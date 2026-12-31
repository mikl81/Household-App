"""Income on the calendar: ticking it as received, and what that does to the budget."""
import asyncio
import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from app.core.db import SessionLocal, engine
from app.modules.budget.models import Transaction
from app.modules.google_calendar import sorting
from .test_google_calendar import YEAR, all_day, edit, fake, items, start, sync, weekly  # noqa: F401
from .test_import import _kept, _preview, _txs

TODAY = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()  # a new household's time zone


def day(n: int) -> str:
    return (TODAY + dt.timedelta(days=n)).isoformat()


async def pay(api, date=None, cents=250000, code=201, **more) -> dict:
    body = {"type": "income", "date": date or day(0), "title": "Paycheck", "amount_cents": cents, **more}
    r = await api.post("h/calendar/items", json=body)
    assert r.status_code == code, r.text
    return r.json()[0] if code == 201 else r.json()


async def patch(api, item, code=200, series=False, **changes):
    r = await api.patch(f"h/calendar/items/{item['id']}", params={"series": series}, json=changes)
    assert r.status_code == code, r.text
    return r.json()[0] if code == 200 else r.json()["detail"]


async def nearby(api) -> list[dict]:
    """Items around today, also across New Year."""
    return (await api.get("h/calendar/items", params={"start": day(-30), "end": day(30)})).json()


async def add(api, date, cents=250000, **more) -> dict:
    r = await api.post("h/budget/transactions", json=[{"date": date, "description": "ACME PAYROLL", "is_income": True, "amount_cents": cents, **more}])
    assert r.status_code == 201, r.text
    return r.json()[0]


async def test_tick_adds_and_untick_removes(owner):
    p = await pay(owner, day(-2), time="09:00", where="Bank", people=[{"name": "Michael"}])
    assert (p["time"], p["where"], p["people"][0]["name"], p["transaction_id"]) == (None, "", "Michael", None)
    got = await patch(owner, p, done=True, received={"amount_cents": 248000})
    [tx] = await _txs(owner)
    assert (tx["date"], tx["description"], tx["is_income"], tx["amount_cents"]) == (day(-2), "Paycheck", True, 248000)
    assert (got["done"], got["transaction_id"], got["made_transaction"], got["amount_cents"]) == (True, tx["id"], True, 250000)
    await patch(owner, p, done=True)  # ticked again elsewhere
    assert len(await _txs(owner)) == 1
    got = await patch(owner, p, done=False)
    assert (got["done"], got["transaction_id"], got["made_transaction"]) == (False, None, False)
    assert await _txs(owner) == []


@pytest.mark.parametrize("change", [{"done": False}, {"type": "event"}])
async def test_untick_keeps_what_the_bank_reported(owner, change):
    p = await patch(owner, await pay(owner), done=True)
    async with SessionLocal() as db:
        await db.execute(update(Transaction).values(source="bank"))
        await db.commit()
    got = await patch(owner, p, **change)
    assert (got["done"], got["transaction_id"], got["made_transaction"]) == (False, None, False)
    assert [t["id"] for t in await _txs(owner)] == [p["transaction_id"]]


async def test_needs_an_amount(owner):
    await pay(owner, cents=None, code=422)
    p = await pay(owner)
    assert (await owner.patch(f"h/calendar/items/{p['id']}", json={"amount_cents": None})).status_code == 422
    assert (await owner.patch(f"h/calendar/items/{p['id']}", json={"done": True, "received": {"amount_cents": 0}})).status_code == 422


async def test_early_pay_is_dated_today(owner):
    await patch(owner, await pay(owner, day(9)), done=True)
    assert [t["date"] for t in await _txs(owner)] == [day(0)]


async def test_uses_the_income_already_there(owner):
    far, near = await add(owner, day(-15)), await add(owner, day(-7))
    await add(owner, day(-16))
    p = await pay(owner, day(-10))
    got = await patch(owner, p, done=True)
    assert (got["transaction_id"], got["made_transaction"]) == (near["id"], False)
    # The next one can't take the same money.
    q = await pay(owner, day(-10), title="Danny's pay")
    assert (await patch(owner, q, done=True))["transaction_id"] == far["id"]
    await patch(owner, p, done=False)
    assert len(await _txs(owner)) == 3
    assert "no longer free" in await patch(owner, p, 422, done=True, received={"transaction_id": far["id"]})


