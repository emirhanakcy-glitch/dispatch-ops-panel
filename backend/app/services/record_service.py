"""İş mantığı: kayıt oluşturma, şirket bağlama, atomik gönderim kilidi, mail + Excel."""
from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import InsuranceCompany, RecordStatus, TowRecord
from app.services import excel_service, geo_service, mail_service, photo_service
from app.services.excel_service import ExcelRow
from app.services.plate import compact, format_plate_lenient
from app.timeutil import today_local, utcnow

logger = logging.getLogger(__name__)


class RecordLocked(Exception):
    """Kayıt gönderilmiş/gönderiliyor: değiştirilemez, tekrar gönderilemez."""


class NotSendable(Exception):
    def __init__(self, missing: list[str]):
        super().__init__(", ".join(missing))
        self.missing = missing


class MailFailed(Exception):
    def __init__(self, record: TowRecord, message: str):
        super().__init__(message)
        self.record = record
        self.message = message


# --------------------------------------------------------------------------- #
# Şirket bağlama
# --------------------------------------------------------------------------- #
def company_map(db: Session) -> dict[str, InsuranceCompany]:
    rows = db.scalars(select(InsuranceCompany).where(InsuranceCompany.is_active.is_(True))).all()
    return {c.code: c for c in rows}


def link_company(rec: TowRecord, by_code: dict[str, InsuranceCompany]) -> bool:
    """Kaydın şirket kodunu güncel (aktif) şirket tanımına bağlar. Değişiklik olduysa True."""
    comp = by_code.get(rec.company_code or "")
    if (rec.company.id if rec.company else None) != (comp.id if comp else None):
        rec.company = comp
        return True
    return False


def link_companies(db: Session, recs: list[TowRecord]) -> None:
    by_code = company_map(db)
    if any([link_company(r, by_code) for r in recs]):
        db.commit()


# --------------------------------------------------------------------------- #
# Kayıt oluşturma / düzenleme
# --------------------------------------------------------------------------- #
def sms_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.lower().split()).encode()).hexdigest()


def find_duplicate(db: Session, plate: str | None, day: date) -> TowRecord | None:
    plate = format_plate_lenient(plate)
    if not plate:
        return None
    return db.scalars(
        select(TowRecord).where(TowRecord.plate == plate, TowRecord.record_date == day)
    ).first()


def find_duplicate_service(db: Session, service_number: str | None, day: date) -> TowRecord | None:
    """Aynı hizmet numarası aynı gün tekrar gelirse aynı iş sayılır."""
    sn = " ".join((service_number or "").split())
    if not sn:
        return None
    return db.scalars(
        select(TowRecord).where(TowRecord.service_number == sn, TowRecord.record_date == day)
    ).first()


def default_company_code(db: Session) -> str | None:
    """Ayarlardan seçilen varsayılan (aktif) şirketin kodu."""
    return db.scalar(
        select(InsuranceCompany.code).where(
            InsuranceCompany.is_default.is_(True), InsuranceCompany.is_active.is_(True)
        )
    )


def create_record(
    db: Session, *, company_code=None, service_number=None, plate=None, pickup_location=None,
    dropoff_location=None, km=None, km_source=None, raw_sms=None, source="web",
    hashed: str | None = None,
) -> TowRecord:
    # SMS'te / formda şirket kodu yoksa ayarlardaki varsayılan şirket yazılır
    company_code = (company_code or "").strip() or default_company_code(db)
    rec = TowRecord(
        company_code=company_code, service_number=service_number, plate=plate,
        pickup_location=pickup_location, dropoff_location=dropoff_location, km=km,
        km_source=km_source if km is not None else None, raw_sms=raw_sms, source=source,
        sms_hash=hashed, record_date=today_local(),
    )
    link_company(rec, company_map(db))
    db.add(rec)
    db.commit()
    return rec


async def auto_fill_km_job(record_id: int) -> None:
    """Arka plan: KM boşsa (veya daha önce otomatikse) adreslerden hesaplayıp yazar.

    Elle girilmiş KM'ye ve kilitli kayıtlara dokunmaz. Hesaplama sürerken kullanıcı KM girerse
    ya da adres değiştirirse sonuç atılır. Hiçbir durumda istisna fırlatmaz.
    """
    try:
        with SessionLocal() as db:
            rec = db.get(TowRecord, record_id)
            if not rec or rec.is_locked or not (rec.pickup_location and rec.dropoff_location):
                return
            if rec.km is not None and rec.km_source != "auto":
                return
            pickup, dropoff = rec.pickup_location, rec.dropoff_location
            result = await geo_service.compute_route_km(db, pickup, dropoff)
            if result.km is None:
                logger.info("Kayıt %s için KM hesaplanamadı: %s", record_id, result.reason)
                return
            db.refresh(rec)
            if (
                rec.is_locked
                or (rec.km is not None and rec.km_source != "auto")
                or (rec.pickup_location, rec.dropoff_location) != (pickup, dropoff)
            ):
                return
            rec.km, rec.km_source = result.km, "auto"
            db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("Otomatik KM işi başarısız (kayıt %s)", record_id)


def ensure_editable(rec: TowRecord) -> None:
    if rec.is_locked:
        raise RecordLocked(
            "Bu kayıt için mail gönderildi (veya gönderiliyor); artık değiştirilemez."
        )


