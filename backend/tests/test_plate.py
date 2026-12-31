from app.services.plate import find_plate, find_plates, format_plate_lenient, normalize_plate, remove_plates


def test_formats():
    assert normalize_plate("34abc123") == "34 ABC 123"
    assert normalize_plate("34 ABC 123") == "34 ABC 123"
    assert normalize_plate("06-ab-1234") == "06 AB 1234"
    assert normalize_plate("81 A 1234") == "81 A 1234"
    assert normalize_plate("34 abc 12") == "34 ABC 12"


def test_invalid():
    assert normalize_plate("99 ABC 123") is None   # il kodu yok
    assert normalize_plate("34 ABCD 123") is None  # 4 harf
    assert normalize_plate("34 ABC 1234") is None  # 3 harfte 4 rakam geçersiz
    assert normalize_plate("05321234567") is None  # telefon


def test_inside_text_and_dedupe():
    text = "Araç 34 ABC 123 plakalı. Tekrar: 34ABC123. Tel 0532 111 22 33"
    assert find_plate(text) == "34 ABC 123"
    assert find_plates(text) == ["34 ABC 123"]


def test_lenient_and_remove():
    assert format_plate_lenient("  34 abc 1 ") == "34 ABC 1"
    assert format_plate_lenient("") is None
    assert "34" not in remove_plates("x 34 ABC 123 y")
