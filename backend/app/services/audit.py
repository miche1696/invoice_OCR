from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AuditEvent, DocumentRecord


def record_audit(
    db: Session,
    document: DocumentRecord,
    action: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    reason: str | None = None,
    actor: str | None = None,
) -> AuditEvent:
    settings = get_settings()
    event = AuditEvent(
        event_id=f"audit_{uuid.uuid4().hex[:12]}",
        document_ref_id=document.id,
        revision=document.revision,
        actor=actor or settings.actor_default,
        action=action,
        before=before or {},
        after=after or {},
        reason=reason,
    )
    db.add(event)
    db.flush()
    return event
