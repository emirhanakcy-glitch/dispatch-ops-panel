from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import api_error, require_access
from app.models import RecordStatus, TowRecord
from app.schemas import (
    AttachmentInfo, Counts, MailPreview, RecordCreate, RecordListOut, RecordOut,
    RecordUpdate, SendResult, record_to_out,
)
from app.services import excel_service, geo_service, mail_service, photo_service, record_service
from app.services.image_service import ImageError
from app.services.plate import format_plate_lenient
from app.timeutil import today_local

router = APIRouter(prefix="/api/records", tags=["records"], dependencies=[Depends(require_access)])


# --------------------------------------------------------------------------- #
def _get(db: Session, record_id: int) -> TowRecord:
    rec = db.get(TowRecord, record_id)
    if not rec:
        raise api_error(404, "not_found", "Kayıt bulunamadı.")
    record_service.link_companies(db, [rec])
    return rec


def _editable(db: Session, record_id: int) -> TowRecord:
    rec = _get(db, record_id)
    try:
        record_service.ensure_editable(rec)
    except record_service.RecordLocked as exc:
        raise api_error(409, "locked", str(exc))
    return rec


async def _read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise api_error(413, "too_large", f"Dosya {get_settings().max_upload_mb} MB'tan büyük.")
    if not data:
        raise api_error(400, "empty_file", "Boş dosya yüklenemez.")
    return data


# --------------------------------------------------------------------------- #
@router.get("", response_model=RecordListOut)
def list_records(day: date | None = Query(default=None, alias="date"), db: Session = Depends(get_db)):
    """Gün içi takip listesi (varsayılan: bugün)."""
    day = day or today_local()
    recs = list(
        db.scalars(
            select(TowRecord).where(TowRecord.record_date == day).order_by(TowRecord.id.desc())
        ).unique().all()
    )
    record_service.link_companies(db, recs)
    return RecordListOut(
        date=day, counts=Counts(**record_service.counts(recs)), items=[record_to_out(r) for r in recs]
    )


@router.post("", response_model=RecordOut, status_code=201)
def create_record(
    payload: RecordCreate, background: BackgroundTasks, force: bool = False,
    db: Session = Depends(get_db),
):
    plate = format_plate_lenient(payload.plate)
    if not plate:
        raise api_error(422, "plate_required", "Araç plakası gerekli.")
    service_number = " ".join((payload.service_number or "").split()) or None
    if not force:
        dup = record_service.find_duplicate(db, plate, today_local())
        if dup:
            raise api_error(
                409, "duplicate",
                f"{plate} plakası için bugün zaten bir kayıt var ({dup.status_label}).",
                record_id=dup.id,
            )
        dup = record_service.find_duplicate_service(db, service_number, today_local())
        if dup:
            raise api_error(
                409, "duplicate",
                f"{service_number} hizmet numarası için bugün zaten bir kayıt var "
                f"({dup.plate or 'plakasız'}, {dup.status_label}).",
                record_id=dup.id,
            )
    km_source = None if payload.km is None else ("auto" if payload.km_auto else "manual")
    rec = record_service.create_record(
        db, company_code=payload.company_code, service_number=service_number, plate=plate,
        pickup_location=payload.pickup_location, dropoff_location=payload.dropoff_location,
        km=payload.km, km_source=km_source, raw_sms=payload.raw_sms, source="web",
    )
    if rec.km is None and rec.pickup_location and rec.dropoff_location:
        background.add_task(record_service.auto_fill_km_job, rec.id)  # cevabı bekletmez
    return record_to_out(rec)


@router.get("/{record_id}", response_model=RecordOut)
def get_record(record_id: int, db: Session = Depends(get_db)):
    return record_to_out(_get(db, record_id))


@router.patch("/{record_id}", response_model=RecordOut)
def update_record(
    record_id: int, payload: RecordUpdate, background: BackgroundTasks, db: Session = Depends(get_db)
):
    rec = _editable(db, record_id)
    data = payload.model_dump(exclude_unset=True)
    km_auto = bool(data.pop("km_auto", False))
    if "plate" in data and not format_plate_lenient(data["plate"]):
        raise api_error(422, "plate_required", "Araç plakası boş bırakılamaz.")
    old_addr = (rec.pickup_location, rec.dropoff_location)
    for k, v in data.items():
        setattr(rec, k, v)
    if "km" in data:  # KM kaynağı: elle yazıldıysa bir daha otomatik hesap üzerine yazmaz
        rec.km_source = None if rec.km is None else ("auto" if km_auto else "manual")
    addr_changed = (rec.pickup_location, rec.dropoff_location) != old_addr
    have_addr = bool(rec.pickup_location and rec.dropoff_location)
    if addr_changed and "km" not in data and rec.km_source == "auto" and not have_addr:
        rec.km, rec.km_source = None, None  # adres silindi: eski otomatik KM geçersiz
    record_service.link_company(rec, record_service.company_map(db))
    db.commit()
    if addr_changed and "km" not in data and have_addr and (rec.km is None or rec.km_source == "auto"):
        background.add_task(record_service.auto_fill_km_job, rec.id)
    return record_to_out(rec)


