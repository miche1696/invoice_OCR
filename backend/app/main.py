from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.purchase_orders import router as po_router
from app.api.settings import router as settings_router
from app.bootstrap import run_bootstrap
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db import SessionLocal

setup_logging()
settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(documents_router)
app.include_router(po_router)
app.include_router(settings_router)


@app.on_event("startup")
def startup_event() -> None:
    db = SessionLocal()
    try:
        run_bootstrap(db)
    finally:
        db.close()
