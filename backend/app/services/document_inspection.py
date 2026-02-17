from __future__ import annotations

import hashlib
import io
from typing import Any

from PIL import Image
from pypdf import PdfReader

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/jpg",
}


class DocumentInspectionError(Exception):
    pass


def compute_checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_document(data: bytes, mime_type: str) -> dict[str, Any]:
    if mime_type not in ALLOWED_MIME_TYPES:
        raise DocumentInspectionError(f"Unsupported mime type: {mime_type}")

    if mime_type == "application/pdf":
        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)
        return {
            "page_count": page_count,
            "quality_metrics": {
                "dpi_estimate": None,
                "skew_estimate": None,
                "blur_score": None,
            },
        }

    image = Image.open(io.BytesIO(data))
    width, height = image.size
    dpi = image.info.get("dpi")
    dpi_estimate = None
    if dpi and isinstance(dpi, tuple):
        dpi_estimate = int(sum(dpi) / len(dpi))

    return {
        "page_count": 1,
        "quality_metrics": {
            "dpi_estimate": dpi_estimate,
            "skew_estimate": None,
            "blur_score": None,
            "width": width,
            "height": height,
        },
    }
