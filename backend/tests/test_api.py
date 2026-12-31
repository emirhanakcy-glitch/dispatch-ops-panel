import threading
from datetime import timedelta

from openpyxl import load_workbook

from app.config import get_settings
from app.database import SessionLocal
from app.models import RecordStatus, TowRecord
from app.services import record_service
from app.timeutil import utcnow
from tests.conftest import make_jpeg


def _company(client, code="INSA1", email="claims@insurer-a.example"):
    r = client.post("/api/companies", json={"code": code, "name": "Insurer A", "email": email})
    assert r.status_code == 201, r.text
    return r.json()


def _record(client, **kw):
    body = {"company_code": "INSA1", "plate": "34 ABC 123", "pickup_location": "Kadıköy",
            "dropoff_location": "Pendik", "km": 14.5}
    body.update(kw)
    r = client.post("/api/records", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _photos(client, rid, n=4):
    files = [("files", (f"p{i}.jpg", make_jpeg(2000, 1400), "image/jpeg")) for i in range(n)]
    return client.post(f"/api/records/{rid}/photos", files=files)


def _excel_rows():
    ws = load_workbook(get_settings().master_excel_path).active
    return [[c.value for c in row] for row in ws.iter_rows(min_row=2)]


# ------------------------------------------------------------------ genel
def test_health_and_sms_parse(client):
    assert client.get("/api/health").json()["status"] == "ok"
    _company(client)
    r = client.post("/api/sms/parse", json={"text": "INSA1 çekici\nPlaka: 34abc123\nKadıköy -> Pendik"})
    assert r.status_code == 200
    j = r.json()
    assert (j["company_code"], j["plate"], j["pickup_location"], j["dropoff_location"]) == (
        "INSA1", "34 ABC 123", "Kadıköy", "Pendik")
    assert client.post("/api/sms/parse", json={"text": ""}).status_code == 422


def test_company_crud_and_validation(client):
    c = _company(client, code="insa1", email="A@example.com; b@example.com")
    assert c["code"] == "INSA1" and c["recipients"] == ["a@example.com", "b@example.com"]
    assert client.post("/api/companies", json={"code": "INSA1"}).status_code == 409
    bad = client.post("/api/companies", json={"code": "Z", "email": "yanlis"})
    assert bad.status_code == 422 and "Geçersiz mail" in bad.json()["detail"]["message"]
    assert client.patch(f"/api/companies/{c['id']}", json={"email": "yeni@example.com"}).json()["email"] == "yeni@example.com"
    assert client.delete(f"/api/companies/{c['id']}").status_code == 204
    assert client.get("/api/companies").json() == []


# ------------------------------------------------------------------ kayıt + fotoğraf
def test_record_list_duplicate_and_photo_rules(client):
    _company(client)
    rec = _record(client)
    assert rec["status"] == "pending" and rec["status_label"] == "Fotoğraf/KM Bekliyor"
    assert rec["missing"] == ["4 fotoğraf"] and not rec["can_send"]

    dup = client.post("/api/records", json={"plate": "34abc123"})
    assert dup.status_code == 409 and dup.json()["detail"]["record_id"] == rec["id"]
    assert client.post("/api/records?force=true", json={"plate": "34abc123"}).status_code == 201
    assert client.post("/api/records", json={"plate": " "}).status_code == 422

    r = _photos(client, rec["id"], 3)
    assert r.status_code == 201 and r.json()["photo_count"] == 3
    assert _photos(client, rec["id"], 2).status_code == 400            # sadece 1 boş yer var
    bad = client.post(f"/api/records/{rec['id']}/photos", files=[("files", ("x.txt", b"merhaba", "text/plain"))])
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "bad_image"

    r = client.put(f"/api/records/{rec['id']}/photos/4", files={"file": ("a.jpg", make_jpeg(), "image/jpeg")})
    assert r.json()["can_send"] is True
    first = r.json()["photos"][0]
    img = client.get(first["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"

    r = client.delete(f"/api/records/{rec['id']}/photos/4")
    assert r.json()["photo_count"] == 3
    today = client.get("/api/records").json()
    assert today["counts"]["total"] == 2 and today["counts"]["pending"] == 2


# ------------------------------------------------------------------ tek tıkla gönderim
def test_send_success_locks_record_and_updates_excel(client, mail):
    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])

    prev = client.get(f"/api/records/{rec['id']}/mail-preview").json()
    assert prev["can_send"] and prev["to"] == ["claims@insurer-a.example"]
    assert len(prev["attachments"]) == 4 and prev["attachments"][0]["filename"] == "34ABC123_1.jpg"

    r = client.post(f"/api/records/{rec['id']}/send")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["excel_synced"] and j["record"]["status"] == "mail_sent" and j["record"]["is_locked"]

    assert len(mail.sent) == 1
    msg, recipients = mail.sent[0]
    assert recipients == ["claims@insurer-a.example"]
    assert "34 ABC 123" in msg["Subject"] and "INSA1" in msg["Subject"]
    atts = list(msg.iter_attachments())
    assert len(atts) == 4 and all(a.get_content_type() == "image/jpeg" for a in atts)   # Excel eki YOK
    body = msg.get_body().get_content()
    assert "34 ABC 123" in body and "INSA1" in body and "Pendik" not in body and "14.5" not in body

    rows = _excel_rows()
    assert len(rows) == 1
    assert rows[0][1:7] == ["INSA1", "34 ABC 123", "Kadıköy", "Pendik", 14.5, "Gönderildi"]

    # kilit: ikinci gönderim, düzenleme, fotoğraf, silme
    assert client.post(f"/api/records/{rec['id']}/send").status_code == 409
    assert len(mail.sent) == 1
    assert client.patch(f"/api/records/{rec['id']}", json={"km": 99}).status_code == 409
    assert client.delete(f"/api/records/{rec['id']}/photos/1").status_code == 409
    assert client.delete(f"/api/records/{rec['id']}").status_code == 409
    assert client.get("/api/records").json()["counts"]["sent"] == 1


def test_send_validation_does_not_lock(client, mail):
    _company(client)
    rec = _record(client, km=None)
    r = client.post(f"/api/records/{rec['id']}/send")
    assert r.status_code == 422 and r.json()["detail"]["missing"] == ["Yapılan KM", "4 fotoğraf"]
    assert client.get(f"/api/records/{rec['id']}").json()["status"] == "pending"
    assert mail.sent == []

    # şirket maili tanımsız
    rec2 = _record(client, plate="06 AB 1234", company_code="YOK", km=3)
    _photos(client, rec2["id"])
    r = client.post(f"/api/records/{rec2['id']}/send")
    assert r.status_code == 422 and "mail adresi" in r.json()["detail"]["message"]


def test_mail_failure_then_retry_reuses_excel_row(client, mail):
    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])

    mail.error = ConnectionError("down")
    r = client.post(f"/api/records/{rec['id']}/send")
    assert r.status_code == 502
    d = r.json()["detail"]
    assert d["code"] == "mail_failed" and d["record"]["status"] == "mail_failed"
    assert "bağlanılamadı" in d["record"]["mail_error"]
    assert _excel_rows()[0][6] == "Hata - gönderilemedi"

    mail.error = None
    assert client.patch(f"/api/records/{rec['id']}", json={"km": 20}).status_code == 200  # hatalıyken düzenlenebilir
    r = client.post(f"/api/records/{rec['id']}/send")
    assert r.status_code == 200 and len(mail.sent) == 1
    rows = _excel_rows()
    assert len(rows) == 1 and rows[0][5] == 20 and rows[0][6] == "Gönderildi"


