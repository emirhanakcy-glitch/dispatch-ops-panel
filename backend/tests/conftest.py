import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="dispatch_test_")
os.environ["DATA_DIR"] = _tmp
for k in ("ANTHROPIC_API_KEY", "DATABASE_URL", "APP_ACCESS_KEY", "WEBHOOK_SECRET", "MAIL_BCC"):
    os.environ[k] = ""
# Testler gerçek harita servislerine çıkmasın; geo testleri bunu kendisi açar
os.environ["GEO_ENABLED"] = "false"
os.environ["GEO_MIN_INTERVAL_SECONDS"] = "0"

import shutil  # noqa: E402
from io import BytesIO  # noqa: E402

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from app.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from app.database import Base, engine
    from app.main import app

    Base.metadata.drop_all(engine)
    shutil.rmtree(get_settings().upload_dir, ignore_errors=True)
    get_settings().master_excel_path.unlink(missing_ok=True)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def mail(monkeypatch):
    """SMTP ayarlarını doldurur, gerçek gönderimi yakalayıcıyla değiştirir."""
    for k, v in {"SMTP_HOST": "smtp.test", "SMTP_USERNAME": "ops@dispatch.example",
                 "SMTP_PASSWORD": "x", "MAIL_FROM": "ops@dispatch.example"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    from app.services import mail_service

    class Box:
        sent: list = []
        error: Exception | None = None

    box = Box()
    box.sent = []

    async def fake(message, recipients):
        if box.error:
            raise box.error
        box.sent.append((message, recipients))

    monkeypatch.setattr(mail_service, "_smtp_send", fake)
    return box


def make_jpeg(w=1200, h=800, noise=False, fmt="JPEG") -> bytes:
    if noise:
        img = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))
    else:
        img = Image.linear_gradient("L").resize((w, h)).convert("RGB")
    buf = BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()
