"""Fotoğraf depolama: sıkıştır -> diske yaz -> DB'ye işle (hata olursa dosyaları temizle)."""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import REQUIRED_PHOTOS, RecordPhoto, TowRecord
from app.services.image_service import ImageError, ProcessedImage, process_image
from app.services.mail_service import Attachment, attachment_name
from app.services.plate import compact


class PhotoLimit(ValueError):
    pass


def abs_path(file_path: str) -> Path:
    root = get_settings().upload_dir.resolve()
    p = (root / file_path).resolve()
    if root not in p.parents:  # path traversal koruması
        raise ValueError("Geçersiz dosya yolu.")
    return p


def _rel_path(rec: TowRecord, position: int) -> str:
    slug = compact(rec.plate or "") or "PLAKASIZ"
    return f"{rec.id}/{slug}_{position}_{uuid.uuid4().hex[:8]}.jpg"


async def _process(raw: bytes) -> ProcessedImage:
    s = get_settings()
    return await asyncio.to_thread(
        process_image, raw,
        max_edge=s.photo_max_edge_px, quality=s.photo_jpeg_quality,
        max_bytes=s.photo_max_bytes, keep_exif=s.photo_keep_exif,
    )


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _unlink(*paths: Path) -> None:
    for p in paths:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


async def add_photos(
    db: Session, rec: TowRecord, raws: list[tuple[bytes, str | None]]
) -> list[RecordPhoto]:
    """Boş yuvalara sırayla ekler. En fazla 4 fotoğraf."""
    used = {p.position for p in rec.photos}
    free = [i for i in range(1, REQUIRED_PHOTOS + 1) if i not in used]
    if len(raws) > len(free):
        raise PhotoLimit(
            f"En fazla {REQUIRED_PHOTOS} fotoğraf yüklenebilir; {len(free)} boş yer var, {len(raws)} dosya seçildi."
        )
    processed = await asyncio.gather(*[_process(raw) for raw, _ in raws])  # hata olursa hiçbiri yazılmaz
    written: list[Path] = []
    created: list[RecordPhoto] = []
    try:
        for pos, (raw_name, proc) in zip(free, zip([n for _, n in raws], processed)):
            rel = _rel_path(rec, pos)
            path = abs_path(rel)
            await asyncio.to_thread(_write, path, proc.data)
            written.append(path)
            photo = RecordPhoto(
                position=pos, file_path=rel, original_name=(raw_name or "")[:255] or None,
                size_bytes=len(proc.data), width=proc.width, height=proc.height,
            )
            rec.photos.append(photo)
            created.append(photo)
        db.commit()
    except Exception:
        db.rollback()
        _unlink(*written)
        raise
    return created


async def put_photo(
    db: Session, rec: TowRecord, position: int, raw: bytes, original_name: str | None
) -> RecordPhoto:
    """Belirli yuvaya yükler; doluysa değiştirir."""
    if not 1 <= position <= REQUIRED_PHOTOS:
        raise PhotoLimit(f"Fotoğraf sırası 1-{REQUIRED_PHOTOS} arasında olmalı.")
    proc = await _process(raw)
    rel = _rel_path(rec, position)
    path = abs_path(rel)
    await asyncio.to_thread(_write, path, proc.data)
    existing = next((p for p in rec.photos if p.position == position), None)
    old_path = abs_path(existing.file_path) if existing else None
    try:
        if existing:
            existing.file_path = rel
            existing.original_name = (original_name or "")[:255] or None
            existing.size_bytes, existing.width, existing.height = len(proc.data), proc.width, proc.height
            photo = existing
        else:
            photo = RecordPhoto(
                position=position, file_path=rel, original_name=(original_name or "")[:255] or None,
                size_bytes=len(proc.data), width=proc.width, height=proc.height,
            )
            rec.photos.append(photo)
        db.commit()
    except Exception:
        db.rollback()
        _unlink(path)
        raise
    if old_path:
        _unlink(old_path)
    return photo


def delete_photo(db: Session, rec: TowRecord, position: int) -> bool:
    photo = next((p for p in rec.photos if p.position == position), None)
    if not photo:
        return False
    path = abs_path(photo.file_path)
    rec.photos.remove(photo)
    db.commit()
    _unlink(path)
    return True


def delete_record_files(rec: TowRecord) -> None:
    for p in rec.photos:
        _unlink(abs_path(p.file_path))
    try:
        abs_path(str(rec.id)).rmdir()
    except OSError:
        pass


def attachment_sources(rec: TowRecord) -> list[tuple[str, Path]]:
    """(mail eki adı, dosya yolu) – ORM'e dokunmayan düz veri; iş parçacığında okunabilir."""
    return [(attachment_name(rec.plate, p.position), abs_path(p.file_path)) for p in rec.photos]


def read_attachments(sources: list[tuple[str, Path]]) -> list[Attachment]:
    return [Attachment(name, path.read_bytes()) for name, path in sources]


__all__ = [
    "ImageError", "PhotoLimit", "add_photos", "put_photo", "delete_photo",
    "delete_record_files", "attachment_sources", "read_attachments", "abs_path",
]
