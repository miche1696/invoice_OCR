from __future__ import annotations

import json
from pathlib import Path

import boto3
from botocore.client import Config

from app.core.config import get_settings


class StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.backend = self.settings.storage_backend
        self._s3_client = None

    @property
    def s3_client(self):
        if self._s3_client is None:
            endpoint = self.settings.minio_endpoint
            if not endpoint.startswith("http"):
                endpoint = f"http://{endpoint}"
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=self.settings.minio_access_key,
                aws_secret_access_key=self.settings.minio_secret_key,
                config=Config(signature_version="s3v4"),
                region_name="us-east-1",
                use_ssl=self.settings.minio_secure,
                verify=False,
            )
        return self._s3_client

    def ensure_bucket(self) -> None:
        if self.backend != "minio":
            return
        bucket = self.settings.minio_bucket
        try:
            self.s3_client.head_bucket(Bucket=bucket)
        except Exception:
            self.s3_client.create_bucket(Bucket=bucket)

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        if self.backend == "minio":
            self.ensure_bucket()
            self.s3_client.put_object(
                Bucket=self.settings.minio_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
            return key

        root = self.settings.local_storage_dir()
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes:
        if self.backend == "minio":
            response = self.s3_client.get_object(Bucket=self.settings.minio_bucket, Key=key)
            return response["Body"].read()

        root = self.settings.local_storage_dir()
        path = root / key
        return path.read_bytes()

    def put_json(self, key: str, data: dict) -> str:
        payload = json.dumps(data, ensure_ascii=True, indent=2).encode("utf-8")
        return self.put_bytes(key, payload, content_type="application/json")

    def exists(self, key: str) -> bool:
        if self.backend == "minio":
            try:
                self.s3_client.head_object(Bucket=self.settings.minio_bucket, Key=key)
                return True
            except Exception:
                return False

        root = self.settings.local_storage_dir()
        return (root / key).exists()

    def delete_bytes(self, key: str) -> None:
        if self.backend == "minio":
            self.s3_client.delete_object(Bucket=self.settings.minio_bucket, Key=key)
            return

        root = self.settings.local_storage_dir()
        path = root / key
        try:
            path.unlink()
        except FileNotFoundError:
            return
