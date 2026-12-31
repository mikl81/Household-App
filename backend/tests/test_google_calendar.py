"""Google Calendar, against a stand-in for Google."""
import datetime as dt
import re
import uuid
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import pytest
from sqlalchemy import update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.events import EventEnvelope, EventTypes
from app.modules.calendar.models import Item
from app.modules.google_calendar import client as google
from app.modules.google_calendar import repeats, sorting
from app.modules.google_calendar.jobs import sync_google_calendars
from app.modules.google_calendar.models import GoogleAccount, GoogleImport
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
        self.rules = {}  # a repeating event's id -> its recurrence
        self.old_rules = {}  # the same, for ones Google leaves out when asked from a date on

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
        if req.url.params["singleEvents"] == "false":
            rules = self.rules | ({} if "timeMin" in req.url.params else self.old_rules)
            return httpx.Response(200, json={"items": [{"id": "single"}, *({"id": k, "recurrence": v} for k, v in rules.items())]})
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


async def show(api, name, shown=True, **more):
    cal = next(c for c in (await mine(api))["calendars"] if c["name"] == name)
    r = await api.patch(f"h/google/calendars/{cal['id']}", json={"shown": shown, **more})
    assert r.status_code == 200, r.text


async def items(api) -> list[dict]:
    r = await api.get("h/calendar/items", params={"start": f"{YEAR}-01-01", "end": f"{YEAR}-12-31"})
    assert r.status_code == 200, r.text
    return r.json()


async def one(api, title) -> dict:
    [found] = [i for i in await items(api) if i["title"] == title]
    return found


async def edit(api, item, **changes):
    r = await api.patch(f"h/calendar/items/{item['id']}", json=changes)
    assert r.status_code == 200, r.text


async def sync(api):
    r = await api.post("h/google/sync")
    assert r.status_code == 200, r.text


async def start(api, fake, *entries):
    fake.events["family@group"] = list(entries)
    assert await agree(api) == "connected"
    await show(api, "Family")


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


DAY = (f"{YEAR}-12-31T10:00:00-08:00", f"{YEAR}-12-31T11:00:00-08:00")  # never in the past


async def test_entries_become_items(owner, fake):
    fake.events["family@group"] = [
        timed("Dinner", f"{YEAR}-07-04T01:00:00Z", f"{YEAR}-07-04T03:00:00Z", location="Home",
              description="Bring <b>pie</b><br>&amp; plates"),
        all_day("Camp", f"{YEAR}-08-01", f"{YEAR}-08-04"),
        timed("Late show", f"{YEAR}-09-01T20:00:00-07:00", f"{YEAR}-09-02T00:00:00-07:00"),
    ]
    assert await agree(owner) == "connected"
    account = await mine(owner)
    # Nothing is imported until it is chosen.
    assert [(c["name"], c["shown"]) for c in account["calendars"]] == [("Michael's calendar", False), ("Family", False)]
    assert account["email"] == "michael@gmail.com" and await items(owner) == []

    await show(owner, "Family")
    got = await items(owner)
    # 1 AM in London is the evening before in Los Angeles; the camp covers three days; midnight ends the show.
    assert [(e["title"], e["date"][5:], e["time"]) for e in got] == [
        ("Dinner", "07-03", "18:00:00"), ("Camp", "08-01", None), ("Camp", "08-02", None), ("Camp", "08-03", None),
        ("Late show", "09-01", "20:00:00"),
    ]
    assert (got[0]["type"], got[0]["where"], got[0]["notes"], got[0]["source"]) == ("event", "Home", "Bring pie\n& plates", "google")
    assert len({i["series_id"] for i in got[1:4]}) == 1
    assert next(c for c in (await mine(owner))["calendars"] if c["name"] == "Family")["imported"] == {"event": 3}  # the camp counts once

    await sync(owner)
    assert await items(owner) == got  # the same items, not new ones


