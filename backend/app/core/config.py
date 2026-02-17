from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Invoice OCR AP MVP"
    env: str = "dev"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    database_url: str = "postgresql+psycopg://invoice:invoice@postgres:5432/invoice_ocr"
    redis_url: str = "redis://redis:6379/0"

    extractor_provider: str = "mock"  # mock | google_docai
    google_project_id: str | None = None
    google_location: str = "eu"
    google_processor_id: str | None = None

    storage_backend: str = "minio"  # minio | local
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "invoice-docs"
    minio_secure: bool = False
    local_storage_path: str = "/tmp/invoice-storage"

    max_file_size_mb: int = 20
    max_pages: int = 30

    trace_enabled: bool = True
    trace_level: str = "full"
    raw_artifacts_enabled: bool = True
    low_conf_threshold: float = 0.8
    fuzzy_match_threshold: float = 0.8
    tolerance_amount: float = 0.02

    webhook_default_url: str = "http://erp_stub:8010/webhook/erp-post"
    request_timeout_seconds: int = 20

    actor_default: str = "demo_user"

    def local_storage_dir(self) -> Path:
        path = Path(self.local_storage_path)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
