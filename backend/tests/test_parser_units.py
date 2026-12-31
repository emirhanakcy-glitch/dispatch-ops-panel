"""SMS ayrıştırıcı birim testleri: hizmet numarası, plaka, şirket kodu, adres etiketleri.

Tüm SMS metinleri sentetiktir (gerçek kişi/firma/plaka içermez).
Çalıştırma:  python -m pytest tests/test_parser_units.py -v
"""
import pytest

from app.services.plate import find_plate, find_plates, normalize_plate
from app.services.sms_parser import KnownCompany, parse_sms_fallback

KNOWN = [KnownCompany("INSA1", "Insurer A"), KnownCompany("INSB", "Insurer B")]


# --------------------------------------------------------------------------- #
# Hizmet numarası
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "sms, expected",
    [
        ("Hizmet No: 4521987", "4521987"),
        ("HİZMET NO : 4521987", "4521987"),                       # büyük harf + İ + boşluklu ':'
        ("Hizmet Numarası: 4521987", "4521987"),
        ("hizmet numarasi=4521987", "4521987"),
        ("Dosya No: HSR-77/2026 devam", "HSR-77/2026"),
        ("Talep No:998877\nPlaka: 34 ABC 123", "998877"),
        ("Hasar Dosya No: 55123", "55123"),
        ("Yardım Talep No: 12-345", "12-345"),
        ("Referans No: ab12cd", "AB12CD"),                        # büyük harfe çevrilir
        ("Hizmet No：4521987", "4521987"),                         # tam genişlikli iki nokta
        ("Hizmet No:\u200b 4521987", "4521987"),                  # sıfır genişlikli karakter
        ("Hizmet No:\n4521987\nPlaka: 34 ABC 123", "4521987"),    # değer sonraki satırda
    ],
)
def test_service_number_extracted(sms, expected):
    assert parse_sms_fallback(sms).service_number == expected


@pytest.mark.parametrize(
    "sms",
    [
        "Hizmet No: Cekici",                    # rakam içermiyor
        "Dosya No: yok",
        "Alis Yeri: Yeni Sk. No:4 Kadikoy",     # adresteki 'No:' hizmet numarası değildir
        "Plaka No: 34 ABC 123",                 # plaka etiketi
        "merhaba",
        "",
    ],
)
def test_service_number_not_confused(sms):
    assert parse_sms_fallback(sms).service_number is None


def test_service_number_does_not_swallow_following_fields():
    r = parse_sms_fallback("Hizmet No: 4521987 Plaka: 34 ABC 123 Alis Yeri: Kadikoy")
    assert (r.service_number, r.plate, r.pickup_location) == ("4521987", "34 ABC 123", "Kadikoy")


# --------------------------------------------------------------------------- #
# Plaka
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("34abc123", "34 ABC 123"),
        ("34 ABC 123", "34 ABC 123"),
        ("06-ab-1234", "06 AB 1234"),
        ("06.AB.1234", "06 AB 1234"),
        ("81 A 1234", "81 A 1234"),
        ("01 a 123", "01 A 123"),
        ("34 abc 12", "34 ABC 12"),
        ("  35   xy   456 ", "35 XY 456"),
        ("34 İBC 123", "34 IBC 123"),                # Türkçe İ -> I
    ],
)
def test_plate_normalization(raw, expected):
    assert normalize_plate(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["00 ABC 123", "82 ABC 123", "99 ABC 123", "34 ABCD 123", "34 ABC 1234", "34 AB 12", "34 123", "ABC 123", "05321234567", ""],
)
def test_plate_rejected(raw):
    assert normalize_plate(raw) is None


def test_plate_found_inside_sentences_and_deduplicated():
    text = "Sayin yetkili, 34abc123 plakali arac icin cekici. Tekrar: 34 ABC 123. Tel 0532 111 22 33"
    assert find_plate(text) == "34 ABC 123"
    assert find_plates(text) == ["34 ABC 123"]


@pytest.mark.parametrize(
    "sms, expected",
    [
        ("Plaka: 34 abc 123", "34 ABC 123"),
        ("PLAKA : 06 ab 1234", "06 AB 1234"),
        ("Araç Plakası: 35XY456", "35 XY 456"),
        ("Plaka No: 16-AB-123", "16 AB 123"),
        ("34ABC123 plakali arac", "34 ABC 123"),     # etiketsiz
        ("Plaka: yok\n41 ZZ 999", "41 ZZ 999"),      # etiket boş, metinde var
    ],
)
def test_plate_in_sms(sms, expected):
    assert parse_sms_fallback(sms).plate == expected