async def test_asks_when_the_amount_is_close(owner):
    tx = await add(owner, day(-1), 251200)
    p = await pay(owner)
    assert "$2,512.00" in await patch(owner, p, 409, done=True)
    assert not (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()[0]["done"]
    got = await patch(owner, p, done=True, received={"transaction_id": tx["id"]})
    assert (got["transaction_id"], got["made_transaction"]) == (tx["id"], False)
    await patch(owner, p, done=False)
    assert (await patch(owner, p, done=True, received={"separate": True}))["made_transaction"]
    assert len(await _txs(owner)) == 2
    other = await pay(owner, title="Other", cents=100000)  # nothing like it, so nothing to ask
    assert (await patch(owner, other, done=True))["made_transaction"]


async def test_ticking_early_doesnt_take_the_last_pay(owner):
    old = await add(owner, day(-4))
    p = await pay(owner, day(10))
    assert "$2,500.00" in await patch(owner, p, 409, done=True)
    assert (await patch(owner, p, done=True, received={"separate": True}))["made_transaction"]
    await patch(owner, p, done=False)
    assert (await patch(owner, p, done=True, received={"transaction_id": old["id"]}))["transaction_id"] == old["id"]


async def test_late_pay(owner):
    tx = await add(owner, day(-1))
    p = await pay(owner, day(-20))
    assert "$2,500.00" in await patch(owner, p, 409, done=True)  # it could be the next pay, so it asks
    assert (await patch(owner, p, done=True, received={"transaction_id": tx["id"]}))["transaction_id"] == tx["id"]
    q = await pay(owner, day(-20), title="Other")
    await patch(owner, q, 422, done=True, received={"date": day(1)})
    await patch(owner, q, done=True)
    assert [t["date"] for t in await _txs(owner) if t["description"] == "Other"] == [day(0)]
    await patch(owner, q, done=False)
    await patch(owner, q, done=True, received={"date": day(-10)})
    assert [t["date"] for t in await _txs(owner) if t["description"] == "Other"] == [day(-10)]


async def test_ticking_again_with_something_else(owner):
    p = await pay(owner)
    await patch(owner, p, done=True, received={"amount_cents": 250000})
    await patch(owner, p, done=True, received={"amount_cents": 250000})
    assert "already marked as received, for $2,500.00" in await patch(owner, p, 409, done=True, received={"amount_cents": 240000})


async def test_only_this_households_income(owner, new_household):
    other = await new_household("Other", "Sam")
    theirs = await add(other, day(0))
    p = await pay(owner)
    await patch(owner, p, 422, done=True, received={"transaction_id": theirs["id"]})
    assert (await patch(owner, p, done=True))["made_transaction"]


async def test_deleting_either_side(owner):
    p = await pay(owner)
    got = await patch(owner, p, done=True)
    await owner.delete(f"h/calendar/items/{p['id']}")
    [tx] = await _txs(owner)
    # Undo finds the money again instead of adding it twice.
    back = await pay(owner, done=True, transaction_id=got["transaction_id"], made_transaction=True)
    assert (back["transaction_id"], back["made_transaction"]) == (tx["id"], True)
    again = await pay(owner, done=True, transaction_id=tx["id"], made_transaction=True)
    assert (again["transaction_id"], again["made_transaction"]) == (None, False)
    await owner.delete(f"h/budget/transactions/{tx['id']}")
    [a, b] = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()
    assert a["transaction_id"] is b["transaction_id"] is None and a["done"]
    await patch(owner, a, done=False)
    await patch(owner, b, done=False)


async def test_deleted_transaction_put_back(owner):
    p = await pay(owner)
    tx = (await patch(owner, p, done=True))["transaction_id"]
    await owner.delete(f"h/budget/transactions/{tx}")
    new = await add(owner, day(0), pay_for=p["id"], made_for_pay=True)
    [i] = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()
    assert (i["transaction_id"], i["made_transaction"]) == (new["id"], True)
    await patch(owner, p, done=False)
    assert await _txs(owner) == []
    await add(owner, day(0), pay_for=p["id"], made_for_pay=True)  # not received any more, so left alone
    [i] = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()
    assert i["transaction_id"] is None


async def test_changing_kind(owner):
    cat = (await owner.post("h/budget/categories", json={"name": "Fun"})).json()["id"]
    p = await pay(owner)
    await patch(owner, p, done=True)
    got = await patch(owner, p, type="bill", category_id=cat)
    assert (got["done"], got["transaction_id"], got["amount_cents"]) == (False, None, 250000)
    assert await _txs(owner) == []
    # A paid bill that was really pay is received, and the budget is left alone.
    await patch(owner, p, done=True)
    got = await patch(owner, p, type="income")
    assert (got["done"], got["transaction_id"], got["category_id"]) == (True, None, None)
    assert await _txs(owner) == []
    # Refiling the transaction as a refund lets go of the paycheck.
    await patch(owner, p, done=False)
    tx = (await patch(owner, p, done=True))["transaction_id"]
    assert (await owner.patch(f"h/budget/transactions/{tx}", json={"category_id": cat})).status_code == 200
    [i] = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()
    assert (i["transaction_id"], i["made_transaction"]) == (None, False)


async def test_repeats(owner):
    p = await pay(owner, repeat={"every": "biweekly", "until": day(28)})
    await patch(owner, p, done=True)
    await patch(owner, p, series=True, amount_cents=260000)
    rows = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(28)})).json()
    assert [(i["amount_cents"], i["done"]) for i in rows] == [(260000, True), (260000, False), (260000, False)]
    assert [t["amount_cents"] for t in await _txs(owner)] == [250000]


