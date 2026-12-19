from datetime import datetime, timezone

from app.core.recurrence import expand


def test_expand_weekly_with_exception():
    start = datetime(2026, 12, 1, 17, tzinfo=timezone.utc)
    window = (datetime(2026, 12, 1, tzinfo=timezone.utc), datetime(2027, 1, 1, tzinfo=timezone.utc))
    skip = {datetime(2026, 12, 15, 17, tzinfo=timezone.utc)}
    hits = expand("FREQ=WEEKLY", start, *window, exdates=skip)
    assert [h.day for h in hits] == [1, 8, 22, 29]


async def test_month_view_in_household_timezone(owner):
    base = f"/api/h/{owner.hid}/calendar"
    # 02:00 UTC on Dec 2 is 18:00 on Dec 1 in Los Angeles.
    r = await owner.post(f"{base}/events", json={
        "kind": "errand", "title": "Pharmacy", "dtstart": "2026-12-02T02:00:00Z", "rrule": "FREQ=WEEKLY;COUNT=3"})
    assert r.status_code == 201, r.text
    month = (await owner.get(f"{base}/month", params={"month": "2026-12-10"})).json()
    assert month["timezone"] == "America/Los_Angeles" and len(month["days"]) == 31
    days_with_items = [d["day"] for d in month["days"] if d["items"]]
    assert days_with_items == ["2026-12-01", "2026-12-08", "2026-12-15"]

    detail = (await owner.get(f"{base}/events/{r.json()['id']}")).json()
    assert detail["title"] == "Pharmacy" and detail["read_only"] is False


async def test_ics_feed(owner):
    base = f"/api/h/{owner.hid}/calendar"
    await owner.post(f"{base}/events", json={"title": "Dinner; party", "dtstart": "2026-12-20T02:00:00Z"})
    url = (await owner.post(f"{base}/feeds")).json()["url"]
    owner.client.cookies.clear()  # feed works without a session
    r = await owner.client.get(url)
    assert r.status_code == 200 and r"SUMMARY:Dinner\; party" in r.text
    assert (await owner.client.get("/api/calendar/bogus/calendar.ics")).status_code == 404


async def test_bad_repeat_rules_are_refused(owner):
    base = f"/api/h/{owner.hid}/calendar"
    for rule in ("FREQ=WEEKLY;BYDAY=XX", "junk", "FREQ=MINUTELY", "FREQ=DAILY;BYHOUR=1,2",
                 "FREQ=DAILY\r\nBEGIN:VEVENT"):
        r = await owner.post(f"{base}/events", json={"title": "x", "dtstart": "2026-12-02T02:00:00Z", "rrule": rule})
        assert r.status_code == 422, rule
    month = await owner.get(f"{base}/month", params={"month": "2026-12-10"})
    assert month.status_code == 200
