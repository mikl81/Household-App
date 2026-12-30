"""Banks through Plaid, against a stand-in for Plaid."""
import asyncio
import datetime as dt
import json
import logging
import uuid
from collections import deque

import httpx
import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import SessionLocal, engine, utcnow
from app.core.models import Member
from app.modules.bank import client as plaid
from app.modules.bank import service
from app.modules.bank.jobs import sync_banks
from app.modules.bank.models import BankConnection, BankState, BankTransaction

TODAY = dt.date.today()
CHECKING = {"account_id": "a1", "name": "Checking", "mask": "1111", "type": "depository", "subtype": "checking"}


def day(n: int) -> str:
    return (TODAY - dt.timedelta(days=n)).isoformat()


def tx(id, amount, date=None, **more):
    """A transaction as Plaid gives it: money out is positive."""
    return {
        "transaction_id": id, "account_id": "a1", "amount": amount, "date": date or day(1), "authorized_date": None,
        "name": f"NAME {id}", "merchant_name": None, "merchant_entity_id": None, "pending": False,
        "iso_currency_code": "USD", "unofficial_currency_code": None,
        "personal_finance_category": {"primary": "GENERAL_MERCHANDISE", "detailed": "GENERAL_MERCHANDISE_OTHER"}, **more,
    }


class FakePlaid:
    """Each access token has a log of changes; a cursor "cN" is how much of it has been read."""

    def __init__(self):
        self.log: dict[str, list[tuple[str, dict]]] = {}
        self.accounts: dict[str, list[dict]] = {}
        self.requests, self.cursors, self.removed = [], [], []
        self.exchanged = 0
        self.prefix = "access-"
        self.page = 2
        self.ready, self.move_once, self.down = True, False, False
        self.error: str | None = None
        self.login_required: set[str] = set()

    def add(self, *txs, token="access-1", kind="added"):
        self.log.setdefault(token, []).extend((kind, t) for t in txs)

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down")
        assert req.url.host == "sandbox.plaid.com" and req.headers["PLAID-SECRET"] == "plaid secret"
        body, path = json.loads(req.content), req.url.path
        self.requests.append(body)
        token = body.get("access_token")

        def fail(code):
            return httpx.Response(400, json={"error_code": code, "error_message": f"about {token}", "request_id": "r1"})

        if self.error:
            return fail(self.error)
        if token in self.login_required and path != "/link/token/create":
            return fail("ITEM_LOGIN_REQUIRED")
        if path == "/link/token/create":
            return httpx.Response(200, json={"link_token": "link-1"})
        if path == "/item/public_token/exchange":
            self.exchanged += 1
            return httpx.Response(200, json={"access_token": f"{self.prefix}{self.exchanged}", "item_id": f"item-{self.exchanged}"})
        if path == "/item/remove":
            self.removed.append(token)
            return httpx.Response(200, json={})
        assert path == "/transactions/sync"
        self.cursors.append(body.get("cursor"))
        at = int((body.get("cursor") or "c0")[1:])
        if self.move_once and at:
            self.move_once = False
            return fail("TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION")
        log = self.log.get(token, []) if self.ready else []
        rows = log[at:at + self.page]
        return httpx.Response(200, json={
            "added": [t for k, t in rows if k == "added"],
            "modified": [t for k, t in rows if k == "modified"],
            "removed": [{"transaction_id": t["transaction_id"]} for k, t in rows if k == "removed"],
            "accounts": self.accounts.get(token, [CHECKING]),
            "next_cursor": f"c{at + len(rows)}" if self.ready else "",
            "has_more": at + self.page < len(log),
            "transactions_update_status": "HISTORICAL_UPDATE_COMPLETE" if self.ready else "NOT_READY",
        })


@pytest.fixture
def fake(monkeypatch):
    settings = get_settings()
    keys = {"secret_key": "a real key", "plaid_client_id": "id", "plaid_secret": "plaid secret", "public_url": "http://test"}
    for k, v in keys.items():
        monkeypatch.setattr(settings, k, v)
    fake = FakePlaid()
    monkeypatch.setattr(plaid, "transport", httpx.MockTransport(fake))
    return fake


# --- the client ---


async def test_link_token_asks_only_for_transactions(fake):
    assert await plaid.create_link_token(uuid.uuid4()) == "link-1"
    body = fake.requests[-1]
    assert body["products"] == ["transactions"] and body["country_codes"] == ["US"]
    assert body["transactions"] == {"days_requested": 90}
    assert body["redirect_uri"] == "http://test/" and "webhook" not in body


async def test_reconnecting_uses_update_mode(fake):
    await plaid.create_link_token(uuid.uuid4(), "access-1")
    body = fake.requests[-1]
    assert body["access_token"] == "access-1" and "products" not in body and "transactions" not in body


