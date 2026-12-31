"""Türk plakası yardımcıları (il kodu + 1-3 harf + rakam)."""
from __future__ import annotations

import re

_TR_MAP = str.maketrans(
    {"ç": "c", "Ç": "C", "ğ": "g", "Ğ": "G", "ı": "i", "İ": "I",
     "ö": "o", "Ö": "O", "ş": "s", "Ş": "S", "ü": "u", "Ü": "U"}
)


def fold_ascii(text: str) -> str:
    """Türkçe harfleri ASCII'ye çevirir. Uzunluğu KORUR (indeksler orijinalle eşleşir)."""
    return text.translate(_TR_MAP)


def _same_len(text: str, fn) -> str:
    out = []
    for ch in text:
        c = fn(ch)
        out.append(c if len(c) == 1 else ch)
    return "".join(out)


def fold_lower(text: str) -> str:
    return _same_len(fold_ascii(text), str.lower)


def fold_upper(text: str) -> str:
    return _same_len(fold_ascii(text), str.upper)


# 01-81 il kodu, 1-3 harf, 2-4 rakam. Ayraç olarak boşluk/tire/nokta kabul edilir.
_PLATE_RE = re.compile(
    r"(?<![A-Z0-9])(0[1-9]|[1-7]\d|8[01])[ \t]*[-.]?[ \t]*([A-Z]{1,3})[ \t]*[-.]?[ \t]*(\d{2,4})(?![A-Z0-9])"
)
_DIGITS_BY_LETTERS = {1: (3, 4), 2: (3, 4), 3: (2, 3)}


def _valid_matches(text: str):
    for m in _PLATE_RE.finditer(fold_upper(text)):
        lo, hi = _DIGITS_BY_LETTERS[len(m.group(2))]
        if lo <= len(m.group(3)) <= hi:
            yield m


def find_plates(text: str) -> list[str]:
    seen: list[str] = []
    for m in _valid_matches(text):
        plate = f"{m.group(1)} {m.group(2)} {m.group(3)}"
        if plate not in seen:
            seen.append(plate)
    return seen


def find_plate(text: str) -> str | None:
    plates = find_plates(text)
    return plates[0] if plates else None


def normalize_plate(value: str | None) -> str | None:
    """Sıkı doğrulama: geçerli plaka -> '34 ABC 123', aksi halde None."""
    return find_plate(value) if value else None


def format_plate_lenient(value: str | None) -> str | None:
    """Geçerliyse biçimlendirir; değilse kullanıcının yazdığını temiz büyük harfle saklar."""
    if not value or not value.strip():
        return None
    return normalize_plate(value) or " ".join(fold_upper(value).split())


def remove_plates(text: str) -> str:
    """Metindeki plaka parçalarını çıkarır (konum aramasını kirletmesin diye)."""
    spans = [(m.start(), m.end()) for m in _valid_matches(text)]
    for start, end in reversed(spans):
        text = text[:start] + " " + text[end:]
    return text


def compact(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", fold_upper(text))
