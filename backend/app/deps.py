"""Erişim kontrolü ve ortak hata yardımcıları."""
from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, Query

from app.config import get_settings


def api_error(status: int, code: str, message: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def _check(supplied: str | None) -> None:
    expected = get_settings().app_access_key
    if not expected:
        return
    if not secrets.compare_digest((supplied or "").encode(), expected.encode()):
        raise api_error(401, "unauthorized", "Erişim anahtarı geçersiz veya eksik.")


def require_access(x_access_key: str | None = Header(default=None)) -> None:
    """Çoğu uç: sadece X-Access-Key başlığı."""
    _check(x_access_key)


def require_access_or_query(
    x_access_key: str | None = Header(default=None), key: str | None = Query(default=None)
) -> None:
    """<img src> ve indirme bağlantıları başlık gönderemez; bu uçlarda ?key= da kabul edilir."""
    _check(x_access_key or key)
