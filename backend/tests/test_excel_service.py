from datetime import date

from openpyxl import load_workbook

from app.services.excel_service import (
    HEADERS, ID_COL, ExcelRow, ensure_master_exists, rebuild_master, upsert_row,
)


def _row(i, status="Gönderilmedi", **kw):
    base = dict(record_id=i, record_date=date(2026, 12, 14), company_code="INSA1",
                plate="34 ABC 123", pickup_location="Kadıköy", dropoff_location="Pendik",
                km=12.5, mail_status=status)
    base.update(kw)
    return ExcelRow(**base)


def test_create_append_update(tmp_path):
    p = tmp_path / "master_dispatch.xlsx"
    assert upsert_row(_row(1), p) == 2
    assert upsert_row(_row(2, plate="06 AB 1234"), p) == 3
    assert upsert_row(_row(1, status="Gönderildi"), p) == 2   # güncelleme, yeni satır yok

    ws = load_workbook(p).active
    assert [c.value for c in ws[1]][:7] == HEADERS
    assert ws.max_row == 3
    assert ws.cell(2, 7).value == "Gönderildi" and ws.cell(3, 3).value == "06 AB 1234"
    assert ws.cell(2, 1).value.date() == date(2026, 12, 14)
    assert ws.cell(2, 6).value == 12.5
    assert ws.column_dimensions["H"].hidden is True


def test_formula_injection_stays_text(tmp_path):
    p = tmp_path / "m.xlsx"
    upsert_row(_row(1, pickup_location="=1+1", dropoff_location="@SUM(A1)"), p)
    ws = load_workbook(p).active
    assert ws.cell(2, 4).data_type == "s" and ws.cell(2, 4).value == "=1+1"


def test_none_km_and_ensure(tmp_path):
    p = ensure_master_exists(tmp_path / "x.xlsx")
    assert p.exists()
    upsert_row(_row(7, km=None), p)
    assert load_workbook(p).active.cell(2, 6).value is None


def test_rebuild_backs_up(tmp_path):
    p = tmp_path / "m.xlsx"
    upsert_row(_row(1), p)
    rebuild_master([_row(5), _row(3)], p)
    ws = load_workbook(p).active
    assert [ws.cell(2, ID_COL).value, ws.cell(3, ID_COL).value] == [3, 5]
    assert len(list(tmp_path.glob("m.yedek-*.xlsx"))) == 1