async def test_kinds_people_and_bills(owner, fake):
    for name in ("Utilities", "Housing"):
        await owner.post("h/budget/categories", json={"name": name})
    await owner.post("h/members", json={"name": "Ava"})
    await start(
        owner, fake, timed("Ava feed the cat", *DAY), timed("Mow the lawn", *DAY), timed("Pick up prescription", *DAY),
        timed("Renew passport", *DAY), timed("Electric bill $1,084.50", *DAY, location="Online"), timed("Mortgage", *DAY),
        timed("Chore: Homework", *DAY), timed("Old chore: dishes", *DAY), timed("Gas card due", *DAY),
        timed("Laundry", f"{YEAR - 1}-01-05T10:00:00-08:00", f"{YEAR - 1}-01-05T11:00:00-08:00"),
    )
    got = {i["title"]: i for i in await items(owner)}
    assert {k: v["type"] for k, v in got.items()} == {
        "Ava feed the cat": "event", "Mow the lawn": "chore", "Pick up prescription": "errand", "Renew passport": "task",
        "Electric bill $1,084.50": "bill", "Mortgage": "bill", "Homework": "chore", "Old chore: dishes": "chore",
        "Gas card due": "bill",
    }
    assert [p["name"] for p in got["Ava feed the cat"]["people"]] == ["Ava"]
    names = {c["id"]: c["name"] for c in (await owner.get("h/budget/categories")).json()}
    power, mortgage = got["Electric bill $1,084.50"], got["Mortgage"]
    assert (power["amount_cents"], names[power["category_id"]], power["where"], power["time"]) == (108450, "Utilities", "", None)
    # Nothing is made up: the amount waits for someone, and the bill can be ticked and edited meanwhile.
    assert (mortgage["amount_cents"], names[mortgage["category_id"]]) == (None, "Housing")
    await edit(owner, mortgage, done=True, notes="x")
    r = await owner.patch(f"h/calendar/items/{mortgage['id']}", json={"amount_cents": -5})
    assert r.status_code == 422
    r = await owner.get("h/calendar/items", params={"start": f"{YEAR - 1}-01-01", "end": f"{YEAR - 1}-12-31"})
    assert [(i["title"], i["done"]) for i in r.json()] == [("Laundry", True)]  # long past, so not "missed"


async def test_own_calendar_names_its_owner(owner, fake):
    fake.events["michael@gmail.com"] = [timed("Haircut", *DAY)]
    await agree(owner)
    await show(owner, "Michael's calendar")
    assert [p["name"] for p in (await one(owner, "Haircut"))["people"]] == ["Michael"]


async def test_changes_here_stay_and_the_rest_follows_google(owner, fake):
    await start(owner, fake, timed("a", *DAY, location="Old"), timed("b", *DAY), timed("c", *DAY), timed("d", *DAY))
    before = {i["title"]: i for i in await items(owner)}
    await edit(owner, before["a"], title="Mine", type="task")
    await edit(owner, before["b"], notes="Bring cake")
    assert (await owner.delete(f"h/calendar/items/{before['c']['id']}")).status_code == 204

    fake.events["family@group"] = [timed("a", *DAY, location="New") | {"summary": "Theirs"}, timed("c", *DAY), timed("e", *DAY)]
    assert await sync_google_calendars({}) == 1
    after = {i["title"]: i for i in await items(owner)}
    # Changed here: kept. Changed only in Google: followed. Deleted here: stays deleted.
    # Deleted in Google: gone, unless someone changed it here.
    assert set(after) == {"Mine", "b", "e"}
    assert (after["Mine"]["id"], after["Mine"]["type"], after["Mine"]["where"]) == (before["a"]["id"], "task", "New")

    fake.down = True
    assert await sync_google_calendars({}) == 0
    assert len(await items(owner)) == 3 and not (await mine(owner))["needs_reconnect"]


def weekly(title, days, time="10", uid="s@google.com"):
    return [
        timed(title, f"{day}T{time}:00:00-08:00", f"{day}T{time}:30:00-08:00", iCalUID=uid, recurringEventId="s",
              originalStartTime={"dateTime": f"{day}T{time}:00:00-08:00"}) | {"id": f"s_{day}_{time}"}
        for day in days
    ]


