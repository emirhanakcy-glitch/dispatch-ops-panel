"""API giriş/çıkış şemaları."""
from __future__ import annotations

import re
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models import RecordStatus, TowRecord

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class RecordFields(BaseModel):
    company_code: str | None = Field(default=None, max_length=40)
    plate: str | None = Field(default=None, max_length=20)
    pickup_location: str | None = Field(default=None, max_length=300)
    dropoff_location: str | None = Field(default=None, max_length=300)
    km: float | None = Field(default=None, ge=0, le=5000)
    service_number: str | None = Field(default=None, max_length=60)
    # km adresten otomatik hesaplanıp gönderildiyse True ('auto'), kullanıcı yazdıysa False ('manual')
    km_auto: bool = False


class RecordCreate(RecordFields):
    raw_sms: str | None = Field(default=None, max_length=4000)


class RecordUpdate(RecordFields):
    """PATCH: yalnızca gönderilen alanlar güncellenir."""


class PhotoOut(BaseModel):
    id: int
    position: int
    url: str
    size_bytes: int
    width: int | None
    height: int | None


class RecordOut(BaseModel):
    id: int
    record_date: date
    company_code: str | None
    company_name: str | None
    service_number: str | None
    plate: str | None
    pickup_location: str | None
    dropoff_location: str | None
    km: float | None
    km_source: str | None
    status: RecordStatus
    status_label: str
    is_locked: bool
    can_send: bool
    missing: list[str]
    photos: list[PhotoOut]
    photo_count: int
    mail_to: str | None
    mail_sent_at: datetime | None
    mail_error: str | None
    excel_synced: bool
    source: str
    created_at: datetime


def record_to_out(rec: TowRecord) -> RecordOut:
    return RecordOut(
        id=rec.id, record_date=rec.record_date, company_code=rec.company_code,
        company_name=(rec.company.name or None) if rec.company else None,
        service_number=rec.service_number, plate=rec.plate, pickup_location=rec.pickup_location,
        dropoff_location=rec.dropoff_location, km=rec.km, km_source=rec.km_source,
        status=rec.status, status_label=rec.status_label, is_locked=rec.is_locked,
        can_send=rec.can_send, missing=rec.missing_requirements(),
        photos=[
            PhotoOut(id=p.id, position=p.position, url=f"/api/photos/{p.id}",
                     size_bytes=p.size_bytes, width=p.width, height=p.height)
            for p in rec.photos
        ],
        photo_count=rec.photo_count, mail_to=rec.mail_to, mail_sent_at=rec.mail_sent_at,
        mail_error=rec.mail_error, excel_synced=rec.excel_synced, source=rec.source,
        created_at=rec.created_at,
    )


class Counts(BaseModel):
    total: int
    pending: int
    ready: int
    sent: int
    failed: int
    sending: int


class RecordListOut(BaseModel):
    date: date
    counts: Counts
    items: list[RecordOut]


class SendResult(BaseModel):
    record: RecordOut
    excel_synced: bool
    excel_error: str | None = None
    message: str


class AttachmentInfo(BaseModel):
    filename: str
    size_bytes: int


class MailPreview(BaseModel):
    to: list[str]
    subject: str | None
    body: str | None
    attachments: list[AttachmentInfo]
    missing: list[str]
    can_send: bool


# --- Şirketler ---
def _normalize_emails(value: str | None) -> str:
    parts = [p for p in re.split(r"[;,\s]+", (value or "").strip()) if p]
    bad = [p for p in parts if not _EMAIL_RE.fullmatch(p)]
    if bad:
        raise ValueError(f"Geçersiz mail adresi: {', '.join(bad)}")
    return ", ".join(p.lower() for p in parts)


class CompanyIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=500)
    is_active: bool = True
    is_default: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _normalize_emails(v)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("Şirket kodu boş olamaz.")
        return v


class CompanyUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=40)
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    is_default: bool | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return None if v is None else _normalize_emails(v)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        if not v:
            raise ValueError("Şirket kodu boş olamaz.")
        return v


class CompanyOut(BaseModel):
    id: int
    code: str
    name: str
    email: str
    recipients: list[str]
    is_active: bool
    is_default: bool


class RouteIn(BaseModel):
    pickup: str = Field(default="", max_length=300)
    dropoff: str = Field(default="", max_length=300)


class RouteOut(BaseModel):
    km: float | None
    message: str | None = None
