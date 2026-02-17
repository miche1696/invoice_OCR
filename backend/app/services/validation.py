from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import PurchaseOrder
from app.services.matching import match_invoice_to_po
from app.services.normalization import parse_localized_number
from app.services.runtime_settings import get_runtime_settings

REQUIRED_READY_FIELDS = [
    ("supplier", "name"),
    ("invoice", "number"),
    ("invoice", "date"),
    ("invoice", "currency"),
    ("totals", "net_amount"),
    ("totals", "vat_amount"),
    ("totals", "gross_amount"),
]


def _field_dict(section: dict[str, Any], key: str) -> dict[str, Any]:
    value = section.get(key, {})
    if isinstance(value, dict):
        return value
    return {"value": value}


def _field_value(section: dict[str, Any], key: str) -> Any:
    field = _field_dict(section, key)
    value = field.get("normalized")
    if value is not None:
        return value
    return field.get("value")


def _line_field_value(line: dict[str, Any], key: str) -> Any:
    value = line.get(key)
    if isinstance(value, dict):
        return value.get("normalized") if value.get("normalized") is not None else value.get("value")
    return value


def _add_finding(
    findings: list[dict[str, Any]],
    *,
    severity: str,
    code: str,
    message: str,
    field: str | None = None,
    evidence: dict[str, Any] | None = None,
    suggestion: str | None = None,
) -> None:
    findings.append(
        {
            "severity": severity,
            "code": code,
            "field": field,
            "message": message,
            "evidence": evidence or {},
            "suggestion": suggestion,
        }
    )


