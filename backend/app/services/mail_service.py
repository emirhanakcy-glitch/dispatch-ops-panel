"""Sigortaya gidecek mail: gövdede plaka + şirket kodu + tarih, ekte sadece fotoğraflar."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from typing import TYPE_CHECKING

import aiosmtplib

from app.config import get_settings
from app.services.plate import compact

if TYPE_CHECKING:
    from app.models import TowRecord


class MailConfigError(RuntimeError):
    pass


class MailTooLarge(RuntimeError):
    pass


@dataclass
class Attachment:
    filename: str
    data: bytes


def attachment_name(plate: str | None, position: int) -> str:
    return f"{compact(plate or '') or 'PLAKASIZ'}_{position}.jpg"


def build_subject(rec: "TowRecord") -> str:
    base = f"{get_settings().mail_subject_prefix} - {rec.plate} - {rec.company_code}"
    return f"{base} - Hizmet No: {rec.service_number}" if rec.service_number else base


def build_body(rec: "TowRecord", photo_count: int) -> str:
    s = get_settings()
    lines = [
        "Merhaba,",
        "",
        "Aşağıdaki araç için çekici hizmeti fotoğrafları ektedir.",
        "",
        f"Şirket Kodu : {rec.company_code}",
        f"Araç Plakası: {rec.plate}",
        f"Tarih       : {rec.record_date.strftime('%d.%m.%Y')}",
    ]
    if rec.service_number:
        lines.insert(5, f"Hizmet No   : {rec.service_number}")
    if s.mail_include_details:
        if rec.pickup_location:
            lines.append(f"Alış Yeri   : {rec.pickup_location}")
        if rec.dropoff_location:
            lines.append(f"Varış Yeri  : {rec.dropoff_location}")
        if rec.km is not None:
            lines.append(f"Yapılan KM  : {rec.km:g}")
    lines += ["", f"Ek: {photo_count} adet fotoğraf", "", "İyi çalışmalar,", s.mail_from_name]
    return "\n".join(lines)


def sender_address() -> str:
    s = get_settings()
    addr = s.mail_from or s.smtp_username
    if not s.smtp_host or not addr:
        raise MailConfigError("SMTP ayarları eksik (SMTP_HOST, SMTP_USERNAME/MAIL_FROM). .env dosyasını kontrol edin.")
    return addr


def encoded_size(attachments: list[Attachment]) -> int:
    return int(sum(len(a.data) for a in attachments) * 1.37) + 20 * 1024


def build_message(
    rec: "TowRecord", recipients: list[str], attachments: list[Attachment]
) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = formataddr((s.mail_from_name, sender_address()))
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = build_subject(rec)
    msg.set_content(build_body(rec, len(attachments)))
    for a in attachments:
        msg.add_attachment(a.data, maintype="image", subtype="jpeg", filename=a.filename)
    return msg


def bcc_list() -> list[str]:
    import re

    return [a for a in re.split(r"[;,\s]+", get_settings().mail_bcc or "") if a]


async def _smtp_send(message: EmailMessage, recipients: list[str]) -> None:
    s = get_settings()
    await aiosmtplib.send(
        message,
        sender=sender_address(),
        recipients=recipients,
        hostname=s.smtp_host,
        port=s.smtp_port,
        username=s.smtp_username,
        password=s.smtp_password,
        use_tls=s.smtp_use_ssl,
        start_tls=False if s.smtp_use_ssl else s.smtp_use_starttls,
        timeout=30,
    )


async def send_record_mail(
    rec: "TowRecord", recipients: list[str], attachments: list[Attachment]
) -> None:
    s = get_settings()
    if encoded_size(attachments) > s.mail_max_total_mb * 1024 * 1024:
        raise MailTooLarge(f"Ekler toplamı {s.mail_max_total_mb} MB mail sınırını aşıyor.")
    msg = build_message(rec, recipients, attachments)
    await _smtp_send(msg, recipients + bcc_list())


def describe_mail_error(exc: BaseException) -> str:
    """Hatayı operatörün anlayacağı Türkçe mesaja çevirir."""
    if isinstance(exc, (MailConfigError, MailTooLarge)):
        return str(exc)
    if isinstance(exc, aiosmtplib.SMTPAuthenticationError):
        return "Mail sunucusu kullanıcı adı/şifreyi reddetti (çoğu sağlayıcıda uygulama şifresi gerekir)."
    if isinstance(exc, aiosmtplib.SMTPRecipientsRefused):
        return "Sigorta mail adresi mail sunucusu tarafından reddedildi. Adresi kontrol edin."
    if isinstance(exc, (aiosmtplib.SMTPConnectError, aiosmtplib.SMTPServerDisconnected, ConnectionError, OSError)):
        return "Mail sunucusuna bağlanılamadı. İnternet bağlantısını ve SMTP ayarlarını kontrol edin."
    if isinstance(exc, (aiosmtplib.SMTPTimeoutError, asyncio.TimeoutError, TimeoutError)):
        return "Mail sunucusu zamanında cevap vermedi. Tekrar deneyin."
    return f"{type(exc).__name__}: {exc}"[:400]