async def test_fixing_one_fixes_the_rest(owner, fake):
    days = [f"{YEAR + 1}-02-0{n}" for n in (1, 2, 3)]
    await owner.post("h/budget/categories", json={"name": "Fun"})
    [fun] = (await owner.get("h/budget/categories")).json()
    await start(owner, fake, *weekly("Piano", days))

    async def rows():
        r = await owner.get("h/calendar/items", params={"start": f"{YEAR + 1}-01-01", "end": f"{YEAR + 1}-12-31"})
        return r.json()

    first, second, _ = await rows()
    await edit(owner, first, type="chore")
    await sync(owner)
    assert [i["type"] for i in await rows()] == ["chore"] * 3
    await edit(owner, first, type="event")
    await sync(owner)
    assert [i["type"] for i in await rows()] == ["event"] * 3

    # A bill filled in once fills in the others, and later changes to one leave the others alone.
    await edit(owner, first, type="bill")
    await sync(owner)
    await edit(owner, second, amount_cents=4500, category_id=fun["id"])
    await sync(owner)
    assert [(i["type"], i["amount_cents"], i["category_id"]) for i in await rows()] == [("bill", 4500, fun["id"])] * 3
    await edit(owner, second, amount_cents=5000)
    await sync(owner)
    assert [i["amount_cents"] for i in await rows()] == [4500, 5000, 4500]

    # Moving the whole series in Google renames every date's id. The items carry on.
    fake.events["family@group"] = weekly("Piano", days, time="14", uid="s2@google.com")
    ids = [i["id"] for i in await rows()]
    await owner.delete(f"h/calendar/items/{ids[2]}")
    await sync(owner)
    assert [i["id"] for i in await rows()] == ids[:2]


async def test_repeats_work_like_the_apps_own(owner, fake):
    fake.rules = {"s": ["EXDATE:20260101", "RRULE:FREQ=WEEKLY;BYDAY=TU"]}
    days = [f"{YEAR + 1}-02-{n:02}" for n in (1, 8, 15, 22)]
    await start(owner, fake, *weekly("Piano", days))

    async def rows():
        r = await owner.get("h/calendar/items", params={"start": f"{YEAR + 1}-01-01", "end": f"{YEAR + 1}-12-31"})
        return r.json()

    before = await rows()
    assert len({i["series_id"] for i in before}) == 1 and {i["repeats"] for i in before} == {"Every week"}
    [family] = [c for c in (await mine(owner))["calendars"] if c["name"] == "Family"]
    assert family["imported"] == {"event": 1}

    # Changing it from one date on leaves the date before alone, and dates Google adds later follow.
    r = await owner.patch(f"h/calendar/items/{before[1]['id']}", params={"series": True}, json={"title": "Piano, Ava", "where": "Studio"})
    assert len(r.json()) == 3
    days += [f"{YEAR + 1}-03-01", f"{YEAR + 1}-03-08"]
    fake.events["family@group"] = weekly("Piano", days)
    await sync(owner)
    assert [(i["title"], i["where"]) for i in await rows()] == [("Piano", "")] + [("Piano, Ava", "Studio")] * 5

    # A change to one date stays on that date.
    await edit(owner, (await rows())[-1], notes="Recital")
    days.append(f"{YEAR + 1}-03-15")
    fake.events["family@group"] = weekly("Piano", days)
    await sync(owner)
    assert [i["notes"] for i in await rows()][-2:] == ["Recital", ""]

    # Deleting it from one date on also covers dates that Google adds later.
    r = await owner.delete(f"h/calendar/items/{(await rows())[2]['id']}", params={"series": True})
    assert r.status_code == 204
    fake.events["family@group"] = weekly("Piano", days + [f"{YEAR + 1}-03-22"])
    await sync(owner)
    await sync(owner)
    assert [i["date"] for i in await rows()] == days[:2]


