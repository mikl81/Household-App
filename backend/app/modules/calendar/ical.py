"""Minimal RFC 5545 writer for the read-only /calendar.ics subscription feed."""
from datetime import datetime, timezone

from .models import Event


def _fmt(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _escape(text: str) -> str:
    for raw, escaped in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        text = text.replace(raw, escaped)
    return text


def render(events: list[Event], name: str) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Household App//EN",
        f"X-WR-CALNAME:{_escape(name)}",
    ]
    now = _fmt(datetime.now(timezone.utc))
    for ev in events:
        start = ev.dtstart if ev.dtstart.tzinfo else ev.dtstart.replace(tzinfo=timezone.utc)
        lines += [
            "BEGIN:VEVENT",
            f"UID:{ev.id}@household-app",
            f"DTSTAMP:{now}",
            f"DTSTART:{_fmt(start)}",
            f"DURATION:PT{ev.duration_minutes}M",
            f"SUMMARY:{_escape(ev.title)}",
        ]
        if ev.rrule:
            lines.append(f"RRULE:{ev.rrule}")
        if ev.description:
            lines.append(f"DESCRIPTION:{_escape(ev.description)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