@pytest.mark.skipif(engine.dialect.name == "sqlite", reason="SQLite has no row locks")
async def test_two_people_ticking_at_once(owner):
    p = await pay(owner)
    url = f"h/calendar/items/{p['id']}"
    got = await asyncio.gather(*(owner.patch(url, json={"done": True}) for _ in range(4)))
    assert {r.status_code for r in got} == {200}
    assert len(await _txs(owner)) == 1


async def test_a_file_with_pay_already_ticked(owner):
    await patch(owner, await pay(owner, day(-3)), done=True)
    head = "Date,Description,Type,Category,Amount\n"
    file = f"{head}{day(-1)},ACME PAYROLL,Income,,2500\n{day(-1)},DANNY PAYROLL,Income,,2500\n{day(-9)},OLD PAY,Income,,2500\n"
    p = await _preview(owner, file)
    assert [t["already"] for t in p["transactions"]] == [True, False, False]
    # The same row in every way counts once, so it doesn't also hide someone else's pay.
    exact = await _preview(owner, f"{head}{day(-1)},DANNY PAYROLL,Income,,2500\n{day(-3)},Paycheck,Income,,2500\n")
    assert [t["already"] for t in exact["transactions"]] == [False, True]
    assert (await owner.post("h/budget/import", json=_kept(p))).is_success
    assert len(await _txs(owner)) == 3


async def test_a_file_with_nearly_the_same_pay(owner):
    await patch(owner, await pay(owner, day(-3)), done=True)
    head = "Date,Description,Type,Category,Amount\n"
    rows = f"{day(-3)},ACME,Income,,2512.34\n{day(-2)},DANNY,Income,,2490\n{day(-2)},FAR OFF,Income,,2700\n"
    p = await _preview(owner, head + rows)
    assert [t["already"] for t in p["transactions"]] == [False] * 3
    # One paycheck can only be one of them.
    assert [bool(t["ticked_pay"]) for t in p["transactions"]] == [True, False, False]
    assert p["transactions"][0]["ticked_pay"].startswith("Paycheck, $2,500.00 on ")
    # The same amount is chosen over a close one that comes first.
    p = await _preview(owner, f"{head}{day(-3)},ACME,Income,,2512.34\n{day(-1)},PAYROLL,Income,,2500\n")
    assert [(t["already"], bool(t["ticked_pay"])) for t in p["transactions"]] == [(False, False), (True, False)]
    assert (await owner.post("h/budget/import", json=_kept(p, include_already=True))).is_success


async def test_ticking_while_a_file_is_open(owner):
    p = await pay(owner, day(-3))
    file = await _preview(owner, f"Date,Description,Type,Category,Amount\n{day(-1)},ACME PAYROLL,Income,,2500\n")
    await patch(owner, p, done=True)
    assert (await owner.post("h/budget/import", json=_kept(file))).status_code == 409


async def test_imported_paychecks(owner, fake):
    await start(
        owner, fake,
        all_day("Paycheck $2,500", f"{YEAR}-01-05", f"{YEAR}-01-06"), all_day("Paycheck $2,500", f"{YEAR}-12-31", f"{YEAR + 1}-01-01", iCalUID="b"),
        all_day("ACME $900", f"{YEAR}-12-31", f"{YEAR + 1}-01-01"), all_day("ACME $900", f"{YEAR}-12-30", f"{YEAR}-12-31", iCalUID="c"),
    )
    pays = [i for i in await items(owner) if i["type"] == "income"]
    assert [(i["amount_cents"], i["done"], i["transaction_id"]) for i in pays] == [(250000, True, None), (250000, f"{YEAR}-12-31" < day(0), None)]
    assert await _txs(owner) == []
    acme = [i for i in await items(owner) if i["title"].startswith("ACME")]
    assert {i["type"] for i in acme} == {"bill"}
    await edit(owner, acme[0], type="income")
    await sync(owner)
    assert {(i["type"], i["amount_cents"]) for i in await items(owner) if i["title"].startswith("ACME")} == {("income", 90000)}


