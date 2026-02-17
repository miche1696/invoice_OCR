from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db import get_db
from app.models import DocumentRecord, DocumentStatus
from app.queue import get_queue
from app.schemas import (
    AutofixResponse,
    DocumentPatchRequest,
    DocumentResponse,
    ExportRequest,
    ExportResponse,
    ListDocumentsResponse,
    UploadResponse,
    ValidateRequest,
)
from app.services.audit import record_audit
from app.services.canonical import normalize_extraction_result
from app.services.document_inspection import (
    DocumentInspectionError,
    compute_checksum,
    inspect_document,
)
from app.services.exporting import export_document
from app.services.normalization import parse_localized_number
from app.services.revisioning import create_revision, current_snapshot
from app.services.serialization import document_to_response, document_to_summary
from app.services.storage import StorageService
from app.services.tracing import trace_stage
from app.services.validation import validate_extraction
from app.tasks import process_document_task

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)


def _document_query():
    return select(DocumentRecord).options(
        selectinload(DocumentRecord.traces),
        selectinload(DocumentRecord.audits),
        selectinload(DocumentRecord.exports),
    )


def _get_document(db: Session, document_id: str) -> DocumentRecord:
    document = db.scalar(_document_query().where(DocumentRecord.document_id == document_id))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("", response_model=ListDocumentsResponse)
def list_documents(db: Session = Depends(get_db)) -> ListDocumentsResponse:
    documents = db.scalars(select(DocumentRecord).order_by(desc(DocumentRecord.created_at))).all()
    return ListDocumentsResponse(items=[document_to_summary(doc) for doc in documents])


@router.post("", response_model=UploadResponse)
def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)) -> UploadResponse:
    settings = get_settings()

    content = file.file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="File is empty")

    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"File too large. Max {settings.max_file_size_mb}MB")

    mime_type = file.content_type or "application/octet-stream"

    try:
        inspection = inspect_document(content, mime_type)
    except DocumentInspectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    page_count = inspection["page_count"]
    if page_count > settings.max_pages:
        raise HTTPException(status_code=400, detail=f"Page limit exceeded ({settings.max_pages})")

    checksum = compute_checksum(content)
    existing = db.scalar(select(DocumentRecord).where(DocumentRecord.checksum == checksum))
    if existing:
        return UploadResponse(document_id=existing.document_id, status=existing.status, deduplicated=True)

    document_id = f"doc_{uuid.uuid4().hex[:10]}"
    filename = file.filename or f"{document_id}.bin"
    storage_key = f"documents/{document_id}/original/{filename}"

    storage = StorageService()
    storage.put_bytes(storage_key, content, content_type=mime_type)

    document = DocumentRecord(
        document_id=document_id,
        filename=filename,
        mime_type=mime_type,
        checksum=checksum,
        size_bytes=len(content),
        page_count=page_count,
        storage_key=storage_key,
        status=DocumentStatus.PROCESSING,
    )
    db.add(document)
    db.commit()

    try:
        queue = get_queue()
        queue.enqueue("app.tasks.process_document_task", document_id, job_timeout=600)
    except Exception:
        # Keep local demo flow alive even if queue infra is unavailable.
        process_document_task(document_id)

    return UploadResponse(document_id=document_id, status=document.status)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentResponse:
    document = _get_document(db, document_id)
    return DocumentResponse(**document_to_response(document))


