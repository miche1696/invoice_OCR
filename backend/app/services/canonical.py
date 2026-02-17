from __future__ import annotations

from typing import Any

from app.services.normalization import normalize_date_iso, normalize_vat_id, parse_localized_number


def _ensure_field(value: Any) -> dict[str, Any]:
    if isinstance(value, dict) and "value" in value:
        value.setdefault("confidence", None)
        value.setdefault("source", None)
        value.setdefault("normalized", None)
        value.setdefault("derived", False)
        return value
    return {
        "value": value,
        "confidence": None,
        "source": None,
        "normalized": None,
        "derived": False,
    }


def _is_empty_field_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _parse_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"false", "0", "no", "off"}:
            return False
        if lowered in {"true", "1", "yes", "on"}:
            return True
    if value is None:
        return default
    return bool(value)


def _normalize_source_ref(source: Any) -> dict[str, Any] | None:
    if not isinstance(source, dict):
        return None

    page = source.get("page")
    if page is not None:
        try:
            page = int(page)
        except (TypeError, ValueError):
            page = None

    bbox = source.get("bbox")
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            bbox = [float(value) for value in bbox]
        except (TypeError, ValueError):
            bbox = None
    else:
        bbox = None

    if page is None and bbox is None:
        return None
    return {"page": page, "bbox": bbox}


def _normalize_recognized_entities(raw_entities: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_entities, list):
        return []

    normalized_entities: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_entities, start=1):
        if not isinstance(raw, dict):
            continue

        entity_id = str(raw.get("id") or f"ent_{idx}")
        entity_type = str(raw.get("type") or "unknown").strip().lower()
        confidence = raw.get("confidence")
        if confidence is not None:
            try:
                confidence = float(confidence)
            except (TypeError, ValueError):
                confidence = None

        line_no = raw.get("line_no")
        if line_no is not None:
            try:
                line_no = int(line_no)
            except (TypeError, ValueError):
                line_no = None

        normalized_entities.append(
            {
                "id": entity_id,
                "type": entity_type,
                "value": raw.get("value"),
                "confidence": confidence,
                "source": _normalize_source_ref(raw.get("source")),
                "selected": _parse_bool(raw.get("selected"), default=True),
                "line_no": line_no,
            }
        )

    return normalized_entities


def _prune_deselected_fields(
    values: dict[str, Any],
    deselected_entity_ids: set[str],
    *,
    skip_keys: set[str] | None = None,
) -> None:
    skip_keys = skip_keys or set()
    for key, field in list(values.items()):
        if key in skip_keys:
            continue
        if not isinstance(field, dict):
            continue
        entity_id = field.get("entity_id")
        if entity_id is None:
            continue
        if str(entity_id) in deselected_entity_ids:
            values[key] = _ensure_field(None)


