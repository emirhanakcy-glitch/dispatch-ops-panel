from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_access
from app.schemas import RouteIn, RouteOut
from app.services import geo_service

router = APIRouter(prefix="/api/geo", tags=["geo"], dependencies=[Depends(require_access)])


@router.post("/route", response_model=RouteOut)
async def route_km(payload: RouteIn, db: Session = Depends(get_db)):
    """İki adres arası sürüş mesafesi. Hata durumunda 200 + km=null + açıklama döner (arayüz KM'yi elle bırakır)."""
    result = await geo_service.compute_route_km(db, payload.pickup, payload.dropoff)
    return RouteOut(km=result.km, message=result.reason)