# --------------------------------------------------------------------------- #
# Atomik gönderim kilidi
# --------------------------------------------------------------------------- #
def acquire_send_lock(db: Session, record_id: int) -> RecordStatus | None:
    """pending/mail_failed -> sending geçişini TEK SQL UPDATE ile yapar.

    Aynı anda iki istek gelirse yalnızca biri rowcount=1 alır; diğeri None döner.
    Dönen değer: kilit alınmadan önceki durum (gerekirse geri almak için).
    """
    current = db.scalar(select(TowRecord.status).where(TowRecord.id == record_id))
    if current not in (RecordStatus.PENDING, RecordStatus.MAIL_FAILED):
        return None
    res = db.execute(
        update(TowRecord)
        .where(TowRecord.id == record_id, TowRecord.status == current)
        .values(status=RecordStatus.SENDING, mail_error=None, updated_at=utcnow())
    )
    db.commit()
    return current if res.rowcount == 1 else None


def recover_stuck_sending(db: Session, older_than_minutes: int) -> int:
    """Sunucu gönderim ortasında kapandıysa kayıt 'Gönderiliyor'da kalır; hataya çevir."""
    cutoff = utcnow() - timedelta(minutes=older_than_minutes)
    res = db.execute(
        update(TowRecord)
        .where(TowRecord.status == RecordStatus.SENDING, TowRecord.updated_at < cutoff)
        .values(
            status=RecordStatus.MAIL_FAILED,
            mail_error="Gönderim yarıda kaldı. Mail gitmiş olabilir; tekrar göndermeden önce sigorta ile teyit edin.",
        )
    )
    db.commit()
    return res.rowcount or 0


# --------------------------------------------------------------------------- #
# Excel eşitleme
# --------------------------------------------------------------------------- #
async def sync_excel(db: Session, rec: TowRecord) -> str | None:
    """Başarılıysa None, değilse Türkçe hata mesajı döner (kayıt durumunu bozmaz)."""
    row = ExcelRow.from_record(rec)
    try:
        await excel_service.upsert_row_async(row)
        rec.excel_synced = True
        db.commit()
        return None
    except Exception as exc:
        logger.exception("Excel güncellenemedi (kayıt %s)", rec.id)
        rec.excel_synced = False
        db.commit()
        return str(exc) if isinstance(exc, excel_service.ExcelWriteError) else f"Excel güncellenemedi: {exc}"


# --------------------------------------------------------------------------- #
# Tek tıkla: mail gönder + Excel güncelle
# --------------------------------------------------------------------------- #
async def send_record(db: Session, record_id: int) -> tuple[TowRecord, str | None]:
    """Döner: (kayıt, excel_hatası|None). Hatalar: RecordLocked, NotSendable, MailFailed."""
    prev = acquire_send_lock(db, record_id)
    rec = db.get(TowRecord, record_id)
    if prev is None:
        if rec:
            db.refresh(rec)
        raise RecordLocked(
            "Bu kayda mail zaten gönderilmiş veya şu anda gönderiliyor. İkinci kez gönderilemez."
        )
    db.refresh(rec)
    link_company(rec, company_map(db))

    missing = rec.missing_requirements()
    if missing:
        rec.status = prev  # kilidi geri bırak
        db.commit()
        raise NotSendable(missing)

    recipients = list(rec.company.recipients)
    try:
        attachments = await asyncio.to_thread(
            photo_service.read_attachments, photo_service.attachment_sources(rec)
        )
        await mail_service.send_record_mail(rec, recipients, attachments)
    except Exception as exc:
        msg = mail_service.describe_mail_error(exc)
        logger.warning("Mail gönderilemedi (kayıt %s): %s", rec.id, exc)
        rec.status = RecordStatus.MAIL_FAILED
        rec.mail_error = msg
        rec.mail_to = None
        db.commit()
        await sync_excel(db, rec)  # Excel'de "Hata - gönderilemedi" olarak görünsün
        raise MailFailed(rec, msg) from exc

    # Mail GİTTİ: önce kilidi kalıcılaştır (tekrar gönderilemesin), sonra Excel.
    rec.status = RecordStatus.MAIL_SENT
    rec.mail_sent_at = utcnow()
    rec.mail_to = ", ".join(recipients)
    rec.mail_error = None
    db.commit()
    excel_error = await sync_excel(db, rec)
    return rec, excel_error


def counts(recs: list[TowRecord]) -> dict[str, int]:
    return {
        "total": len(recs),
        "pending": sum(r.status == RecordStatus.PENDING for r in recs),
        "ready": sum(r.can_send for r in recs),
        "sent": sum(r.status == RecordStatus.MAIL_SENT for r in recs),
        "failed": sum(r.status == RecordStatus.MAIL_FAILED for r in recs),
        "sending": sum(r.status == RecordStatus.SENDING for r in recs),
    }


__all__ = [
    "RecordLocked", "NotSendable", "MailFailed", "company_map", "link_company",
    "link_companies", "sms_hash", "find_duplicate", "find_duplicate_service", "default_company_code",
    "auto_fill_km_job", "create_record", "ensure_editable",
    "acquire_send_lock", "recover_stuck_sending", "sync_excel", "send_record", "counts",
    "compact",
]
