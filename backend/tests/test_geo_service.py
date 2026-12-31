import asyncio
import json

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base
from app.models import GeocodeCache
from app.services import geo_service
from app.services.plate import fold_lower


@pytest.fixture()
def db():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()


class _FakeClock:
    """Devre kesici / olumsuz önbellek sürelerini test içinde ilerletmek için."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def geo(monkeypatch):
    """Haritayı açar, sahte HTTP taşıyıcısı bağlar. handler: (request) -> httpx.Response."""
    monkeypatch.setenv("GEO_ENABLED", "true")
    monkeypatch.setenv("GEO_CONTACT", "test@dispatch.example")
    get_settings.cache_clear()
    geo_service.reset_state()                      # olumsuz önbellek / devre kesiciler testler arası sızmasın
    monkeypatch.setattr(geo_service, "_clock", _FakeClock())

    class Box:
        requests: list[httpx.Request] = []
        handler = None

    box = Box()
    box.requests = []

    async def handle(request: httpx.Request) -> httpx.Response:
        box.requests.append(request)
        return await box.handler(request) if asyncio.iscoroutinefunction(box.handler) else box.handler(request)

    monkeypatch.setattr(geo_service, "_transport", httpx.MockTransport(handle))
    return box


def _ok_handler(distance=12345.6):
    places = {"kadikoy": ("40.99", "29.03"), "pendik": ("40.88", "29.23")}

    def handler(req: httpx.Request) -> httpx.Response:
        host = req.url.host
        if host == "nominatim.openstreetmap.org":
            q = fold_lower(req.url.params["q"])
            for name, (lat, lon) in places.items():
                if name in q:
                    return httpx.Response(200, json=[{"lat": lat, "lon": lon, "display_name": name}])
            return httpx.Response(200, json=[])
        if host == "router.project-osrm.org":
            return httpx.Response(200, json={"code": "Ok", "routes": [{"distance": distance}]})
        return httpx.Response(200, json={"features": []})

    return handler


def _n(box, host):
    return [r for r in box.requests if r.url.host == host]


def test_success_rounds_to_tenth_and_sends_clean_queries(db, geo):
    geo.handler = _ok_handler()
    res = asyncio.run(geo_service.compute_route_km(db, "Fikirtepe Mah. Yeni Sk. No:4 Kadıköy", "Pendik Oto Sanayi"))
    assert res.km == 12.3 and res.reason is None
    first = _n(geo, "nominatim.openstreetmap.org")[0]
    assert "Mahallesi" in first.url.params["q"] and "Sokak" in first.url.params["q"]
    assert first.url.params["countrycodes"] == "tr"
    assert "DispatchOpsPanel" in first.headers["user-agent"] and "test@dispatch.example" in first.headers["user-agent"]
    osrm = _n(geo, "router.project-osrm.org")[0]
    assert osrm.url.path.startswith("/route/v1/driving/29.030000,40.990000;29.230000,40.880000")


def test_geocode_results_are_cached(db, geo):
    geo.handler = _ok_handler()
    asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    n_first = len(_n(geo, "nominatim.openstreetmap.org"))
    assert n_first == 2 and db.scalar(select(func.count()).select_from(GeocodeCache)) == 2
    res = asyncio.run(geo_service.compute_route_km(db, "kadıköy", "PENDİK"))
    assert res.km == 12.3
    assert len(_n(geo, "nominatim.openstreetmap.org")) == n_first      # ikinci çağrıda Nominatim'e gidilmedi


def test_photon_fallback_when_nominatim_fails(db, geo):
    def handler(req):
        if req.url.host == "nominatim.openstreetmap.org":
            return httpx.Response(429, text="slow down")
        if req.url.host == "photon.komoot.io":
            return httpx.Response(200, json={"features": [{"geometry": {"coordinates": [29.1, 40.9]}, "properties": {"name": "x"}}]})
        return httpx.Response(200, json={"code": "Ok", "routes": [{"distance": 5000}]})

    geo.handler = handler
    res = asyncio.run(geo_service.compute_route_km(db, "A sokak", "B sokak"))
    assert res.km == 5.0
    assert db.scalars(select(GeocodeCache.provider)).first() == "photon"


def test_address_not_found_returns_none_without_raising(db, geo):
    geo.handler = lambda req: httpx.Response(200, json=[] if "nominatim" in req.url.host else {"features": []})
    res = asyncio.run(geo_service.compute_route_km(db, "Olmayan Yer 123", "Pendik"))
    assert res.km is None and "haritada bulunamadı" in res.reason

    geo.handler = _ok_handler()
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Hayali Mahalle"))
    assert res.km is None and res.reason.startswith("Varış adresi")


def test_all_services_down(db, geo):
    def boom(req):
        raise httpx.ConnectError("down")

    geo.handler = boom
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "ulaşılamadı" in res.reason


def test_osrm_failures(db, geo):
    base = _ok_handler()

    def osrm_500(req):
        return httpx.Response(500) if req.url.host == "router.project-osrm.org" else base(req)

    geo.handler = osrm_500
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "Rota servisine" in res.reason

    def no_route(req):
        if req.url.host == "router.project-osrm.org":
            return httpx.Response(400, json={"code": "NoRoute"})
        return base(req)

    geo.handler = no_route
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "rotası bulunamadı" in res.reason

    geo.handler = _ok_handler(distance=9_000_000)
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None            # 5000 km üstü mantıksız


def test_total_timeout(db, geo, monkeypatch):
    monkeypatch.setenv("GEO_TOTAL_TIMEOUT_SECONDS", "0.05")
    get_settings.cache_clear()

    async def slow(req):
        await asyncio.sleep(1)
        return httpx.Response(200, json=[])

    geo.handler = slow
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "zamanında" in res.reason


def test_disabled_and_missing_inputs_make_no_requests(db, geo, monkeypatch):
    geo.handler = _ok_handler()
    assert asyncio.run(geo_service.compute_route_km(db, "", "Pendik")).km is None
    monkeypatch.setenv("GEO_ENABLED", "false")
    get_settings.cache_clear()
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "kapalı" in res.reason
    assert geo.requests == []


def test_address_cleaning():
    c = geo_service._candidates("Fikirtepe Mah. Yeni Sk. No:4 Kat:2 Daire 5 Kadıköy")
    assert c[0] == "Fikirtepe Mahallesi Yeni Sokak No:4 Kat:2 Daire 5 Kadıköy"
    assert c[1] == "Fikirtepe Mahallesi Yeni Sokak Kadıköy"
    assert geo_service._candidates("Pendik") == ["Pendik"]


# ----------------------------------------------------------------- dayanıklılık: önbellek, yeniden deneme, devre kesici
def test_route_result_is_cached_by_coordinates(db, geo):
    geo.handler = _ok_handler()
    assert asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik")).km == 12.3
    assert asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik")).km == 12.3
    assert len(_n(geo, "router.project-osrm.org")) == 1                  # ikinci çağrıda OSRM'ye gidilmedi


def test_route_cache_expires(db, geo, monkeypatch):
    monkeypatch.setenv("GEO_ROUTE_CACHE_DAYS", "0")
    get_settings.cache_clear()
    geo.handler = _ok_handler()
    asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert len(_n(geo, "router.project-osrm.org")) == 2                  # süresi dolmuş: yeniden soruldu


def test_not_found_is_remembered_briefly_but_service_errors_are_not(db, geo):
    geo.handler = lambda req: httpx.Response(200, json=[] if "nominatim" in req.url.host else {"features": []})
    asyncio.run(geo_service.compute_route_km(db, "Hayali Sokak", "Pendik"))
    before = len(geo.requests)
    res = asyncio.run(geo_service.compute_route_km(db, "Hayali Sokak", "Pendik"))
    assert res.km is None and len(geo.requests) == before                # kesin "bulunamadı": servise tekrar sorulmadı

    geo_service.reset_state()
    seen = []

    def down(req):
        seen.append(req)
        raise httpx.ConnectError("down")

    geo.handler = down
    asyncio.run(geo_service.compute_route_km(db, "Baska Yer", "Pendik"))
    n1 = len(seen)
    asyncio.run(geo_service.compute_route_km(db, "Baska Yer", "Pendik"))
    assert len(seen) > n1                                                # servis hatası olumsuz önbelleğe alınmaz


def test_osrm_retries_transient_errors_once(db, geo):
    base = _ok_handler()
    state = {"n": 0}

    def flaky(req):
        if req.url.host == "router.project-osrm.org":
            state["n"] += 1
            return httpx.Response(503) if state["n"] == 1 else base(req)
        return base(req)

    geo.handler = flaky
    assert asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik")).km == 12.3
    assert state["n"] == 2

    # kalıcı cevap (NoRoute) yeniden denenmez
    geo_service.reset_state()
    db.query(geo_service.RouteCache).delete(); db.commit()
    calls = {"n": 0}

    def no_route(req):
        if req.url.host == "router.project-osrm.org":
            calls["n"] += 1
            return httpx.Response(400, json={"code": "NoRoute"})
        return base(req)

    geo.handler = no_route
    assert asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik")).km is None
    assert calls["n"] == 1


def test_osrm_timeout_gives_message_not_exception(db, geo):
    base = _ok_handler()

    def slow(req):
        if req.url.host == "router.project-osrm.org":
            raise httpx.ReadTimeout("zaman aşımı")
        return base(req)

    geo.handler = slow
    res = asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik"))
    assert res.km is None and "Rota servisine" in res.reason


def test_circuit_breaker_skips_dead_services_then_recovers(db, geo):
    seen = []

    def down(req):
        seen.append(req.url.host)
        raise httpx.ConnectError("down")

    geo.handler = down
    for i in range(2):                                                    # 2 çağrı x 2 adres = eşik (3) aşılır
        asyncio.run(geo_service.compute_route_km(db, f"Yer {i}", f"Hedef {i}"))
    n_open = len(seen)
    res = asyncio.run(geo_service.compute_route_km(db, "Yeni Yer", "Yeni Hedef"))
    assert len(seen) == n_open                                            # devre açık: hiç istek gitmedi
    assert res.km is None and "ulaşılamadı" in res.reason

    geo_service._clock.t += 61                                           # bekleme süresi doldu
    geo.handler = _ok_handler()
    assert asyncio.run(geo_service.compute_route_km(db, "Kadıköy", "Pendik")).km == 12.3
    assert not geo_service._breaker_is_open("nominatim") and not geo_service._breaker_is_open("osrm")
