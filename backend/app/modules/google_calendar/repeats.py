"""Says how a Google entry repeats, in the words the app uses for its own repeats.

Google's rule (RFC 5545) says it when there is one. Some entries are only a list of dates, so the pattern is read off those.
"""
import calendar
import datetime as dt
from collections import Counter
from collections.abc import Iterable, Iterator

DAYS = {"MO": "Monday", "TU": "Tuesday", "WE": "Wednesday", "TH": "Thursday", "FR": "Friday", "SA": "Saturday", "SU": "Sunday"}
PLACES = {"1": "1st", "2": "2nd", "3": "3rd", "4": "4th", "5": "5th", "-1": "last"}
UNITS = {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}


def describe(recurrence: list[str] | None) -> str:
    """ "Every 2 weeks", "Every month on the 2nd Tuesday". Just "Yes" when the rule is missing or unusual."""
    rule = next((r[6:] for r in recurrence or [] if r.upper().startswith("RRULE:")), "")
    parts = dict(p.split("=", 1) for p in rule.upper().split(";") if "=" in p)
    unit = UNITS.get(parts.get("FREQ", ""))
    if unit is None:
        return "Yes"
    n = parts.get("INTERVAL", "1")
    every = f"Every {unit}" if n == "1" else f"Every {n} {unit}s"
    days = [d for d in parts.get("BYDAY", "").split(",") if d]
    if unit in ("day", "week") and len(days) > 1:
        chosen = [d for d in DAYS if d in days]
        if n == "1" and len(chosen) == 7:
            return "Every day"
        if n == "1" and chosen == list(DAYS)[:5]:
            return "Every weekday"
        names = [DAYS[d] for d in chosen]
        return f"{every} on {', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else every
    if unit == "month" and n == "1" and (len(days) > 1 or "," in parts.get("BYMONTHDAY", "")) and "BYSETPOS" not in parts:
        return "Several times a month"
    if unit == "month" and len(days) == 1:
        place = PLACES.get(days[0][:-2].lstrip("+") or parts.get("BYSETPOS", ""))
        day = DAYS.get(days[0][-2:])
        return f"{every} on the {place} {day}" if place and day else every
    if unit == "month" and parts.get("BYMONTHDAY") == "-1":
        return f"{every} on the last day"
    return every


def has_rule(recurrence: list[str] | None) -> bool:
    return any(r.upper().startswith("RRULE:") for r in recurrence or [])


def from_dates(dates: Iterable[dt.date]) -> str:
    """The pattern that all the dates are on, "with breaks" if it skips some. "Yes" if there is none, or too few dates to tell."""
    days = sorted(set(dates))
    if len(days) < 3:
        return "Yes"
    # How many dates come right after the one before, for each pattern. The first of the best ones counts.
    patterns = [(sum(follows) / len(follows), words) for words, follows in _patterns(days)]
    share, words = max(patterns, key=lambda p: p[0], default=(0, ""))
    if share == 1:
        return words
    # Some dates left out is still the pattern, as long as most of them follow on.
    return f"{words}, with breaks" if len(days) > 3 and share > 1 / 2 else "Yes"


def _patterns(days: list[dt.date]) -> Iterator[tuple[str, list[bool]]]:
    """Every pattern that all these dates are on, and for each date after the first, whether it is the very next one."""
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    monday = days[0] - dt.timedelta(days=days[0].weekday())
    for weeks in (1, 2):
        places = [(d - monday).days % (7 * weeks) for d in days]
        cycle = sorted(set(places))
        if min(Counter(places).values()) >= 3:  # each of its days often enough not to be chance
            after = {a: (b - a) % (7 * weeks) or 7 * weeks for a, b in zip(cycle, cycle[1:] + cycle[:1])}
            yield _weekly(cycle, weeks), [after[place] == gap for place, gap in zip(places, gaps)]
    step = Counter(gaps).most_common(1)[0][0]
    if step % 7 == 0 and all(g % step == 0 for g in gaps):
        yield _every(step // 7, "week"), [g == step for g in gaps]

    place = _place_in_month(days)
    months = [d.year * 12 + d.month for d in days]
    apart = [b - a for a, b in zip(months, months[1:])]
    every = Counter(apart).most_common(1)[0][0]
    if place is not None and every and all(n % every == 0 for n in apart):
        words = _every(every // 12, "year") if every % 12 == 0 and not place else _every(every, "month") + place
        yield words, [n == every for n in apart]

    if len(set(gaps)) == 1:
        yield _every(step, "day"), [True] * len(gaps)


def _every(n: int, unit: str) -> str:
    return f"Every {unit}" if n == 1 else f"Every {n} {unit}s"


def _weekly(cycle: list[int], weeks: int) -> str:
    """`cycle` is days counted from a Monday. Alternate weeks with different days are spelled out: "Every 2 weeks: Wed, then Tue"."""
    codes = list(DAYS)
    if len({day // 7 for day in cycle}) == 1:
        return describe([f"RRULE:FREQ=WEEKLY;INTERVAL={weeks};BYDAY={','.join(codes[day % 7] for day in cycle)}"])
    names = [[DAYS[codes[day % 7]][:3] for day in cycle if day // 7 == week] for week in range(weeks)]
    return "Every 2 weeks: " + ", then ".join(" and ".join(filter(None, (", ".join(n[:-1]), n[-1]))) for n in names)


def _place_in_month(days: list[dt.date]) -> str | None:
    """What the dates share within their months, to go after "Every month". Empty for the same day; None for nothing."""
    lengths = [calendar.monthrange(d.year, d.month)[1] for d in days]
    if all(d.day == n for d, n in zip(days, lengths)):
        return " on the last day"
    latest = max(d.day for d in days)  # the 30th is the 28th in February
    if all(d.day == min(latest, n) for d, n in zip(days, lengths)):
        return ""
    if len({d.weekday() for d in days}) == 1:
        weekday = list(DAYS.values())[days[0].weekday()]
        which = {(d.day - 1) // 7 + 1 for d in days}
        if len(which) == 1:
            return f" on the {PLACES[str(which.pop())]} {weekday}"
        if all(d.day > n - 7 for d, n in zip(days, lengths)):
            return f" on the last {weekday}"
    return None