async def test_sync_joins_pages(fake):
    fake.add(tx("t1", 1), tx("t2", 2), tx("t3", 3))
    r = await plaid.sync("access-1", None)
    assert [t["transaction_id"] for t in r.added] == ["t1", "t2", "t3"] and r.cursor == "c3" and r.ready


async def test_sync_starts_over_when_data_moves(fake):
    fake.add(tx("t1", 1), tx("t2", 2), tx("t3", 3))
    fake.move_once = True
    r = await plaid.sync("access-1", "c0")
    assert len(r.added) == 3 and fake.cursors == ["c0", "c2", "c0", "c2"]


async def test_errors_never_carry_secrets(fake, caplog):
    caplog.set_level(logging.DEBUG)
    fake.error = "INTERNAL_SERVER_ERROR"
    with pytest.raises(plaid.PlaidError) as e:
        await plaid.sync("access-1", None)
    assert e.value.code == "INTERNAL_SERVER_ERROR" and "INTERNAL_SERVER_ERROR" in caplog.text
    assert "access-1" not in caplog.text + str(e.value) and "plaid secret" not in caplog.text


# --- connecting ---


async def connect(api, start="90days", bank="ins_1"):
    body = {"public_token": "public-1", "institution_id": bank, "institution_name": f"Bank {bank}", "start": start}
    return await api.post("h/bank/connections", json=body)


async def banks(api) -> list[dict]:
    return (await api.get("h/bank")).json()["connections"]


async def stored() -> list[BankConnection]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(BankConnection).order_by(BankConnection.created_at)))


async def rows() -> list[BankTransaction]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(BankTransaction).order_by(BankTransaction.plaid_id)))


async def check(api) -> dict:
    r = await api.post("h/bank/sync")
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
async def danny(owner, sign_in):
    r = await owner.post("h/members", json={"name": "Danny", "email": "danny@example.com", "password": "correct horse 2"})
    assert r.status_code == 201, r.text
    return await sign_in("danny@example.com", "correct horse 2")


async def test_off_without_keys(owner):
    assert (await owner.get("h/bank")).json() == {"ready": False, "app_url": "", "sandbox": True, "connections": []}
    assert (await owner.post("h/bank/link", json={})).status_code == 503


async def test_token_is_encrypted_and_never_returned(owner, fake):
    assert (await owner.post("h/bank/link", json={})).json() == {"link_token": "link-1"}
    r = await connect(owner)
    assert r.status_code == 200 and "access-1" not in r.text
    [saved] = await stored()
    assert "access-1" not in saved.access_token


async def test_the_same_bank_twice_counts_its_accounts_once(owner, fake):
    # Plaid has made the second connection by now, so refusing it would leave it running with nobody able to end it.
    await connect(owner)
    await connect(owner)
    fake.add(tx("t1", 5))
    fake.add(tx("same", 5), token="access-2")
    await sync_banks({})
    assert [r.plaid_id for r in await rows()] == ["t1"]
    assert [c["accounts"][0]["shared"] for c in await banks(owner)] == [False, True]


async def test_only_the_person_who_connected_manages_it(owner, danny, fake):
    [c] = (await connect(owner)).json()["connections"]
    assert c["mine"] and c["institution"] == "Bank ins_1"
    [seen] = await banks(danny)
    assert seen["mine"] is False and seen["member_name"] == "Michael"
    path = f"h/bank/connections/{c['id']}"
    assert (await danny.delete(path)).status_code == 404
    assert (await danny.post(f"{path}/reconnected")).status_code == 404
    assert (await danny.post("h/bank/link", json={"connection_id": c["id"]})).status_code == 404


async def test_other_households_are_out_of_reach(owner, new_household, fake):
    [c] = (await connect(owner)).json()["connections"]
    other = await new_household("Other", "Pat")
    assert await banks(other) == []
    assert (await other.delete(f"h/bank/connections/{c['id']}")).status_code == 404


async def test_disconnecting_ends_the_access_at_plaid(owner, fake):
    [c] = (await connect(owner)).json()["connections"]
    assert (await owner.delete(f"h/bank/connections/{c['id']}")).status_code == 204
    assert await banks(owner) == [] and fake.removed == ["access-1"]


async def test_disconnecting_waits_until_plaid_can_be_told(owner, fake):
    [c] = (await connect(owner)).json()["connections"]
    fake.down = True
    assert (await owner.delete(f"h/bank/connections/{c['id']}")).status_code == 502
    assert len(await banks(owner)) == 1


async def test_disconnecting_a_bank_plaid_no_longer_knows(owner, fake):
    [c] = (await connect(owner)).json()["connections"]
    fake.error = "ITEM_NOT_FOUND"
    assert (await owner.delete(f"h/bank/connections/{c['id']}")).status_code == 204


