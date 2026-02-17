from __future__ import annotations

from types import SimpleNamespace

from app.services.extraction import GoogleDocAIExtractionProvider


class FakeEntity:
    def __init__(self, type_: str, value: str, confidence: float = 0.99) -> None:
        self.type_ = type_
        self.mention_text = value
        self.normalized_value = None
        self.confidence = confidence
        self.properties = []


class FakeClient:
    def __init__(self, entities: list[FakeEntity]) -> None:
        self._entities = entities

    def process_document(self, _request: object) -> SimpleNamespace:
        return SimpleNamespace(document=SimpleNamespace(entities=self._entities, text=""))


def _provider_with_entities(entities: list[FakeEntity]) -> GoogleDocAIExtractionProvider:
    provider = GoogleDocAIExtractionProvider.__new__(GoogleDocAIExtractionProvider)
    provider.documentai = SimpleNamespace(
        RawDocument=lambda **kwargs: SimpleNamespace(**kwargs),
        ProcessRequest=lambda **kwargs: SimpleNamespace(**kwargs),
    )
    provider.client = FakeClient(entities)
    provider.processor_name = "processors/test"
    return provider


def test_google_docai_maps_total_tax_amount_to_vat_amount():
    provider = _provider_with_entities([FakeEntity("total_tax_amount", "22.03")])

    result = provider.extract(
        document_id="doc_1",
        filename="invoice.png",
        mime_type="image/png",
        data=b"image-bytes",
    )

    vat_amount = result["totals"]["vat_amount"]
    assert vat_amount["value"] == "22.03"
    assert vat_amount["normalized"] == 22.03
    assert vat_amount["entity_type"] == "total_tax_amount"
