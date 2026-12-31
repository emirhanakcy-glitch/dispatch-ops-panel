import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import InsuranceCompany, RecordPhoto, RecordStatus, TowRecord


@pytest.fixture()
def db():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()


def test_company_normalization_and_recipients(db):
    c = InsuranceCompany(code=" insa1 ", name=" Insurer A ", email=" A@example.com; b@example.com ,c@example.com ")
    db.add(c); db.commit()
    assert c.code == "INSA1" and c.recipients == ["a@example.com", "b@example.com", "c@example.com"]
    with pytest.raises(ValueError):
        InsuranceCompany(code="  ")


def test_record_lifecycle_and_requirements(db):
    c = InsuranceCompany(code="INSA1", email="a@example.com")
    db.add(c); db.flush()
    r = TowRecord(company_code="insa1", company_id=c.id, plate="34abc123", pickup_location="  Kadıköy ")
    db.add(r); db.commit()
    assert r.plate == "34 ABC 123" and r.company_code == "INSA1" and r.pickup_location == "Kadıköy"
    assert r.status == RecordStatus.PENDING and r.status_label == "Fotoğraf/KM Bekliyor"
    assert r.missing_requirements() == ["Yapılan KM", "4 fotoğraf"]

    r.km = 12.5
    for i in range(1, 5):
        r.photos.append(RecordPhoto(position=i, file_path=f"p/{i}.jpg"))
    db.commit()
    assert r.missing_requirements() == [] and r.can_send

    r.status = RecordStatus.MAIL_SENT
    db.commit()
    assert r.is_locked and not r.can_send and r.status_label == "Mail Gönderildi"


def test_missing_company_email_is_reported(db):
    c = InsuranceCompany(code="NOMAIL", email="")
    db.add(c); db.flush()
    r = TowRecord(company_code="NOMAIL", company_id=c.id, plate="34 ABC 123", km=1)
    db.add(r); db.commit()
    assert any("mail adresi" in m for m in r.missing_requirements())


def test_photo_slot_unique_and_range(db):
    r = TowRecord(plate="34 ABC 123"); db.add(r); db.flush()
    db.add(RecordPhoto(record_id=r.id, position=1, file_path="a.jpg")); db.commit()
    db.add(RecordPhoto(record_id=r.id, position=1, file_path="b.jpg"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    with pytest.raises(ValueError):
        RecordPhoto(position=5, file_path="x")


def test_negative_km_rejected():
    with pytest.raises(ValueError):
        TowRecord(km=-1)