@router.get("/{document_id}/file")
def get_document_file(document_id: str, db: Session = Depends(get_db)) -> Response:
    document = _get_document(db, document_id)
    storage = StorageService()
    try:
        data = storage.get_bytes(document.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(content=data, media_type=document.mime_type)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> Response:
    document = _get_document(db, document_id)
    cleanup_keys = {document.storage_key}
    cleanup_keys.update(trace.artifact_key for trace in document.traces if trace.artifact_key)

    db.delete(document)
    db.commit()

    storage = StorageService()
    for key in cleanup_keys:
        try:
            storage.delete_bytes(key)
        except Exception:
            # Keep the primary delete flow resilient; storage cleanup is best-effort.
            logger.warning("Failed to cleanup storage object %s for document %s", key, document_id)

    return Response(status_code=204)


@router.patch("/{document_id}", response_model=DocumentResponse)
def patch_document(
    document_id: str,
    request: DocumentPatchRequest,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    document = _get_document(db, document_id)
    before = current_snapshot(document)

    normalized = normalize_extraction_result(request.extraction_result, document.document_id)
    document.extraction_result = normalized
    document.validation_result = normalized.get("validation", document.validation_result)
    document.status = DocumentStatus.REVIEW

    after = current_snapshot(document)
    create_revision(
        db,
        document,
        action="USER_EDIT",
        before=before,
        after=after,
        reason=request.reason,
    )
    db.commit()
    db.refresh(document)
    return DocumentResponse(**document_to_response(document))


@router.post("/{document_id}/validate", response_model=DocumentResponse)
def validate_document(
    document_id: str,
    request: ValidateRequest,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    document = _get_document(db, document_id)
    if not document.extraction_result:
        raise HTTPException(status_code=400, detail="Document has no extraction result yet")

    before = current_snapshot(document)

    validation = validate_extraction(db, document.extraction_result)
    document.validation_result = validation
    document.extraction_result["validation"] = validation

    if request.force_ready:
        if validation.get("findings") and not request.reason:
            raise HTTPException(status_code=400, detail="Override reason is required")
        document.status = DocumentStatus.READY
        record_audit(
            db,
            document,
            action="FORCE_READY_OVERRIDE",
            before=before,
            after=current_snapshot(document),
            reason=request.reason,
        )
    else:
        document.status = (
            DocumentStatus.READY if validation.get("status") == "READY" else DocumentStatus.REVIEW
        )

    after = current_snapshot(document)
    create_revision(
        db,
        document,
        action="REVALIDATE",
        before=before,
        after=after,
        reason=request.reason,
    )
    db.commit()
    db.refresh(document)
    return DocumentResponse(**document_to_response(document))


@router.post("/{document_id}/autofix-totals", response_model=AutofixResponse)
def autofix_totals(document_id: str, db: Session = Depends(get_db)) -> AutofixResponse:
    document = _get_document(db, document_id)
    extraction = document.extraction_result
    if not extraction:
        raise HTTPException(status_code=400, detail="Document has no extraction result")

    before = current_snapshot(document)

    line_sum = 0.0
    for line in extraction.get("line_items", []):
        value = line.get("line_net_amount", {})
        current = value.get("normalized") if isinstance(value, dict) else None
        if current is None:
            current = parse_localized_number(value.get("value") if isinstance(value, dict) else None)
        line_sum += float(current or 0.0)

    net = round(line_sum, 2)
    vat_rate = 0.22
    vat = round(net * vat_rate, 2)
    gross = round(net + vat, 2)

    totals = extraction.setdefault("totals", {})
    totals.setdefault("net_amount", {})
    totals.setdefault("vat_amount", {})
    totals.setdefault("gross_amount", {})

    for key, amount in [("net_amount", net), ("vat_amount", vat), ("gross_amount", gross)]:
        totals[key]["value"] = amount
        totals[key]["normalized"] = amount
        totals[key]["derived"] = True

    totals["vat_breakdown"] = [{"rate": vat_rate, "taxable": net, "vat": vat}]

    document.extraction_result = extraction
    document.status = DocumentStatus.REVIEW

    after = current_snapshot(document)
    create_revision(
        db,
        document,
        action="AUTOFIX_TOTALS",
        before=before,
        after=after,
        reason="auto-fix totals from lines",
    )
    db.commit()
    return AutofixResponse(document_id=document.document_id, status=document.status, revision=document.revision)


@router.post("/{document_id}/export", response_model=ExportResponse)
def export_doc(
    document_id: str,
    request: ExportRequest,
    db: Session = Depends(get_db),
) -> ExportResponse:
    document = _get_document(db, document_id)

    if document.status not in {DocumentStatus.READY, DocumentStatus.EXPORTED}:
        raise HTTPException(status_code=400, detail="Document must be READY before export")

    before_status = document.status

    with trace_stage(
        db,
        document,
        "export",
        metadata={"send_webhook": request.send_webhook},
        input_ref=f"document:{document.document_id}:rev{document.revision}",
    ) as stage:
        record = export_document(
            db,
            document,
            send_webhook=request.send_webhook,
            webhook_url=request.webhook_url,
            idempotency_key=request.idempotency_key,
        )
        stage["output_ref"] = f"export_version:{record.export_version}"
        stage["metadata"]["webhook_status"] = record.webhook_status

    record_audit(
        db,
        document,
        action="EXPORT",
        before={"status": before_status},
        after={"status": document.status, "export_version": record.export_version},
        reason="manual export",
    )
    db.commit()

    return ExportResponse(
        document_id=document.document_id,
        export_version=record.export_version,
        idempotency_key=record.idempotency_key,
        webhook_status=record.webhook_status,
        payload=record.payload,
    )
