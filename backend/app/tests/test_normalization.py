from app.services.normalization import normalize_date_iso, normalize_vat_id, parse_localized_number


def test_parse_localized_number():
    assert parse_localized_number("1.234,56") == 1234.56
    assert parse_localized_number("1234.56") == 1234.56
    assert parse_localized_number("EUR 44,10") == 44.10


def test_normalize_vat_id():
    assert normalize_vat_id("IT 01234567890") == "IT01234567890"
    assert normalize_vat_id("01234567890") == "01234567890"


def test_normalize_date_iso():
    assert normalize_date_iso("16/02/2026") == "2026-02-16"
