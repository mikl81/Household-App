import pytest

from app.modules.budget.importers import CsvImportSource, to_cents


@pytest.mark.parametrize("raw,cents", [("12.34", 1234), ("$1,234.56", 123456), ("(12.00)", -1200), ("-0.10", -10)])
def test_to_cents(raw, cents):
    assert to_cents(raw) == cents


def test_csv_source():
    rows = CsvImportSource("date,description,amount\n2026-12-01,Coffee,-4.50\n").rows()
    assert rows[0].amount_cents == -450 and rows[0].description == "Coffee"


async def _setup(owner):
    base = f"/api/h/{owner.hid}/budget"
    acct = (await owner.post(f"{base}/accounts", json={"name": "Checking"})).json()
    cat = (await owner.post(f"{base}/categories", json={"name": "Groceries"})).json()
    return base, acct, cat


async def test_month_summary_feeds_pie_and_heatmap(owner):
    base, acct, cat = await _setup(owner)
    for day, amount, cid in [("2026-12-01", 250000, None), ("2026-12-03", -8000, cat["id"]), ("2026-12-03", -2000, None)]:
        r = await owner.post(f"{base}/transactions", json={
            "account_id": acct["id"], "category_id": cid, "posted_on": day, "amount_cents": amount, "description": "x"})
        assert r.status_code == 201, r.text
    s = (await owner.get(f"{base}/summary", params={"month": "2026-12-15"})).json()
    assert s["income_cents"] == 250000 and s["expense_cents"] == 10000
    assert s["by_category"][0] == {"category_id": cat["id"], "name": "Groceries", "spent_cents": 8000, "budgeted_cents": 0}
    assert {d["day"]: d["expense_cents"] for d in s["by_day"]}["2026-12-03"] == 10000


async def test_csv_import_dedupes(owner):
    base, acct, _ = await _setup(owner)
    # Two real coffees on one day are both kept; importing the file again adds nothing.
    csv = b"date,description,amount\n2026-12-01,Coffee,-4.50\n2026-12-01,Coffee,-4.50\n2026-12-02,Pay,1000\n"
    for expected in (3, 0):
        r = await owner.post(f"{base}/transactions/import-csv", data={"account_id": acct["id"]},
                             files={"file": ("t.csv", csv, "text/csv")})
        assert r.json()["imported"] == expected


async def test_bill_shows_on_calendar(owner, drain):
    base, acct, _ = await _setup(owner)
    r = await owner.post(f"{base}/bills", json={
        "name": "Rent", "amount_cents": 180000, "account_id": acct["id"],
        "dtstart": "2026-01-01", "rrule": "FREQ=MONTHLY;BYMONTHDAY=1"})
    assert r.status_code == 201
    await drain()
    month = (await owner.get(f"/api/h/{owner.hid}/calendar/month", params={"month": "2026-12-01"})).json()
    first = month["days"][0]["items"]
    assert [(i["kind"], i["title"], i["read_only"], i["amount_cents"]) for i in first] == [("bill", "Rent due", True, 180000)]
