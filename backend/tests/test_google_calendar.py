"""Google Calendar, against a stand-in for Google."""
import datetime as dt
import re
import uuid
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import pytest

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.events import EventEnvelope, EventTypes
from app.modules.google_calendar import client as google
from app.modules.google_calendar.jobs import sync_google_calendars
from app.modules.google_calendar.models import GoogleAccount
from app.modules.google_calendar.subscribers import forget_google_accounts

YEAR = dt.date.today().year


def timed(id, start, end, **more):
    return {"id": id, "iCalUID": f"{id}@google.com", "status": "confirmed", "summary": id,
            "start": {"dateTime": start}, "end": {"dateTime": end}, **more}


def all_day(id, start, end, **more):
    return {**timed(id, "", ""), "start": {"date": start}, "end": {"date": end}, **more}


class FakeGoogle:
    def __init__(self):
        self.email = "michael@gmail.com"
        self.scope = " ".join(google.SCOPES)
        self.events = {"michael@gmail.com": [], "family@group": []}
        self.revoked, self.refuse, self.down = [], False, False
        self.page = 2

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down")
        path = req.url.path
        if path == "/token":
            form = parse_qs(req.content.decode())
            if self.refuse:
                return httpx.Response(400, json={"error": "invalid_grant"})
            extra = {"refresh_token": "refresh-1"} if form["grant_type"] == ["authorization_code"] else {}
            return httpx.Response(200, json={"access_token": "access-1", "scope": self.scope, **extra})
        if path == "/revoke":
            self.revoked.append(parse_qs(req.content.decode())["token"][0])
            return httpx.Response(200, json={})
        assert req.headers["Authorization"] == "Bearer access-1" and req.method == "GET"
        if path.endswith("/calendarList"):
            return httpx.Response(200, json={"items": [
                {"id": self.email, "summary": self.email, "primary": True, "backgroundColor": "#9fe1e7"},
                {"id": "family@group", "summary": "Family", "backgroundColor": "#f83a22"},
            ]})
        calendar = unquote(re.search(r"/calendars/(.+)/events$", path)[1])
        rows, at = self.events[calendar], int(req.url.params.get("pageToken", 0))
        more = {"nextPageToken": str(at + self.page)} if at + self.page < len(rows) else {}
        return httpx.Response(200, json={"items": rows[at:at + self.page], **more})


@pytest.fixture
def fake(monkeypatch):
    settings = get_settings()
    for k, v in {"secret_key": "a real key", "google_client_id": "id", "google_client_secret": "secret", "public_url": "http://test"}.items():
        monkeypatch.setattr(settings, k, v)
    fake = FakeGoogle()
    monkeypatch.setattr(google, "transport", httpx.MockTransport(fake))
    return fake


async def agree(api, **answer) -> str:
    """Goes through Google's page and back. Returns what the app is told."""
    url = (await api.post("h/google/connect")).json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    r = await api.get("/api/google/callback", params={"state": state, "code": "code-1", **answer})
    assert r.status_code == 303
    return r.headers["location"].removeprefix("http://test/?google=")


async def mine(api) -> dict:
    return next(a for a in (await api.get("h/google")).json()["accounts"] if a["mine"])


async def show(api, name, shown=True):
    cal = next(c for c in (await mine(api))["calendars"] if c["name"] == name)
    r = await api.patch(f"h/google/calendars/{cal['id']}", json={"shown": shown})
    assert r.status_code == 200, r.text


async def events(api) -> list[dict]:
    r = await api.get("h/google/events", params={"start": f"{YEAR}-01-01", "end": f"{YEAR}-12-31"})
    assert r.status_code == 200, r.text
    return r.json()


async def test_off_until_set_up(owner):
    assert (await owner.get("h/google")).json() == {"ready": False, "app_url": "", "accounts": []}
    assert (await owner.post("h/google/connect")).status_code == 503


async def test_off_with_the_example_secret_key(owner, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "change-me")
    assert (await owner.post("h/google/connect")).status_code == 503


