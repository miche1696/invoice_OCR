from __future__ import annotations

import csv
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base, engine
from app.models import (
    AuditEvent,
    DocumentRecord,
    DocumentRevision,
    ExportRecord,
    PurchaseOrder,
    PurchaseOrderLine,
    TraceEvent,
    Vendor,
)
from app.services.document_inspection import compute_checksum, inspect_document
from app.services.storage import StorageService

logger = logging.getLogger(__name__)


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def seed_vendors(db: Session) -> None:
    vendors = [
        {"vendor_id": "VEND-ACME", "name": "ACME SRL", "vat_id": "IT01234567890"},
        {"vendor_id": "VEND-BETA", "name": "Beta Tools GmbH", "vat_id": "DE123456789"},
        {"vendor_id": "VEND-US1", "name": "Northwind Supplies Inc", "vat_id": None},
    ]
    for payload in vendors:
        exists = db.scalar(select(Vendor).where(Vendor.vendor_id == payload["vendor_id"]))
        if exists:
            continue
        db.add(Vendor(**payload))


def seed_purchase_orders(db: Session, csv_path: Path) -> None:
    if not csv_path.exists():
        return

    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["po_number"], []).append(row)

    for po_number, po_rows in grouped.items():
        existing = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == po_number))
        if existing:
            continue

        first = po_rows[0]
        po = PurchaseOrder(
            po_number=po_number,
            supplier_name=first["supplier_name"],
            supplier_vat_id=first["supplier_vat_id"] or None,
            currency=first["currency"] or "EUR",
            total_amount=float(first["total_amount"]) if first["total_amount"] else None,
        )
        db.add(po)
        db.flush()

        for row in po_rows:
            db.add(
                PurchaseOrderLine(
                    po_id=po.id,
                    line_no=int(row["line_no"]),
                    item_code=row["item_code"] or None,
                    description=row["description"],
                    quantity=float(row["quantity"]) if row["quantity"] else None,
                    uom=row["uom"] or None,
                    unit_price=float(row["unit_price"]) if row["unit_price"] else None,
                    line_amount=float(row["line_amount"]) if row["line_amount"] else None,
                )
            )


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return _utcnow()
    candidate = ts.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return _utcnow()


def _payload_hash(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def seed_demo_documents(db: Session, seed_dir: Path) -> None:
    if not seed_dir.exists():
        return

    storage = StorageService()

    for fixture_path in sorted(seed_dir.glob("*.json")):
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        document_id = fixture.get("document_id")
        if not document_id:
            continue

        exists = db.scalar(select(DocumentRecord).where(DocumentRecord.document_id == document_id))
        if exists:
            continue

        filename = fixture.get("filename") or "seed-document.bin"
        source_file = fixture.get("source_file") or filename
        source_path = seed_dir / source_file
        if not source_path.exists():
            logger.warning("Seed fixture %s missing source file %s", fixture_path, source_path)
            continue

        mime_type = fixture.get("mime_type") or "application/octet-stream"
        data = source_path.read_bytes()

        try:
            inspection = inspect_document(data, mime_type)
            page_count = inspection.get("page_count", 1)
        except Exception:
            page_count = 1

        checksum = compute_checksum(data)
        storage_key = f"documents/{document_id}/original/{filename}"
        storage.put_bytes(storage_key, data, content_type=mime_type)

        created_at = _parse_iso(fixture.get("created_at"))
        updated_at = _parse_iso(fixture.get("updated_at"))

        document = DocumentRecord(
            document_id=document_id,
            filename=filename,
            mime_type=mime_type,
            checksum=checksum,
            size_bytes=len(data),
            page_count=page_count,
            storage_key=storage_key,
            status=fixture.get("status") or "REVIEW",
            revision=int(fixture.get("revision") or 0),
            latest_export_version=int(fixture.get("latest_export_version") or 0),
            extraction_result=fixture.get("extraction_result") or {},
            validation_result=fixture.get("validation_result") or {},
            created_at=created_at,
            updated_at=updated_at,
        )
        db.add(document)
        db.flush()

        if document.revision > 0:
            db.add(
                DocumentRevision(
                    document_ref_id=document.id,
                    revision=document.revision,
                    snapshot={
                        "extraction_result": document.extraction_result,
                        "validation_result": document.validation_result,
                        "status": document.status,
                    },
                    created_at=updated_at,
                )
            )

        for trace in fixture.get("traces", []):
            db.add(
                TraceEvent(
                    document_ref_id=document.id,
                    stage=trace.get("stage") or "seed",
                    status=trace.get("status") or "SUCCESS",
                    started_at=_parse_iso(trace.get("started_at")),
                    ended_at=_parse_iso(trace.get("ended_at")) if trace.get("ended_at") else None,
                    duration_ms=trace.get("duration_ms"),
                    input_ref=trace.get("input_ref"),
                    output_ref=trace.get("output_ref"),
                    model_version=trace.get("model_version"),
                    artifact_key=trace.get("artifact_key"),
                    error=trace.get("error"),
                    metadata_json=trace.get("metadata") or {},
                    created_at=_parse_iso(trace.get("created_at") or trace.get("started_at")),
                )
            )

        for audit in fixture.get("audits", []):
            db.add(
                AuditEvent(
                    event_id=audit.get("event_id") or f"audit_seed_{uuid.uuid4().hex[:12]}",
                    document_ref_id=document.id,
                    revision=int(audit.get("revision") or document.revision),
                    actor=audit.get("actor") or "seed_loader",
                    action=audit.get("action") or "SEED",
                    before=audit.get("before") or {},
                    after=audit.get("after") or {},
                    reason=audit.get("reason"),
                    created_at=_parse_iso(audit.get("created_at")),
                )
            )

        for export in fixture.get("exports", []):
            payload = export.get("payload") or {}
            db.add(
                ExportRecord(
                    document_ref_id=document.id,
                    export_version=int(export.get("export_version") or 1),
                    idempotency_key=export.get("idempotency_key")
                    or f"{document.document_id}:seed:{uuid.uuid4().hex[:8]}",
                    payload=payload,
                    payload_hash=export.get("payload_hash") or _payload_hash(payload),
                    webhook_url=export.get("webhook_url"),
                    webhook_status=export.get("webhook_status"),
                    response_body=export.get("response_body"),
                    exported_at=_parse_iso(export.get("exported_at")),
                )
            )

        logger.info("Seeded demo document %s from %s", document_id, fixture_path.name)


def run_bootstrap(db: Session) -> None:
    create_tables()
    seed_vendors(db)

    root = Path(__file__).resolve().parents[1]
    if not (root / "data").exists():
        root = root.parent

    seed_csv = root / "data" / "seed_po" / "purchase_orders_seed.csv"
    seed_purchase_orders(db, seed_csv)

    seed_demo_dir = root / "data" / "seed_demo"
    seed_demo_documents(db, seed_demo_dir)

    db.commit()
