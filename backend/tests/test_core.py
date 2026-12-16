import uuid

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Membership, OutboxEvent, Role


async def test_health(make_user):
    api = await make_user()
    r = await api.get("/api/health")
    assert r.json() == {"status": "ok"}


async def test_register_login_me(make_user):
    api = await make_user()
    assert (await api.get("/api/auth/me")).json()["email"] == "alex@example.com"
    r = await api.client.post("/api/auth/login", json={"email": "alex@example.com", "password": "wrong"})
    assert r.status_code == 401


async def test_unauthenticated_is_401(make_user):
    api = await make_user()
    api.client.cookies.clear()
    assert (await api.get("/api/households")).status_code == 401


async def test_csrf_required_for_writes(owner):
    r = await owner.client.post("/api/households", json={"name": "No CSRF"})
    assert r.status_code == 403


async def test_create_household_makes_owner_and_publishes_event(owner):
    members = (await owner.get(f"/api/h/{owner.hid}/members")).json()
    assert [m["role"] for m in members] == ["owner"]
    async with SessionLocal() as db:
        types = list(await db.scalars(select(OutboxEvent.type)))
    assert types == ["MemberJoined"]


async def test_other_household_is_404(owner, make_user):
    stranger = await make_user("sam@example.com", "Sam")
    for path in ("members", "budget/accounts", "calendar/month?month=2026-12-01", "chores", "notifications"):
        r = await stranger.get(f"/api/h/{owner.hid}/{path}")
        assert r.status_code == 404, (path, r.status_code)


async def test_child_cannot_see_budget(owner, make_user):
    kid = await make_user("kid@example.com", "Kid")
    async with SessionLocal() as db:
        db.add(Membership(household_id=uuid.UUID(owner.hid), user_id=uuid.UUID(kid.user["id"]), role=Role.child))
        await db.commit()
    assert (await kid.get(f"/api/h/{owner.hid}/budget/accounts")).status_code == 403
    assert (await kid.get(f"/api/h/{owner.hid}/chores")).status_code == 200
    assert (await kid.post(f"/api/h/{owner.hid}/invites", json={"email": "x@example.com"})).status_code == 403


async def test_invite_returns_token_once(owner):
    r = await owner.post(f"/api/h/{owner.hid}/invites", json={"email": "Partner@Example.com", "role": "adult"})
    assert r.status_code == 201
    assert r.json()["email"] == "partner@example.com" and r.json()["token"]