async def test_a_web_page_from_google_says_its_status(monkeypatch):
    page = httpx.MockTransport(lambda req: httpx.Response(502, text="<html>Bad gateway</html>"))
    monkeypatch.setattr(google, "transport", page)
    with pytest.raises(google.GoogleError, match="502"):
        await google.access_token("r")


async def test_only_asks_to_read(owner, fake):
    url = (await owner.post("h/google/connect")).json()["url"]
    asked = parse_qs(urlsplit(url).query)
    assert all(s.endswith(".readonly") for s in asked["scope"][0].split())
    assert asked["redirect_uri"] == ["http://test/api/google/callback"]


async def test_connect_choose_and_see_events(owner, fake):
    fake.events["family@group"] = [
        timed("Dinner", f"{YEAR}-07-04T01:00:00Z", f"{YEAR}-07-04T03:00:00Z", location="Home",
              description="Bring <b>pie</b><br>&amp; plates", htmlLink="https://www.google.com/calendar/event?eid=1"),
        all_day("Camp", f"{YEAR}-08-01", f"{YEAR}-08-04"),
        timed("Late show", f"{YEAR}-09-01T20:00:00-07:00", f"{YEAR}-09-02T00:00:00-07:00"),
    ]
    assert await agree(owner) == "connected"
    account = await mine(owner)
    # Nothing is shared until it is chosen.
    assert [(c["name"], c["shown"]) for c in account["calendars"]] == [("Michael's calendar", False), ("Family", False)]
    assert account["email"] == "michael@gmail.com" and await events(owner) == []

    await show(owner, "Family")
    got = await events(owner)
    # 1 AM in London is the evening before in Los Angeles; the camp covers three days; midnight ends the show.
    assert [(e["title"], e["date"][5:], e["time"]) for e in got] == [
        ("Dinner", "07-03", "18:00:00"), ("Camp", "08-01", None), ("Camp", "08-02", None), ("Camp", "08-03", None),
        ("Late show", "09-01", "20:00:00"),
    ]
    assert got[0] | {"id": ""} == {
        "id": "", "date": f"{YEAR}-07-03", "time": "18:00:00", "title": "Dinner", "where": "Home",
        "notes": "Bring pie\n& plates", "color": "#f83a22", "url": "https://www.google.com/calendar/event?eid=1",
        "calendars": ["Family"],
    }
    assert len({e["id"] for e in got}) == len(got)

    await show(owner, "Family", False)
    assert await events(owner) == []


async def test_long_events_are_clipped_to_the_days_asked_for(owner, fake):
    fake.events["family@group"] = [all_day("Trip", f"{YEAR - 1}-12-30", f"{YEAR}-01-03")]
    await agree(owner)
    await show(owner, "Family")
    assert [e["date"] for e in await events(owner)] == [f"{YEAR}-01-01", f"{YEAR}-01-02"]


async def test_private_and_declined_events(owner, fake):
    day = (f"{YEAR}-03-03T10:00:00-08:00", f"{YEAR}-03-03T11:00:00-08:00")
    fake.events["family@group"] = [
        timed("Doctor", *day, visibility="private", location="Clinic", description="secret", htmlLink="https://x"),
        timed("Skipped", *day, attendees=[{"self": True, "responseStatus": "declined"}]),
        timed("Office", *day, eventType="workingLocation"),
        timed("Gone", *day, status="cancelled"),
    ]
    await agree(owner)
    await show(owner, "Family")
    [e] = await events(owner)
    assert (e["title"], e["where"], e["notes"], e["url"]) == ("Busy", "", "", "")


async def test_sync_follows_changes_and_survives_an_outage(owner, fake):
    day = (f"{YEAR}-03-03T10:00:00-08:00", f"{YEAR}-03-03T11:00:00-08:00")
    fake.events["family@group"] = [timed("a", *day), timed("b", *day), timed("c", *day)]
    await agree(owner)
    await show(owner, "Family")
    before = {e["title"]: e["id"] for e in await events(owner)}
    fake.events["family@group"] = [timed("a", *day) | {"summary": "A moved"}, timed("c", *day), timed("d", *day)]
    assert await sync_google_calendars({}) == 1
    after = {e["title"]: e["id"] for e in await events(owner)}
    assert set(after) == {"A moved", "c", "d"} and after["A moved"] == before["a"]

    fake.down = True
    assert await sync_google_calendars({}) == 0
    assert len(await events(owner)) == 3 and not (await mine(owner))["needs_reconnect"]


