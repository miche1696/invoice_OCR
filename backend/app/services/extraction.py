from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.services.normalization import make_field, normalize_date_iso, normalize_vat_id, parse_localized_number


class ExtractionProvider(ABC):
    @abstractmethod
    def extract(
        self,
        *,
        document_id: str,
        filename: str,
        mime_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        raise NotImplementedError


class MockExtractionProvider(ExtractionProvider):
    def extract(
        self,
        *,
        document_id: str,
        filename: str,
        mime_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        digest = hashlib.sha1(data).hexdigest()[:6]
        label = "SupplierInvoice"
        po_number = f"PO-{digest[:4].upper()}"
        gross = 1513.41
        net = 1240.50
        vat = round(gross - net, 2)

        filename_lower = filename.lower()
        po_conf = 0.88
        if "po-missing" in filename_lower:
            po_number = None
        if "lowconf" in filename_lower:
            po_conf = 0.42
        if "mismatch" in filename_lower:
            gross = 1518.11

        line_items = [
            {
                "line_no": 1,
                "item_code": make_field("KRA2424", confidence=0.74, page=1, bbox=[0.15, 0.45, 0.15, 0.04]),
                "description": make_field(
                    "Chiave dinamometrica professionale",
                    confidence=0.89,
                    page=1,
                    bbox=[0.30, 0.45, 0.45, 0.04],
                ),
                "quantity": make_field(2, confidence=0.86, page=1),
                "uom": make_field("PZ", confidence=0.7, page=1),
                "unit_price": make_field(310.0, confidence=0.83, page=1),
                "line_net_amount": make_field(620.0, confidence=0.85, page=1),
                "vat_rate": make_field(0.22, confidence=0.74, page=1),
            },
            {
                "line_no": 2,
                "item_code": make_field("KRA2511", confidence=0.79, page=1),
                "description": make_field("Set bussole metriche", confidence=0.88, page=1),
                "quantity": make_field(3, confidence=0.9, page=1),
                "uom": make_field("PZ", confidence=0.85, page=1),
                "unit_price": make_field(206.83, confidence=0.82, page=1),
                "line_net_amount": make_field(620.5, confidence=0.8, page=1),
                "vat_rate": make_field(0.22, confidence=0.74, page=1),
            },
        ]

        return {
            "document_id": document_id,
            "document_type": {"label": label, "confidence": 0.98},
            "supplier": {
                "name": make_field("ACME SRL", confidence=0.93, page=1, bbox=[0.12, 0.18, 0.35, 0.04]),
                "vat_id": make_field("IT01234567890", confidence=0.95, page=1, normalized="IT01234567890"),
                "tax_id": make_field("12345678901", confidence=0.78, page=1),
                "address": make_field("Via Roma 10, Milano", confidence=0.74, page=1),
                "iban": make_field("IT60X0542811101000000123456", confidence=0.7, page=1),
            },
            "invoice": {
                "number": make_field(f"FAT-2026-{digest.upper()}", confidence=0.92, page=1),
                "date": make_field("2026-02-01", confidence=0.9, page=1, normalized="2026-02-01"),
                "currency": make_field("EUR", confidence=0.99, page=1),
                "po_number": make_field(po_number, confidence=po_conf, page=1),
                "payment_terms": make_field("30 days", confidence=0.72, page=1),
                "customer_entity": make_field("KEFI SPA", confidence=0.66, page=1),
            },
            "totals": {
                "net_amount": make_field(net, confidence=0.94, page=1),
                "vat_amount": make_field(vat, confidence=0.91, page=1),
                "gross_amount": make_field(gross, confidence=0.96, page=1),
                "vat_breakdown": [
                    {
                        "rate": 0.22,
                        "taxable": net,
                        "vat": vat,
                    }
                ],
            },
            "line_items": line_items,
            "recognized_entities": [],
            "model_info": {"provider": "mock", "version": "v1"},
            "timestamps": {"received_at": now, "processed_at": now},
        }


class GoogleDocAIExtractionProvider(ExtractionProvider):
    def __init__(self) -> None:
        self.settings = get_settings()
        from google.api_core.client_options import ClientOptions
        from google.cloud import documentai

        self.documentai = documentai
        api_endpoint = f"{self.settings.google_location}-documentai.googleapis.com"
        self.client = documentai.DocumentProcessorServiceClient(
            client_options=ClientOptions(api_endpoint=api_endpoint)
        )
        self.processor_name = self.client.processor_path(
            self.settings.google_project_id,
            self.settings.google_location,
            self.settings.google_processor_id,
        )

    @staticmethod
    def _entity_source(entity: Any) -> dict[str, Any] | None:
        try:
            page_refs = entity.page_anchor.page_refs
            if not page_refs:
                return None
            page_ref = page_refs[0]
            page = int(page_ref.page) + 1
            bbox = None
            if page_ref.bounding_poly and page_ref.bounding_poly.normalized_vertices:
                verts = page_ref.bounding_poly.normalized_vertices
                if len(verts) >= 4:
                    x_values = [v.x for v in verts]
                    y_values = [v.y for v in verts]
                    bbox = [min(x_values), min(y_values), max(x_values) - min(x_values), max(y_values) - min(y_values)]
            return {"page": page, "bbox": bbox}
        except Exception:
            return None

    @staticmethod
    def _entity_value(entity: Any) -> Any:
        normalized_value = getattr(entity, "normalized_value", None)
        if normalized_value and getattr(normalized_value, "text", None):
            return normalized_value.text
        return getattr(entity, "mention_text", None)

    @staticmethod
    def _field_from_entity(
        entity: Any,
        *,
        normalized: Any | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
    ) -> dict[str, Any]:
        value = GoogleDocAIExtractionProvider._entity_value(entity)
        return {
            "value": value,
            "confidence": float(entity.confidence) if entity.confidence is not None else None,
            "source": GoogleDocAIExtractionProvider._entity_source(entity),
            "normalized": normalized,
            "derived": False,
            "entity_type": entity_type,
            "entity_id": entity_id,
        }

    @staticmethod
    def _recognized_entity(
        entity: Any,
        *,
        entity_type: str,
        entity_id: str,
        line_no: int | None = None,
    ) -> dict[str, Any]:
        return {
            "id": entity_id,
            "type": entity_type or "unknown",
            "value": GoogleDocAIExtractionProvider._entity_value(entity),
            "confidence": float(entity.confidence) if entity.confidence is not None else None,
            "source": GoogleDocAIExtractionProvider._entity_source(entity),
            "selected": True,
            "line_no": line_no,
        }

    def extract(
        self,
        *,
        document_id: str,
        filename: str,
        mime_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        raw_document = self.documentai.RawDocument(content=data, mime_type=mime_type)
        request = self.documentai.ProcessRequest(name=self.processor_name, raw_document=raw_document)
        result = self.client.process_document(request=request)
        doc = result.document

        supplier: dict[str, Any] = {}
        invoice: dict[str, Any] = {}
        totals: dict[str, Any] = {"vat_breakdown": []}
        line_items: list[dict[str, Any]] = []
        recognized_entities: list[dict[str, Any]] = []

        for entity_idx, entity in enumerate(doc.entities, start=1):
            etype = (entity.type_ or "").lower()
            entity_id = f"ent_{entity_idx}"
            recognized_entities.append(
                self._recognized_entity(entity, entity_type=etype, entity_id=entity_id)
            )
            if etype == "supplier_name":
                supplier["name"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype in {"supplier_tax_id", "supplier_vat_id"}:
                vat = normalize_vat_id(self._entity_value(entity))
                supplier["vat_id"] = self._field_from_entity(
                    entity, normalized=vat, entity_type=etype, entity_id=entity_id
                )
            elif etype == "supplier_address":
                supplier["address"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype in {"invoice_id", "invoice_number"}:
                invoice["number"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype == "invoice_date":
                invoice["date"] = self._field_from_entity(
                    entity,
                    normalized=normalize_date_iso(self._entity_value(entity)),
                    entity_type=etype,
                    entity_id=entity_id,
                )
            elif etype in {"purchase_order", "po_number"}:
                invoice["po_number"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype == "currency":
                invoice["currency"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype in {"payment_terms", "payment_term"}:
                invoice["payment_terms"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype in {"iban", "bank_account"}:
                supplier["iban"] = self._field_from_entity(entity, entity_type=etype, entity_id=entity_id)
            elif etype in {"subtotal", "net_amount", "amount_due_before_tax"}:
                totals["net_amount"] = self._field_from_entity(
                    entity,
                    normalized=parse_localized_number(self._entity_value(entity)),
                    entity_type=etype,
                    entity_id=entity_id,
                )
            elif etype in {"total_tax", "total_tax_amount", "tax", "vat_amount"}:
                totals["vat_amount"] = self._field_from_entity(
                    entity,
                    normalized=parse_localized_number(self._entity_value(entity)),
                    entity_type=etype,
                    entity_id=entity_id,
                )
            elif etype in {"total_amount", "amount_due"}:
                totals["gross_amount"] = self._field_from_entity(
                    entity,
                    normalized=parse_localized_number(self._entity_value(entity)),
                    entity_type=etype,
                    entity_id=entity_id,
                )
            elif etype == "line_item":
                line: dict[str, Any] = {}
                line_no = len(line_items) + 1
                for prop_idx, prop in enumerate(entity.properties, start=1):
                    ptype = (prop.type_ or "").lower()
                    prop_id = f"{entity_id}.p{prop_idx}"
                    recognized_entities.append(
                        self._recognized_entity(
                            prop,
                            entity_type=ptype,
                            entity_id=prop_id,
                            line_no=line_no,
                        )
                    )
                    if ptype in {"line_item/description", "description"}:
                        line["description"] = self._field_from_entity(
                            prop, entity_type=ptype, entity_id=prop_id
                        )
                    elif ptype in {"line_item/quantity", "quantity"}:
                        line["quantity"] = self._field_from_entity(
                            prop,
                            normalized=parse_localized_number(self._entity_value(prop)),
                            entity_type=ptype,
                            entity_id=prop_id,
                        )
                    elif ptype in {"line_item/unit_price", "unit_price"}:
                        line["unit_price"] = self._field_from_entity(
                            prop,
                            normalized=parse_localized_number(self._entity_value(prop)),
                            entity_type=ptype,
                            entity_id=prop_id,
                        )
                    elif ptype in {"line_item/amount", "amount", "line_item/line_total"}:
                        line["line_net_amount"] = self._field_from_entity(
                            prop,
                            normalized=parse_localized_number(self._entity_value(prop)),
                            entity_type=ptype,
                            entity_id=prop_id,
                        )
                    elif ptype in {"line_item/product_code", "product_code", "item_code"}:
                        line["item_code"] = self._field_from_entity(
                            prop, entity_type=ptype, entity_id=prop_id
                        )
                    elif ptype in {"line_item/unit", "uom"}:
                        line["uom"] = self._field_from_entity(
                            prop, entity_type=ptype, entity_id=prop_id
                        )
                    elif ptype in {"line_item/tax", "tax", "vat_rate"}:
                        line["vat_rate"] = self._field_from_entity(
                            prop,
                            normalized=parse_localized_number(self._entity_value(prop)),
                            entity_type=ptype,
                            entity_id=prop_id,
                        )
                if line:
                    line["line_no"] = line_no
                    line_items.append(line)

        if not invoice.get("currency"):
            invoice["currency"] = make_field("EUR", confidence=0.5)

        now = datetime.now(timezone.utc).isoformat()
        return {
            "document_id": document_id,
            "document_type": {"label": "SupplierInvoice", "confidence": 0.9},
            "supplier": supplier,
            "invoice": invoice,
            "totals": totals,
            "line_items": line_items,
            "recognized_entities": recognized_entities,
            "model_info": {
                "provider": "google_docai",
                "version": "invoice_processor_v1",
            },
            "timestamps": {"received_at": now, "processed_at": now},
            "raw_text": doc.text,
        }


class ExtractionService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def provider(self) -> ExtractionProvider:
        if self.settings.extractor_provider == "google_docai":
            if not self.settings.google_project_id or not self.settings.google_processor_id:
                raise RuntimeError("google_project_id and google_processor_id must be set")
            return GoogleDocAIExtractionProvider()
        return MockExtractionProvider()

    def extract(
        self,
        *,
        document_id: str,
        filename: str,
        mime_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        provider = self.provider()
        return provider.extract(document_id=document_id, filename=filename, mime_type=mime_type, data=data)