def normalize_extraction_result(extraction: dict[str, Any], document_id: str) -> dict[str, Any]:
    extraction = extraction or {}

    supplier = extraction.setdefault("supplier", {})
    invoice = extraction.setdefault("invoice", {})
    totals = extraction.setdefault("totals", {})
    line_items = extraction.setdefault("line_items", [])
    recognized_entities = _normalize_recognized_entities(extraction.get("recognized_entities"))
    deselected_entity_ids = {
        entity["id"] for entity in recognized_entities if entity.get("selected") is False
    }

    supplier["name"] = _ensure_field(supplier.get("name"))
    supplier["vat_id"] = _ensure_field(supplier.get("vat_id"))
    supplier["tax_id"] = _ensure_field(supplier.get("tax_id"))
    supplier["address"] = _ensure_field(supplier.get("address"))
    supplier["iban"] = _ensure_field(supplier.get("iban"))

    invoice["number"] = _ensure_field(invoice.get("number"))
    invoice["date"] = _ensure_field(invoice.get("date"))
    invoice["currency"] = _ensure_field(invoice.get("currency") or "EUR")
    invoice["po_number"] = _ensure_field(invoice.get("po_number"))
    invoice["payment_terms"] = _ensure_field(invoice.get("payment_terms"))
    invoice["customer_entity"] = _ensure_field(invoice.get("customer_entity"))

    totals["net_amount"] = _ensure_field(totals.get("net_amount"))
    vat_amount = _ensure_field(totals.get("vat_amount"))
    if _is_empty_field_value(vat_amount.get("value")):
        for alias_key in ("total_tax_amount", "total_tax", "tax_amount", "tax"):
            alias_value = _ensure_field(totals.get(alias_key))
            if not _is_empty_field_value(alias_value.get("value")):
                vat_amount = alias_value
                break
    totals["vat_amount"] = vat_amount
    totals["gross_amount"] = _ensure_field(totals.get("gross_amount"))
    totals.setdefault("vat_breakdown", [])

    supplier_vat = normalize_vat_id(supplier["vat_id"].get("value"))
    if supplier_vat:
        supplier["vat_id"]["normalized"] = supplier_vat

    invoice_date = normalize_date_iso(invoice["date"].get("value"))
    if invoice_date:
        invoice["date"]["normalized"] = invoice_date

    for key in ["net_amount", "vat_amount", "gross_amount"]:
        parsed = parse_localized_number(totals[key].get("value"))
        if parsed is not None:
            totals[key]["normalized"] = round(parsed, 2)
            totals[key]["value"] = round(parsed, 2)

    normalized_lines = []
    for idx, line in enumerate(line_items, start=1):
        item = dict(line)
        item["line_no"] = item.get("line_no") or idx

        for field_name in [
            "item_code",
            "description",
            "quantity",
            "uom",
            "unit_price",
            "line_net_amount",
            "vat_rate",
            "delivery_note_ref",
        ]:
            item[field_name] = _ensure_field(item.get(field_name))

        quantity = parse_localized_number(item["quantity"].get("value"))
        unit_price = parse_localized_number(item["unit_price"].get("value"))
        line_net = parse_localized_number(item["line_net_amount"].get("value"))

        if quantity is not None:
            item["quantity"]["normalized"] = quantity
            item["quantity"]["value"] = quantity
        if unit_price is not None:
            item["unit_price"]["normalized"] = round(unit_price, 4)
            item["unit_price"]["value"] = round(unit_price, 4)

        if line_net is not None:
            item["line_net_amount"]["normalized"] = round(line_net, 2)
            item["line_net_amount"]["value"] = round(line_net, 2)
        elif quantity is not None and unit_price is not None:
            derived = round(quantity * unit_price, 2)
            item["line_net_amount"]["value"] = derived
            item["line_net_amount"]["normalized"] = derived
            item["line_net_amount"]["derived"] = True

        vat_rate = parse_localized_number(item["vat_rate"].get("value"))
        if vat_rate is not None:
            if vat_rate > 1:
                vat_rate = vat_rate / 100.0
            item["vat_rate"]["normalized"] = round(vat_rate, 4)
            item["vat_rate"]["value"] = round(vat_rate, 4)

        normalized_lines.append(item)

    if deselected_entity_ids:
        _prune_deselected_fields(supplier, deselected_entity_ids)
        _prune_deselected_fields(invoice, deselected_entity_ids)
        _prune_deselected_fields(totals, deselected_entity_ids, skip_keys={"vat_breakdown"})
        for item in normalized_lines:
            _prune_deselected_fields(item, deselected_entity_ids, skip_keys={"line_no"})

    extraction["document_id"] = document_id
    extraction.setdefault("document_type", {"label": "SupplierInvoice", "confidence": 0.8})
    extraction["supplier"] = supplier
    extraction["invoice"] = invoice
    extraction["totals"] = totals
    extraction["line_items"] = normalized_lines
    extraction["recognized_entities"] = recognized_entities
    extraction.setdefault("model_info", {"provider": "unknown", "version": "unknown"})
    extraction.setdefault("timestamps", {})
    extraction.setdefault("validation", {"status": "REVIEW", "findings": []})

    return extraction