async def test_paychecks_imported_before_income_existed(owner, fake, monkeypatch):
    old = sorting.sort
    monkeypatch.setattr(sorting, "sort", lambda t, *a: sorting.B if sorting.amount_cents(t) else sorting.E)
    future = (TODAY + dt.timedelta(days=2)).isoformat()
    ends = (TODAY + dt.timedelta(days=3)).isoformat()
    await start(
        owner, fake, all_day("Paycheck $2,500", day(-20), day(-19)), all_day("Paycheck $2,400", future, ends),
        all_day("Paycheck", future, ends), all_day("Paycheck $10", day(-18), day(-17)),
    )
    before = {i["title"]: i for i in await nearby(owner)}
    assert [before[t]["type"] for t in ("Paycheck $2,500", "Paycheck $2,400", "Paycheck")] == ["bill", "bill", "event"]
    await edit(owner, before["Paycheck $10"], done=False)  # someone's own change keeps it as it was
    monkeypatch.setattr(sorting, "sort", old)
    await sync(owner)
    await sync(owner)
    after = {i["title"]: i for i in await nearby(owner)}
    assert {t: i["id"] for t, i in after.items()} == {t: i["id"] for t, i in before.items()}
    assert {t: (i["type"], i["amount_cents"], i["done"]) for t, i in after.items()} == {
        "Paycheck $2,500": ("income", 250000, True), "Paycheck $2,400": ("income", 240000, False),
        "Paycheck": ("income", None, False), "Paycheck $10": ("bill", 1000, False),
    }
    assert await _txs(owner) == []


async def test_amount_is_learned_and_a_received_one_stays(owner, fake):
    dates = [(TODAY + dt.timedelta(days=n)).isoformat() for n in (0, 1)]
    fake.events["family@group"] = []
    await start(owner, fake, *weekly("Paycheck", dates))
    [a, b] = await nearby(owner)
    assert (a["type"], a["amount_cents"], a["time"]) == ("income", None, None)
    assert "Enter the amount" in await patch(owner, a, 422, done=True)
    await patch(owner, a, done=True, received={"amount_cents": 200000})
    await sync(owner)
    [a, b] = await nearby(owner)
    assert (a["amount_cents"], a["done"], b["amount_cents"], b["done"]) == (200000, True, 200000, False)
    # Gone from Google: the received one stays, the other goes.
    fake.events["family@group"] = []
    await sync(owner)
    assert [i["id"] for i in await nearby(owner)] == [a["id"]]


async def test_retick_of_old_pay_survives_google(owner, fake):
    # In the middle of last year, which is always imported and always past.
    fake.events["family@group"] = []
    await start(owner, fake, all_day("Paycheck $2,500", f"{YEAR - 1}-06-05", f"{YEAR - 1}-06-06"))
    span = {"start": f"{YEAR - 1}-06-05", "end": f"{YEAR - 1}-06-05"}
    [i] = (await owner.get("h/calendar/items", params=span)).json()
    await edit(owner, i, done=False)
    await edit(owner, i, done=True)
    fake.events["family@group"] = []
    await sync(owner)
    [i] = (await owner.get("h/calendar/items", params=span)).json()
    assert i["transaction_id"]


async def test_linking_gives_the_amount(owner, fake):
    tx = await add(owner, day(0), 251200)
    await start(owner, fake, all_day("Paycheck", day(0), day(1)))
    [i] = (await owner.get("h/calendar/items", params={"start": day(0), "end": day(0)})).json()
    got = await patch(owner, i, done=True, received={"transaction_id": tx["id"]})
    assert (got["amount_cents"], got["transaction_id"], got["made_transaction"]) == (251200, tx["id"], False)


@pytest.mark.parametrize("title, kind", [
    ("Paycheck", "income"), ("Paycheck $2,500", "income"), ("Pay day", "income"), ("Salary payment", "income"), ("Direct deposit", "income"),
    ("Michael's paychecks", "income"), ("Payroll meeting", "event"), ("Payday party", "event"), ("Pay the sitter $80", "bill"),
    ("Payday loan payment", "bill"), ("Income tax $300", "bill"), ("Submit payroll", "task"), ("Netflix $15.99", "bill"),
])
def test_sorting(title, kind):
    assert sorting.sort(title).value == kind


def test_sorting_by_hand():
    assert sorting.label("Income: ACME") == (sorting.I, "ACME")
    assert sorting.sort("ACME", "Income").value == "income"
