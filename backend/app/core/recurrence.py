"""RFC 5545 RRULE expansion, shared by calendar events and recurring bills.

It lives in the core so budget and calendar both use one recurrence engine
without importing each other.
"""
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr


def expand(
    rrule: str | None,
    dtstart: datetime,
    window_start: datetime,
    window_end: datetime,
    exdates: set[datetime] | None = None,
) -> list[datetime]:
    """Occurrence start times in [window_start, window_end).

    `dtstart` and the window must be timezone-aware. A missing rrule means a
    single occurrence. `exdates` (cancelled/moved occurrences) are skipped.
    """
    exdates = exdates or set()
    if not rrule:
        hits = [dtstart] if window_start <= dtstart < window_end else []
    else:
        rule = rrulestr(rrule, dtstart=dtstart)
        hits = [d for d in rule.between(window_start, window_end, inc=True) if d < window_end]
    return [d for d in hits if d not in exdates]


def expand_dates(rrule: str, dtstart: date, start: date, end: date) -> list[date]:
    """Date-only variant for bills: occurrences in [start, end)."""
    as_dt = lambda d: datetime.combine(d, time.min, tzinfo=timezone.utc)  # noqa: E731
    return [d.date() for d in expand(rrule, as_dt(dtstart), as_dt(start), as_dt(end))]


def to_local(dt: datetime, tz: str) -> datetime:
    """Stored in UTC, displayed in the household timezone."""
    return dt.astimezone(ZoneInfo(tz))