async def test_reconnecting_keeps_the_cursor(owner, fake):
    fake.add(tx("t1", 1))
    [c] = (await connect(owner)).json()["connections"]
    await check(owner)
    fake.login_required = {"access-1"}
    assert (await check(owner))["connections"][0]["problem"] == "sign_in"
    assert (await owner.post("h/bank/link", json={"connection_id": c["id"]})).status_code == 200
    assert fake.requests[-1]["access_token"] == "access-1"
    fake.login_required = set()
    r = await owner.post(f"h/bank/connections/{c['id']}/reconnected")
    assert r.json()["connections"][0]["problem"] is None
    assert (await stored())[0].cursor == "c1" and fake.exchanged == 1


async def remove(member_id: str, ago: dt.timedelta):
    async with SessionLocal() as db:
        await db.execute(update(Member).where(Member.id == uuid.UUID(member_id)).values(removed_at=utcnow() - ago))
        await db.commit()


async def test_someone_who_leaves_stops_sharing_their_bank(owner, danny, fake):
    await connect(danny)
    fake.add(tx("t1", 1))
    await remove(danny.member["id"], dt.timedelta(minutes=10))
    fake.down = True
    await sync_banks({})
    assert len(await stored()) == 1  # kept until Plaid can be told
    fake.down = False
    await sync_banks({})
    assert await stored() == [] and fake.removed == ["access-1"] and await rows() == []


async def test_a_removal_can_be_undone_without_losing_the_bank(owner, danny, fake):
    await connect(danny)
    fake.add(tx("t1", 1))
    await remove(danny.member["id"], dt.timedelta(seconds=5))
    await sync_banks({})
    assert len(await stored()) == 1 and fake.removed == [] and await rows() == []


async def test_a_real_bank_is_not_forgotten_in_test_mode(owner, fake, monkeypatch):
    fake.prefix = "access-production-"
    [c] = (await connect(owner)).json()["connections"]
    fake.error = "INVALID_ACCESS_TOKEN"  # what Plaid says to a token from its other environment
    r = await owner.delete(f"h/bank/connections/{c['id']}")
    assert r.status_code == 409 and "HH_PLAID_ENV" in r.json()["detail"]
    assert len(await stored()) == 1


async def test_a_slow_answer_does_not_outlast_the_app(owner, fake, monkeypatch):
    async def slow(request):
        await asyncio.sleep(5)

    monkeypatch.setattr(plaid, "transport", httpx.MockTransport(slow))
    monkeypatch.setattr(plaid, "SECONDS", 0.05)
    assert (await connect(owner)).status_code == 502


# --- the hourly check ---


async def test_signs_dates_and_names(owner, fake):
    await connect(owner)
    fake.add(
        tx("t1", 42.5, day(2), authorized_date=day(4), merchant_name="Safeway"),
        tx("t2", -2500),
        tx("t3", 0.29),
    )
    await check(owner)
    a, b, c = await rows()
    assert (a.amount_cents, a.date.isoformat(), a.description, a.state) == (-4250, day(4), "Safeway", BankState.review)
    assert (b.amount_cents, b.description) == (250000, "NAME t2")
    assert c.amount_cents == -29


async def test_before_the_start_date_is_ignored(owner, fake):
    await connect(owner, "today")
    fake.add(tx("old", 1, day(3)), tx("new", 2, TODAY.isoformat()))
    # The household may be a day behind the test's clock.
    async with SessionLocal() as db:
        await db.execute(update(BankConnection).values(start_date=TODAY))
        await db.commit()
    await check(owner)
    assert [r.plaid_id for r in await rows()] == ["new"]


async def test_pending_then_posted_is_one_row(owner, fake):
    await connect(owner)
    fake.add(tx("p1", 20, pending=True))
    await check(owner)
    assert [(r.plaid_id, r.state) for r in await rows()] == [("p1", BankState.pending)]
    fake.add(tx("p1", 20), kind="removed")
    fake.add(tx("t1", 24))
    await check(owner)
    [r] = await rows()
    assert (r.plaid_id, r.state, r.amount_cents) == ("t1", BankState.review, -2400)


async def test_bank_corrections_replace_what_waits(owner, fake):
    await connect(owner)
    fake.add(tx("t1", 20))
    await check(owner)
    fake.add(tx("t1", 21), kind="modified")
    await check(owner)
    assert [r.amount_cents for r in await rows()] == [-2100]


async def test_catches_up_after_days_off(owner, fake):
    await connect(owner)
    fake.add(tx("t1", 1))
    assert await sync_banks({}) == 1
    fake.add(*[tx(f"t{n}", n) for n in range(2, 8)])
    assert await sync_banks({}) == 1
    assert await sync_banks({}) == 1
    assert [r.plaid_id for r in await rows()] == [f"t{n}" for n in range(1, 8)]