def test_send_lock_is_atomic(client, mail):
    _company(client)
    rec = _record(client)
    results = []

    def grab():
        with SessionLocal() as db:
            results.append(record_service.acquire_send_lock(db, rec["id"]))

    ts = [threading.Thread(target=grab) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert results.count(RecordStatus.PENDING) == 1 and results.count(None) == 7


def test_excel_failure_does_not_unlock_sent_record(client, mail, monkeypatch):
    from app.services import excel_service

    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])

    def boom(*a, **k):
        raise excel_service.ExcelWriteError("Dosya Excel'de açık")

    monkeypatch.setattr(excel_service, "upsert_row", boom)
    r = client.post(f"/api/records/{rec['id']}/send")
    assert r.status_code == 200
    j = r.json()
    assert j["excel_synced"] is False and "açık" in j["excel_error"] and j["record"]["status"] == "mail_sent"
    assert client.post(f"/api/records/{rec['id']}/send").status_code == 409   # yine de tekrar gitmez

    monkeypatch.undo()
    r = client.post(f"/api/records/{rec['id']}/sync-excel")
    assert r.json()["excel_synced"] is True and len(_excel_rows()) == 1


def test_delete_pending_record_removes_files_and_failed_excel_row(client, mail):
    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])
    mail.error = ConnectionError("x")
    client.post(f"/api/records/{rec['id']}/send")
    assert len(_excel_rows()) == 1
    folder = get_settings().upload_dir / str(rec["id"])
    assert folder.exists()
    assert client.delete(f"/api/records/{rec['id']}").status_code == 204
    assert not folder.exists() and _excel_rows() == []