async def test_items_imported_before_repeats_were_known(owner, fake):
    days = [f"{YEAR + 1}-02-{n:02}" for n in (1, 8, 15, 22)]
    await start(owner, fake, *weekly("Piano", days))
    async with SessionLocal() as db:  # as the version before left them
        await db.execute(update(Item).values(repeats=None))
        await db.execute(update(GoogleImport).values(series_id=None))
        await db.commit()
    url = "h/calendar/items", {"start": f"{YEAR + 1}-01-01", "end": f"{YEAR + 1}-12-31"}
    first, second, third, _ = before = (await owner.get(url[0], params=url[1])).json()
    await edit(owner, first, title="Mine")
    await edit(owner, second, type="chore", done=True)
    await owner.delete(f"h/calendar/items/{third['id']}")

    fake.old_rules = {"s": ["RRULE:FREQ=WEEKLY;INTERVAL=2"]}
    await sync(owner)
    after = (await owner.get(url[0], params=url[1])).json()
    assert [i["id"] for i in after] == [before[n]["id"] for n in (0, 1, 3)]
    assert {i["repeats"] for i in after} == {"Every 2 weeks"} and {i["series_id"] for i in after} == {first["series_id"]}
    assert (after[0]["title"], after[1]["type"], after[1]["done"]) == ("Mine", "chore", True)


@pytest.mark.parametrize("rule, words", [
    ("FREQ=WEEKLY;BYDAY=TU", "Every week"), ("FREQ=WEEKLY;WKST=SU;INTERVAL=2;BYDAY=TU", "Every 2 weeks"),
    ("FREQ=WEEKLY;BYDAY=FR,MO,WE", "Every week on Monday, Wednesday and Friday"),
    ("FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", "Every weekday"), ("FREQ=DAILY;COUNT=5", "Every day"),
    ("FREQ=MONTHLY", "Every month"), ("FREQ=MONTHLY;BYDAY=2TU", "Every month on the 2nd Tuesday"),
    ("FREQ=MONTHLY;BYDAY=-1FR", "Every month on the last Friday"), ("FREQ=MONTHLY;BYDAY=TU;BYSETPOS=3", "Every month on the 3rd Tuesday"),
    ("FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=15", "Every 3 months"), ("FREQ=MONTHLY;BYMONTHDAY=-1", "Every month on the last day"),
    ("FREQ=MONTHLY;BYDAY=1MO,3MO", "Several times a month"), ("FREQ=MONTHLY;BYMONTHDAY=1,15", "Several times a month"),
    ("FREQ=YEARLY", "Every year"), ("FREQ=HOURLY", "Yes"),
])
def test_repeats_in_words(rule, words):
    assert repeats.describe([f"RRULE:{rule}"]) == words
    assert repeats.describe(None) == repeats.describe(["RDATE:20260101"]) == "Yes"


def spaced(first, *gaps):
    days = [dt.date.fromisoformat(first)]
    for gap in gaps:
        days.append(days[-1] + dt.timedelta(days=gap))
    return days


def on(*days):
    return [dt.date.fromisoformat(d) for d in days]


@pytest.mark.parametrize("dates, words", [
    # Evenly spaced
    (spaced("2027-01-05", 7, 7), "Every week"), (spaced("2027-01-05", 14, 14, 14), "Every 2 weeks"),
    (spaced("2027-01-05", 182, 182), "Every 26 weeks"),
    (spaced("2027-01-05", 1, 1, 1), "Every day"), (spaced("2027-01-05", 3, 3, 3), "Every 3 days"),
    # By the month: the same day, the last day, or the same weekday
    (on("2027-01-02", "2027-02-02", "2027-03-02"), "Every month"), (on("2027-07-01", "2027-08-01", "2027-09-01"), "Every month"),
    (on("2027-01-30", "2027-02-28", "2027-03-30"), "Every month"),
    (on("2027-01-31", "2027-02-28", "2027-03-31"), "Every month on the last day"),
    (on("2027-01-15", "2027-04-15", "2027-07-15"), "Every 3 months"), (on("2026-05-06", "2027-05-06", "2028-05-06"), "Every year"),
    (spaced("2027-01-11", 28, 28, 35, 28, 35), "Every month on the 2nd Monday"),
    (on("2027-01-29", "2027-02-26", "2027-03-26", "2027-04-30"), "Every month on the last Friday"),
    # Several days a week, or different days in alternate weeks
    (spaced("2027-01-04", *[1, 1, 1, 1, 3] * 3), "Every weekday"),
    (spaced("2027-01-04", *[2, 5] * 3), "Every week on Monday and Wednesday"),
    (spaced("2027-01-06", *[6, 8] * 3), "Every 2 weeks: Wed, then Tue"),
    (spaced("2027-01-07", *[1, 1, 4, 1, 1, 1, 5] * 3), "Every 2 weeks: Thu, Fri and Sat, then Wed, Thu, Fri and Sat"),
    # Some dates left out
    (spaced("2027-01-05", 14, 14, 28, 14, 14), "Every 2 weeks, with breaks"),
    (spaced("2027-01-05", 7, 7, 21, 7, 7), "Every week, with breaks"),
    (on("2027-01-03", "2027-02-03", "2027-06-03", "2027-07-03"), "Every month, with breaks"),
    (spaced("2027-04-05", 28, 126, 28), "Every month on the 1st Monday, with breaks"),
    (on("2027-01-02", "2027-05-02", "2027-06-02", "2027-07-02", "2027-11-02", "2027-12-02"), "Every month, with breaks"),
    # No pattern, or too few dates to tell
    ([], "Yes"), (spaced("2027-01-05"), "Yes"), (spaced("2027-01-05", 14), "Yes"), (spaced("2027-01-05", 14, 28), "Yes"),
    (spaced("2027-01-05", 7, 21, 7, 14), "Yes"),
    (spaced("2027-01-05", 3, 11, 5, 20, 2), "Yes"), (spaced("2027-01-05", 14, 14, 15, 14), "Yes"),
    (spaced("2027-01-25", 56, 126), "Yes"), (spaced("2027-01-05", 7, 21, 7, 28, 14), "Yes"),
    (spaced("2027-01-04", 1, 1, 1, 1, 3, 1, 1), "Yes"),
])
def test_repeats_from_the_dates(dates, words):
    assert repeats.from_dates(dates) == words
    assert repeats.from_dates(dates[::-1] + dates) == words  # in any order, and twice is once


