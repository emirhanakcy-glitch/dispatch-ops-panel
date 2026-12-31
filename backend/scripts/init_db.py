"""Tabloları ve boş master Excel'i oluşturur:  python -m scripts.init_db"""
from app.database import init_db
from app.services.excel_service import ensure_master_exists

if __name__ == "__main__":
    init_db()
    print("Veritabanı hazır. Excel:", ensure_master_exists())