def test_stuck_sending_recovery(client):
    rec = _record(client)
    with SessionLocal() as db:
        r = db.get(TowRecord, rec["id"])
        r.status = RecordStatus.SENDING
        r.updated_at = utcnow() - timedelta(minutes=30)
        db.commit()
        assert record_service.recover_stuck_sending(db, 10) == 1
    got = client.get(f"/api/records/{rec['id']}").json()
    assert got["status"] == "mail_failed" and "teyit" in got["mail_error"]


# ------------------------------------------------------------------ Excel dosyası
def test_excel_download_and_rebuild(client, mail):
    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])
    client.post(f"/api/records/{rec['id']}/send")
    r = client.get("/api/excel/download")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    get_settings().master_excel_path.unlink()
    assert client.post("/api/excel/rebuild").json()["rows"] == 1
    assert _excel_rows()[0][2] == "34 ABC 123"


# ------------------------------------------------------------------ webhook + erişim
def test_webhook(client, monkeypatch):
    sms = {"text": "Şirket Kodu: INSA1\nPlaka: 34 ABC 123\nAlındığı Yer: Kadıköy\nGidilen Yer: Pendik"}
    assert client.post("/api/webhook/sms", json=sms).status_code == 503       # secret yok -> kapalı
    monkeypatch.setenv("WEBHOOK_SECRET", "s3cret"); get_settings.cache_clear()
    assert client.post("/api/webhook/sms", json=sms).status_code == 401
    h = {"X-Webhook-Secret": "s3cret"}
    r = client.post("/api/webhook/sms", json=sms, headers=h)
    assert r.status_code == 201 and r.json()["created"] and r.json()["record"]["source"] == "webhook"
    assert r.json()["record"]["plate"] == "34 ABC 123"
    again = client.post("/api/webhook/sms", json=sms, headers=h)               # yeniden deneme -> aynı kayıt
    assert again.status_code == 200 and again.json()["record"]["id"] == r.json()["record"]["id"]
    form = client.post("/api/webhook/sms", data={"message": "Plaka: 06 AB 1234"}, headers=h)
    assert form.status_code == 201 and form.json()["record"]["missing"]        # eksik de olsa kayıt açılır
    assert client.post("/api/webhook/sms", json={"x": 1}, headers=h).status_code == 400
    assert client.get("/api/records").json()["counts"]["total"] == 2


def test_access_key(client, monkeypatch):
    monkeypatch.setenv("APP_ACCESS_KEY", "pin-1234"); get_settings.cache_clear()
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/records").status_code == 401
    assert client.get("/api/records", headers={"X-Access-Key": "yanlis"}).status_code == 401
    ok = {"X-Access-Key": "pin-1234"}
    assert client.get("/api/records", headers=ok).status_code == 200
    assert client.get("/api/excel/download").status_code == 401
    assert client.get("/api/excel/download?key=pin-1234").status_code == 200


# ================================================================== Adım 4: hizmet no, varsayılan şirket, otomatik KM
from app.services import geo_service  # noqa: E402
from app.services.geo_service import RouteResult  # noqa: E402


def _fake_route(monkeypatch, *values):
    """compute_route_km sırayla values döndürür (None -> hesaplanamadı). Çağrı sayısını tutar."""
    calls = []
    seq = list(values)

    async def fake(db, pickup, dropoff):
        calls.append((pickup, dropoff))
        v = seq.pop(0) if len(seq) > 1 else seq[0]
        if isinstance(v, Exception):
            raise v
        return RouteResult(v, None if v is not None else "Adres haritada bulunamadı.")

    monkeypatch.setattr(geo_service, "compute_route_km", fake)
    return calls


def _get(client, rid):
    return client.get(f"/api/records/{rid}").json()


