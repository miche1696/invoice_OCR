from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

from sqlalchemy.orm import Session

from app.models import DocumentRecord, TraceEvent
from app.services.runtime_settings import get_runtime_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _duration_ms(start: float, end: float) -> int:
    return int((end - start) * 1000)


def trace_event(
    db: Session,
    document: DocumentRecord,
    stage: str,
    status: str,
    started_at: datetime,
    ended_at: datetime,
    duration_ms: int,
    metadata: dict[str, Any] | None = None,
    error: str | None = None,
    input_ref: str | None = None,
    output_ref: str | None = None,
    model_version: str | None = None,
    artifact_key: str | None = None,
) -> None:
    runtime = get_runtime_settings(db)
    if not runtime.get("trace_enabled", True):
        return

    event = TraceEvent(
        document_ref_id=document.id,
        stage=stage,
        status=status,
        started_at=started_at,
        ended_at=ended_at,
        duration_ms=duration_ms,
        metadata_json=metadata or {},
        error=error,
        input_ref=input_ref,
        output_ref=output_ref,
        model_version=model_version,
        artifact_key=artifact_key,
    )
    db.add(event)
    db.flush()


@contextmanager
def trace_stage(
    db: Session,
    document: DocumentRecord,
    stage: str,
    metadata: dict[str, Any] | None = None,
    input_ref: str | None = None,
):
    started_at = utcnow()
    start_perf = perf_counter()
    state: dict[str, Any] = {
        "output_ref": None,
        "model_version": None,
        "artifact_key": None,
        "metadata": metadata or {},
    }
    try:
        yield state
        ended_at = utcnow()
        end_perf = perf_counter()
        trace_event(
            db=db,
            document=document,
            stage=stage,
            status="SUCCESS",
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=_duration_ms(start_perf, end_perf),
            metadata=state.get("metadata") or {},
            input_ref=input_ref,
            output_ref=state.get("output_ref"),
            model_version=state.get("model_version"),
            artifact_key=state.get("artifact_key"),
        )
        db.commit()
    except Exception as exc:
        ended_at = utcnow()
        end_perf = perf_counter()
        trace_event(
            db=db,
            document=document,
            stage=stage,
            status="ERROR",
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=_duration_ms(start_perf, end_perf),
            metadata=state.get("metadata") or {},
            error=str(exc),
            input_ref=input_ref,
            output_ref=state.get("output_ref"),
            model_version=state.get("model_version"),
            artifact_key=state.get("artifact_key"),
        )
        db.commit()
        raise
