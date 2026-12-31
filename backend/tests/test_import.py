"""Importing a budget and transactions from Excel or CSV."""
import datetime as dt
import io
import uuid
from zoneinfo import ZoneInfo

import pytest
from openpyxl import Workbook, load_workbook

from sqlalchemy import update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.budget import spreadsheets
from app.modules.budget.models import Transaction
from app.modules.budget.spreadsheets import SheetError, read_cents, read_date, read_file, read_month

TX_HEAD = "Date,Description,Type,Category,Amount\n"
THIS_MONTH = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().replace(day=1)  # a new household's time zone


def book(**sheets) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def _cat(api, name, cents=0):
    return (await api.post("h/budget/categories", json={"name": name, "amount_cents": cents})).json()["id"]


async def _preview(api, data, code=200):
    data = data.encode() if isinstance(data, str) else data
    r = await api.post("h/budget/import/preview", files={"file": ("f", data)})
    assert r.status_code == code, r.text
    return r.json()


def _kept(p, include_already=False):
    return {
        "budget": p["budget"],
        "transactions": [{**t, "read_cents": t["amount_cents"]} for t in p["transactions"] if include_already or not t["already"]],
    }


async def _txs(api):
    return (await api.get("h/budget/transactions", params={"start": "2000-01-01", "end": "2100-01-01"})).json()


@pytest.mark.parametrize("raw,cents", [
    (42.5, 4250), (1.005, 101), (7, 700), ("$1,234.50", 123450), ("-$5", -500), ("$-5", -500), ("(42.50)", -4250), (".5", 50), ("−3", -300),
])
def test_amounts(raw, cents):
    assert read_cents(raw) == cents


@pytest.mark.parametrize("raw", ["12,50", "abc", "1.2.3", "--5", True, float("nan"), float("inf"), 1e300, "5 USD", "٣"])
def test_bad_amounts(raw):
    with pytest.raises(ValueError):
        read_cents(raw)


def test_dates_and_months():
    for raw in ("2026-12-05", "12/5/2026", "12/05/26", dt.datetime(2026, 12, 5, 9), "Dec 5, 2026"):
        assert read_date(raw) == dt.date(2026, 12, 5)
    for raw in ("2026-12", "12/2026", "December 2026", "Dec-26", dt.datetime(2026, 12, 9)):
        assert read_month(raw) == dt.date(2026, 12, 1)
    for raw in ("25/12/2026", "0206-12-05", 46000, "soon"):
        with pytest.raises(ValueError):
            read_date(raw)


def test_csv_from_other_programs():
    row = "2026-12-01;Café;;Fun;4.50\n"
    head = TX_HEAD.replace(",", ";")
    for data in ((head + row).encode("cp1252"), (head + row).encode("utf-16"), (head + row).encode("utf-8-sig")):
        assert read_file(data).transactions[0].description == "Café"


@pytest.mark.parametrize("data,says", [
    (b"", "no filled-in rows"),
    (b"PK\x03\x04 not a zip", "couldn't be opened"),
    (b"\xd0\xcf\x11\xe0....", "old .xls"),
    (b"\x89PNG\x00\x00", "isn't an Excel or CSV"),
    (b"a,b\n1,2\n", "headings"),
    (TX_HEAD.encode(), "no filled-in rows"),
    ((TX_HEAD + "2026-12-01,Café").encode() + b"\xff,,Fun,1\n", "damaged"),
    (b"Date,Date,Description,Category,Amount\n", "twice"),
    ((TX_HEAD + "2026-12-01,x,,Fun,1\n" * 2001).encode(), "more than 2,000"),
])
def test_files_that_cant_be_used(data, says):
    with pytest.raises(SheetError, match=says):
        read_file(data)


def test_a_broken_transactions_sheet_is_not_skipped_quietly():
    good = [["Category", "Monthly amount"], ["Fun", 5]]
    with pytest.raises(SheetError, match="Transactions sheet"):
        read_file(book(Budget=good, Transactions=[["Day", "What"], ["2026-12-01", "x"]]))
    assert read_file(book(Budget=good, Notes=[["hello"]])).ignored == ["Notes"]


def test_a_csv_may_start_with_pk():
    assert read_file(b"PK,Date,Description,Category,Amount\n1,2026-12-01,x,Fun,1\n").transactions[0].description == "x"


def test_the_whole_template_is_formatted():
    txs = load_workbook(io.BytesIO(spreadsheets.template_xlsx([])))["Transactions"]
    assert txs.cell(spreadsheets.MAX_ROWS + 1, 1).number_format == "yyyy-mm-dd"


