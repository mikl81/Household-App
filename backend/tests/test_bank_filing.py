"""Filing bank transactions in the budget, against a stand-in for Plaid."""
import datetime as dt
import uuid

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.bank.filing import is_own_transfer
from app.modules.bank.jobs import sync_banks
from app.modules.bank.models import BankTransaction

from .test_bank import CHECKING, banks, connect, danny, day, fake, stored, tx  # noqa: F401 (fixtures)


def groceries(id, amount=42.5, n=1, **more):
    return tx(id, amount, day(n), merchant_name="Safeway", merchant_entity_id="safeway", **more)


async def cat(api, name="Groceries") -> str:
    return (await api.post("h/budget/categories", json={"name": name})).json()["id"]


async def typed(api, cents, n=1, category=None, what="Typed", code=201) -> str:
    row = {"date": day(n), "description": what, "category_id": category, "is_income": category is None, "amount_cents": cents}
    r = await api.post("h/budget/transactions", json=[row])
    assert r.status_code == code, r.text
    return r.json()[0]["id"]


async def budget(api) -> list[dict]:
    r = await api.get("h/budget/transactions", params={"start": day(120), "end": day(-10)})
    return r.json()


async def review(api) -> dict:
    r = await api.get("h/bank/review")
    assert r.status_code == 200, r.text
    return r.json()


async def file(api, row, action, code=200, **more):
    r = await api.post(f"h/bank/review/{row['id']}", json={"action": action, **more})
    assert r.status_code == code, r.text
    return r.json()


async def arrive(fake, *txs, kind="added", token="access-1"):
    fake.add(*txs, token=token, kind=kind)
    assert await sync_banks({}) >= 1


@pytest.fixture
async def bank(owner, fake):
    await connect(owner)
    return fake


@pytest.mark.parametrize("category,credit,aside", [
    ("TRANSFER_OUT_SAVINGS", False, True),
    ("TRANSFER_IN_ACCOUNT_TRANSFER", False, True),
    ("LOAN_PAYMENTS_CREDIT_CARD_PAYMENT", True, True),
    ("LOAN_PAYMENTS_CREDIT_CARD_PAYMENT", False, False),
    ("TRANSFER_OUT_TRANSFER_OUT_FROM_APPS", True, False),
    ("TRANSFER_OUT_WITHDRAWAL", True, False),
])
def test_own_transfers(category, credit, aside):
    assert is_own_transfer(category, credit) is aside