async def test_reconnecting_after_google_ends_access(owner, fake):
    await agree(owner)
    await show(owner, "Family")
    fake.refuse = True
    await owner.post("h/google/sync")
    assert (await mine(owner))["needs_reconnect"] is True
    fake.refuse = False
    assert await agree(owner) == "connected"
    accounts = (await owner.get("h/google")).json()["accounts"]
    assert len(accounts) == 1 and not accounts[0]["needs_reconnect"]
    assert [c["shown"] for c in accounts[0]["calendars"]] == [False, True]  # their choice is kept


async def test_callback_only_for_who_asked(owner, fake, new_household):
    other = await new_household("Next door", "Sam")
    url = (await other.post("h/google/connect")).json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]

    async def outcome(api, **params):
        return (await api.get("/api/google/callback", params=params)).headers["location"].split("=")[1]

    assert await outcome(owner, state=state, code="x") == "expired"
    assert await outcome(owner, code="x") == "expired"
    assert await outcome(owner, state="²." , code="x") == "expired"
    assert await outcome(other, state=state, error="access_denied") == "cancelled"
    await other.post("/api/auth/sign-out")
    assert await outcome(other, state=state, code="x") == "signed-out"
    fake.scope = google.SCOPES[0]
    assert await agree(owner) == "incomplete"
    fake.down = True
    assert await agree(owner) == "failed"
    assert (await owner.get("h/google")).json()["accounts"] == []


async def test_two_members_sharing_one_calendar(owner, fake, sign_in, new_household):
    await owner.post("h/members", json={"name": "Jordan", "email": "jordan@example.com", "password": "correct horse 2"})
    jordan = await sign_in("jordan@example.com", "correct horse 2")
    fake.events["family@group"] = [timed("Dinner", f"{YEAR}-07-04T18:00:00Z", f"{YEAR}-07-04T19:00:00Z")]
    await agree(owner)
    await show(owner, "Family")
    await agree(jordan)
    await show(jordan, "Family")
    assert [(e["title"], e["calendars"]) for e in await events(owner)] == [("Dinner", ["Family"])]

    # Others see what is shared, not the address or the calendars left out, and can't change it.
    theirs = next(a for a in (await jordan.get("h/google")).json()["accounts"] if not a["mine"])
    assert (theirs["email"], [c["name"] for c in theirs["calendars"]]) == (None, ["Family"])
    assert (await jordan.delete(f"h/google/accounts/{theirs['id']}")).status_code == 404
    assert (await jordan.patch(f"h/google/calendars/{theirs['calendars'][0]['id']}", json={"shown": False})).status_code == 404
    assert await events(await new_household("Next door", "Sam")) == []

    # Same Google account for both, so access is only given up when the last one leaves.
    assert (await owner.delete(f"h/google/accounts/{theirs['id']}")).status_code == 204
    assert fake.revoked == [] and len(await events(owner)) == 1
    await forget_google_accounts_of(owner, jordan)
    assert fake.revoked == ["refresh-1"] and await events(owner) == []


async def forget_google_accounts_of(owner, member):
    event = EventEnvelope(
        type=EventTypes.MEMBER_REMOVED, household_id=uuid.UUID(owner.hid), payload={"member_id": member.member["id"]}
    )
    async with SessionLocal() as db:
        await forget_google_accounts(event, db)


async def test_token_is_stored_encrypted(owner, fake, monkeypatch):
    await agree(owner)
    async with SessionLocal() as db:
        [account] = (await db.scalars(GoogleAccount.__table__.select().with_only_columns(GoogleAccount.refresh_token))).all()
    assert "refresh-1" not in account
    monkeypatch.setattr(get_settings(), "secret_key", "another")
    assert await sync_google_calendars({}) == 0
    assert (await mine(owner))["needs_reconnect"] is True