async def test_too_big_a_file_names_the_limit(owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 2 * 1024 * 1024)
    assert "2 MB" in (await _preview(owner, b"x" * (2 * 1024 * 1024 + 1), code=413))["detail"]


async def test_templates_come_filled_in_and_change_nothing(owner):
    await _cat(owner, "Groceries", 60000)
    await _cat(owner, "=1+1", 1050)
    for name in ("household-budget.xlsx", "household-budget.csv"):
        r = await owner.get(f"h/budget/import/{name}")
        assert name in r.headers["content-disposition"]
        p = await _preview(owner, r.content)
        assert (p["budget"], p["transactions"], p["unchanged"], p["problems"], p["ignored"]) == ([], [], 2, [], [])
    wb = load_workbook(io.BytesIO((await owner.get("h/budget/import/household-budget.xlsx")).content))
    assert wb.sheetnames == ["How to", "Budget", "Transactions"]
    assert [c.value for c in wb["Transactions"][1]] == spreadsheets.TRANSACTION_COLUMNS
    assert (await owner.get("h/budget/import/household-transactions.csv")).content.decode("utf-8-sig").strip() == TX_HEAD.strip()
    assert (await owner.get("h/budget/import/other.xlsx")).status_code == 422


async def test_workbook_updates_budget_and_adds_transactions(owner):
    food = await _cat(owner, "Groceries", 60000)
    data = book(
        Budget=[["Category", "Monthly amount", "Starting month"], ["groceries", 650, None], ["Pets", 40, "2026-01"]],
        Transactions=[
            ["Date", "Description", "Type", "Category", "Amount"],
            [dt.date(2026, 12, 3), "Safeway", None, "GROCERIES", 87.34],
            [dt.date(2026, 12, 4), "Vet", "Spending", "pets", -20],
            [dt.date(2026, 12, 5), "Safeway", "Refund", "Groceries", 5],
            [dt.date(2026, 12, 6), "Paycheck", "Income", None, 2500],
            [dt.date(2026, 12, 7), "Mystery", None, "Grocries", 1],
        ],
    )
    p = await _preview(owner, data)
    assert p["problems"] == []
    assert [(b["category"], b["is_new"], b["from_month"], b["before_cents"], b["amount_cents"]) for b in p["budget"]] == [
        ("Pets", True, "2026-01-01", None, 4000), ("Groceries", False, THIS_MONTH.isoformat(), 60000, 65000),
    ]
    assert [(t["category"], t["amount_cents"]) for t in p["transactions"]] == [
        ("Groceries", -8734), ("Pets", -2000), ("Groceries", 500), (None, 250000), (None, -100),
    ]
    assert p["transactions"][4]["written_category"] == "Grocries"
    assert await _txs(owner) == []  # nothing is saved by looking

    # A row without a known category is refused, and takes everything else with it.
    assert (await owner.post("h/budget/import", json=_kept(p))).status_code == 422
    assert await _txs(owner) == []
    assert len((await owner.get("h/budget/categories")).json()) == 1

    p["transactions"][4]["category"] = "Groceries"
    r = await owner.post("h/budget/import", json=_kept(p))
    assert r.status_code == 204, r.text
    assert len(await _txs(owner)) == 5
    amounts = [a for a in (await owner.get("h/budget/amounts")).json() if a["category_id"] == food]
    assert [(a["from_month"], a["amount_cents"]) for a in amounts] == [(None, 60000), (THIS_MONTH.isoformat(), 65000)]

    again = await _preview(owner, data)
    assert again["budget"] == [] and all(t["already"] for t in again["transactions"])


async def test_same_purchase_twice_in_a_day(owner):
    await _cat(owner, "Fun")
    one = "2026-12-01,Coffee,,Fun,4.50\n"
    p = await _preview(owner, TX_HEAD + one)
    assert (await owner.post("h/budget/import", json=_kept(p))).status_code == 204
    # A second coffee is new; the first is already there.
    p = await _preview(owner, TX_HEAD + one + one.replace("Coffee", " coffee "))
    assert [t["already"] for t in p["transactions"]] == [True, False]
    kept = _kept(p)
    assert (await owner.post("h/budget/import", json=kept)).status_code == 204
    # Sending the same save again, as after a lost connection, adds nothing.
    assert (await owner.post("h/budget/import", json=kept)).status_code == 409
    assert len(await _txs(owner)) == 2