async def test_a_new_merchant_waits_and_adding_it_counts_it(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1", personal_finance_category={"detailed": "FOOD_AND_DRINK_GROCERIES"}))
    [row] = (await review(owner))["waiting"]
    assert row["account"] == "Checking ··1111" and row["amount_cents"] == -4250 and row["match"] is None
    assert row["suggestion"] == {"category_id": food, "is_income": False}
    assert await budget(owner) == []
    out = await file(owner, row, "add", category_id=food)
    [saved] = await budget(owner)
    assert out["transaction"] == saved and out["review"]["waiting"] == []
    assert (saved["description"], saved["date"], saved["amount_cents"], saved["source"]) == ("Safeway", day(1), -4250, "bank")


async def test_a_typed_row_is_offered_not_merged(owner, bank):
    typed_id = await typed(owner, -4250, 5, await cat(owner), "Groceries run")
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    assert row["match"]["id"] == typed_id and row["match"]["description"] == "Groceries run"
    assert len(await budget(owner)) == 1
    await file(owner, row, "link", transaction_id=typed_id)
    [saved] = await budget(owner)
    assert (saved["description"], saved["date"], saved["source"]) == ("Groceries run", day(5), "bank")


async def test_a_match_beats_a_familiar_merchant(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1", 1, 40), groceries("t2", 2, 30))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    await typed(owner, -4250, 2, food)
    await arrive(bank, groceries("t3"))
    [row] = (await review(owner))["waiting"]
    assert row["match"] and len(await budget(owner)) == 3


async def test_two_equal_purchases_match_one_typed_row_once(owner, bank):
    await typed(owner, -500, 1, await cat(owner))
    await arrive(bank, groceries("t1", 5), groceries("t2", 5))
    assert sorted(bool(r["match"]) for r in (await review(owner))["waiting"]) == [False, True]


async def test_the_nearest_day_wins(owner, bank):
    food = await cat(owner)
    far, near = await typed(owner, -500, 6, food), await typed(owner, -500, 3, food)
    await arrive(bank, groceries("t1", 5, 2))
    [row] = (await review(owner))["waiting"]
    assert row["match"]["id"] == near != far


async def test_six_days_apart_is_no_match(owner, bank):
    await typed(owner, -4250, 7, await cat(owner))
    await arrive(bank, groceries("t1"))
    assert (await review(owner))["waiting"][0]["match"] is None


@pytest.mark.parametrize("arrived,matches", [(-2487.13, True), (-2300, False)])
async def test_paycheck_near_the_expected_amount(owner, bank, arrived, matches):
    pay = await typed(owner, 250000)
    await arrive(bank, tx("pay", arrived))
    [row] = (await review(owner))["waiting"]
    assert bool(row["match"]) is matches
    await file(owner, row, "link", 200 if matches else 409, transaction_id=pay)
    [saved] = await budget(owner)
    assert saved["amount_cents"] == (248713 if matches else 250000) and saved["is_income"]


async def test_unticking_pay_the_bank_confirmed_keeps_the_money(owner, bank):
    body = {"type": "income", "date": day(1), "title": "Pay", "amount_cents": 250000}
    item = (await owner.post("h/calendar/items", json=body)).json()[0]["id"]
    await owner.patch(f"h/calendar/items/{item}", json={"done": True})
    await arrive(bank, tx("pay", -2487.13))
    [row] = (await review(owner))["waiting"]
    await file(owner, row, "link", transaction_id=row["match"]["id"])
    r = await owner.patch(f"h/calendar/items/{item}", json={"done": False})
    assert r.status_code == 200 and [t["amount_cents"] for t in await budget(owner)] == [248713]


async def test_undoing_a_link_puts_everything_back(owner, bank):
    body = {"type": "income", "date": day(1), "title": "Pay", "amount_cents": 250000}
    item = (await owner.post("h/calendar/items", json=body)).json()[0]["id"]
    await owner.patch(f"h/calendar/items/{item}", json={"done": True})
    before = await budget(owner)
    await arrive(bank, tx("pay", -2487.13))
    [row] = (await review(owner))["waiting"]
    await file(owner, row, "link", transaction_id=row["match"]["id"])
    await file(owner, row, "restore")
    assert await budget(owner) == before and (await review(owner))["waiting"] == [row]
    await owner.patch(f"h/calendar/items/{item}", json={"done": False})
    assert await budget(owner) == []  # the tick had added it, so unticking takes it back


async def test_third_time_files_itself(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1", 1, 20), groceries("t2", 2, 10))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    await arrive(bank, groceries("t3", 3))
    assert (await review(owner))["waiting"] == []
    assert [(t["amount_cents"], t["category_id"], t["source"]) for t in await budget(owner)][-1] == (-300, food, "bank")


async def test_different_categories_keep_waiting(owner, bank):
    food, fun = await cat(owner), await cat(owner, "Fun")
    await arrive(bank, groceries("t1", 1, 20), groceries("t2", 2, 10))
    newest, oldest = (await review(owner))["waiting"]
    await file(owner, oldest, "add", category_id=food)
    await file(owner, newest, "add", category_id=fun)
    await arrive(bank, groceries("t3", 3))
    [row] = (await review(owner))["waiting"]
    assert row["suggestion"]["category_id"] == fun  # the last one used


async def test_a_refund_is_not_filed_like_a_purchase(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1", 1, 20), groceries("t2", 2, 10))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    await arrive(bank, groceries("t3", -3))
    assert len((await review(owner))["waiting"]) == 1


async def test_payment_apps_always_ask(owner, bank):
    fun, app = await cat(owner, "Fun"), {"detailed": "TRANSFER_OUT_TRANSFER_OUT_FROM_APPS"}
    await arrive(bank, *(tx(f"v{n}", n, day(30 - n), merchant_name="Venmo", personal_finance_category=app) for n in (1, 2)))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=fun)
    await arrive(bank, tx("v3", 3, merchant_name="Venmo", personal_finance_category=app))
    [row] = (await review(owner))["waiting"]
    assert row["suggestion"]["category_id"] == fun


async def test_recategorising_teaches(owner, bank):
    food, dining = await cat(owner), await cat(owner, "Dining")
    await arrive(bank, groceries("t1", 1, 20), groceries("t2", 2, 10))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    for t in await budget(owner):
        await owner.patch(f"h/budget/transactions/{t['id']}", json={"category_id": dining})
    await arrive(bank, groceries("t3", 3))
    assert (await budget(owner))[-1]["category_id"] == dining


async def test_own_transfers_go_aside_and_can_come_back(owner, bank):
    move = {"detailed": "TRANSFER_OUT_SAVINGS"}
    await arrive(bank, tx("t1", 100, personal_finance_category=move))
    seen = await review(owner)
    assert seen["waiting"] == [] and len(seen["aside"]) == 1
    await file(owner, seen["aside"][0], "restore")
    seen = await review(owner)
    assert len(seen["waiting"]) == 1 and seen["aside"] == []
    await sync_banks({})
    await file(owner, seen["waiting"][0], "aside")
    assert await budget(owner) == []


async def test_filing_twice_adds_one(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    await file(owner, row, "add", category_id=food)
    await file(owner, row, "add", 409, category_id=food)
    assert len(await budget(owner)) == 1


async def test_undoing_an_add(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    added = (await file(owner, row, "add", category_id=food))["transaction"]
    out = await file(owner, row, "restore")
    assert out["removed"] == added["id"] and await budget(owner) == []
    assert [r["id"] for r in out["review"]["waiting"]] == [row["id"]]


async def test_deleted_rows_stay_deleted(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    added = (await file(owner, row, "add", category_id=food))["transaction"]
    await owner.delete(f"h/budget/transactions/{added['id']}")
    await arrive(bank, groceries("t1", 43), kind="modified")
    assert await budget(owner) == [] and (await review(owner))["waiting"] == []


async def test_bank_correction_respects_edits(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1"), groceries("t2", 7))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    mine = next(t for t in await budget(owner) if t["amount_cents"] == -700)
    await owner.patch(f"h/budget/transactions/{mine['id']}", json={"description": "Party food"})
    await arrive(bank, groceries("t1", 43), groceries("t2", 8), kind="modified")
    assert sorted((t["description"], t["amount_cents"]) for t in await budget(owner)) == [("Party food", -800), ("Safeway", -4300)]
    await owner.patch(f"h/budget/transactions/{mine['id']}", json={"amount_cents": -400})
    await arrive(bank, groceries("t2", 9), kind="modified")
    assert -400 in [t["amount_cents"] for t in await budget(owner)]


async def test_withdrawn_transaction(owner, bank):
    food = await cat(owner)
    linked = await typed(owner, -900, 1, food, "Linked")
    await arrive(bank, groceries("t1", 1), groceries("t2", 2), groceries("t3", 9))
    for row in (await review(owner))["waiting"]:
        if row["match"]:
            await file(owner, row, "link", transaction_id=linked)
        else:
            await file(owner, row, "add", category_id=food)
    edited = next(t for t in await budget(owner) if t["amount_cents"] == -200)
    await owner.patch(f"h/budget/transactions/{edited['id']}", json={"description": "Edited"})
    await arrive(bank, groceries("t1"), groceries("t2"), groceries("t3"), kind="removed")
    assert sorted(t["description"] for t in await budget(owner)) == ["Edited", "Linked"]


async def test_a_withdrawn_match_puts_the_paycheck_back(owner, bank):
    body = {"type": "income", "date": day(1), "title": "Pay", "amount_cents": 250000}
    item = (await owner.post("h/calendar/items", json=body)).json()[0]["id"]
    await owner.patch(f"h/calendar/items/{item}", json={"done": True})
    before = await budget(owner)
    await arrive(bank, tx("pay", -2487.13))
    [row] = (await review(owner))["waiting"]
    await file(owner, row, "link", transaction_id=row["match"]["id"])
    await arrive(bank, tx("pay", -2487.13), kind="removed")
    assert await budget(owner) == before
    await owner.patch(f"h/calendar/items/{item}", json={"done": False})
    assert await budget(owner) == []


async def test_a_purchase_is_never_filed_as_income(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1", 1, 20), groceries("t2", 2, 10))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    for t in await budget(owner):
        r = await owner.patch(f"h/budget/transactions/{t['id']}", json={"is_income": True, "category_id": None})
        assert r.status_code == 200
    await arrive(bank, groceries("t3", 3))
    [row] = (await review(owner))["waiting"]
    assert row["suggestion"] is None


async def test_nameless_transactions_always_ask(owner, bank):
    food = await cat(owner)
    await arrive(bank, tx("t1", 1, day(20), name=""), tx("t2", 2, day(10), name=""))
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    await arrive(bank, tx("t3", 3, name=""))
    [row] = (await review(owner))["waiting"]
    assert row["description"] == "Bank transaction" and row["suggestion"] is None


CARD = {**CHECKING, "account_id": "v1", "name": "Visa", "mask": "4444", "type": "credit", "subtype": "credit card"}
PAID = {"personal_finance_category": {"detailed": "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"}}


async def test_paying_a_card_that_is_not_connected_asks(owner, bank):
    bank.accounts["access-1"] = [CHECKING, CARD]
    await arrive(bank, tx("visa", 300, day(3), **PAID), tx("amex", 900, day(3), **PAID))
    assert len((await review(owner))["waiting"]) == 2  # the Visa's side hasn't come in yet
    await arrive(bank, tx("got", -300, account_id="v1", **PAID))
    seen = await review(owner)
    assert [r["description"] for r in seen["waiting"]] == ["NAME amex"] and len(seen["aside"]) == 2
    # That side is used up, so an equal payment to another card still asks.
    await arrive(bank, tx("amex2", 300, day(1), **PAID))
    assert len((await review(owner))["waiting"]) == 2


async def test_undoing_a_delete_keeps_the_tie_to_the_bank(owner, bank):
    food = await cat(owner)
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    old = (await file(owner, row, "add", category_id=food))["transaction"]
    await owner.delete(f"h/budget/transactions/{old['id']}")
    body = {k: old[k] for k in ("date", "description", "category_id", "is_income", "amount_cents")}
    r = await owner.post("h/bank/restored", json={"was": old["id"], "transaction": body})
    assert r.status_code == 201 and r.json()["source"] == "bank"
    await arrive(bank, groceries("t1", 43), kind="modified")
    assert [t["amount_cents"] for t in await budget(owner)] == [-4300]
    await arrive(bank, groceries("t2", 43))
    assert (await review(owner))["waiting"][0]["match"] is None


async def test_other_currency_only_waits(owner, bank):
    food = await cat(owner)
    await typed(owner, -4250, 1, food)
    await arrive(bank, groceries("t1", iso_currency_code="CAD", personal_finance_category={"detailed": "FOOD_AND_DRINK_GROCERIES"}))
    [row] = (await review(owner))["waiting"]
    assert row["currency"] == "CAD" and row["match"] is None and row["suggestion"] is None
    await file(owner, row, "add", 422, category_id=food)
    await file(owner, row, "aside")


async def test_money_out_is_never_income(owner, bank):
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    await file(owner, row, "add", 422, is_income=True)
    assert await budget(owner) == [] and len((await review(owner))["waiting"]) == 1


async def test_pending_ones_are_only_shown(owner, bank):
    await arrive(bank, groceries("t1", pending=True))
    seen = await review(owner)
    assert seen["waiting"] == [] and len(seen["pending"]) == 1 and await budget(owner) == []
    await file(owner, seen["pending"][0], "aside", 409)


async def test_other_households_are_out_of_reach(owner, new_household, bank):
    other = await new_household("Other", "Olive")
    theirs = await cat(other)
    their_row = await typed(other, -4250, 1, theirs)
    await arrive(bank, groceries("t1"))
    [row] = (await review(owner))["waiting"]
    assert row["match"] is None
    assert await review(other) == {"connected": False, "waiting": [], "pending": [], "aside": []}
    await file(other, row, "aside", 404)
    await file(owner, row, "link", 409, transaction_id=their_row)
    await file(owner, row, "add", 422, category_id=theirs)


# --- an account two people share, under two names ---


@pytest.fixture
async def twice(owner, danny, bank):
    """Danny's bank calls the household's checking account something else, so it is read twice."""
    food = await cat(owner)
    await connect(danny)
    bank.accounts["access-2"] = [{**CHECKING, "account_id": "b1", "name": "Joint"}]
    await arrive(bank, groceries("t1", 5))
    await arrive(bank, groceries("same", 5, account_id="b1"), token="access-2")
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    assert len(await budget(owner)) == 2
    return bank


async def say(api, same_as, account="b1", code=200):
    [c] = [c for c in await banks(api) if c["mine"]]
    r = await api.post(f"h/bank/connections/{c['id']}/accounts", json={"account_id": account, "same_as": same_as})
    assert r.status_code == code, r.text
    return r.json()


async def test_saying_an_account_is_shared_takes_it_out(owner, danny, twice):
    await say(danny, "a1")
    [left] = await budget(owner)
    [account] = [a for c in await banks(danny) if c["mine"] for a in c["accounts"]]
    assert account["shared"] and account["same_as"] == "a1"
    await arrive(twice, groceries("later", 6, account_id="b1"), token="access-2")
    assert await budget(owner) == [left] and (await review(owner))["waiting"] == []


async def test_an_edited_row_survives_that(owner, danny, twice):
    for t in await budget(owner):
        await owner.patch(f"h/budget/transactions/{t['id']}", json={"description": "Mine"})
    await say(danny, "a1")
    assert len(await budget(owner)) == 2


async def test_taking_it_back_reads_the_account_again(owner, danny, twice):
    await say(danny, "a1")
    await say(danny, None)
    await sync_banks({})
    # The other connection's purchase is linked already, so this one is new again.
    seen = (await review(owner))["waiting"]
    assert len(seen) + len(await budget(owner)) == 2


async def test_it_comes_back_when_the_other_connection_goes(owner, danny, twice):
    await say(danny, "a1")
    [c] = [c for c in await banks(owner) if c["mine"]]
    await owner.delete(f"h/bank/connections/{c['id']}")
    await sync_banks({})
    await sync_banks({})
    [row] = (await review(owner))["waiting"]
    assert row["match"] and len(await budget(owner)) == 1


async def test_a_wrong_guess_can_be_corrected(owner, danny, bank):
    await connect(danny)
    bank.accounts["access-2"] = [{**CHECKING, "account_id": "b1"}]
    await arrive(bank, groceries("t1", 5))
    await arrive(bank, groceries("t2", 6, account_id="b1"), token="access-2")
    assert len((await review(owner))["waiting"]) == 1
    await say(danny, None)
    await sync_banks({})
    await sync_banks({})
    assert len((await review(owner))["waiting"]) == 2


async def test_correcting_a_wrong_guess_keeps_both_accounts_coming(owner, danny, bank):
    await connect(danny)
    bank.accounts["access-2"] = [{**CHECKING, "account_id": "b1"}]
    await sync_banks({})
    await say(danny, None)
    for n in (1, 2):
        await arrive(bank, groceries(f"a{n}", n))
        await arrive(bank, groceries(f"b{n}", n + 10, account_id="b1"), token="access-2")
    assert len((await review(owner))["waiting"]) == 4


async def test_history_the_other_connection_never_reads_stays(owner, danny, fake):
    """The other one started later, so what came before is only here."""
    food = await cat(owner)
    await connect(danny)
    fake.add(groceries("old", 9, 30), groceries("new", 5, 0))
    await sync_banks({})
    for row in (await review(owner))["waiting"]:
        await file(owner, row, "add", category_id=food)
    await connect(owner, start="today")
    fake.accounts["access-2"] = [{**CHECKING, "account_id": "b1", "name": "Joint"}]
    fake.add(groceries("same", 5, 0, account_id="b1"), token="access-2")
    await sync_banks({})
    await say(danny, "b1", account="a1")
    assert [t["amount_cents"] for t in await budget(owner)] == [-900, -500]  # and the 5.00 only once


async def test_a_shared_account_still_brings_what_came_before_the_other(owner, danny, fake):
    await connect(owner, start="today")
    await sync_banks({})
    await connect(danny)
    fake.accounts["access-2"] = [{**CHECKING, "account_id": "b1"}]
    fake.add(groceries("old", 9, 30, account_id="b1"), groceries("same", 5, 0, account_id="b1"), token="access-2")
    await sync_banks({})
    assert [r["amount_cents"] for r in (await review(owner))["waiting"]] == [-900]


async def test_reading_everything_again_drops_what_the_bank_withdrew(owner, danny, twice):
    twice.accounts["access-2"].append({**CHECKING, "account_id": "b2", "mask": "9999", "type": "credit"})
    await arrive(twice, tx("p1", 60, account_id="b2", pending=True), token="access-2")
    await say(danny, "a1")
    await say(danny, None)
    twice.log["access-2"] = [("added", tx("p2", 60, account_id="b2"))]
    await sync_banks({})
    seen = await review(owner)
    assert seen["pending"] == [] and [r["description"] for r in seen["waiting"]] == ["NAME p2"]


async def test_only_a_real_other_account_at_the_same_bank(owner, danny, twice):
    await say(danny, "nope", code=422)
    await say(danny, "b1", code=422)
    await say(danny, "a1", account="a1", code=404)
    await say(danny, "a1")
    await say(owner, "b1", account="a1", code=422)  # then nobody would bring it in
