from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="ERP Stub", version="0.1.0")

POSTED_PAYLOADS: list[dict] = []


class WebhookPayload(BaseModel):
    payload: dict | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook/erp-post")
def erp_post(payload: dict) -> dict:
    record = {
        "received_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    POSTED_PAYLOADS.append(record)
    return {"status": "accepted", "index": len(POSTED_PAYLOADS) - 1}


@app.get("/webhook/posts")
def list_posts() -> dict:
    return {"count": len(POSTED_PAYLOADS), "items": POSTED_PAYLOADS}
