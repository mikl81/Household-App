from datetime import timedelta, timezone

from sqlalchemy import select, update

from app.core.db import SessionLocal, utcnow
from app.core.models import Session


async def test_health(owner):
    assert (await owner.get("/api/health")).json() == {"status": "ok"}


async def test_create_household_signs_in_first_member(owner):
    me = (await owner.get("/api/auth/me")).json()
    assert me["member"]["name"] == "Michael" and me["household"]["name"] == "Home"
    assert [m["name"] for m in (await owner.get("h/members")).json()] == ["Michael"]


async def test_sign_in_by_name_ignores_case(owner, sign_in, client):
    api = await sign_in("michael", "correct horse 1")
    assert api.member["name"] == "Michael"
    r = await client().post("/api/auth/sign-in", json={"name": "Michael", "password": "wrong"})
    assert r.status_code == 401


async def test_sign_out(owner):
    assert (await owner.post("/api/auth/sign-out")).status_code == 204
    assert (await owner.get("/api/auth/me")).status_code == 401


async def test_csrf_required_for_writes(owner):
    r = await owner.client.post(f"/api/h/{owner.hid}/members", json={"name": "Ava"})
    assert r.status_code == 403


async def test_members_add_rename_remove(owner, sign_in):
    r = await owner.post("h/members", json={"name": "Jordan", "password": "jordan pass"})
    assert r.status_code == 201 and r.json()["has_password"]
    assert (await owner.post("h/members", json={"name": " jordan "})).status_code == 409
    ava = (await owner.post("h/members", json={"name": "Ava"})).json()
    assert not ava["has_password"]
    assert [m["name"] for m in (await owner.get("h/members")).json()] == ["Michael", "Jordan", "Ava"]

    jordan = await sign_in("Jordan", "jordan pass")
    jid = jordan.member["id"]
    assert (await owner.patch(f"h/members/{jid}", json={"name": "Jo"})).json()["name"] == "Jo"
    assert (await owner.delete(f"h/members/{jid}")).status_code == 204
    assert [m["name"] for m in (await owner.get("h/members")).json()] == ["Michael", "Ava"]
    # Removed members are signed out and can't sign back in.
    assert (await jordan.get("/api/auth/me")).status_code == 401


async def test_other_household_is_404(owner, new_household):
    other = await new_household("Next door", "Sam")
    for path in ("members", "budget/categories", "calendar/items?start=2026-12-01&end=2026-12-31", "uploads"):
        r = await other.get(f"/api/h/{owner.hid}/{path}")
        assert r.status_code == 404, (path, r.status_code)


async def test_me_gives_the_csrf_token_back_after_a_reload(owner):
    r = await owner.get("/api/auth/me")
    assert r.json()["csrf_token"] == owner.csrf
    assert "hh_session=" in r.headers["set-cookie"]  # the cookie is renewed too


async def test_session_window_slides_on_reads(owner):
    old = utcnow() - timedelta(days=20)
    async with SessionLocal() as db:
        await db.execute(update(Session).values(last_seen_at=old, expires_at=old + timedelta(days=30)))
        await db.commit()
    await owner.get("h/members")
    async with SessionLocal() as db:
        s = await db.scalar(select(Session))
        assert s.expires_at.replace(tzinfo=timezone.utc) > utcnow() + timedelta(days=29)


async def test_new_household_gets_its_starter_categories(client):
    c = client()
    body = {"name": "Home", "member_name": "Sam", "password": "long enough", "starter_categories": ["Rent", "Food", "Food", "Income"]}
    hid = (await c.post("/api/households", json=body)).json()["household"]["id"]
    assert [x["name"] for x in (await c.get(f"/api/h/{hid}/budget/categories")).json()] == ["Rent", "Food"]
    assert [a["amount_cents"] for a in (await c.get(f"/api/h/{hid}/budget/amounts")).json()] == [0, 0]


async def test_adding_a_removed_member_brings_them_back(owner, sign_in):
    ava = (await owner.post("h/members", json={"name": "Ava", "password": "ava's pass"})).json()
    await owner.delete(f"h/members/{ava['id']}")
    back = await owner.post("h/members", json={"name": "ava"})
    assert back.status_code == 201 and back.json() == {**ava, "name": "ava"}  # spelt as it was typed this time
    await sign_in("Ava", "ava's pass")


async def test_cannot_remove_yourself(owner):
    assert (await owner.delete(f"h/members/{owner.member['id']}")).status_code == 409
