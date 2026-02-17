from __future__ import annotations

import io
from pathlib import Path

from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import DocumentRecord
from app.tasks import process_document_task


def make_png_bytes() -> bytes:
    image = Image.new("RGB", (1000, 1400), color=(255, 255, 255))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def test_full_document_flow(client):
    png_bytes = make_png_bytes()

    upload = client.post(
        "/documents",
        files={"file": ("demo-lowconf.png", png_bytes, "image/png")},
    )
    assert upload.status_code == 200
    doc_id = upload.json()["document_id"]

    process_document_task(doc_id)

    detail = client.get(f"/documents/{doc_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["status"] in {"REVIEW", "READY"}
    assert data["revision"] >= 1

    validated = client.post(
        f"/documents/{doc_id}/validate",
        json={"force_ready": True, "reason": "demo override"},
    )
    assert validated.status_code == 200
    assert validated.json()["status"] == "READY"

    exported = client.post(f"/documents/{doc_id}/export", json={"send_webhook": False})
    assert exported.status_code == 200
    payload = exported.json()
    assert payload["document_id"] == doc_id
    assert payload["payload"]["header"]["invoice_number"]


def test_delete_document_flow(client):
    png_bytes = make_png_bytes()
    filename = "delete-me.png"

    upload = client.post(
        "/documents",
        files={"file": (filename, png_bytes, "image/png")},
    )
    assert upload.status_code == 200
    doc_id = upload.json()["document_id"]

    db = SessionLocal()
    try:
        document = db.scalar(select(DocumentRecord).where(DocumentRecord.document_id == doc_id))
        assert document is not None
        storage_key = document.storage_key
    finally:
        db.close()

    storage_path = Path(get_settings().local_storage_dir() / storage_key)
    assert storage_path.exists()

    deleted = client.delete(f"/documents/{doc_id}")
    assert deleted.status_code == 204

    missing = client.get(f"/documents/{doc_id}")
    assert missing.status_code == 404

    listed = client.get("/documents")
    assert listed.status_code == 200
    assert all(item["document_id"] != doc_id for item in listed.json()["items"])

    assert not storage_path.exists()