async def test_problems_name_the_row(owner):
    p = await _preview(owner, TX_HEAD + (
        "soon,A,,Fun,1\n2026-12-01,,,Fun,1\n2026-12-01,B,,Fun,\n2026-12-01,C,,Fun,0\n2026-12-01,D,Gift,Fun,1\n"
        "2026-12-01,E,Income,Fun,1\n2026-12-01,F,Spending,Income,1\n2026-12-01,G,Refund,Fun,-1\n"
    ))
    assert p["transactions"] == []
    assert [x.split(":")[0] for x in p["problems"]] == [f"Row {n}" for n in range(2, 10)]
    p = await _preview(owner, "Category,Monthly amount\nFun,\nIncome,5\nFun,-1\nPets,5\npets,6\n")
    assert len(p["problems"]) == 4


async def test_budget_rows_build_on_earlier_months(owner):
    await _cat(owner, "Fun", 100)
    p = await _preview(owner, "Category,Monthly amount,Starting month\nFun,1,2026-03\nFun,2,2026-01\nFun,1,2025-12\n")
    # December matches what is saved; March only differs because of January.
    assert [(b["from_month"], b["before_cents"], b["amount_cents"]) for b in p["budget"]] == [
        ("2026-01-01", 100, 200), ("2026-03-01", 200, 100),
    ]
    assert p["unchanged"] == 1


async def test_other_households_are_out_of_reach(owner, new_household):
    other = await new_household("Other", "Sam")
    r = await other.get(f"/api/h/{owner.hid}/budget/import/household-budget.xlsx")
    assert r.status_code == 404
    assert (await other.post(f"/api/h/{owner.hid}/budget/import", json={})).status_code == 404


# --- rows a bank reported ---


async def _from_bank(api, *rows):
    """Budget rows as the bank link saves them: (day in December 2025, description, cents)."""
    cat = await _cat(api, "Groceries")
    body = [{"date": f"2025-12-{d}", "description": w, "category_id": cat, "amount_cents": c} for d, w, c in rows]
    ids = [uuid.UUID(t["id"]) for t in (await api.post("h/budget/transactions", json=body)).json()]
    async with SessionLocal() as db:
        await db.execute(update(Transaction).where(Transaction.id.in_(ids)).values(source="bank"))
        await db.commit()


async def test_bank_rows_match_by_amount_and_nearby_date(owner):
    await _from_bank(owner, (22, "SAFEWAY #1234", -4250))
    p = await _preview(owner, TX_HEAD + "2025-12-20,Food run,Spending,Groceries,42.50\n2025-12-14,Food run,Spending,Groceries,42.50\n")
    assert [t["already"] for t in p["transactions"]] == [True, False]


async def test_a_bank_row_accounts_for_one_line(owner):
    await _from_bank(owner, (22, "SAFEWAY #1234", -4250))
    p = await _preview(owner, TX_HEAD + "2025-12-22,Food run,Spending,Groceries,42.50\n" * 2)
    assert sorted(t["already"] for t in p["transactions"]) == [False, True]


async def test_a_bank_row_found_by_its_own_words_is_used_up(owner):
    await _from_bank(owner, (22, "Safeway", -4250))
    p = await _preview(owner, TX_HEAD + "2025-12-21,Food run,Spending,Groceries,42.50\n2025-12-22,Safeway,Spending,Groceries,42.50\n")
    assert [t["already"] for t in p["transactions"]] == [False, True]


async def test_typed_rows_still_need_the_same_words(owner):
    cat = await _cat(owner, "Groceries")
    row = {"date": "2025-12-22", "description": "Safeway", "category_id": cat, "amount_cents": -4250}
    await owner.post("h/budget/transactions", json=[row])
    p = await _preview(owner, TX_HEAD + "2025-12-22,Food run,Spending,Groceries,42.50\n")
    assert [t["already"] for t in p["transactions"]] == [False]


async def test_saving_after_the_bank_added_one_is_refused(owner):
    p = await _preview(owner, TX_HEAD + "2025-12-20,Food run,Spending,Groceries,42.50\n")
    await _from_bank(owner, (22, "SAFEWAY #1234", -4250))
    assert (await owner.post("h/budget/import", json=_kept(p))).status_code == 409


async def test_the_nearest_line_gets_the_bank_row(owner):
    await _from_bank(owner, (22, "STARBUCKS", -500))
    p = await _preview(owner, TX_HEAD + "2025-12-18,Coffee,Spending,Groceries,5\n2025-12-22,Latte,Spending,Groceries,5\n")
    assert [t["already"] for t in p["transactions"]] == [False, True]
