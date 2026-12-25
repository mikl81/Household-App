async def _cat(api, name, cents=0, from_month=None):
    r = await api.post("h/budget/categories", json={"name": name, "amount_cents": cents, "from_month": from_month})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_categories_in_order_and_unique(owner):
    await _cat(owner, "Groceries")
    await _cat(owner, "Dining")
    assert (await owner.post("h/budget/categories", json={"name": "dining"})).status_code == 409
    assert (await owner.post("h/budget/categories", json={"name": "Income"})).status_code == 422
    assert (await owner.post("h/budget/categories", json={"name": "  "})).status_code == 422
    assert [c["name"] for c in (await owner.get("h/budget/categories")).json()] == ["Groceries", "Dining"]


async def test_amounts_hold_from_their_month(owner):
    dining = await _cat(owner, "Dining", 30000)
    r = await owner.put(f"h/budget/categories/{dining}/amounts", json={"from_month": "2026-11-15", "amount_cents": 25000})
    assert r.json()["from_month"] == "2026-11-01"
    plan = (await owner.get("h/budget/amounts")).json()
    assert [(a["from_month"], a["amount_cents"]) for a in plan] == [(None, 30000), ("2026-11-01", 25000)]
    # Undo puts the old plan back.
    await owner.put(f"h/budget/categories/{dining}/plan", json=[{"from_month": None, "amount_cents": 30000}])
    assert len((await owner.get("h/budget/amounts")).json()) == 1


async def test_transactions_income_and_spending(owner):
    food = await _cat(owner, "Groceries")
    r = await owner.post("h/budget/transactions", json=[
        {"date": "2026-12-03", "description": "Whole Foods", "category_id": food, "amount_cents": -8734},
        {"date": "2026-12-05", "description": "Paycheck", "is_income": True, "amount_cents": -250000},
    ])
    assert r.status_code == 201, r.text
    assert [(t["category_id"], t["is_income"], t["amount_cents"]) for t in r.json()] == [
        (food, False, -8734), (None, True, 250000),
    ]
    assert (await owner.post("h/budget/transactions", json=[
        {"date": "2026-12-03", "description": "No category", "amount_cents": -1}
    ])).status_code == 422

    pay = r.json()[1]["id"]
    t = (await owner.patch(f"h/budget/transactions/{pay}", json={"category_id": food})).json()
    assert (t["is_income"], t["category_id"]) == (False, food)
    txs = (await owner.get("h/budget/transactions", params={"start": "2026-12-01", "end": "2026-12-31"})).json()
    assert len(txs) == 2


async def test_removing_a_category_moves_transactions_and_bills(owner):
    fun, kids = await _cat(owner, "Fun", 5000), await _cat(owner, "Kids")
    await owner.post("h/budget/transactions", json=[
        {"date": "2026-12-03", "description": "Netflix", "category_id": fun, "amount_cents": -1549}
    ])
    await owner.post("h/calendar/items", json={
        "type": "bill", "date": "2026-12-09", "title": "Netflix", "amount_cents": 1549, "category_id": fun,
    })
    assert (await owner.delete(f"h/budget/categories/{fun}", params={"move_to": kids})).status_code == 204
    txs = (await owner.get("h/budget/transactions", params={"start": "2026-12-01", "end": "2026-12-31"})).json()
    items = (await owner.get("h/calendar/items", params={"start": "2026-12-01", "end": "2026-12-31"})).json()
    assert txs[0]["category_id"] == kids and items[0]["category_id"] == kids
    assert [c["name"] for c in (await owner.get("h/budget/categories")).json()] == ["Kids"]
    assert all(a["category_id"] == kids for a in (await owner.get("h/budget/amounts")).json())


async def test_category_usage_counts_every_month(owner):
    pets = (await owner.post("h/budget/categories", json={"name": "Pets"})).json()["id"]
    rows = [{"date": d, "description": "Vet", "category_id": pets, "amount_cents": -100} for d in ("2020-01-01", "2026-12-01")]
    await owner.post("h/budget/transactions", json=rows)
    bill = {"type": "bill", "date": "2030-01-01", "title": "Insurance", "amount_cents": 500, "category_id": pets}
    await owner.post("h/calendar/items", json=bill)
    assert (await owner.get(f"h/budget/categories/{pets}/usage")).json() == {"transactions": 2, "bills": 1}
