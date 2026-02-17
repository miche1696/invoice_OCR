from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocumentRecord, DocumentRevision
from app.services.audit import record_audit


def current_snapshot(document: DocumentRecord) -> dict[str, Any]:
    return {
        "extraction_result": document.extraction_result or {},
        "validation_result": document.validation_result or {},
        "status": document.status,
    }


def create_revision(
    db: Session,
    document: DocumentRecord,
    *,
    action: str,
    before: dict[str, Any],
    after: dict[str, Any],
    reason: str | None = None,
) -> int:
    document.revision += 1
    revision = DocumentRevision(
        document_ref_id=document.id,
        revision=document.revision,
        snapshot=after,
    )
    db.add(revision)
    record_audit(
        db,
        document,
        action=action,
        before=before,
        after=after,
        reason=reason,
    )
    db.flush()
    return document.revision


def get_revision_snapshot(db: Session, document: DocumentRecord, revision: int) -> dict[str, Any] | None:
    row = db.scalar(
        select(DocumentRevision).where(
            DocumentRevision.document_ref_id == document.id,
            DocumentRevision.revision == revision,
        )
    )
    return row.snapshot if row else None
