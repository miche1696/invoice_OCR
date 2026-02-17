from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import RuntimeSetting

RUNTIME_KEYS = {
    "trace_enabled",
    "trace_level",
    "raw_artifacts_enabled",
    "low_conf_threshold",
    "fuzzy_match_threshold",
}


def _to_string(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _parse_value(key: str, value: str) -> object:
    if key in {"trace_enabled", "raw_artifacts_enabled"}:
        return value.lower() == "true"
    if key in {"low_conf_threshold", "fuzzy_match_threshold"}:
        return float(value)
    return value


def get_runtime_settings(db: Session) -> dict[str, object]:
    settings = get_settings()
    defaults = {
        "trace_enabled": settings.trace_enabled,
        "trace_level": settings.trace_level,
        "raw_artifacts_enabled": settings.raw_artifacts_enabled,
        "low_conf_threshold": settings.low_conf_threshold,
        "fuzzy_match_threshold": settings.fuzzy_match_threshold,
    }

    rows = db.scalars(select(RuntimeSetting).where(RuntimeSetting.key.in_(RUNTIME_KEYS))).all()
    for row in rows:
        defaults[row.key] = _parse_value(row.key, row.value)
    return defaults


def update_runtime_settings(db: Session, patch: dict[str, object]) -> dict[str, object]:
    current = get_runtime_settings(db)
    for key, value in patch.items():
        if key not in RUNTIME_KEYS or value is None:
            continue
        row = db.get(RuntimeSetting, key)
        if row is None:
            row = RuntimeSetting(key=key, value=_to_string(value))
            db.add(row)
        else:
            row.value = _to_string(value)
        current[key] = value
    db.commit()
    return current