def test_labeled_plate_wins_over_other_plates_in_text():
    r = parse_sms_fallback("Not: eski arac 06 AA 111\nPlaka: 34 ABC 123")
    assert r.plate == "34 ABC 123"


# --------------------------------------------------------------------------- #
# Şirket kodu
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "sms, expected",
    [
        ("Şirket Kodu: INSA1", "INSA1"),
        ("ŞİRKET KODU: ins-a1 Plaka: 34 ABC 123", "INS-A1"),       # İ + küçük harf + tire
        ("Sirket Kodu : insa1", "INSA1"),
        ("Firma Kodu: X77", "X77"),
        ("Acente Kodu=AC-09", "AC-09"),
        ("Kod: SGR1 34XY456 aracı", "SGR1"),                        # değerden sonra metin gelse de ilk sözcük
        ("Şirket Kodu：BETA2", "BETA2"),                            # tam genişlikli ':'
    ],
)
def test_company_code_labeled(sms, expected):
    assert parse_sms_fallback(sms).company_code == expected


@pytest.mark.parametrize(
    "sms, expected",
    [
        ("Sigorta: Insurer B Plaka: 34 ABC 123", "INSB"),           # ad -> kod
        ("SİGORTA ŞİRKETİ: insurer a", "INSA1"),
        ("INSB cekici talebi 34 ABC 123", "INSB"),                 # etiket yok, bilinen kod metinde
        ("Insurer A adina cekici", "INSA1"),                        # etiket yok, bilinen ad metinde
    ],
)
def test_company_code_resolved_with_known_companies(sms, expected):
    assert parse_sms_fallback(sms, KNOWN).company_code == expected


def test_company_code_absent():
    assert parse_sms_fallback("merhaba", KNOWN).company_code is None
    assert parse_sms_fallback("Plaka: 34 ABC 123").company_code is None


# --------------------------------------------------------------------------- #
# Adres etiketleri: Türkçe karakter varyantları + "Not:" / "İşlem iptal" blokları
# --------------------------------------------------------------------------- #
DROPOFF_LABELS = [
    "Bırakılacağı Yer", "Birakilacagi Yer", "BIRAKILACAĞI YER", "BIRAKILACAGI YER", "bırakılacağı yer",
    "BİRAKILACAĞI YER", "Bırakılacağı Adres", "Bırakılacağı", "Bırakılacak Yer", "Gidilecek Yer",
    "Gidileceği Adres", "Gidilen Yer", "Teslim Edilecek Yer", "Teslim Adresi", "Varış Noktası", "Hedef Adres",
]
PICKUP_LABELS = [
    "Alındığı Yer", "Alindigi Yer", "ALINDIĞI YER", "Alınacağı Yer", "Alinacagi Adres", "Alınacağı",
    "Aracın Bulunduğu Yer", "Kaza Yeri", "Alış Adresi", "Alış Noktası", "Kalkış Yeri",
]
TRAILERS = [
    "",
    "\nNot: Araç kilitli, anahtar teslim alınacak.",
    " Not: Araç kilitli, anahtar teslim alınacak.",
    " NOT : Araç kilitli.",
    "\nNotlar: anahtar bekçide\nİşlem iptal edilirse bu SMS geçersizdir.",
    "\nİşlem iptal edilirse bu SMS geçersizdir.",
    " İşlem iptal edilirse bu SMS geçersizdir.",
    " Işlem iptal olursa haber verin.",
    " Açıklama: yoldaki araç\nİletişim: 0 555 000 00 00",
    " Tel. 0555 000 00 00",
    " Uyarı: kapı kilitli. Dikkat: park yasak.",
]


@pytest.mark.parametrize("label", DROPOFF_LABELS)
@pytest.mark.parametrize("trailer", TRAILERS)
def test_dropoff_address_is_clean(label, trailer):
    sms = f"Plaka: 34 ABC 123\nAlındığı Yer: Kadıköy Fikirtepe Mah.\n{label}: Pendik Oto Sanayi Sitesi{trailer}"
    r = parse_sms_fallback(sms)
    assert r.dropoff_location == "Pendik Oto Sanayi Sitesi"
    assert r.pickup_location == "Kadıköy Fikirtepe Mah."