def test_default_company_is_single_and_validated(client):
    a = _company(client, code="INSA1")
    b = _company(client, code="INSB", email="claims@insurer-b.example")
    assert client.patch(f"/api/companies/{a['id']}", json={"is_default": True}).json()["is_default"] is True
    assert client.patch(f"/api/companies/{b['id']}", json={"is_default": True}).json()["is_default"] is True
    flags = {c["code"]: c["is_default"] for c in client.get("/api/companies").json()}
    assert flags == {"INSA1": False, "INSB": True}                       # aynı anda tek varsayılan

    # pasif şirket varsayılan olamaz; varsayılan pasife alınırsa bayrağı düşer
    c = client.post("/api/companies", json={"code": "OFF", "is_active": False, "is_default": True})
    assert c.status_code == 422 and c.json()["detail"]["code"] == "inactive_default"
    assert client.patch(f"/api/companies/{b['id']}", json={"is_active": False}).json()["is_default"] is False
    # yeni şirket varsayılan olarak eklenebilir
    d = client.post("/api/companies", json={"code": "NEW", "email": "n@example.com", "is_default": True}).json()
    assert d["is_default"] is True and not any(x["is_default"] for x in client.get("/api/companies").json() if x["code"] != "NEW")


def test_default_company_fills_new_records_and_mail_recipient(client, mail):
    _company(client, code="INSA1", email="claims@insurer-a.example")
    assert _record(client, company_code=None, plate="06 AB 1234")["company_code"] is None   # varsayılan yokken boş
    ax = client.get("/api/companies").json()[0]
    client.patch(f"/api/companies/{ax['id']}", json={"is_default": True})

    r = client.post("/api/records", json={"plate": "34 ABC 123", "km": 3})
    assert r.status_code == 201 and r.json()["company_code"] == "INSA1"
    explicit = client.post("/api/records", json={"plate": "35 XY 456", "company_code": "BASKA"}).json()
    assert explicit["company_code"] == "BASKA"                          # açık seçim varsayılanı ezer

    rec = r.json()
    _photos(client, rec["id"])
    prev = client.get(f"/api/records/{rec['id']}/mail-preview").json()
    assert prev["to"] == ["claims@insurer-a.example"] and prev["can_send"]       # alıcı önizlemede görünür


def test_service_number_end_to_end(client, mail):
    _company(client)
    rec = _record(client, service_number="  4521987 ")
    assert rec["service_number"] == "4521987"
    dup = client.post("/api/records", json={"plate": "06 AB 1234", "service_number": "4521987"})
    assert dup.status_code == 409 and "hizmet numarası" in dup.json()["detail"]["message"]
    assert dup.json()["detail"]["record_id"] == rec["id"]
    assert client.post("/api/records?force=true", json={"plate": "06 AB 1234", "service_number": "4521987"}).status_code == 201

    assert client.patch(f"/api/records/{rec['id']}", json={"service_number": "999"}).json()["service_number"] == "999"
    client.patch(f"/api/records/{rec['id']}", json={"service_number": "4521987"})
    _photos(client, rec["id"])
    assert client.post(f"/api/records/{rec['id']}/send").status_code == 200

    msg, _ = mail.sent[0]
    assert msg["Subject"].endswith("Hizmet No: 4521987")
    assert "Hizmet No   : 4521987" in msg.get_body().get_content()
    ws = load_workbook(get_settings().master_excel_path).active
    row = [c.value for c in ws[2]]
    assert row[1:7] == ["INSA1", "34 ABC 123", "Kadıköy", "Pendik", 14.5, "Gönderildi"]   # ilk 7 sütun yerinde
    assert ws.cell(1, 9).value == "Hizmet No" and row[8] == "4521987"


def test_mail_without_service_number_is_unchanged(client, mail):
    _company(client)
    rec = _record(client)
    _photos(client, rec["id"])
    client.post(f"/api/records/{rec['id']}/send")
    msg, _ = mail.sent[0]
    assert "Hizmet No" not in msg["Subject"] and "Hizmet No" not in msg.get_body().get_content()


