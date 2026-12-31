"""FastAPI uygulaması.  Çalıştırma:  uvicorn app.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import companies, files, geo, records, sms
from app.services import excel_service, record_service

logger = logging.getLogger("dispatch_ops")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    init_db()
    excel_service.ensure_master_exists()
    with SessionLocal() as db:
        n = record_service.recover_stuck_sending(db, settings.stuck_sending_minutes)
        if n:
            logger.warning("%d kayıt 'Gönderiliyor' durumunda takılı kalmıştı, 'Mail Hatası'na çevrildi.", n)
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_handler(_req: Request, exc: RequestValidationError):
    """Doğrulama hatalarını da {code, message} biçiminde döndür (arayüz tek formatı okusun)."""
    parts = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []) if x not in ("body", "query", "path"))
        parts.append(f"{loc}: {e.get('msg')}" if loc else str(e.get("msg")))
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "validation", "message": "; ".join(parts) or "Geçersiz istek."}},
    )


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "version": app.version}


app.include_router(sms.router)
app.include_router(records.router)
app.include_router(companies.router)
app.include_router(files.router)
app.include_router(geo.router)

# Adım 3'te üretilecek React arayüzü (frontend/dist) varsa aynı sunucudan yayınlanır.
_dist = settings.frontend_dist_dir
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