async def test_repeats_google_has_no_rule_for(owner, fake):
    """Google keeps some repeats as a list of dates. One moved date doesn't hide the pattern; a real rule wins."""
    days = [f"{YEAR + 1}-02-{n:02}" for n in (1, 8, 15, 22)]
    rows = weekly("Piano", days)
    moved = f"{YEAR + 1}-02-17"
    rows[2] |= {"start": {"dateTime": f"{moved}T10:00:00-08:00"}, "end": {"dateTime": f"{moved}T10:30:00-08:00"}}
    fake.rules = {"s": ["RDATE;VALUE=DATE:20270201"]}
    await start(owner, fake, *rows)

    async def said():
        r = await owner.get("h/calendar/items", params={"start": f"{YEAR + 1}-01-01", "end": f"{YEAR + 1}-12-31"})
        return [(i["date"], i["repeats"]) for i in r.json()]

    assert await said() == [(d, "Every week") for d in (*days[:2], moved, days[3])]
    fake.rules = {"s": ["RRULE:FREQ=HOURLY"]}
    await sync(owner)
    assert {words for _, words in await said()} == {"Yes"}


async def test_same_thing_already_written_down_by_hand(owner, fake):
    r = await owner.post("h/calendar/items", json={"type": "event", "date": f"{YEAR}-12-31", "title": "dinner "})
    [mine_already] = r.json()
    await start(owner, fake, timed("Dinner", *DAY), timed("Dinner", *DAY) | {"id": "2", "iCalUID": "2"})
    # One entry is the dinner already here, left as it was. The other is a second dinner.
    got = await items(owner)
    assert len(got) == 2 and mine_already in got
    fake.events["family@group"] = []
    await sync(owner)
    assert await items(owner) == [mine_already]


async def test_private_declined_and_very_long_entries(owner, fake):
    await start(
        owner, fake, timed("Doctor", *DAY, visibility="private", location="Clinic", description="secret"),
        timed("Skipped", *DAY, attendees=[{"self": True, "responseStatus": "declined"}]),
        timed("Office", *DAY, eventType="workingLocation"), timed("Gone", *DAY, status="cancelled"),
        all_day("School year", f"{YEAR}-01-10", f"{YEAR}-06-01"),
    )
    long, busy = await items(owner)
    assert (long["title"], long["date"], long["notes"]) == ("School year", f"{YEAR}-01-10", f"Until May 31, {YEAR}.")
    assert (busy["title"], busy["where"], busy["notes"]) == ("Busy", "", "")


