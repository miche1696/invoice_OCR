from app.services.validation import validate_extraction


def _sample_extraction():
    return {
        "supplier": {"name": {"value": "ACME", "confidence": 0.95}},
        "invoice": {
            "number": {"value": "INV-1", "confidence": 0.95},
            "date": {"value": "2026-02-01", "confidence": 0.95},
            "currency": {"value": "EUR", "confidence": 0.95},
            "po_number": {"value": None, "confidence": 0.9},
        },
        "totals": {
            "net_amount": {"value": 100, "confidence": 0.95},
            "vat_amount": {"value": 22, "confidence": 0.95},
            "gross_amount": {"value": 122, "confidence": 0.95},
            "vat_breakdown": [],
        },
        "line_items": [
            {
                "line_no": 1,
                "description": {"value": "Item", "confidence": 0.95},
                "quantity": {"value": 2, "confidence": 0.95},
                "unit_price": {"value": 50, "confidence": 0.95},
                "line_net_amount": {"value": 100, "confidence": 0.95},
            }
        ],
    }


def test_validation_detects_po_warning(client):
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        result = validate_extraction(db, _sample_extraction())
    finally:
        db.close()

    assert any(f["code"] == "PO_NOT_FOUND" for f in result["findings"])


def test_validation_totals_error(client):
    from app.db import SessionLocal

    extraction = _sample_extraction()
    extraction["totals"]["gross_amount"]["value"] = 130

    db = SessionLocal()
    try:
        result = validate_extraction(db, extraction)
    finally:
        db.close()

    assert any(f["code"] == "TOTALS_MISMATCH_GROSS" for f in result["findings"])
