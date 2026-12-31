"""Alış ve varış adresi arasındaki SÜRÜŞ mesafesi (km): OpenStreetMap, API anahtarı gerektirmez.

Akış:  adres -> koordinat (Nominatim, yedek: Photon)  ->  sürüş mesafesi (OSRM)

Dayanıklılık (ortak/ücretsiz sunucular için):
  * Zaman aşımı: istek başına (GEO_TIMEOUT_SECONDS) + toplam (GEO_TOTAL_TIMEOUT_SECONDS).
  * Önbellek: adres->koordinat ve koordinat çifti->km veritabanında; "adres bulunamadı" cevabı kısa süre
    bellekte hatırlanır (aynı yanlış adresle servisi yormamak için).
  * Yeniden deneme: OSRM'de geçici hata (zaman aşımı, 429/5xx) için bir kez.
  * Devre kesici: bir servis art arda hata verirse kısa süre atlanır; her kayıtta 25 sn beklenmez.
  * Nominatim kullanım politikası: saniyede en fazla 1 istek, tanımlayıcı User-Agent, sonuç önbelleği.

Sözleşme: compute_route_km() ASLA istisna fırlatmaz. Adres bulunamazsa, servis çökerse ya da zaman aşımı
olursa km=None ve Türkçe bir 'reason' döner; çağıran taraf KM alanını boş/manuel bırakır.
Not: bu, alış ile varış arasındaki mesafedir; garajdan alış noktasına giden yolu içermez.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import GeocodeCache, RouteCache
from app.services.plate import fold_lower
from app.timeutil import utcnow

logger = logging.getLogger(__name__)

MAX_KM = 5000.0
_TURKEY_BBOX = "25.6,35.8,44.9,42.2"  # Photon için (lon_min,lat_min,lon_max,lat_max)

# Testlerde httpx.MockTransport bağlamak / saati kontrol etmek için
_transport: httpx.AsyncBaseTransport | None = None
_clock = time.monotonic

_throttle_lock = asyncio.Lock()
_last_nominatim_call = 0.0
_not_found: dict[str, float] = {}                  # adres anahtarı -> bitiş zamanı (olumsuz önbellek)
_breakers: dict[str, "_Breaker"] = {}


@dataclass
class RouteResult:
    km: float | None = None
    reason: str | None = None


@dataclass
class Coord:
    lat: float
    lon: float
    name: str | None = None
    provider: str = "nominatim"


@dataclass
class _Breaker:
    fails: int = 0
    open_until: float = 0.0


def reset_state() -> None:
    """Bellekteki geçici durumu (olumsuz önbellek, devre kesiciler) sıfırlar. Testler için."""
    global _last_nominatim_call
    _not_found.clear()
    _breakers.clear()
    _last_nominatim_call = 0.0


# --------------------------------------------------------------------------- #
# Devre kesici
# --------------------------------------------------------------------------- #
def _breaker_is_open(name: str) -> bool:
    b = _breakers.get(name)
    return bool(b and b.open_until > _clock())


def _breaker_ok(name: str) -> None:
    _breakers.pop(name, None)


def _breaker_fail(name: str) -> None:
    s = get_settings()
    b = _breakers.setdefault(name, _Breaker())
    b.fails += 1
    if b.fails >= s.geo_breaker_threshold:
        b.open_until = _clock() + s.geo_breaker_cooldown_seconds
        b.fails = 0
        logger.warning("%s art arda hata verdi; %d sn atlanacak", name, s.geo_breaker_cooldown_seconds)


# --------------------------------------------------------------------------- #
# Adres temizleme (SMS adresleri kısaltmalı ve gürültülü olur)
# --------------------------------------------------------------------------- #
_ABBR = [
    (re.compile(r"\bmah\b\.?", re.I), "Mahallesi"),
    (re.compile(r"\b(?:sk|sok)\b\.?", re.I), "Sokak"),
    (re.compile(r"\b(?:cd|cad)\b\.?", re.I), "Caddesi"),
    (re.compile(r"\b(?:bulv?|blv)\b\.?", re.I), "Bulvarı"),
]
_HOUSE_DETAIL = [
    re.compile(r"\b(?:kapı\s*)?no\s*[:.]?\s*\d+[\w/\-]*", re.I),
    re.compile(r"\bkat\s*[:.]?\s*\d+", re.I),
    re.compile(r"\bdaire\s*[:.]?\s*\d+", re.I),
    re.compile(r"\bd\s*:\s*\d+", re.I),
]


def _candidates(address: str) -> list[str]:
    base = " ".join(address.split())
    expanded = base
    for rx, repl in _ABBR:
        expanded = rx.sub(repl, expanded)
    expanded = " ".join(expanded.split())
    stripped = expanded
    for rx in _HOUSE_DETAIL:
        stripped = rx.sub(" ", stripped)
    stripped = " ".join(stripped.replace(" ,", ",").split()).strip(" ,.-")
    out: list[str] = []
    for c in (expanded, stripped):
        if c and c not in out:
            out.append(c)
    return out


# --------------------------------------------------------------------------- #
# Sağlayıcılar
# --------------------------------------------------------------------------- #
async def _throttle() -> None:
    """Nominatim politikası: ortak sunucuda saniyede en fazla 1 istek."""
    global _last_nominatim_call
    async with _throttle_lock:
        wait = get_settings().geo_min_interval_seconds - (time.monotonic() - _last_nominatim_call)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_nominatim_call = time.monotonic()


async def _nominatim(client: httpx.AsyncClient, query: str) -> Coord | None:
    await _throttle()
    r = await client.get(
        f"{get_settings().nominatim_url}/search",
        params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "tr", "accept-language": "tr"},
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        return None
    return Coord(float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name"), "nominatim")


async def _photon(client: httpx.AsyncClient, query: str) -> Coord | None:
    r = await client.get(
        f"{get_settings().photon_url}/api/", params={"q": query, "limit": 1, "bbox": _TURKEY_BBOX}
    )
    r.raise_for_status()
    feats = r.json().get("features") or []
    if not feats:
        return None
    lon, lat = feats[0]["geometry"]["coordinates"][:2]
    props = feats[0].get("properties") or {}
    name = ", ".join(str(props[k]) for k in ("name", "street", "district", "city") if props.get(k)) or None
    return Coord(float(lat), float(lon), name, "photon")


_GEO_ERRORS = (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError)
_PROVIDERS = (("nominatim", _nominatim), ("photon", _photon))


def _key(address: str) -> str:
    return " ".join(fold_lower(address).split())[:300]


async def _geocode(db: Session, client: httpx.AsyncClient, address: str) -> tuple[Coord | None, bool]:
    """(koordinat|None, servis_hatası). servis_hatası: hiçbir sağlayıcı cevap veremedi."""
    key = _key(address)
    hit = db.scalar(select(GeocodeCache).where(GeocodeCache.key == key))
    if hit:
        return Coord(hit.lat, hit.lon, hit.display_name, hit.provider), False
    if _not_found.get(key, 0) > _clock():            # yakın zamanda "bulunamadı" denmişti
        return None, False

    queries = _candidates(address)
    answered = errored = False
    for name, provider in _PROVIDERS:
        if _breaker_is_open(name):
            errored = True
            continue
        for q in queries:
            try:
                coord = await provider(client, q)
            except _GEO_ERRORS as exc:
                errored = True
                _breaker_fail(name)
                logger.warning("Geocode hatası (%s): %s", name, exc)
                break  # bu sağlayıcıyı bırak, diğerine geç
            _breaker_ok(name)
            answered = True
            if coord:
                try:
                    db.add(GeocodeCache(key=key, lat=coord.lat, lon=coord.lon,
                                        display_name=(coord.name or "")[:400] or None, provider=coord.provider))
                    db.commit()
                except IntegrityError:
                    db.rollback()
                return coord, False
    if answered and not errored:                      # sağlayıcılar cevap verdi ve bulamadı: kesin
        _not_found[key] = _clock() + get_settings().geo_negative_ttl_seconds
    return None, errored and not answered


# --------------------------------------------------------------------------- #
# Rota (OSRM) + önbellek
# --------------------------------------------------------------------------- #
def _retryable(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(exc, (httpx.TimeoutException, httpx.TransportError))


async def _osrm_km(client: httpx.AsyncClient, a: Coord, b: Coord) -> float | None:
    url = f"{get_settings().osrm_url}/route/v1/driving/{a.lon:.6f},{a.lat:.6f};{b.lon:.6f},{b.lat:.6f}"
    r = await client.get(url, params={"overview": "false", "alternatives": "false", "steps": "false"})
    if r.status_code == 400:  # NoRoute / InvalidQuery: kalıcı cevap, yeniden denenmez
        return None
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        return None
    return round(float(data["routes"][0]["distance"]) / 1000.0, 1)


async def _osrm_with_retry(client: httpx.AsyncClient, a: Coord, b: Coord) -> float | None:
    if _breaker_is_open("osrm"):
        raise httpx.ConnectError("osrm devre kesici açık")
    for attempt in (1, 2):
        try:
            km = await _osrm_km(client, a, b)
            _breaker_ok("osrm")
            return km
        except _GEO_ERRORS as exc:
            if attempt == 1 and _retryable(exc):
                await asyncio.sleep(0.4)
                continue
            _breaker_fail("osrm")
            raise
    return None  # pragma: no cover


def _route_key(a: Coord, b: Coord) -> str:
    return f"{a.lat:.4f},{a.lon:.4f}>{b.lat:.4f},{b.lon:.4f}"


# --------------------------------------------------------------------------- #
# Dış API
# --------------------------------------------------------------------------- #
async def _compute(db: Session, pickup: str, dropoff: str) -> RouteResult:
    s = get_settings()
    async with httpx.AsyncClient(
        timeout=s.geo_timeout_seconds,
        headers={"User-Agent": s.geo_user_agent, "Accept-Language": "tr"},
        transport=_transport,
    ) as client:
        a, a_err = await _geocode(db, client, pickup)
        b, b_err = await _geocode(db, client, dropoff)
        if a is None or b is None:
            if a_err or b_err:
                return RouteResult(None, "Harita servisine ulaşılamadı. KM'yi elle girebilirsiniz.")
            missing = "Alış ve varış adresi" if a is None and b is None else ("Alış adresi" if a is None else "Varış adresi")
            return RouteResult(None, f"{missing} haritada bulunamadı. KM'yi elle girebilirsiniz.")

        key = _route_key(a, b)
        cached = db.scalar(select(RouteCache).where(RouteCache.key == key))
        fresh_after = utcnow() - timedelta(days=s.geo_route_cache_days)
        if cached and cached.created_at >= fresh_after:
            return RouteResult(cached.km, None)

        try:
            km = await _osrm_with_retry(client, a, b)
        except _GEO_ERRORS as exc:
            logger.warning("OSRM hatası: %s", exc)
            return RouteResult(None, "Rota servisine ulaşılamadı. KM'yi elle girebilirsiniz.")
        if km is None or km > MAX_KM:
            return RouteResult(None, "İki adres arasında sürüş rotası bulunamadı. KM'yi elle girebilirsiniz.")
        try:
            if cached:
                cached.km, cached.created_at = km, utcnow()
            else:
                db.add(RouteCache(key=key, km=km))
            db.commit()
        except IntegrityError:
            db.rollback()
        return RouteResult(km, None)


async def compute_route_km(db: Session, pickup: str | None, dropoff: str | None) -> RouteResult:
    """Sürüş mesafesi (km, 0,1 hassasiyet). Hata durumunda istisna YOK: km=None + reason."""
    s = get_settings()
    if not s.geo_enabled:
        return RouteResult(None, "Otomatik KM hesaplama kapalı.")
    pickup, dropoff = (pickup or "").strip(), (dropoff or "").strip()
    if not pickup or not dropoff:
        return RouteResult(None, "Alış ve varış adresi gerekli.")
    try:
        return await asyncio.wait_for(_compute(db, pickup, dropoff), timeout=s.geo_total_timeout_seconds)
    except asyncio.TimeoutError:
        return RouteResult(None, "Harita servisi zamanında cevap vermedi. KM'yi elle girebilirsiniz.")
    except Exception:  # noqa: BLE001 - sözleşme: asla istisna fırlatma
        logger.exception("KM hesaplanırken beklenmeyen hata")
        return RouteResult(None, "KM hesaplanamadı. KM'yi elle girebilirsiniz.")
