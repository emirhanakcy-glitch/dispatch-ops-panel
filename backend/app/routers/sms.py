"""SMS ayrıştırma ve telefondan otomatik SMS yönlendirme (webhook)."""
from __future__ import annotations

import asyncio
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import api_error, require_access
from app.models import InsuranceCompany, TowRecord
from app.schemas import ParseRequest, record_to_out
from app.services import record_service
from app.services.sms_parser import ParsedSMS, parse_sms, parse_sms_fallback
from app.timeutil import today_local

router = APIRouter(tags=["sms"])


def _known(db: Session) -> list[InsuranceCompany]:
    return list(db.scalars(select(InsuranceCompany).where(InsuranceCompany.is_active.is_(True))).all())


@router.post("/api/sms/parse", response_model=ParsedSMS, dependencies=[Depends(require_access)])
async def parse_endpoint(payload: ParseRequest, db: Session = Depends(get_db)):
    """Yapıştırılan SMS'i ayrıştırır; kayıt OLUŞTURMAZ (form alanlarını doldurmak için)."""
    return await parse_sms(payload.text, _known(db))


_TEXT_KEYS = ("text", "message", "body", "content", "sms", "msg")


async def _extract_text(request: Request) -> str:
    """SMS yönlendirme uygulamaları JSON ya da form gönderebilir."""
    data: dict = {}
    ctype = request.headers.get("content-type", "")
    try:
        if "json" in ctype:
            parsed = await request.json()
            data = parsed if isinstance(parsed, dict) else {}
        else:
            data = dict(await request.form())
    except Exception:
        data = {}
    for k in _TEXT_KEYS:
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


@router.post("/api/webhook/sms")
async def sms_webhook(
    request: Request,
    background: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Telefon -> sunucu otomatik SMS yönlendirme. Başlık: X-Webhook-Secret.

    Kayıt, alanlar eksik olsa bile oluşturulur (SMS kaybolmasın); operatör sonra tamamlar.
    Aynı SMS tekrar gelirse (yönlendirme uygulaması yeniden dener) yeni kayıt açılmaz.
    """
    s = get_settings()
    if not s.webhook_secret:
        raise api_error(503, "webhook_disabled", "Webhook kapalı (WEBHOOK_SECRET tanımlı değil).")
    if not secrets.compare_digest((x_webhook_secret or "").encode(), s.webhook_secret.encode()):
        raise api_error(401, "unauthorized", "Webhook anahtarı geçersiz.")

    text = await _extract_text(request)
    if not text:
        raise api_error(400, "empty", "SMS metni bulunamadı (text/message/body alanı bekleniyor).")

    h = record_service.sms_hash(text)
    existing = db.scalars(
        select(TowRecord).where(TowRecord.sms_hash == h, TowRecord.record_date == today_local())
    ).first()
    if existing:
        return JSONResponse(
            jsonable_encoder({"created": False, "record": record_to_out(existing)}), status_code=200
        )

    known = _known(db)
    try:  # yönlendirme uygulamalarının zaman aşımına takılmamak için AI'ya süre sınırı
        parsed = await asyncio.wait_for(parse_sms(text, known), timeout=s.webhook_parse_timeout_seconds)
    except asyncio.TimeoutError:
        parsed = parse_sms_fallback(text, known)

    same_job = record_service.find_duplicate_service(db, parsed.service_number, today_local())
    if same_job:  # aynı hizmet numarası = aynı iş (sigorta SMS'i farklı metinle tekrar göndermiş olabilir)
        return JSONResponse(
            jsonable_encoder({"created": False, "record": record_to_out(same_job)}), status_code=200
        )

    rec = record_service.create_record(
        db, company_code=parsed.company_code, service_number=parsed.service_number,
        plate=parsed.plate, pickup_location=parsed.pickup_location,
        dropoff_location=parsed.dropoff_location, raw_sms=text, source="webhook", hashed=h,
    )
    if rec.pickup_location and rec.dropoff_location:
        background.add_task(record_service.auto_fill_km_job, rec.id)
    return JSONResponse(
        jsonable_encoder({"created": True, "record": record_to_out(rec), "parsed": parsed}),
        status_code=201,
    )
