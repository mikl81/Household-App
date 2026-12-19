import json
import uuid

from app.core.db import SessionLocal
from app.modules.uploads import service
from app.modules.uploads.models import StatementUpload
from app.modules.uploads.readers import FakeReader
from app.modules.uploads.schemas import ParsedRow


async def test_statement_picture_to_transactions(owner, drain):
    acct = (await owner.post(f"/api/h/{owner.hid}/budget/accounts", json={"name": "Checking"})).json()
    base = f"/api/h/{owner.hid}/uploads/statements"
    r = await owner.post(base, data={"account_id": acct["id"]}, files={"file": ("s.png", b"\x89PNG", "image/png")})
    assert r.status_code == 202 and r.json()["status"] == "pending"
    upload_id = r.json()["id"]

    # What the worker's parse_statement job does, with a fake reader.
    rows = [ParsedRow(posted_on="2026-12-05", amount_cents=-4599, description="Gas")]
    async with SessionLocal() as db:
        upload = await db.get(StatementUpload, uuid.UUID(upload_id))
        await service.parse(db, upload, FakeReader(rows))
        await db.commit()
    assert (await owner.get(f"{base}/{upload_id}")).json()["status"] == "parsed"

    r = await owner.post(f"{base}/{upload_id}/confirm", json={"rows": [rows[0].model_dump(mode="json")]})
    assert r.json()["status"] == "confirmed"
    redis = await drain()
    # The live stream any member can open must not carry budget data.
    assert redis.published and all(json.loads(data).keys() == {"type", "id"} for _, data in redis.published)
    txs =(await owner.get(f"/api/h/{owner.hid}/budget/transactions", params={"month": "2026-12-01"})).json()
    assert [(t["amount_cents"], t["source"]) for t in txs] == [(-4599, "statement_image")]


async def test_rejects_non_image(owner):
    acct = (await owner.post(f"/api/h/{owner.hid}/budget/accounts", json={"name": "C"})).json()
    r = await owner.post(f"/api/h/{owner.hid}/uploads/statements", data={"account_id": acct["id"]},
                         files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415
