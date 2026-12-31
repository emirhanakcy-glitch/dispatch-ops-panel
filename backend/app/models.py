"""Veritabanı modelleri: insurance_companies, tow_records, record_photos."""
from __future__ import annotations

import enum
import re
from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer, String,
    Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database import Base
from app.services.plate import format_plate_lenient
from app.timeutil import today_local, utcnow


class RecordStatus(str, enum.Enum):
    PENDING = "pending"          # Fotoğraf/KM bekliyor
    SENDING = "sending"          # Gönderim sürüyor (çift tıklama kilidi)
    MAIL_SENT = "mail_sent"      # Mail gönderildi (kilitli)
    MAIL_FAILED = "mail_failed"  # Mail hatası (tekrar denenebilir)


STATUS_LABELS: dict[RecordStatus, str] = {
    RecordStatus.PENDING: "Fotoğraf/KM Bekliyor",
    RecordStatus.SENDING: "Gönderiliyor",
    RecordStatus.MAIL_SENT: "Mail Gönderildi",
    RecordStatus.MAIL_FAILED: "Mail Hatası",
}

REQUIRED_PHOTOS = 4


def _enum_col(enum_cls: type[enum.Enum]) -> Enum:
    return Enum(
        enum_cls, native_enum=False, length=20,
        values_callable=lambda e: [m.value for m in e],
    )


class InsuranceCompany(Base):
    __tablename__ = "insurance_companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    # Birden fazla adres: virgül / noktalı virgül / boşlukla ayrılabilir
    email: Mapped[str] = mapped_column(String(500), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # SMS'te şirket kodu yoksa yeni kayda otomatik yazılır (aynı anda yalnızca biri varsayılan)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    records: Mapped[list["TowRecord"]] = relationship(back_populates="company")

    @validates("code")
    def _v_code(self, _key, value: str) -> str:
        value = (value or "").strip().upper()
        if not value:
            raise ValueError("Şirket kodu boş olamaz.")
        return value

    @validates("name")
    def _v_name(self, _key, value: str) -> str:
        return (value or "").strip()

    @validates("email")
    def _v_email(self, _key, value: str) -> str:
        return (value or "").strip().lower()

    @property
    def recipients(self) -> list[str]:
        return [a for a in re.split(r"[;,\s]+", self.email or "") if a]


class TowRecord(Base):
    __tablename__ = "tow_records"
    __table_args__ = (Index("ix_tow_records_date_status", "record_date", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    record_date: Mapped[date] = mapped_column(Date, default=today_local, index=True)

    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("insurance_companies.id", ondelete="SET NULL"), nullable=True
    )
    company_code: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)
    service_number: Mapped[str | None] = mapped_column(String(60), index=True, nullable=True)
    plate: Mapped[str | None] = mapped_column(String(20), index=True, nullable=True)
    pickup_location: Mapped[str | None] = mapped_column(String(300), nullable=True)
    dropoff_location: Mapped[str | None] = mapped_column(String(300), nullable=True)
    km: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 'auto': adreslerden hesaplandı (adres değişirse yeniden hesaplanır) | 'manual': elle girildi
    # (hiç dokunulmaz) | None: boş ya da eski kayıt
    km_source: Mapped[str | None] = mapped_column(String(10), nullable=True)

    raw_sms: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="web")  # web | webhook
    sms_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)

    status: Mapped[RecordStatus] = mapped_column(
        _enum_col(RecordStatus), default=RecordStatus.PENDING, index=True
    )
    mail_to: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mail_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    mail_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    excel_synced: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    company: Mapped[InsuranceCompany | None] = relationship(
        back_populates="records", lazy="joined"
    )
    photos: Mapped[list["RecordPhoto"]] = relationship(
        back_populates="record", cascade="all, delete-orphan",
        order_by="RecordPhoto.position", lazy="selectin",
    )

    # --- Doğrulayıcılar ---
    @validates("company_code")
    def _v_company_code(self, _key, value):
        value = (value or "").strip().upper()
        return value or None

    @validates("plate")
    def _v_plate(self, _key, value):
        return format_plate_lenient(value) if value else None

    @validates("pickup_location", "dropoff_location")
    def _v_loc(self, _key, value):
        value = " ".join((value or "").split())
        return value or None

    @validates("service_number")
    def _v_service_number(self, _key, value):
        value = " ".join((value or "").split())
        return value[:60] or None

    @validates("km_source")
    def _v_km_source(self, _key, value):
        if value not in (None, "auto", "manual"):
            raise ValueError("km_source 'auto' veya 'manual' olmalı.")
        return value

    @validates("km")
    def _v_km(self, _key, value):
        if value is None:
            return None
        value = float(value)
        if value < 0:
            raise ValueError("KM negatif olamaz.")
        return value

    # --- Türetilmiş durum bilgileri ---
    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]

    @property
    def is_locked(self) -> bool:
        """Gönderilmiş / gönderilmekte olan kayda ikinci mail atılamaz."""
        return self.status in (RecordStatus.SENDING, RecordStatus.MAIL_SENT)

    @property
    def photo_count(self) -> int:
        return len(self.photos)

    def missing_requirements(self) -> list[str]:
        """'Onayla ve Gönder' için eksik olanların Türkçe listesi (boşsa gönderilebilir)."""
        missing: list[str] = []
        if not self.plate:
            missing.append("Araç plakası")
        if not self.company_code:
            missing.append("Şirket kodu")
        elif self.company is None or not self.company.recipients:
            missing.append(f"'{self.company_code}' için sigorta mail adresi (Ayarlar)")
        if self.km is None:
            missing.append("Yapılan KM")
        eksik_foto = REQUIRED_PHOTOS - self.photo_count
        if eksik_foto > 0:
            missing.append(f"{eksik_foto} fotoğraf")
        return missing

    @property
    def can_send(self) -> bool:
        return not self.is_locked and not self.missing_requirements()


class RecordPhoto(Base):
    __tablename__ = "record_photos"
    __table_args__ = (UniqueConstraint("record_id", "position", name="uq_photo_slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    record_id: Mapped[int] = mapped_column(
        ForeignKey("tow_records.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)  # 1..4
    file_path: Mapped[str] = mapped_column(String(300))  # upload_dir'e göre göreli
    original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str] = mapped_column(String(50), default="image/jpeg")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    record: Mapped[TowRecord] = relationship(back_populates="photos")

    @validates("position")
    def _v_position(self, _key, value: int) -> int:
        if not 1 <= int(value) <= REQUIRED_PHOTOS:
            raise ValueError(f"Fotoğraf sırası 1-{REQUIRED_PHOTOS} arasında olmalı.")
        return int(value)


class GeocodeCache(Base):
    """Adres -> koordinat önbelleği (Nominatim kullanım politikası: aynı adresi tekrar sorma)."""

    __tablename__ = "geocode_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    display_name: Mapped[str | None] = mapped_column(String(400), nullable=True)
    provider: Mapped[str] = mapped_column(String(20), default="nominatim")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RouteCache(Base):
    """İki nokta arası sürüş mesafesi önbelleği (koordinatlar ~10 m'ye yuvarlanır)."""

    __tablename__ = "route_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    km: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
