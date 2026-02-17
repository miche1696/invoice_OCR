from __future__ import annotations

from app.models import DocumentRecord


def document_to_summary(document: DocumentRecord) -> dict:
    return {
        "document_id": document.document_id,
        "filename": document.filename,
        "status": document.status,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "revision": document.revision,
        "latest_export_version": document.latest_export_version,
    }


def document_to_response(document: DocumentRecord) -> dict:
    traces = [
        {
            "stage": trace.stage,
            "status": trace.status,
            "started_at": trace.started_at,
            "ended_at": trace.ended_at,
            "duration_ms": trace.duration_ms,
            "input_ref": trace.input_ref,
            "output_ref": trace.output_ref,
            "model_version": trace.model_version,
            "artifact_key": trace.artifact_key,
            "error": trace.error,
            "metadata": trace.metadata_json,
        }
        for trace in sorted(document.traces, key=lambda t: t.id)
    ]
    audits = [
        {
            "event_id": audit.event_id,
            "revision": audit.revision,
            "actor": audit.actor,
            "action": audit.action,
            "before": audit.before,
            "after": audit.after,
            "reason": audit.reason,
            "created_at": audit.created_at,
        }
        for audit in sorted(document.audits, key=lambda a: a.id)
    ]
    exports = [
        {
            "export_version": export.export_version,
            "idempotency_key": export.idempotency_key,
            "payload_hash": export.payload_hash,
            "payload": export.payload,
            "webhook_status": export.webhook_status,
            "response_body": export.response_body,
            "webhook_url": export.webhook_url,
            "exported_at": export.exported_at,
        }
        for export in sorted(document.exports, key=lambda e: e.id)
    ]

    payload = document_to_summary(document)
    payload.update(
        {
            "page_count": document.page_count,
            "checksum": document.checksum,
            "extraction_result": document.extraction_result or {},
            "validation_result": document.validation_result or {},
            "processing_error": document.processing_error,
            "traces": traces,
            "audits": audits,
            "exports": exports,
        }
    )
    return payload
