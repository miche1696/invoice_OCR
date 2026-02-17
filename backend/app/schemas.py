from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SourceRef(BaseModel):
    page: int | None = None
    bbox: list[float] | None = None
    anchor: str | None = None


class ValueField(BaseModel):
    value: Any = None
    confidence: float | None = None
    source: SourceRef | None = None
    normalized: Any | None = None
    derived: bool = False


class ValidationFinding(BaseModel):
    severity: str
    code: str
    field: str | None = None
    message: str
    evidence: dict[str, Any] | None = None
    suggestion: str | None = None


class ValidationResult(BaseModel):
    status: str = "REVIEW"
    findings: list[ValidationFinding] = Field(default_factory=list)
    matching: dict[str, Any] = Field(default_factory=dict)


class InvoiceExtractionResult(BaseModel):
    document_id: str
    document_type: dict[str, Any] = Field(default_factory=dict)
    supplier: dict[str, ValueField] = Field(default_factory=dict)
    invoice: dict[str, ValueField] = Field(default_factory=dict)
    totals: dict[str, Any] = Field(default_factory=dict)
    line_items: list[dict[str, Any]] = Field(default_factory=list)
    recognized_entities: list[dict[str, Any]] = Field(default_factory=list)
    validation: ValidationResult = Field(default_factory=ValidationResult)
    model_info: dict[str, Any] = Field(default_factory=dict)
    timestamps: dict[str, Any] = Field(default_factory=dict)


class DocumentSummary(BaseModel):
    document_id: str
    filename: str
    status: str
    created_at: datetime
    updated_at: datetime
    revision: int
    latest_export_version: int


class DocumentResponse(DocumentSummary):
    page_count: int
    checksum: str
    extraction_result: dict[str, Any] = Field(default_factory=dict)
    validation_result: dict[str, Any] = Field(default_factory=dict)
    processing_error: str | None = None
    traces: list[dict[str, Any]] = Field(default_factory=list)
    audits: list[dict[str, Any]] = Field(default_factory=list)
    exports: list[dict[str, Any]] = Field(default_factory=list)


class UploadResponse(BaseModel):
    document_id: str
    status: str
    deduplicated: bool = False


class DocumentPatchRequest(BaseModel):
    extraction_result: dict[str, Any]
    reason: str | None = None


class ValidateRequest(BaseModel):
    force_ready: bool = False
    reason: str | None = None


class AutofixResponse(BaseModel):
    document_id: str
    status: str
    revision: int


class ExportRequest(BaseModel):
    send_webhook: bool = True
    webhook_url: str | None = None
    idempotency_key: str | None = None


class ExportResponse(BaseModel):
    document_id: str
    export_version: int
    idempotency_key: str
    webhook_status: str | None = None
    payload: dict[str, Any]


class PurchaseOrderLinePayload(BaseModel):
    line_no: int
    item_code: str | None = None
    description: str
    quantity: float | None = None
    uom: str | None = None
    unit_price: float | None = None
    line_amount: float | None = None


class PurchaseOrderPayload(BaseModel):
    po_number: str
    supplier_name: str
    supplier_vat_id: str | None = None
    currency: str = "EUR"
    total_amount: float | None = None
    lines: list[PurchaseOrderLinePayload] = Field(default_factory=list)


class PurchaseOrderResponse(PurchaseOrderPayload):
    pass


class PurchaseOrderImportResponse(BaseModel):
    imported_headers: int
    imported_lines: int


class RuntimeSettingsResponse(BaseModel):
    trace_enabled: bool
    trace_level: str
    raw_artifacts_enabled: bool
    low_conf_threshold: float
    fuzzy_match_threshold: float


class RuntimeSettingsPatch(BaseModel):
    trace_enabled: bool | None = None
    trace_level: str | None = None
    raw_artifacts_enabled: bool | None = None
    low_conf_threshold: float | None = None
    fuzzy_match_threshold: float | None = None


class ListDocumentsResponse(BaseModel):
    items: list[DocumentSummary]
