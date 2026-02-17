from __future__ import annotations

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Configure environment before importing app modules.
TEST_ROOT = Path("/tmp/invoice_ocr_test")
TEST_ROOT.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_ROOT / 'test.db'}"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = str(TEST_ROOT / "storage")
os.environ["EXTRACTOR_PROVIDER"] = "mock"
os.environ["REDIS_URL"] = "redis://localhost:6379/9"

@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    from app.bootstrap import create_tables, run_bootstrap
    from app.db import Base, SessionLocal, engine
    from app.main import app

    class DummyQueue:
        def enqueue(self, *args, **kwargs):
            return None

    monkeypatch.setattr("app.api.documents.get_queue", lambda: DummyQueue())

    Base.metadata.drop_all(bind=engine)
    create_tables()
    db = SessionLocal()
    run_bootstrap(db)
    db.close()

    with TestClient(app) as c:
        yield c