@router.post("/{record_id}/recalculate-km", response_model=RecordOut)
async def recalculate_km(record_id: int, db: Session = Depends(get_db)):
    """'KM'yi yeniden hesapla' düğmesi: adreslerden sürüş mesafesini hesaplar (elle girileni de değiştirir)."""
    rec = _editable(db, record_id)
    if not (rec.pickup_location and rec.dropoff_location):
        raise api_error(422, "addresses_required", "KM hesaplamak için alış ve varış adresi gerekli.")
    result = await geo_service.compute_route_km(db, rec.pickup_location, rec.dropoff_location)
    if result.km is None:
        raise api_error(422, "km_unavailable", result.reason or "KM hesaplanamadı.")
    rec.km, rec.km_source = result.km, "auto"
    db.commit()
    return record_to_out(rec)


@router.delete("/{record_id}", status_code=204)
async def delete_record(record_id: int, db: Session = Depends(get_db)):
    rec = _editable(db, record_id)
    had_excel_row = rec.excel_synced
    rid = rec.id
    photo_service.delete_record_files(rec)
    db.delete(rec)
    db.commit()
    if had_excel_row:  # mail hatasıyla Excel'e "Hata" satırı yazılmış olabilir
        try:
            await excel_service.delete_row_async(rid)
        except excel_service.ExcelWriteError:
            pass


# --------------------------------------------------------------------------- #
# Fotoğraflar
# --------------------------------------------------------------------------- #
@router.post("/{record_id}/photos", response_model=RecordOut, status_code=201)
async def upload_photos(
    record_id: int, files: list[UploadFile] = File(...), db: Session = Depends(get_db)
):
    """Galeriden seçilen 1-4 fotoğrafı boş yuvalara sırayla ekler."""
    rec = _editable(db, record_id)
    raws = [(await _read_upload(f), f.filename) for f in files]
    try:
        await photo_service.add_photos(db, rec, raws)
    except photo_service.PhotoLimit as exc:
        raise api_error(400, "photo_limit", str(exc))
    except ImageError as exc:
        raise api_error(400, "bad_image", str(exc))
    return record_to_out(rec)


@router.put("/{record_id}/photos/{position}", response_model=RecordOut)
async def put_photo(
    record_id: int, position: int, file: UploadFile = File(...), db: Session = Depends(get_db)
):
    """Belirli yuvaya (1-4) fotoğraf yükler; doluysa değiştirir."""
    rec = _editable(db, record_id)
    raw = await _read_upload(file)
    try:
        await photo_service.put_photo(db, rec, position, raw, file.filename)
    except photo_service.PhotoLimit as exc:
        raise api_error(400, "photo_limit", str(exc))
    except ImageError as exc:
        raise api_error(400, "bad_image", str(exc))
    return record_to_out(rec)


@router.delete("/{record_id}/photos/{position}", response_model=RecordOut)
def delete_photo(record_id: int, position: int, db: Session = Depends(get_db)):
    rec = _editable(db, record_id)
    if not photo_service.delete_photo(db, rec, position):
        raise api_error(404, "not_found", "Bu sırada fotoğraf yok.")
    return record_to_out(rec)


# --------------------------------------------------------------------------- #
# Mail önizleme / gönderim / Excel
# --------------------------------------------------------------------------- #
@router.get("/{record_id}/mail-preview", response_model=MailPreview)
def mail_preview(record_id: int, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    missing = rec.missing_requirements()
    ready_basics = bool(rec.plate and rec.company_code)
    return MailPreview(
        to=list(rec.company.recipients) if rec.company else [],
        subject=mail_service.build_subject(rec) if ready_basics else None,
        body=mail_service.build_body(rec, rec.photo_count) if ready_basics else None,
        attachments=[
            AttachmentInfo(filename=mail_service.attachment_name(rec.plate, p.position), size_bytes=p.size_bytes)
            for p in rec.photos
        ],
        missing=missing,
        can_send=rec.can_send,
    )


@router.post("/{record_id}/send", response_model=SendResult)
async def send(record_id: int, db: Session = Depends(get_db)):
    """'Onayla ve Gönder': sigortaya mail + master Excel güncellemesi."""
    if not db.get(TowRecord, record_id):
        raise api_error(404, "not_found", "Kayıt bulunamadı.")
    try:
        rec, excel_error = await record_service.send_record(db, record_id)
    except record_service.RecordLocked as exc:
        raise api_error(409, "locked", str(exc))
    except record_service.NotSendable as exc:
        raise api_error(422, "not_ready", "Gönderim için eksikler var: " + ", ".join(exc.missing), missing=exc.missing)
    except record_service.MailFailed as exc:
        raise api_error(
            502, "mail_failed", f"Mail gönderilemedi: {exc.message}",
            record=jsonable_encoder(record_to_out(exc.record)),
        )
    msg = "Mail gönderildi ve Excel güncellendi."
    if excel_error:
        msg = "Mail gönderildi ancak Excel güncellenemedi: " + excel_error
    return SendResult(
        record=record_to_out(rec), excel_synced=excel_error is None, excel_error=excel_error, message=msg
    )


@router.post("/{record_id}/sync-excel", response_model=SendResult)
async def resync_excel(record_id: int, db: Session = Depends(get_db)):
    """Mail gitti ama Excel yazılamadıysa (ör. dosya açıktı) Excel'i tekrar dener."""
    rec = _get(db, record_id)
    if rec.status not in (RecordStatus.MAIL_SENT, RecordStatus.MAIL_FAILED):
        raise api_error(409, "not_sent", "Excel'e yalnızca gönderim denenmiş kayıtlar yazılır.")
    err = await record_service.sync_excel(db, rec)
    return SendResult(
        record=record_to_out(rec), excel_synced=err is None, excel_error=err,
        message="Excel güncellendi." if err is None else f"Excel güncellenemedi: {err}",
    )