async def test_cursor_is_kept_only_with_its_rows(owner, fake, monkeypatch):
    await connect(owner)
    fake.add(tx("t1", 1))

    async def broken(*_):
        raise RuntimeError("no space")

    with monkeypatch.context() as m:
        m.setattr(service, "apply", broken)
        assert await sync_banks({}) == 0
    assert (await stored())[0].cursor is None
    assert await sync_banks({}) == 1
    assert len(await rows()) == 1


async def test_nothing_is_saved_until_plaid_is_ready(owner, fake):
    await connect(owner)
    fake.ready = False
    assert (await check(owner))["connections"][0]["synced_at"] is None
    assert (await stored())[0].cursor is None


async def test_one_bank_needing_sign_in_does_not_stop_another(owner, danny, fake):
    await connect(owner)
    await connect(danny, bank="ins_2")
    fake.login_required = {"access-1"}
    fake.add(tx("t1", 1), token="access-2")
    assert await sync_banks({}) == 1
    assert [c.problem for c in await stored()] == ["sign_in", None]
    assert len(await rows()) == 1


async def test_changed_secret_key(owner, fake, monkeypatch, caplog):
    [c] = (await connect(owner)).json()["connections"]
    monkeypatch.setattr(get_settings(), "secret_key", "another")
    assert await sync_banks({}) == 0
    assert (await banks(owner))[0]["problem"] == "key"
    assert (await owner.post("h/bank/link", json={"connection_id": c["id"]})).status_code == 409
    # Putting the key back is enough to carry on.
    monkeypatch.setattr(get_settings(), "secret_key", "a real key")
    assert await sync_banks({}) == 1
    assert (await banks(owner))[0]["problem"] is None
    monkeypatch.setattr(get_settings(), "secret_key", "another")
    assert (await owner.delete(f"h/bank/connections/{c['id']}")).status_code == 204
    assert "item-1" in caplog.text  # its access is still running at Plaid


@pytest.mark.parametrize("code, problem", [
    ("ITEM_NOT_FOUND", "ended"), ("INVALID_ACCESS_TOKEN", "ended"), ("USER_SETUP_REQUIRED", "sign_in"),
    ("ACCESS_NOT_GRANTED", "sign_in"), ("INTERNAL_SERVER_ERROR", None),
])
async def test_lasting_problems_are_told_from_outages(owner, fake, code, problem):
    await connect(owner)
    fake.error = code
    assert (await check(owner))["connections"][0]["problem"] == problem


async def shared_bank(owner, danny, fake):
    """Danny's connection reaches the household's checking account and one of Danny's own."""
    await connect(owner)
    await connect(danny)
    fake.accounts["access-2"] = [{**CHECKING, "account_id": "b1"}, {**CHECKING, "account_id": "b2", "mask": "2222"}]
    fake.add(tx("t1", 5))
    fake.add(tx("same", 5, account_id="b1"), tx("own", 6, account_id="b2"), token="access-2")


async def test_an_account_two_people_share_comes_in_once(owner, danny, fake):
    await shared_bank(owner, danny, fake)
    await sync_banks({})
    assert [r.plaid_id for r in await rows()] == ["own", "t1"]
    theirs = next(c for c in await banks(danny) if c["mine"])
    assert [a["shared"] for a in theirs["accounts"]] == [True, False]


async def test_a_shared_account_comes_in_once_whoever_is_read_first(owner, danny, fake):
    await shared_bank(owner, danny, fake)
    _, theirs = await stored()
    async with SessionLocal() as db:
        assert await service.sync_connection(db, theirs.id)
    await sync_banks({})
    await sync_banks({})
    assert [r.plaid_id for r in await rows()] == ["own", "same"]


async def test_a_shared_account_survives_the_other_connection(owner, danny, fake):
    await shared_bank(owner, danny, fake)
    await sync_banks({})
    [c] = [c for c in await banks(owner) if c["mine"]]
    await owner.delete(f"h/bank/connections/{c['id']}")
    await sync_banks({})
    await sync_banks({})
    assert [r.plaid_id for r in await rows()] == ["own", "same"]


async def test_accounts_that_only_end_alike_are_not_shared(owner, danny, fake):
    await connect(owner)
    await connect(danny)
    fake.accounts["access-2"] = [{**CHECKING, "account_id": "b1", "name": "Savings", "subtype": "savings"}]
    fake.add(tx("t1", 5))
    fake.add(tx("t2", 5, account_id="b1"), token="access-2")
    await sync_banks({})
    assert [r.plaid_id for r in await rows()] == ["t1", "t2"]


def test_database_errors_do_not_quote_transactions():
    assert engine.sync_engine.hide_parameters


def test_merchant_keys():
    assert service.merchant_key(tx("t", 1, merchant_entity_id="e1")) == "e1"
    assert service.merchant_key(tx("t", 1, merchant_name="Corner  Shop")) == "corner shop"
