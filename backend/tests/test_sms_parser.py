import asyncio

import pytest

from app.config import get_settings
from app.services import sms_parser
from app.services.sms_parser import KnownCompany, parse_sms, parse_sms_fallback

KNOWN = [KnownCompany("INSB", "Insurer B"), KnownCompany("INSA1", "Insurer A")]


def test_multiline_labels():
    sms = (
        "Şirket Kodu: ANK-102\nPlaka: 34 abc 123\n"
        "Alındığı Yer: Kadıköy Fikirtepe Mah. Yeni Sk. No:4\nGidilen Yer: Pendik Oto Sanayi"
    )
    r = parse_sms_fallback(sms)
    assert r.company_code == "ANK-102"
    assert r.plate == "34 ABC 123"
    assert r.pickup_location == "Kadıköy Fikirtepe Mah. Yeni Sk. No:4"
    assert r.dropoff_location == "Pendik Oto Sanayi"
    assert r.missing_fields == ["service_number"] and r.method == "fallback"   # SMS'te hizmet no yok


def test_single_line_with_company_name_resolved():
    sms = "Sigorta: Insurer B Plaka: 06AB1234 Alış Yeri: Çankaya Varış Yeri: Etimesgut"
    r = parse_sms_fallback(sms, KNOWN)
    assert r.company_code == "INSB"
    assert r.plate == "06 AB 1234"
    assert (r.pickup_location, r.dropoff_location) == ("Çankaya", "Etimesgut")


def test_turkish_suffix_route():
    r = parse_sms_fallback("Kod: SGR1 34XY456 aracı Kadıköy'den Pendik'e çekilecek")
    assert r.company_code == "SGR1"
    assert r.plate == "34 XY 456"
    assert (r.pickup_location, r.dropoff_location) == ("Kadıköy", "Pendik")


def test_arrow_route_and_known_code_in_text():
    r = parse_sms_fallback("INSA1 çekici talebi\n34 ABC 123\nKadıköy -> Pendik", KNOWN)
    assert r.company_code == "INSA1"
    assert r.plate == "34 ABC 123"
    assert (r.pickup_location, r.dropoff_location) == ("Kadıköy", "Pendik")


def test_garbage_and_empty():
    assert parse_sms_fallback("").method == "none"
    r = parse_sms_fallback("merhaba nasılsın")
    assert r.method == "none" and len(r.missing_fields) == 5


def _with_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_settings():
    yield
    get_settings.cache_clear()


def test_ai_success_with_code_fence(monkeypatch):
    _with_key(monkeypatch)

    async def fake(text, known):
        return '```json\n{"company_code":"insurer b","plate":"34 abc 123",' \
               '"pickup_location":"Kadıköy","dropoff_location":"Pendik"}\n```'

    monkeypatch.setattr(sms_parser, "_call_claude", fake)
    r = asyncio.run(parse_sms("Insurer B 34ABC123 Kadıköy Pendik", KNOWN))
    assert r.method == "ai"
    assert (r.company_code, r.plate, r.pickup_location, r.dropoff_location) == (
        "INSB", "34 ABC 123", "Kadıköy", "Pendik")


def test_ai_hallucinated_plate_is_dropped_and_fallback_fills(monkeypatch):
    _with_key(monkeypatch)

    async def fake(text, known):
        return '{"company_code":null,"plate":"06 ZZ 999","pickup_location":"Kadıköy","dropoff_location":null}'

    monkeypatch.setattr(sms_parser, "_call_claude", fake)
    r = asyncio.run(parse_sms("Plaka: 34 ABC 123 Alış Yeri: Kadıköy Varış Yeri: Pendik"))
    assert r.plate == "34 ABC 123"          # AI'nın uydurduğu plaka elendi
    assert r.dropoff_location == "Pendik"   # eksik alan fallback ile tamamlandı
    assert r.method == "ai+fallback"


def test_ai_failure_falls_back(monkeypatch):
    _with_key(monkeypatch)

    async def boom(text, known):
        raise TimeoutError("ağ yok")

    monkeypatch.setattr(sms_parser, "_call_claude", boom)
    r = asyncio.run(parse_sms("Plaka: 34 ABC 123"))
    assert r.plate == "34 ABC 123" and r.method == "fallback"
    assert "TimeoutError" in (r.ai_error or "")


def test_no_key_uses_fallback_without_error():
    r = asyncio.run(parse_sms("Plaka: 34 ABC 123"))
    assert r.method == "fallback" and r.ai_error is None


# ----------------------------------------------------------------- hizmet numarası
SAMPLE_1 = (
    "Hizmet No: 4521987\nSirket Kodu: INSA1\nPlaka: 34 ABC 123\n"
    "Alindigi Yer: Kadikoy Fikirtepe Mah. Yeni Sk. No:4\nGidilen Yer: Pendik Oto Sanayi"
)
SAMPLE_2 = "Dosya No: HSR-77/2026 INSA1 cekici talebi 06AB1234 Cankaya'dan Etimesgut'a"


def test_service_number_labeled_multiline():
    r = parse_sms_fallback(SAMPLE_1)
    assert r.service_number == "4521987"
    assert (r.company_code, r.plate) == ("INSA1", "34 ABC 123")
    assert r.pickup_location == "Kadikoy Fikirtepe Mah. Yeni Sk. No:4"
    assert r.dropoff_location == "Pendik Oto Sanayi" and r.missing_fields == []


def test_service_number_single_line_variants():
    r = parse_sms_fallback(SAMPLE_2, KNOWN)
    assert r.service_number == "HSR-77/2026"
    assert r.plate == "06 AB 1234"
    assert r.company_code == "INSA1"
    assert parse_sms_fallback("Talep No: 998877 Plaka: 34 ABC 123").service_number == "998877"
    assert parse_sms_fallback("Hasar Dosya No:55123\nPlaka: 34 ABC 123").service_number == "55123"


def test_service_number_needs_a_digit_and_is_not_confused_with_address_no():
    assert parse_sms_fallback("Dosya No: Cekici").service_number is None
    r = parse_sms_fallback("Alis Yeri: Yeni Sk. No:4 Kadikoy\nVaris Yeri: Pendik")
    assert r.service_number is None and r.pickup_location == "Yeni Sk. No:4 Kadikoy"


def test_ai_service_number_is_verified_against_sms_text(monkeypatch):
    _with_key(monkeypatch)

    async def fake(text, known):
        return '{"company_code":null,"service_number":"99999","plate":null,"pickup_location":null,"dropoff_location":null}'

    monkeypatch.setattr(sms_parser, "_call_claude", fake)
    r = asyncio.run(parse_sms("Hizmet No: 4521987 Plaka: 34 ABC 123"))
    assert r.service_number == "4521987"            # AI'nın uydurduğu 99999 elendi, fallback bulundu
    assert r.method == "ai+fallback" or r.method == "fallback"

    async def good(text, known):
        return '{"service_number":"4521987"}'

    monkeypatch.setattr(sms_parser, "_call_claude", good)
    r = asyncio.run(parse_sms("Hizmet No: 4521987"))
    assert r.service_number == "4521987" and r.method == "ai"
