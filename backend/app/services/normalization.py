from __future__ import annotations

import re
from datetime import date
from typing import Any

from dateutil import parser as date_parser


def parse_localized_number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None

    cleaned = re.sub(r"[^0-9,.-]", "", text)
    if cleaned.count(",") > 0 and cleaned.count(".") > 0:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif cleaned.count(",") > 0:
        cleaned = cleaned.replace(".", "").replace(",", ".")

    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_vat_id(value: str | None) -> str | None:
    if not value:
        return None
    text = re.sub(r"\s+", "", value.upper())
    if text.startswith("IT"):
        suffix = re.sub(r"\D", "", text[2:])
        return f"IT{suffix}" if suffix else None
    digits = re.sub(r"\D", "", text)
    return digits or None


def normalize_date_iso(value: str | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    try:
        return date_parser.parse(text, dayfirst=True).date().isoformat()
    except Exception:
        return None


def make_field(
    value: Any,
    confidence: float | None = None,
    page: int | None = None,
    bbox: list[float] | None = None,
    normalized: Any | None = None,
    derived: bool = False,
) -> dict[str, Any]:
    field: dict[str, Any] = {
        "value": value,
        "confidence": confidence,
        "source": {"page": page, "bbox": bbox} if page is not None or bbox else None,
        "normalized": normalized,
        "derived": derived,
    }
    return field
