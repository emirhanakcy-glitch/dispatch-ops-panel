"""Pillow ile fotoğraf işleme: yönü düzelt, küçült, JPEG olarak sıkıştır.

Amaç: telefon fotoğrafları (5-12 MB) mail sınırına takılmayacak boyuta indirilir.
Önce hedef kenar uzunluğu + kalite denenir, hâlâ büyükse kademeli düşürülür.
"""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

try:  # iPhone HEIC/HEIF desteği (opsiyonel)
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover
    pass

Image.MAX_IMAGE_PIXELS = 80_000_000
ALLOWED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "HEIF"}


class ImageError(ValueError):
    """Kullanıcıya gösterilebilir Türkçe mesaj taşır."""


@dataclass
class ProcessedImage:
    data: bytes
    width: int
    height: int


def process_image(
    raw: bytes, *, max_edge: int, quality: int, max_bytes: int, keep_exif: bool = False
) -> ProcessedImage:
    try:
        img = Image.open(BytesIO(raw))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_FORMATS:
            raise ImageError("Desteklenmeyen dosya türü. JPEG, PNG, WEBP veya HEIC fotoğraf seçin.")
        exif = img.getexif() if keep_exif else None
        img = ImageOps.exif_transpose(img)
        img.load()
    except ImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        raise ImageError("Dosya geçerli bir fotoğraf değil veya çok büyük.") from exc

    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")

    extra: dict = {}
    if exif is not None:
        try:
            exif[0x0112] = 1  # yön zaten düzeltildi
            extra["exif"] = exif.tobytes()
        except Exception:  # pragma: no cover
            pass

    edges = [max_edge] + [e for e in (1280, 1024, 800) if e < max_edge]
    qualities = sorted({quality, 70, 60, 50}, reverse=True)
    qualities = [q for q in qualities if q <= quality] or [quality]

    best: tuple[bytes, tuple[int, int]] | None = None
    for edge in edges:
        work = img.copy()
        work.thumbnail((edge, edge), Image.LANCZOS)
        for q in qualities:
            buf = BytesIO()
            work.save(buf, "JPEG", quality=q, optimize=True, progressive=True, **extra)
            data = buf.getvalue()
            if best is None or len(data) < len(best[0]):
                best = (data, work.size)
            if len(data) <= max_bytes:
                return ProcessedImage(data, work.size[0], work.size[1])
    assert best is not None
    raise ImageError("Fotoğraf mail sınırına sığacak kadar küçültülemedi.")
