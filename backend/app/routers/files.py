"""Fotoğraf görüntüleme ve master Excel indirme/yeniden üretme."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import api_error, require_access, require_access_or_query
from app.models import RecordPhoto, RecordStatus, TowRecord
from app.services import excel_service, photo_service

router = APIRouter(tags=["files"])


@router.get("/api/photos/{photo_id}", dependencies=[Depends(require_access_or_query)])
def get_photo(photo_id: int, db: Session = Depends(get_db)):
    photo = db.get(RecordPhoto, photo_id)
    if not photo:
        raise api_error(404, "not_found", "Fotoğraf bulunamadı.")
    path = photo_service.abs_path(photo.file_path)
    if not path.exists():
        raise api_error(404, "missing_file", "Fotoğraf dosyası diskte bulunamadı.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/api/excel/download", dependencies=[Depends(require_access_or_query)])
def download_excel():
    """Güncel master_dispatch.xlsx dosyasını tek tuşla indirir."""
    path = excel_service.ensure_master_exists()
    return FileResponse(
        path, filename=path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/api/excel/rebuild", dependencies=[Depends(require_access)])
def rebuild_excel(db: Session = Depends(get_db)):
    """Excel'i veritabanından yeniden üretir (bozulma / elle silinme durumunda). Eski dosya yedeklenir."""
    recs = list(
        db.scalars(
            select(TowRecord).where(TowRecord.status.in_([RecordStatus.MAIL_SENT, RecordStatus.MAIL_FAILED]))
        ).unique().all()
    )
    try:
        excel_service.rebuild_master([excel_service.ExcelRow.from_record(r) for r in recs])
    except excel_service.ExcelWriteError as exc:
        raise api_error(500, "excel_error", str(exc))
    for r in recs:
        r.excel_synced = True
    db.commit()
    return {"rows": len(recs), "message": f"Excel {len(recs)} kayıttan yeniden oluşturuldu."}
