from io import BytesIO

import pytest
from PIL import Image

from app.services.image_service import ImageError, process_image
from tests.conftest import make_jpeg


def test_downsizes_and_caps_bytes():
    raw = make_jpeg(3000, 2000, noise=True)
    out = process_image(raw, max_edge=1600, quality=80, max_bytes=1_500_000)
    assert len(out.data) <= 1_500_000 and len(out.data) < len(raw)
    assert max(out.width, out.height) <= 1600
    assert Image.open(BytesIO(out.data)).format == "JPEG"


def test_png_with_alpha_and_exif_orientation():
    img = Image.new("RGBA", (400, 200), (255, 0, 0, 128))
    buf = BytesIO(); img.save(buf, "PNG")
    out = process_image(buf.getvalue(), max_edge=1600, quality=80, max_bytes=1_000_000)
    assert Image.open(BytesIO(out.data)).mode == "RGB"

    j = Image.new("RGB", (400, 200), "blue"); ex = j.getexif(); ex[0x0112] = 6  # 90° döndür
    buf = BytesIO(); j.save(buf, "JPEG", exif=ex.tobytes())
    out = process_image(buf.getvalue(), max_edge=1600, quality=80, max_bytes=1_000_000)
    assert (out.width, out.height) == (200, 400)


def test_rejects_non_images():
    with pytest.raises(ImageError):
        process_image(b"hello world", max_edge=1600, quality=80, max_bytes=1_000_000)
    buf = BytesIO(); Image.new("RGB", (10, 10)).save(buf, "GIF")
    with pytest.raises(ImageError):
        process_image(buf.getvalue(), max_edge=1600, quality=80, max_bytes=1_000_000)
