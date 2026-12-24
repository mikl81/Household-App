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
