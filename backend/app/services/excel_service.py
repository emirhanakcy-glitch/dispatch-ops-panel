"""master_dispatch.xlsx yönetimi: her çekici kaydını alt alta ekler / günceller.

Tasarım notları:
- Görünür 7 sütun: Tarih, Şirket Kodu, Araç Plakası, Alış Yeri, Varış Yeri, Yapılan KM,
  Mail Gönderim Durumu. 8. sütun (gizli) "Kayıt No" -> aynı kayıt tekrar yazılırsa
  (ör. mail hatası sonrası yeniden deneme) satır çoğalmaz, mevcut satır güncellenir.
- Yazma işlemi atomik: önce geçici dosyaya kaydedilir, sonra os.replace ile değiştirilir.
- SMS'ten gelen metin '=' ile başlasa bile formül olarak çalışmaz (hücre tipi 'string').
- Süreç içi kilit (RLock) ile eşzamanlı isteklerde dosya bozulmaz.
"""
from __future__ import annotations

import asyncio
import os
from copy import copy
import shutil
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Iterable
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet

from app.config import get_settings
from app.timeutil import now_local

if TYPE_CHECKING:  # döngüsel import olmasın
    from app.models import TowRecord

SHEET_NAME = "Çekici Kayıtları"
HEADERS = [
    "Tarih", "Şirket Kodu", "Araç Plakası", "Alış Yeri", "Varış Yeri",
    "Yapılan KM", "Mail Gönderim Durumu",
]
ID_HEADER = "Kayıt No"
ID_COL = len(HEADERS) + 1  # 8 (gizli)
SERVICE_HEADER = "Hizmet No"
SERVICE_COL = ID_COL + 1  # 9: ilk 7 sütunun yerini ve eski dosyaların gizli "Kayıt No" sütununu bozmaz
COL_WIDTHS = [12, 16, 16, 34, 34, 12, 24, 10, 18]

_LOCK = threading.RLock()
_THIN = Side(style="thin", color="D0D5DD")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_FILL_OK = PatternFill("solid", fgColor="C6EFCE")
_FILL_ERR = PatternFill("solid", fgColor="FFC7CE")
_FILL_WAIT = PatternFill("solid", fgColor="FFEB9C")


class ExcelWriteError(RuntimeError):
    """Excel dosyası okunamadı/yazılamadı (Türkçe, kullanıcıya gösterilebilir mesaj)."""


@dataclass
class ExcelRow:
    record_id: int
    record_date: date
    company_code: str | None
    plate: str | None
    pickup_location: str | None
    dropoff_location: str | None
    km: float | None
    mail_status: str
    service_number: str | None = None

    @classmethod
    def from_record(cls, rec: "TowRecord") -> "ExcelRow":
        return cls(
            record_id=rec.id,
            record_date=rec.record_date,
            company_code=rec.company_code,
            plate=rec.plate,
            pickup_location=rec.pickup_location,
            dropoff_location=rec.dropoff_location,
            km=rec.km,
            mail_status=mail_status_text(rec.status.value),
            service_number=rec.service_number,
        )


def mail_status_text(status_value: str) -> str:
    return {
        "mail_sent": "Gönderildi",
        "mail_failed": "Hata - gönderilemedi",
        "sending": "Gönderiliyor",
    }.get(status_value, "Gönderilmedi")


# --------------------------------------------------------------------------- #
# Dosya açma / oluşturma / kaydetme
# --------------------------------------------------------------------------- #
def master_path() -> Path:
    return get_settings().master_excel_path


def _style_header(ws: Worksheet) -> None:
    for c, title in enumerate(HEADERS + [ID_HEADER, SERVICE_HEADER], start=1):
        cell = ws.cell(row=1, column=c, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER
    for i, width in enumerate(COL_WIDTHS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width
    ws.column_dimensions[ws.cell(row=1, column=ID_COL).column_letter].hidden = True
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(HEADERS)).column_letter}1"


def _new_workbook() -> tuple[Workbook, Worksheet]:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    _style_header(ws)
    return wb, ws