def test_webhook_default_company_service_number_and_job_dedupe(client, monkeypatch):
    calls = _fake_route(monkeypatch, 17.4)
    monkeypatch.setenv("WEBHOOK_SECRET", "s"); get_settings.cache_clear()
    c = _company(client, code="INSA1")
    client.patch(f"/api/companies/{c['id']}", json={"is_default": True})
    h = {"X-Webhook-Secret": "s"}
    sms = {"text": "Hizmet No: 777123\nPlaka: 34 ABC 123\nAlındığı Yer: Kadıköy\nGidilen Yer: Pendik"}
    r = client.post("/api/webhook/sms", json=sms, headers=h)
    assert r.status_code == 201
    rec = r.json()["record"]
    assert (rec["company_code"], rec["service_number"]) == ("INSA1", "777123")   # varsayılan şirket + hizmet no
    got = _get(client, rec["id"])
    assert got["km"] == 17.4 and got["km_source"] == "auto" and len(calls) == 1  # arka planda hesaplandı

    # aynı iş, farklı metin: yeni kayıt açılmaz
    again = client.post("/api/webhook/sms", json={"text": "HATIRLATMA Hizmet No: 777123 Plaka: 34 ABC 123"}, headers=h)
    assert again.status_code == 200 and again.json()["created"] is False and again.json()["record"]["id"] == rec["id"]


# ------------------------------------------------------------------ otomatik KM
def test_create_without_km_fills_it_in_background(client, monkeypatch):
    calls = _fake_route(monkeypatch, 12.3)
    rec = client.post("/api/records", json={"plate": "34 ABC 123", "pickup_location": "Kadıköy", "dropoff_location": "Pendik"}).json()
    got = _get(client, rec["id"])
    assert got["km"] == 12.3 and got["km_source"] == "auto" and calls == [("Kadıköy", "Pendik")]


def test_manual_km_is_never_overwritten(client, monkeypatch):
    calls = _fake_route(monkeypatch, 99.0)
    rec = _record(client, km=5)                                          # elle girilmiş
    assert rec["km_source"] == "manual"
    client.patch(f"/api/records/{rec['id']}", json={"pickup_location": "Üsküdar", "dropoff_location": "Gebze"})
    got = _get(client, rec["id"])
    assert got["km"] == 5 and got["km_source"] == "manual" and calls == []   # hesap bile yapılmadı


def test_auto_km_is_recomputed_when_addresses_change(client, monkeypatch):
    calls = _fake_route(monkeypatch, 10.0, 25.5)
    rec = client.post("/api/records", json={"plate": "34 ABC 123", "pickup_location": "A", "dropoff_location": "B"}).json()
    assert _get(client, rec["id"])["km"] == 10.0
    client.patch(f"/api/records/{rec['id']}", json={"dropoff_location": "C"})
    got = _get(client, rec["id"])
    assert got["km"] == 25.5 and got["km_source"] == "auto" and len(calls) == 2
    client.patch(f"/api/records/{rec['id']}", json={"pickup_location": None})   # adres silindi -> eski otomatik KM geçersiz
    got = _get(client, rec["id"])
    assert got["km"] is None and got["km_source"] is None


def test_user_typed_km_beats_background_and_km_auto_flag(client, monkeypatch):
    _fake_route(monkeypatch, 40.0)
    rec = client.post("/api/records", json={"plate": "34 ABC 123", "pickup_location": "A", "dropoff_location": "B"}).json()
    assert _get(client, rec["id"])["km_source"] == "auto"
    r = client.patch(f"/api/records/{rec['id']}", json={"km": 33})              # kullanıcı yazdı
    assert (r.json()["km"], r.json()["km_source"]) == (33, "manual")
    client.patch(f"/api/records/{rec['id']}", json={"dropoff_location": "Z"})
    assert _get(client, rec["id"])["km"] == 33                                  # artık dokunulmaz
    r = client.patch(f"/api/records/{rec['id']}", json={"km": 41.5, "km_auto": True})  # arayüz tahminini gönderdi
    assert (r.json()["km"], r.json()["km_source"]) == (41.5, "auto")
    r = client.post("/api/records?force=true", json={"plate": "06 AB 1234", "km": 8, "km_auto": True})
    assert r.json()["km_source"] == "auto"


def test_geo_failures_never_break_record_creation(client, monkeypatch):
    for outcome in (None, RuntimeError("beklenmeyen")):
        _fake_route(monkeypatch, outcome)
        r = client.post("/api/records?force=true", json={"plate": "34 ABC 123", "pickup_location": "A", "dropoff_location": "B"})
        assert r.status_code == 201
        got = _get(client, r.json()["id"])
        assert got["km"] is None and got["km_source"] is None                    # boş, elle girilebilir
        assert client.patch(f"/api/records/{got['id']}", json={"km": 7}).json()["km"] == 7