def validate_extraction(
    db: Session,
    extraction: dict[str, Any],
    *,
    tolerance: float | None = None,
) -> dict[str, Any]:
    app_settings = get_settings()
    runtime_settings = get_runtime_settings(db)

    tolerance = tolerance if tolerance is not None else app_settings.tolerance_amount
    low_conf_threshold = float(runtime_settings.get("low_conf_threshold", app_settings.low_conf_threshold))
    fuzzy_match_threshold = float(
        runtime_settings.get("fuzzy_match_threshold", app_settings.fuzzy_match_threshold)
    )

    findings: list[dict[str, Any]] = []

    supplier = extraction.get("supplier", {})
    invoice = extraction.get("invoice", {})
    totals = extraction.get("totals", {})
    line_items: list[dict[str, Any]] = extraction.get("line_items", [])

    for section_name, field_name in REQUIRED_READY_FIELDS:
        section = extraction.get(section_name, {})
        value = _field_value(section, field_name)
        if value in (None, ""):
            _add_finding(
                findings,
                severity="ERROR",
                code="MISSING_REQUIRED",
                field=f"{section_name}.{field_name}",
                message="Required field missing",
                suggestion="Fill this field before export",
            )

    net_amount = parse_localized_number(_field_value(totals, "net_amount")) or 0.0
    vat_amount = parse_localized_number(_field_value(totals, "vat_amount")) or 0.0
    gross_amount = parse_localized_number(_field_value(totals, "gross_amount")) or 0.0

    line_sum = 0.0
    for idx, line in enumerate(line_items, start=1):
        description = _line_field_value(line, "description")
        qty = parse_localized_number(_line_field_value(line, "quantity"))
        unit_price = parse_localized_number(_line_field_value(line, "unit_price"))
        line_amount = parse_localized_number(_line_field_value(line, "line_net_amount"))

        if not description or qty is None or unit_price is None:
            _add_finding(
                findings,
                severity="WARNING",
                code="INVALID_LINE_MINIMUM",
                field=f"line_items[{idx}]",
                message="Line item misses minimum fields (description, quantity, unit_price)",
            )

        if line_amount is None and qty is not None and unit_price is not None:
            line_amount = round(qty * unit_price, 2)
            line.setdefault("line_net_amount", {})
            if isinstance(line["line_net_amount"], dict):
                line["line_net_amount"]["value"] = line_amount
                line["line_net_amount"]["derived"] = True
        line_sum += float(line_amount or 0)

    if abs(line_sum - net_amount) > tolerance:
        _add_finding(
            findings,
            severity="WARNING",
            code="TOTALS_MISMATCH_LINES_NET",
            field="totals.net_amount",
            message="Sum of line net amounts does not match net total",
            evidence={"line_sum": round(line_sum, 2), "net_amount": net_amount},
            suggestion="Use auto-fix totals or correct line values",
        )

    if abs((net_amount + vat_amount) - gross_amount) > tolerance:
        _add_finding(
            findings,
            severity="ERROR",
            code="TOTALS_MISMATCH_GROSS",
            field="totals.gross_amount",
            message="net_amount + vat_amount does not match gross_amount",
            evidence={
                "net_plus_vat": round(net_amount + vat_amount, 2),
                "gross_amount": gross_amount,
            },
            suggestion="Correct totals before export or override with reason",
        )

    po_number = _field_value(invoice, "po_number")
    matching_result: dict[str, Any] = {
        "matched_lines": [],
        "unmatched_invoice_lines": [],
        "unmatched_po_lines": [],
        "match_score": 0,
    }

    if not po_number:
        _add_finding(
            findings,
            severity="WARNING",
            code="PO_NOT_FOUND",
            field="invoice.po_number",
            message="PO number missing on invoice",
            suggestion="Enter PO number or continue with override",
        )
    else:
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == str(po_number)))
        if po is None:
            _add_finding(
                findings,
                severity="WARNING",
                code="PO_NOT_FOUND",
                field="invoice.po_number",
                message=f"PO {po_number} not found in reference data",
                suggestion="Import PO data or override with reason",
            )
        else:
            po_lines = [
                {
                    "line_no": line.line_no,
                    "item_code": line.item_code,
                    "description": line.description,
                    "quantity": line.quantity,
                    "uom": line.uom,
                    "unit_price": line.unit_price,
                    "line_amount": line.line_amount,
                }
                for line in po.lines
            ]
            matching_result = match_invoice_to_po(line_items, po_lines, fuzzy_threshold=fuzzy_match_threshold)

            if matching_result["unmatched_invoice_lines"]:
                _add_finding(
                    findings,
                    severity="WARNING",
                    code="UNMATCHED_INVOICE_LINES",
                    field="line_items",
                    message="One or more invoice lines could not be matched to PO lines",
                    evidence={"count": len(matching_result["unmatched_invoice_lines"])},
                )

    for section_name in ["supplier", "invoice", "totals"]:
        section = extraction.get(section_name, {})
        for key, field in section.items():
            if not isinstance(field, dict):
                continue
            conf = field.get("confidence")
            if conf is not None and float(conf) < low_conf_threshold:
                _add_finding(
                    findings,
                    severity="WARNING",
                    code="LOW_CONFIDENCE",
                    field=f"{section_name}.{key}",
                    message="Field confidence below threshold",
                    evidence={"confidence": conf, "threshold": low_conf_threshold},
                )

    for idx, line in enumerate(line_items, start=1):
        for key, field in line.items():
            if not isinstance(field, dict):
                continue
            conf = field.get("confidence")
            if conf is not None and float(conf) < low_conf_threshold:
                _add_finding(
                    findings,
                    severity="WARNING",
                    code="LOW_CONFIDENCE",
                    field=f"line_items[{idx}].{key}",
                    message="Line field confidence below threshold",
                    evidence={"confidence": conf, "threshold": low_conf_threshold},
                )

    has_blocking_errors = any(f["severity"] == "ERROR" for f in findings)
    status = "REVIEW" if findings else "READY"
    if has_blocking_errors:
        status = "REVIEW"

    return {
        "status": status,
        "findings": findings,
        "matching": matching_result,
        "metrics": {
            "line_sum": round(line_sum, 2),
            "net_amount": net_amount,
            "vat_amount": vat_amount,
            "gross_amount": gross_amount,
        },
    }
