"""Puts Google's rule for a repeating entry (RFC 5545) in the words the app uses for its own repeats."""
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