def test_recalculate_endpoint(client, monkeypatch, mail):
    _company(client)
    rec = _record(client, km=5)
    _fake_route(monkeypatch, 21.7)
    r = client.post(f"/api/records/{rec['id']}/recalculate-km")
    assert r.status_code == 200 and (r.json()["km"], r.json()["km_source"]) == (21.7, "auto")

    _fake_route(monkeypatch, None)
    r = client.post(f"/api/records/{rec['id']}/recalculate-km")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "km_unavailable"
    assert _get(client, rec["id"])["km"] == 21.7                                # başarısızlıkta değer korunur

    noaddr = client.post("/api/records?force=true", json={"plate": "06 AB 1234"}).json()
    assert client.post(f"/api/records/{noaddr['id']}/recalculate-km").json()["detail"]["code"] == "addresses_required"

    _photos(client, rec["id"])
    client.post(f"/api/records/{rec['id']}/send")
    assert client.post(f"/api/records/{rec['id']}/recalculate-km").status_code == 409   # kilitli


def test_geo_route_endpoint(client, monkeypatch):
    _fake_route(monkeypatch, 12.3)
    assert client.post("/api/geo/route", json={"pickup": "A", "dropoff": "B"}).json() == {"km": 12.3, "message": None}
    monkeypatch.undo()
    r = client.post("/api/geo/route", json={"pickup": "A", "dropoff": "B"})       # GEO_ENABLED=false
    assert r.status_code == 200 and r.json()["km"] is None and "kapalı" in r.json()["message"]


# ------------------------------------------------------------------ geçiş (migration) ve eski Excel
def test_migration_adds_columns_and_keeps_data(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.database import migrate

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE tow_records (id INTEGER PRIMARY KEY, plate VARCHAR(20), km FLOAT)"))
        c.execute(text("CREATE TABLE insurance_companies (id INTEGER PRIMARY KEY, code VARCHAR(40), is_active BOOLEAN)"))
        c.execute(text("INSERT INTO tow_records (plate, km) VALUES ('34 ABC 123', 9.5)"))
        c.execute(text("INSERT INTO insurance_companies (code, is_active) VALUES ('INSA1', 1)"))
    added = migrate(eng)
    assert sorted(added) == ["insurance_companies.is_default", "tow_records.km_source", "tow_records.service_number"]
    cols = {c["name"] for c in inspect(eng).get_columns("tow_records")}
    assert {"service_number", "km_source"} <= cols
    with eng.connect() as c:
        assert c.execute(text("SELECT plate, km, service_number, km_source FROM tow_records")).one() == ("34 ABC 123", 9.5, None, None)
        assert c.execute(text("SELECT is_default FROM insurance_companies")).scalar() == 0
    assert migrate(eng) == []                                                  # tekrar çalıştırmak zararsız


def test_legacy_excel_gets_service_column_without_moving_others(tmp_path):
    from openpyxl import Workbook

    from app.services.excel_service import ExcelRow, upsert_row

    p = tmp_path / "eski.xlsx"
    wb = Workbook(); ws = wb.active; ws.title = "Çekici Kayıtları"
    ws.append(["Tarih", "Şirket Kodu", "Araç Plakası", "Alış Yeri", "Varış Yeri", "Yapılan KM", "Mail Gönderim Durumu", "Kayıt No"])
    ws.append([None, "OLD", "01 A 123", "x", "y", 1, "Gönderildi", 1])
    wb.save(p)
    from datetime import date
    upsert_row(ExcelRow(2, date(2026, 12, 14), "INSA1", "34 ABC 123", "A", "B", 3.0, "Gönderilmedi", service_number="55"), p)
    ws = load_workbook(p).active
    assert [c.value for c in ws[1]][:9] == ["Tarih", "Şirket Kodu", "Araç Plakası", "Alış Yeri", "Varış Yeri",
                                            "Yapılan KM", "Mail Gönderim Durumu", "Kayıt No", "Hizmet No"]
    assert ws.cell(2, 2).value == "OLD" and ws.cell(3, 9).value == "55" and ws.cell(3, 8).value == 2


def test_legacy_km_without_source_is_treated_as_manual(client, monkeypatch):
    """Eski kayıtlar (km dolu, km_source boş) adres değişince otomatik hesapla ezilmez."""
    calls = _fake_route(monkeypatch, 77.0)
    rec = _record(client, km=5)
    with SessionLocal() as db:
        r = db.get(TowRecord, rec["id"])
        r.km_source = None
        db.commit()
    client.patch(f"/api/records/{rec['id']}", json={"dropoff_location": "Başka Yer"})
    got = _get(client, rec["id"])
    assert got["km"] == 5 and calls == []
