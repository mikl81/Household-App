async def _category(api, name="Utilities"):
    r = await api.post("h/budget/categories", json={"name": name, "amount_cents": 20000})
    return r.json()["id"]


async def test_add_event_with_people_and_tick_off(owner):
    await owner.post("h/members", json={"name": "Ava"})
    r = await owner.post("h/calendar/items", json={
        "type": "chore", "date": "2026-12-20", "time": "17:30", "title": "Feed the cat", "picture": "pet",
        "people": [{"name": "ava"}, {"name": "Sam the sitter"}],
    })
    assert r.status_code == 201, r.text
    [item] = r.json()
    assert [(p["name"], p["member_id"] is not None) for p in item["people"]] == [("Ava", True), ("Sam the sitter", False)]
    assert item["series_id"] is None and item["picture"] == "pet"

    r = await owner.patch(f"h/calendar/items/{item['id']}", json={"done": True})
    assert r.json()[0]["done"] is True
    items = (await owner.get("h/calendar/items", params={"start": "2026-12-01", "end": "2026-12-31"})).json()
    assert [(i["title"], i["done"], i["time"]) for i in items] == [("Feed the cat", True, "17:30:00")]


async def test_repeats_share_a_series(owner):
    r = await owner.post("h/calendar/items", json={
        "type": "task", "date": "2026-01-31", "title": "Pay rent", "repeat": {"every": "monthly", "until": "2026-04-30"},
    })
    items = r.json()
    assert [i["date"] for i in items] == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]
    assert len({i["series_id"] for i in items}) == 1 and {i["repeats"] for i in items} == {"Every month"}

    # Changing the series from the second one on leaves the first alone.
    r = await owner.patch(f"h/calendar/items/{items[1]['id']}", params={"series": True}, json={"title": "Rent"})
    assert [i["title"] for i in r.json()] == ["Rent", "Rent", "Rent"]
    assert (await owner.delete(f"h/calendar/items/{items[2]['id']}", params={"series": True})).status_code == 204
    left = (await owner.get("h/calendar/items", params={"start": "2026-01-01", "end": "2026-12-31"})).json()
    assert [(i["date"], i["title"]) for i in left] == [("2026-01-31", "Pay rent"), ("2026-02-28", "Rent")]


async def test_bill_needs_amount_and_category(owner):
    bad = await owner.post("h/calendar/items", json={"type": "bill", "date": "2026-12-01", "title": "Power"})
    assert bad.status_code == 422
    cat = await _category(owner)
    r = await owner.post("h/calendar/items", json={
        "type": "bill", "date": "2026-12-01", "title": "Power", "amount_cents": 8999, "category_id": cat,
        "people": [{"name": "Michael"}], "picture": "trash",
    })
    [bill] = r.json()
    assert (bill["amount_cents"], bill["category_id"], bill["people"], bill["picture"]) == (8999, cat, [], None)


async def test_other_households_category_is_refused(owner, new_household):
    other = await new_household("Next door", "Sam")
    cat = await _category(other)
    r = await owner.post("h/calendar/items", json={
        "type": "bill", "date": "2026-12-01", "title": "Power", "amount_cents": 100, "category_id": cat,
    })
    assert r.status_code == 422


async def test_changing_type_with_people(owner):
    cat = await _category(owner)
    [bill] = (await owner.post("h/calendar/items", json={
        "type": "bill", "date": "2026-12-01", "title": "Power", "amount_cents": 8999, "category_id": cat,
    })).json()
    [chore] = (await owner.post("h/calendar/items", json={
        "type": "chore", "date": "2026-12-02", "title": "Feed the cat", "picture": "pet",
    })).json()
    # Only the type and people are sent; the old amount, category and picture have to go by themselves.
    [event] = (await owner.patch(f"h/calendar/items/{bill['id']}", json={"type": "event", "people": [{"name": "Michael"}]})).json()
    assert (event["type"], event["amount_cents"], event["category_id"]) == ("event", None, None)
    [task] = (await owner.patch(f"h/calendar/items/{chore['id']}", json={"type": "task", "people": [{"name": "Michael"}]})).json()
    assert (task["type"], task["picture"], [p["name"] for p in task["people"]]) == ("task", None, ["Michael"])
