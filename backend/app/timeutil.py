"""Zaman yardımcıları. İş günü Türkiye saatine (UTC+3) göre hesaplanır."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import get_settings


@lru_cache
def get_tz() -> tzinfo:
    try:
        return ZoneInfo(get_settings().timezone)
    except ZoneInfoNotFoundError:
        # tzdata kurulu olmayan sistemler için: Türkiye 2016'dan beri sabit UTC+3
        return timezone(timedelta(hours=3))


def now_local() -> datetime:
    return datetime.now(get_tz())


def today_local() -> date:
    return now_local().date()


def utcnow() -> datetime:
    """SQLite timezone saklamadığı için 'naive UTC' kullanıyoruz."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
