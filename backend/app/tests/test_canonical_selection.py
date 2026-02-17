from app.services.canonical import normalize_extraction_result


def test_normalize_prunes_deselected_recognized_entities():
    extraction = {
        "supplier": {
            "name": {"value": "ACME SRL", "entity_id": "ent_1"},
        },
        "invoice": {
            "number": {"value": "INV-001", "entity_id": "ent_2"},
        },
        "totals": {
            "net_amount": {"value": 100, "entity_id": "ent_3"},
            "vat_amount": {"value": 22, "entity_id": "ent_4"},
            "gross_amount": {"value": 122, "entity_id": "ent_5"},
        },
        "line_items": [
            {
                "line_no": 1,
                "description": {"value": "Item A", "entity_id": "ent_6"},
            }
        ],
        "recognized_entities": [
            {"id": "ent_1", "type": "supplier_name", "selected": False},
            {"id": "ent_2", "type": "invoice_number", "selected": True},
            {"id": "ent_6", "type": "line_item/description", "selected": "false"},
        ],
    }

    normalized = normalize_extraction_result(extraction, "doc_test")

    assert normalized["supplier"]["name"]["value"] is None
    assert normalized["invoice"]["number"]["value"] == "INV-001"
    assert normalized["line_items"][0]["description"]["value"] is None
    assert normalized["recognized_entities"][0]["selected"] is False
    assert normalized["recognized_entities"][2]["selected"] is False


def test_normalize_maps_total_tax_amount_to_vat_amount():
    extraction = {
        "totals": {
            "total_tax_amount": {"value": "22.03", "entity_type": "total_tax_amount"},
        }
    }

    normalized = normalize_extraction_result(extraction, "doc_test")

    assert normalized["totals"]["vat_amount"]["value"] == 22.03
    assert normalized["totals"]["vat_amount"]["normalized"] == 22.03
    assert normalized["totals"]["vat_amount"]["entity_type"] == "total_tax_amount"