async def test_unticking_keeps_or_removes(owner, fake):
    await start(owner, fake, timed("a", *DAY), timed("b", *DAY))
    before = await items(owner)
    await show(owner, "Family", False)
    assert await items(owner) == before
    await show(owner, "Family")
    assert await items(owner) == before  # found again, not added twice

    await edit(owner, await one(owner, "a"), title="Mine")
    await show(owner, "Family", False, remove=True)
    assert [i["title"] for i in await items(owner)] == ["Mine"]
    await show(owner, "Family")
    assert [i["title"] for i in await items(owner)] == ["Mine", "b"]

    # Connecting the account afresh also finds what is here.
    account = await mine(owner)
    assert (await owner.delete(f"h/google/accounts/{account['id']}")).status_code == 204
    assert len(await items(owner)) == 2
    await agree(owner)
    await show(owner, "Family")
    assert len(await items(owner)) == 2
    account = await mine(owner)
    await owner.delete(f"h/google/accounts/{account['id']}", params={"remove": True})
    assert [i["title"] for i in await items(owner)] == ["Mine"]


async def test_deleted_import_can_be_put_back(owner, fake):
    await start(owner, fake, timed("Mortgage", *DAY))
    item = await one(owner, "Mortgage")
    await owner.delete(f"h/calendar/items/{item['id']}")
    body = {k: item[k] for k in ("type", "date", "title", "source")}
    assert (await owner.post("h/calendar/items", json=body)).status_code == 201
    assert (await owner.post("h/calendar/items", json=body | {"source": None})).status_code == 422
    await sync(owner)
    assert len(await items(owner)) == 1


@pytest.mark.parametrize("title, kind", [
    ("Book club", "event"), ("Book flights", "task"), ("Dentist cleaning", "event"), ("Schedule dentist appointment", "task"),
    ("Lunch with Bill", "event"), ("Water bill", "bill"), ("Water the plants", "chore"), ("Water park", "event"),
    ("Pay rent", "bill"), ("Payday", "income"), ("Rent", "bill"), ("Trash", "chore"), ("Budget meeting", "event"),
    ("Pick up Ava from practice", "errand"), ("Call with Sam", "event"), ("Call Sam", "task"), ("Netflix $15.99", "bill"),
    ("Library books due", "task"), ("Grocery shopping", "errand"), ("Soccer practice", "event"), ("Something else", "event"),
    ("Credit card due", "bill"), ("Uncle Bill visits", "event"), ("Clean teeth with Dr Lee", "chore"),
])
def test_sorting(title, kind):
    assert sorting.sort(title).value == kind


def test_sorting_by_calendar_and_guests():
    assert sorting.sort("Anything", calendar="Chores").value == "chore"
    assert sorting.sort("Pay rent", guests=True).value == "bill"
    assert sorting.sort("Pick up groceries", guests=True).value == "errand"
    assert sorting.sort("Call about the budget", guests=True).value == "event"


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
    await start(owner, fake, timed("Dinner", *DAY))
    await start(jordan, fake, timed("Dinner", *DAY))
    [dinner] = await items(owner)

    # Others see what is shared, not the address or the calendars left out, and can't change it.
    theirs = next(a for a in (await jordan.get("h/google")).json()["accounts"] if not a["mine"])
    assert (theirs["email"], [c["name"] for c in theirs["calendars"]]) == (None, ["Family"])
    assert (await jordan.delete(f"h/google/accounts/{theirs['id']}")).status_code == 404
    assert (await jordan.patch(f"h/google/calendars/{theirs['calendars'][0]['id']}", json={"shown": False})).status_code == 404
    assert await items(await new_household("Next door", "Sam")) == []

    # Same Google account for both, so access is only given up when the last one leaves. Jordan's takes over.
    assert (await owner.delete(f"h/google/accounts/{theirs['id']}")).status_code == 204
    fake.events["family@group"] = [timed("Dinner", *DAY, location="Cafe")]
    await sync(jordan)
    assert fake.revoked == [] and [(i["id"], i["where"]) for i in await items(owner)] == [(dinner["id"], "Cafe")]
    await forget_google_accounts_of(owner, jordan)
    assert fake.revoked == ["refresh-1"] and len(await items(owner)) == 1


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
