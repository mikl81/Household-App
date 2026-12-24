from datetime import timedelta, timezone

from sqlalchemy import select, update

from app.core.db import SessionLocal, utcnow
from app.core.models import Member, Session


async def test_health(owner):
    assert (await owner.get("/api/health")).json() == {"status": "ok"}


async def test_create_household_signs_in_first_member(owner):
    me = (await owner.get("/api/auth/me")).json()
    assert me["member"]["name"] == "Michael" and me["household"]["name"] == "Home"
    assert [m["name"] for m in (await owner.get("h/members")).json()] == ["Michael"]


async def test_sign_in_by_email_ignores_case(owner, sign_in, client):
    api = await sign_in(" Michael@Example.com ", "correct horse 1")
    assert api.member["name"] == "Michael" and api.member["email"] == "michael@example.com"
    r = await client().post("/api/auth/sign-in", json={"email": "michael@example.com", "password": "wrong"})
    assert r.status_code == 401
    # The name is no longer enough once the account has an email.
    r = await client().post("/api/auth/sign-in", json={"email": "Michael", "password": "correct horse 1"})
    assert r.status_code == 401


async def test_an_email_belongs_to_one_person_on_the_server(owner, new_household, client):
    taken = {"name": "Next door", "member_name": "Mike", "email": "MICHAEL@example.com", "password": "long enough"}
    assert (await client().post("/api/households", json=taken)).status_code == 409
    other = await new_household("Next door", "Sam")
    assert (await other.post("h/members", json={"name": "Mike", "email": "michael@example.com"})).status_code == 409
    sid = other.member["id"]
    assert (await other.patch(f"h/members/{sid}", json={"email": "michael@example.com"})).status_code == 409
    assert (await other.patch(f"h/members/{sid}", json={"email": ""})).status_code == 422
    r = await other.patch(f"h/members/{sid}", json={"email": "SAM@example.com"})  # their own, spelt differently
    assert r.status_code == 200 and r.json()["email"] == "sam@example.com"


async def test_same_name_and_password_in_two_households(new_household, client):
    a = await new_household("A")
    body = {"name": "B", "member_name": "Michael", "email": "other@example.com", "password": "correct horse 1"}
    b = (await client().post("/api/households", json=body)).json()
    r = await client().post("/api/auth/sign-in", json={"email": "other@example.com", "password": "correct horse 1"})
    assert r.json()["household"]["id"] == b["household"]["id"] != a.hid


async def _forget_emails():
    """Puts every account back to how it was before emails were added."""
    async with SessionLocal() as db:
        await db.execute(update(Member).values(email=None))
        await db.commit()


async def test_account_without_an_email_signs_in_by_name_until_it_has_one(owner, sign_in, client):
    await _forget_emails()
    old = await sign_in("michael", "correct horse 1")
    assert old.member["email"] is None
    r = await old.patch(f"h/members/{old.member['id']}", json={"email": "m@example.com"})
    assert r.json()["email"] == "m@example.com"
    await sign_in("m@example.com", "correct horse 1")
    r = await client().post("/api/auth/sign-in", json={"email": "Michael", "password": "correct horse 1"})
    assert r.status_code == 401


async def test_ambiguous_name_opens_neither_household(new_household, client):
    await new_household("A")
    body = {"name": "B", "member_name": "Michael", "email": "other@example.com", "password": "correct horse 1"}
    await client().post("/api/households", json=body)
    await _forget_emails()
    r = await client().post("/api/auth/sign-in", json={"email": "Michael", "password": "correct horse 1"})
    assert r.status_code == 409


async def test_a_password_needs_an_email(owner):
    assert (await owner.post("h/members", json={"name": "Ava", "password": "ava's pass"})).status_code == 422
    assert (await owner.post("h/members", json={"name": "Ava", "email": "not an email"})).status_code == 422
    ava = (await owner.post("h/members", json={"name": "Ava"})).json()
    assert (await owner.patch(f"h/members/{ava['id']}", json={"password": "ava's pass"})).status_code == 422
    r = await owner.patch(f"h/members/{ava['id']}", json={"email": "ava@example.com", "password": "ava's pass"})
    assert r.status_code == 200 and r.json()["has_password"]


async def test_sign_out(owner):
    assert (await owner.post("/api/auth/sign-out")).status_code == 204
    assert (await owner.get("/api/auth/me")).status_code == 401


async def test_csrf_required_for_writes(owner):
    r = await owner.client.post(f"/api/h/{owner.hid}/members", json={"name": "Ava"})
    assert r.status_code == 403


async def test_members_add_rename_remove(owner, sign_in):
    r = await owner.post("h/members", json={"name": "Jordan", "email": "jordan@example.com", "password": "jordan pass"})
    assert r.status_code == 201 and r.json()["has_password"]
    assert (await owner.post("h/members", json={"name": " jordan "})).status_code == 409
    ava = (await owner.post("h/members", json={"name": "Ava"})).json()
    assert not ava["has_password"]
    assert [m["name"] for m in (await owner.get("h/members")).json()] == ["Michael", "Jordan", "Ava"]

    jordan = await sign_in("jordan@example.com", "jordan pass")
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
    body = {"name": "Home", "member_name": "Sam", "email": "sam@example.com", "password": "long enough", "starter_categories": ["Rent", "Food", "Food", "Income"]}
    hid = (await c.post("/api/households", json=body)).json()["household"]["id"]
    assert [x["name"] for x in (await c.get(f"/api/h/{hid}/budget/categories")).json()] == ["Rent", "Food"]
    assert [a["amount_cents"] for a in (await c.get(f"/api/h/{hid}/budget/amounts")).json()] == [0, 0]


async def test_adding_a_removed_member_brings_them_back(owner, sign_in):
    ava = (await owner.post("h/members", json={"name": "Ava", "email": "ava@example.com", "password": "ava's pass"})).json()
    await owner.delete(f"h/members/{ava['id']}")
    back = await owner.post("h/members", json={"name": "ava"})
    assert back.status_code == 201 and back.json() == {**ava, "name": "ava"}  # spelt as it was typed this time
    await sign_in("ava@example.com", "ava's pass")


async def test_removed_members_email_can_be_used_by_someone_else(owner, new_household):
    ava = (await owner.post("h/members", json={"name": "Ava", "email": "ava@example.com", "password": "ava's pass"})).json()
    await owner.delete(f"h/members/{ava['id']}")
    await new_household("Ava's own", "Ava")
    back = (await owner.post("h/members", json={"name": "Ava"})).json()
    assert back["id"] == ava["id"] and back["email"] is None and not back["has_password"]


async def test_cannot_remove_yourself(owner):
    assert (await owner.delete(f"h/members/{owner.member['id']}")).status_code == 409
