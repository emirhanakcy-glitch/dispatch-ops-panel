"""SQLAlchemy altyapısı (SQLite)."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()
settings.ensure_dirs()


class Base(DeclarativeBase):
    pass


_is_sqlite = settings.db_url.startswith("sqlite")
engine = create_engine(
    settings.db_url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI bağımlılığı."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Adım 1-3'te oluşturulmuş mevcut veritabanlarına yeni sütunları ekler (veri korunur).
_ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "tow_records": {"service_number": "VARCHAR(60)", "km_source": "VARCHAR(10)"},
    "insurance_companies": {"is_default": "BOOLEAN NOT NULL DEFAULT 0"},
}


def migrate(bind=None) -> list[str]:
    """Eksik sütunları ekler. Eklenenlerin listesini döndürür (idempotent)."""
    from sqlalchemy import inspect, text

    bind = bind or engine
    insp = inspect(bind)
    added: list[str] = []
    with bind.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            if not insp.has_table(table):
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    added.append(f"{table}.{name}")
        if insp.has_table("tow_records"):
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_tow_records_service_number ON tow_records (service_number)"
            ))
    return added


def init_db() -> None:
    from app import models  # noqa: F401  (tabloları Base'e kaydeder)

    Base.metadata.create_all(bind=engine)
    migrate(engine)
