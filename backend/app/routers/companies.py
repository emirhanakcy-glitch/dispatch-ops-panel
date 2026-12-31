from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import api_error, require_access
from app.models import InsuranceCompany
from app.schemas import CompanyIn, CompanyOut, CompanyUpdate

router = APIRouter(prefix="/api/companies", tags=["companies"], dependencies=[Depends(require_access)])


def _out(c: InsuranceCompany) -> CompanyOut:
    return CompanyOut(id=c.id, code=c.code, name=c.name, email=c.email, recipients=c.recipients,
                      is_active=c.is_active, is_default=c.is_default)


def _get(db: Session, company_id: int) -> InsuranceCompany:
    c = db.get(InsuranceCompany, company_id)
    if not c:
        raise api_error(404, "not_found", "Şirket bulunamadı.")
    return c


def _single_default(db: Session, c: InsuranceCompany) -> None:
    """Aynı anda yalnızca bir varsayılan şirket olabilir."""
    if c.is_default:
        db.execute(
            update(InsuranceCompany).where(InsuranceCompany.id != c.id).values(is_default=False)
        )


@router.get("", response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)):
    rows = db.scalars(select(InsuranceCompany).order_by(InsuranceCompany.code)).all()
    return [_out(c) for c in rows]


@router.post("", response_model=CompanyOut, status_code=201)
def create_company(payload: CompanyIn, db: Session = Depends(get_db)):
    if payload.is_default and not payload.is_active:
        raise api_error(422, "inactive_default", "Pasif bir şirket varsayılan olamaz.")
    c = InsuranceCompany(**payload.model_dump())
    db.add(c)
    try:
        db.flush()
        _single_default(db, c)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "duplicate", f"'{payload.code}' kodlu şirket zaten kayıtlı.")
    return _out(c)


@router.patch("/{company_id}", response_model=CompanyOut)
def update_company(company_id: int, payload: CompanyUpdate, db: Session = Depends(get_db)):
    c = _get(db, company_id)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            setattr(c, k, v)
    if data.get("is_default") and not c.is_active:
        db.rollback()
        raise api_error(422, "inactive_default", "Pasif bir şirket varsayılan olamaz.")
    if not c.is_active:  # pasife alınan şirket varsayılan kalamaz
        c.is_default = False
    try:
        db.flush()
        _single_default(db, c)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "duplicate", "Bu şirket kodu başka bir kayıtta kullanılıyor.")
    return _out(c)


@router.delete("/{company_id}", status_code=204)
def delete_company(company_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, company_id))
    db.commit()
