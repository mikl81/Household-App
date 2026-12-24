import uuid
from pathlib import Path

import pytest

from app.core.db import SessionLocal
from app.modules.uploads import service
from app.modules.uploads.models import Upload
from app.modules.uploads.readers import FakeReader
from app.modules.uploads.schemas import FoundRow


@pytest.fixture(autouse=True)
def reader_set_up(monkeypatch):
    monkeypatch.setattr("app.modules.uploads.router.reader_ready", lambda: True)


async def _read(upload_id, reader):
    """What the worker's parse_statement job does, with a fake reader."""
    async with SessionLocal() as db:
        upload = await db.get(Upload, uuid.UUID(upload_id))
        path = Path(upload.storage_path)
        assert path.exists()
        await service.parse(db, upload, reader)
        await db.commit()
    return path


async def test_statement_picture_to_transactions(owner):
    gas = (await owner.post("h/budget/categories", json={"name": "Transport"})).json()["id"]
    r = await owner.post("h/uploads", files={"file": ("s.png", b"\x89PNG", "image/png")})
    assert r.status_code == 202 and r.json()["status"] == "reading"
    upload_id = r.json()["id"]

    rows = [FoundRow(date="2026-12-05", amount_cents=-4599, description="Chevron", category="Transport")]
    path = await _read(upload_id, FakeReader(rows))
    up = (await owner.get(f"h/uploads/{upload_id}")).json()
    assert up["status"] == "ready" and up["found"][0]["description"] == "Chevron"
    # The picture is gone as soon as it has been read.
    assert not path.exists() and up["picture_deleted_at"]

    kept = [{"date": "2026-12-05", "description": "Chevron", "category_id": gas, "amount_cents": -4599}]
    r = await owner.post(f"h/uploads/{upload_id}/add", json={"rows": kept})
    assert r.json()["status"] == "added" and r.json()["found"] == []
    txs = (await owner.get("h/budget/transactions", params={"start": "2026-12-01", "end": "2026-12-31"})).json()
    assert [(t["amount_cents"], t["upload_id"]) for t in txs] == [(-4599, upload_id)]


async def test_picture_deleted_when_reading_fails(owner):
    r = await owner.post("h/uploads", files={"file": ("s.jpg", b"\xff\xd8", "image/jpeg")})
    path = await _read(r.json()["id"], FakeReader([], fail=True))
    up = (await owner.get(f"h/uploads/{r.json()['id']}")).json()
    assert up["status"] == "failed" and not path.exists()


async def test_rejects_non_image(owner):
    r = await owner.post("h/uploads", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415


async def test_nothing_is_stored_without_a_reader(owner, monkeypatch):
    monkeypatch.setattr("app.modules.uploads.router.reader_ready", lambda: False)
    r = await owner.post("h/uploads", files={"file": ("s.png", b"\x89PNG", "image/png")})
    assert r.status_code == 503 and (await owner.get("h/uploads")).json() == []


async def test_refused_rows_leave_the_upload_as_it_was(owner):
    """Either every kept row becomes a transaction, or nothing changes and the person is told."""
    upload_id = (await owner.post("h/uploads", files={"file": ("s.png", b"\x89PNG", "image/png")})).json()["id"]
    await _read(upload_id, FakeReader([FoundRow(date="2026-12-05", amount_cents=-4599, description="Chevron")]))
    good = {"date": "2026-12-05", "description": "Refund", "is_income": True, "amount_cents": 100}
    zero = {**good, "amount_cents": 0}
    gone = {"date": "2026-12-05", "description": "Chevron", "category_id": str(uuid.uuid4()), "amount_cents": -4599}
    for bad in (zero, gone):
        assert (await owner.post(f"h/uploads/{upload_id}/add", json={"rows": [good, bad]})).status_code == 422
    up = (await owner.get(f"h/uploads/{upload_id}")).json()
    assert up["status"] == "ready" and len(up["found"]) == 1
    period = {"start": "2026-12-01", "end": "2026-12-31"}
    assert (await owner.get("h/budget/transactions", params=period)).json() == []
