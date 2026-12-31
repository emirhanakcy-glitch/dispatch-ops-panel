"""Uygulama ayarları (.env / ortam değişkenlerinden okunur)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Dispatch Ops Panel"
    timezone: str = "Europe/Istanbul"

    # Depolama
    data_dir: Path = BASE_DIR / "data"
    database_url: str | None = None
    master_excel_filename: str = "master_dispatch.xlsx"

    # Claude
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_timeout_seconds: float = 20.0

    # SMTP (Adım 2)
    smtp_host: str | None = None  # boşsa mail gönderimi "SMTP ayarları eksik" hatası verir
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_starttls: bool = True
    smtp_use_ssl: bool = False
    mail_from: str | None = None
    mail_from_name: str = "Dispatch Ops"
    mail_subject_prefix: str = "Çekici Hizmeti"  # konu: "<önek> - <plaka> - <şirket kodu>"

    # Fotoğraf / mail limitleri
    required_photo_count: int = 4
    photo_max_edge_px: int = 1600
    photo_jpeg_quality: int = 80
    mail_max_total_mb: int = 15

    # Webhook
    webhook_secret: str | None = None
    webhook_parse_timeout_seconds: float = 8.0

    # Erişim / sunum
    app_access_key: str | None = None  # doluysa tüm /api uçları X-Access-Key ister
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_dist_dir: Path = BASE_DIR.parent / "frontend" / "dist"

    # Fotoğraf / mail ek ayarları
    max_upload_mb: int = 25            # tek bir yüklenen ham dosya için üst sınır
    photo_keep_exif: bool = False      # True: konum/saat EXIF bilgisi korunur
    mail_include_details: bool = False  # True: mail gövdesine alış/varış/KM de eklenir
    mail_bcc: str | None = None        # her gönderimin gizli kopyası (kendi adresiniz)
    stuck_sending_minutes: int = 10

    # Otomatik KM: OpenStreetMap (Nominatim + OSRM). API anahtarı gerekmez.
    geo_enabled: bool = True
    geo_contact: str | None = None      # Nominatim politikası: User-Agent'ta iletişim bilgisi
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    photon_url: str = "https://photon.komoot.io"   # Nominatim cevap vermezse yedek
    osrm_url: str = "https://router.project-osrm.org"
    geo_timeout_seconds: float = 6.0
    geo_total_timeout_seconds: float = 25.0
    geo_min_interval_seconds: float = 1.1          # Nominatim: en fazla saniyede 1 istek
    geo_route_cache_days: int = 30                 # aynı iki nokta arası rota sonucu önbellekte kalma süresi
    geo_negative_ttl_seconds: int = 600            # "adres bulunamadı" cevabı kaç sn hatırlansın
    geo_breaker_threshold: int = 3                 # art arda bu kadar hatadan sonra servis kısa süre atlanır
    geo_breaker_cooldown_seconds: int = 60

    @field_validator(
        "anthropic_api_key", "smtp_host", "smtp_username", "smtp_password", "mail_from",
        "webhook_secret", "database_url", "app_access_key", "mail_bcc", "geo_contact", mode="before",
    )
    @classmethod
    def _empty_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    # --- Türetilmiş yollar ---
    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'dispatch_ops.db').as_posix()}"

    @property
    def master_excel_path(self) -> Path:
        return self.data_dir / self.master_excel_filename

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def geo_user_agent(self) -> str:
        who = self.geo_contact or "kurulum-sahibi"
        return f"DispatchOpsPanel/1.0 ({who})"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def photo_max_bytes(self) -> int:
        """Mail toplam sınırından (base64 ~%37 şişer) tek fotoğraf bütçesi."""
        total = self.mail_max_total_mb * 1024 * 1024
        return int((total - 200 * 1024) / 1.37 / max(1, self.required_photo_count))

    @property
    def anthropic_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