def _open(path: Path) -> tuple[Workbook, Worksheet]:
    if not path.exists():
        return _new_workbook()
    try:
        wb = load_workbook(path)
    except (BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as exc:
        raise ExcelWriteError(
            f"'{path.name}' okunamadı (dosya bozuk veya başka programda açık olabilir): {exc}"
        ) from exc
    ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active
    if ws.cell(row=1, column=1).value is None:  # boş dosya
        _style_header(ws)
    elif ws.cell(row=1, column=ID_COL).value != ID_HEADER:
        ws.cell(row=1, column=ID_COL, value=ID_HEADER)
        ws.column_dimensions[ws.cell(row=1, column=ID_COL).column_letter].hidden = True
    if ws.cell(row=1, column=SERVICE_COL).value != SERVICE_HEADER:  # eski (Adım 1-3) dosyaya sütunu ekle
        head = ws.cell(row=1, column=SERVICE_COL, value=SERVICE_HEADER)
        head._style = copy(ws.cell(row=1, column=1)._style)
        ws.column_dimensions[head.column_letter].width = COL_WIDTHS[SERVICE_COL - 1]
    return wb, ws


def _atomic_save(wb: Workbook, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except PermissionError as exc:
        raise ExcelWriteError(
            f"'{path.name}' yazılamadı. Dosya Excel'de açık olabilir; kapatıp tekrar deneyin."
        ) from exc
    except OSError as exc:
        raise ExcelWriteError(f"'{path.name}' kaydedilemedi: {exc}") from exc
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


# --------------------------------------------------------------------------- #
# Satır işlemleri
# --------------------------------------------------------------------------- #
def _next_free_row(ws: Worksheet) -> int:
    r = ws.max_row
    while r > 1 and all(ws.cell(row=r, column=c).value is None for c in range(1, SERVICE_COL + 1)):
        r -= 1
    return r + 1


def _find_row(ws: Worksheet, record_id: int) -> int | None:
    for r in range(2, ws.max_row + 1):
        v = ws.cell(row=r, column=ID_COL).value
        try:
            if v is not None and int(v) == record_id:
                return r
        except (TypeError, ValueError):
            continue
    return None


def _write_row(ws: Worksheet, r: int, row: ExcelRow) -> None:
    values = [
        row.record_date, row.company_code or "", row.plate or "",
        row.pickup_location or "", row.dropoff_location or "",
        row.km, row.mail_status, row.record_id, row.service_number or "",
    ]
    for c, v in enumerate(values, start=1):
        cell = ws.cell(row=r, column=c)
        cell.value = v
        if isinstance(v, str):
            cell.data_type = "s"  # '=...' ile başlasa da formül olarak yorumlanmasın
        cell.border = _BORDER
        cell.alignment = Alignment(vertical="top", wrap_text=c in (4, 5))
    ws.cell(row=r, column=1).number_format = "DD.MM.YYYY"
    ws.cell(row=r, column=6).number_format = "#,##0.0"
    status_cell = ws.cell(row=r, column=7)
    s = row.mail_status
    status_cell.fill = _FILL_OK if s.startswith("Gönderildi") else _FILL_ERR if s.startswith("Hata") else _FILL_WAIT


def upsert_row(row: ExcelRow, path: Path | None = None) -> int:
    """Kaydı Excel'e ekler (yoksa) veya günceller (varsa). Yazılan satır numarasını döndürür."""
    path = path or master_path()
    with _LOCK:
        wb, ws = _open(path)
        target = _find_row(ws, row.record_id) or _next_free_row(ws)
        _write_row(ws, target, row)
        _atomic_save(wb, path)
        return target


async def upsert_row_async(row: ExcelRow, path: Path | None = None) -> int:
    return await asyncio.to_thread(upsert_row, row, path)


def delete_row(record_id: int, path: Path | None = None) -> bool:
    """Kaydın Excel satırını siler. Satır yoksa False döner."""
    path = path or master_path()
    if not path.exists():
        return False
    with _LOCK:
        wb, ws = _open(path)
        r = _find_row(ws, record_id)
        if r is None:
            return False
        ws.delete_rows(r)
        _atomic_save(wb, path)
        return True


async def delete_row_async(record_id: int, path: Path | None = None) -> bool:
    return await asyncio.to_thread(delete_row, record_id, path)


def ensure_master_exists(path: Path | None = None) -> Path:
    path = path or master_path()
    with _LOCK:
        if not path.exists():
            wb, _ = _new_workbook()
            _atomic_save(wb, path)
    return path


def rebuild_master(rows: Iterable[ExcelRow], path: Path | None = None) -> Path:
    """Excel'i veritabanındaki kayıtlardan sıfırdan yeniden üretir (mevcut dosya yedeklenir)."""
    path = path or master_path()
    with _LOCK:
        if path.exists():
            stamp = now_local().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(path, path.with_name(f"{path.stem}.yedek-{stamp}{path.suffix}"))
        wb, ws = _new_workbook()
        for r, row in enumerate(sorted(rows, key=lambda x: (x.record_date, x.record_id)), start=2):
            _write_row(ws, r, row)
        _atomic_save(wb, path)
    return path
