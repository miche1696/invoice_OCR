from __future__ import annotations

import hashlib
import json
from typing import Any

import httpx
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import DocumentRecord, DocumentStatus, ExportRecord, Vendor
from app.services.normalization import normalize_vat_id


def _field_value(section: dict[str, Any], key: str) -> Any:
    field = section.get(key)
    if isinstance(field, dict):
        return field.get("normalized") if field.get("normalized") is not None else field.get("value")
    return field


def _line_field_value(line: dict[str, Any], key: str) -> Any:
    value = line.get(key)
    if isinstance(value, dict):
        return value.get("normalized") if value.get("normalized") is not None else value.get("value")
    return value


def resolve_vendor_id(db: Session, extraction: dict[str, Any]) -> str:
    supplier = extraction.get("supplier", {})
    supplier_name = (_field_value(supplier, "name") or "").strip()
    vat_id = normalize_vat_id(_field_value(supplier, "vat_id"))

    if vat_id:
        vendor = db.scalar(select(Vendor).where(Vendor.vat_id == vat_id))
        if vendor:
            return vendor.vendor_id

    if supplier_name:
        vendors = db.scalars(select(Vendor)).all()
        best_score = 0
        best_vendor = None
        for vendor in vendors:
            score = fuzz.token_set_ratio(supplier_name.lower(), vendor.name.lower())
            if score > best_score:
                best_score = score
                best_vendor = vendor
        if best_vendor and best_score >= 80:
            return best_vendor.vendor_id

    return "unknown"


def build_posting_payload(document: DocumentRecord, db: Session) -> dict[str, Any]:
    extraction = document.extraction_result or {}
    supplier = extraction.get("supplier", {})
    invoice = extraction.get("invoice", {})
    totals = extraction.get("totals", {})
    line_items = extraction.get("line_items", [])

    vendor_id = resolve_vendor_id(db, extraction)

    accounting_lines = []
    for line in line_items:
        qty = _line_field_value(line, "quantity")
        unit_price = _line_field_value(line, "unit_price")
        line_amount = _line_field_value(line, "line_net_amount")
        if line_amount is None and qty is not None and unit_price is not None:
            line_amount = round(float(qty) * float(unit_price), 2)

        accounting_lines.append(
            {
                "line_no": line.get("line_no"),
                "item_code": _line_field_value(line, "item_code"),
                "description": _line_field_value(line, "description"),
                "quantity": qty,
                "uom": _line_field_value(line, "uom"),
                "unit_price": unit_price,
                "line_net_amount": line_amount,
                "account_code": "6000",
            }
        )

    vat_lines = totals.get("vat_breakdown") or []
    if not vat_lines:
        vat_lines = [
            {
                "rate": _line_field_value(line_items[0], "vat_rate") if line_items else None,
                "taxable": _field_value(totals, "net_amount"),
                "vat": _field_value(totals, "vat_amount"),
            }
        ]

    return {
        "vendor_id": vendor_id,
        "header": {
            "supplier_name": _field_value(supplier, "name"),
            "supplier_vat_id": normalize_vat_id(_field_value(supplier, "vat_id")),
            "invoice_number": _field_value(invoice, "number"),
            "invoice_date": _field_value(invoice, "date"),
            "currency": _field_value(invoice, "currency") or "EUR",
            "po_number": _field_value(invoice, "po_number"),
            "gross_amount": _field_value(totals, "gross_amount"),
            "net_amount": _field_value(totals, "net_amount"),
            "vat_amount": _field_value(totals, "vat_amount"),
        },
        "accounting_lines": accounting_lines,
        "vat_lines": vat_lines,
        "references": {
            "document_id": document.document_id,
            "revision": document.revision,
        },
        "attachments": {
            "storage_key": document.storage_key,
            "filename": document.filename,
            "mime_type": document.mime_type,
        },
    }


def create_or_get_export_record(
    db: Session,
    document: DocumentRecord,
    payload: dict[str, Any],
    *,
    idempotency_key: str,
    export_version: int,
) -> ExportRecord:
    existing = db.scalar(select(ExportRecord).where(ExportRecord.idempotency_key == idempotency_key))
    if existing:
        return existing

    payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    record = ExportRecord(
        document_ref_id=document.id,
        export_version=export_version,
        idempotency_key=idempotency_key,
        payload=payload,
        payload_hash=payload_hash,
    )
    db.add(record)
    db.flush()
    return record


def send_to_webhook(payload: dict[str, Any], webhook_url: str) -> tuple[str, str]:
    settings = get_settings()
    with httpx.Client(timeout=settings.request_timeout_seconds) as client:
        response = client.post(webhook_url, json=payload)
        body = response.text[:3000]
        status = f"HTTP_{response.status_code}"
        return status, body


def export_document(
    db: Session,
    document: DocumentRecord,
    *,
    send_webhook: bool,
    webhook_url: str | None,
    idempotency_key: str | None,
) -> ExportRecord:
    payload = build_posting_payload(document, db)

    next_version = document.latest_export_version + 1
    computed_key = idempotency_key or f"{document.document_id}:rev{document.revision}"

    record = create_or_get_export_record(
        db,
        document,
        payload,
        idempotency_key=computed_key,
        export_version=next_version,
    )

    if record.id == 0:
        # SQLAlchemy won't set id=0, this branch is only defensive.
        pass

    if record.webhook_status is None and send_webhook:
        target_url = webhook_url or get_settings().webhook_default_url
        try:
            status, body = send_to_webhook(payload, target_url)
            record.webhook_status = status
            record.response_body = body
            record.webhook_url = target_url
        except Exception as exc:
            record.webhook_status = "ERROR"
            record.response_body = str(exc)
            record.webhook_url = target_url

    if record.export_version == next_version:
        document.latest_export_version = next_version
    document.status = DocumentStatus.EXPORTED

    db.flush()
    return record
