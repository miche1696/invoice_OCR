from __future__ import annotations

from typing import Any

from rapidfuzz import fuzz


def _field_value(line: dict[str, Any], key: str) -> Any:
    value = line.get(key)
    if isinstance(value, dict):
        return value.get("value")
    return value


def match_invoice_to_po(
    invoice_lines: list[dict[str, Any]],
    po_lines: list[dict[str, Any]],
    fuzzy_threshold: float,
) -> dict[str, Any]:
    matched_lines: list[dict[str, Any]] = []
    unmatched_invoice: list[dict[str, Any]] = []
    used_po_idx: set[int] = set()

    for inv_line in invoice_lines:
        inv_code = _field_value(inv_line, "item_code")
        inv_desc = (_field_value(inv_line, "description") or "").strip()
        inv_qty = _field_value(inv_line, "quantity")
        inv_price = _field_value(inv_line, "unit_price")

        best_idx = None
        best_score = 0.0
        best_reason = ""

        for idx, po_line in enumerate(po_lines):
            if idx in used_po_idx:
                continue
            score = 0.0
            reason = ""

            po_code = po_line.get("item_code")
            po_desc = (po_line.get("description") or "").strip()
            po_qty = po_line.get("quantity")
            po_price = po_line.get("unit_price")

            if inv_code and po_code and str(inv_code).lower() == str(po_code).lower():
                score = 100
                reason = "item_code_exact"
            else:
                desc_score = fuzz.token_set_ratio(inv_desc, po_desc)
                if desc_score >= fuzzy_threshold * 100:
                    score = desc_score
                    reason = "description_fuzzy"

            if score == 0 and inv_qty is not None and inv_price is not None:
                qty_delta = abs(float(inv_qty) - float(po_qty or 0))
                price_delta = abs(float(inv_price) - float(po_price or 0))
                if qty_delta <= 0.01 and price_delta <= 0.02:
                    score = 75
                    reason = "qty_price_heuristic"

            if score > best_score:
                best_idx = idx
                best_score = score
                best_reason = reason

        if best_idx is None:
            unmatched_invoice.append(inv_line)
            continue

        used_po_idx.add(best_idx)
        matched_lines.append(
            {
                "invoice_line_no": inv_line.get("line_no"),
                "po_line_no": po_lines[best_idx].get("line_no"),
                "score": round(best_score, 2),
                "reason": best_reason,
            }
        )

    unmatched_po = [line for idx, line in enumerate(po_lines) if idx not in used_po_idx]

    total_invoice_lines = max(len(invoice_lines), 1)
    total_score = sum(match["score"] for match in matched_lines)
    normalized_score = round(total_score / total_invoice_lines, 2)

    return {
        "matched_lines": matched_lines,
        "unmatched_invoice_lines": unmatched_invoice,
        "unmatched_po_lines": unmatched_po,
        "match_score": normalized_score,
    }
