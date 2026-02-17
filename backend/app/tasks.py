from __future__ import annotations

import logging
import time
from typing import Any

from sqlalchemy import select

from app.db import SessionLocal
from app.models import DocumentRecord, DocumentStatus
from app.services.canonical import normalize_extraction_result
from app.services.extraction import ExtractionService
from app.services.revisioning import create_revision, current_snapshot
from app.services.runtime_settings import get_runtime_settings
from app.services.storage import StorageService
from app.services.tracing import trace_stage
from app.services.validation import validate_extraction

logger = logging.getLogger(__name__)


def _run_extraction_with_retry(
    service: ExtractionService,
    *,
    document_id: str,
    filename: str,
    mime_type: str,
    data: bytes,
) -> dict[str, Any]:
    attempts = 3
    for attempt in range(attempts):
        try:
            return service.extract(
                document_id=document_id,
                filename=filename,
                mime_type=mime_type,
                data=data,
            )
        except Exception:
            if attempt == attempts - 1:
                raise
            sleep_for = 2**attempt
            time.sleep(sleep_for)
    raise RuntimeError("Unexpected extraction retry flow")


def process_document_task(document_id: str) -> None:
    db = SessionLocal()
    try:
        document = db.scalar(select(DocumentRecord).where(DocumentRecord.document_id == document_id))
        if document is None:
            logger.error("Document %s not found", document_id)
            return

        document.status = DocumentStatus.PROCESSING
        document.processing_error = None
        db.commit()

        storage = StorageService()
        extraction_service = ExtractionService()

        with trace_stage(db, document, "ingest", metadata={"document_id": document.document_id}) as stage:
            data = storage.get_bytes(document.storage_key)
            stage["metadata"]["bytes"] = len(data)

        with trace_stage(db, document, "preprocess") as stage:
            # Light preprocessing MVP: passthrough bytes + metadata for traceability.
            preprocessed_data = data
            stage["metadata"]["mode"] = "light_passthrough"
            stage["output_ref"] = "preprocess:passthrough"

        with trace_stage(db, document, "extract") as stage:
            extracted = _run_extraction_with_retry(
                extraction_service,
                document_id=document.document_id,
                filename=document.filename,
                mime_type=document.mime_type,
                data=preprocessed_data,
            )
            model_info = extracted.get("model_info", {})
            stage["model_version"] = model_info.get("version")
            runtime = get_runtime_settings(db)
            if runtime.get("raw_artifacts_enabled", True):
                artifact_key = (
                    f"artifacts/{document.document_id}/extract/rev{document.revision + 1}_raw.json"
                )
                storage.put_json(artifact_key, extracted)
                stage["artifact_key"] = artifact_key

        with trace_stage(db, document, "normalize") as stage:
            normalized = normalize_extraction_result(extracted, document.document_id)
            stage["metadata"]["line_count"] = len(normalized.get("line_items", []))

        before = current_snapshot(document)
        with trace_stage(db, document, "validate") as stage:
            validation = validate_extraction(db, normalized)
            normalized["validation"] = validation

            document.extraction_result = normalized
            document.validation_result = validation
            document.status = (
                DocumentStatus.READY if validation.get("status") == "READY" else DocumentStatus.REVIEW
            )
            document.processing_error = None
            db.flush()
            stage["metadata"]["findings"] = len(validation.get("findings", []))
            stage["output_ref"] = f"status:{document.status}"

        after = current_snapshot(document)
        create_revision(
            db,
            document,
            action="SYSTEM_EXTRACTION",
            before=before,
            after=after,
        )
        db.commit()

    except Exception as exc:
        logger.exception("Failed processing document %s", document_id)
        document = db.scalar(select(DocumentRecord).where(DocumentRecord.document_id == document_id))
        if document:
            document.status = DocumentStatus.ERROR
            document.processing_error = str(exc)
            db.commit()
    finally:
        db.close()