@pytest.mark.parametrize("label", PICKUP_LABELS)
@pytest.mark.parametrize("trailer", TRAILERS)
def test_pickup_address_is_clean_even_when_it_is_the_last_field(label, trailer):
    sms = f"Plaka: 34 ABC 123\nBırakılacağı Yer: Pendik Oto Sanayi\n{label}: Kadıköy Fikirtepe Mah.{trailer}"
    r = parse_sms_fallback(sms)
    assert r.pickup_location == "Kadıköy Fikirtepe Mah."
    assert r.dropoff_location == "Pendik Oto Sanayi"


@pytest.mark.parametrize("trailer", TRAILERS)
def test_single_line_sms_with_trailing_blocks(trailer):
    sms = (
        "Hizmet No: 7788123 Şirket Kodu: INSA1 Plaka: 34 ABC 123 "
        "Alındığı Yer: Kadıköy Fikirtepe Mah. Bırakılacağı Yer: Pendik Oto Sanayi" + trailer.replace("\n", " ")
    )
    r = parse_sms_fallback(sms)
    assert (r.service_number, r.company_code, r.plate) == ("7788123", "INSA1", "34 ABC 123")
    assert r.pickup_location == "Kadıköy Fikirtepe Mah."
    assert r.dropoff_location == "Pendik Oto Sanayi"


def test_address_value_on_next_line():
    r = parse_sms_fallback("Alındığı Yer:\nKadıköy Fikirtepe\nBırakılacağı Yer:\nPendik Oto Sanayi\nNot: x")
    assert (r.pickup_location, r.dropoff_location) == ("Kadıköy Fikirtepe", "Pendik Oto Sanayi")


def test_empty_address_followed_by_note_is_none_not_note_text():
    r = parse_sms_fallback("Alındığı Yer: Kadıköy\nBırakılacağı Yer:\nNot: araç yolda")
    assert r.dropoff_location is None
    assert r.pickup_location == "Kadıköy"


@pytest.mark.parametrize(
    "variant",
    [
        "B\u0130RAKILACA\u011eI YER",      # tek karakter İ ve Ğ
        "BI\u0307RAKILACA\u011eI YER",     # ayrık (I + birleştirici nokta) İ
        "Bi\u0307rakilacagi Yer",          # küçük i + birleştirici nokta
        "Birakilacagi\u00a0Yer",           # kesilmez boşluk
    ],
)
def test_unicode_variants_of_label(variant):
    r = parse_sms_fallback(f"{variant}: Pendik Oto Sanayi\nNot: x")
    assert r.dropoff_location == "Pendik Oto Sanayi"


def test_address_words_that_look_like_markers_are_kept():
    # "Ücretsiz", "Notere", "Telsiz" gibi sözcükler ve "No:" adres parçası değer bitirmez
    r = parse_sms_fallback("Bırakılacağı Yer: Telsiz Cad. Notere Sk. No:7 Ücretsiz Otopark\nPlaka: 34 ABC 123")
    assert r.dropoff_location == "Telsiz Cad. Notere Sk. No:7 Ücretsiz Otopark"


def test_full_realistic_sample_with_note_and_cancel_blocks():
    sms = (
        "Hizmet No: 7788123\n"
        "Şirket Kodu: INSA1\n"
        "Plaka: 34 ABC 123\n"
        "Alındığı Yer: Kadıköy Fikirtepe Mah. Yeni Sk. No:4\n"
        "Bırakılacağı Yer: Pendik Oto Sanayi Sitesi\n"
        "Not: Araç kilitli, anahtar teslim alınacak.\n"
        "İşlem iptal edilirse bu SMS geçersizdir."
    )
    r = parse_sms_fallback(sms, KNOWN)
    assert r.model_dump(exclude={"missing_fields"}) == {
        "company_code": "INSA1", "service_number": "7788123", "plate": "34 ABC 123",
        "pickup_location": "Kadıköy Fikirtepe Mah. Yeni Sk. No:4",
        "dropoff_location": "Pendik Oto Sanayi Sitesi", "method": "fallback", "ai_error": None,
    }
    assert r.missing_fields == []
