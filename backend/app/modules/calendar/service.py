"""Calendar rules: month expansion, creating items, derived items from other modules."""
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Member
from app.core.events import EventEnvelope, EventTypes, publish
from app.core.models import Household, Role
from app.core.recurrence import expand

from . import repository
from .models import Event, EventAttendee, ItemKind
from .schemas import Day, EventIn, MonthView, Occurrence


def occurrences(
    events: list[Event], exceptions, window_start: datetime, window_end: datetime, tz: str
) -> list[Occurrence]:
    """Expand events into occurrences in the window, applying moved/cancelled exceptions."""
    zone = ZoneInfo(tz)
    by_event = defaultdict(list)
    for ex in exceptions:
        by_event[ex.event_id].append(ex)
    out: list[Occurrence] = []
    for ev in events:
        start = _aware(ev.dtstart)
        skip = {_aware(x.original_start) for x in by_event[ev.id]}
        starts = expand(ev.rrule, start, window_start, window_end, skip)
        starts += [
            _aware(x.new_start)
            for x in by_event[ev.id]
            if x.new_start and not x.cancelled and window_start <= _aware(x.new_start) < window_end
        ]
        for s in starts:
            local = s.astimezone(zone)
            out.append(
                Occurrence(
                    event_id=ev.id,
                    kind=ev.kind,
                    title=ev.title,
                    start=local,
                    end=local + timedelta(minutes=ev.duration_minutes),
                    all_day=ev.all_day,
                    read_only=ev.read_only,
                    amount_cents=ev.amount_cents,
                )
            )
    return sorted(out, key=lambda o: (not o.all_day, o.start))


async def month_view(db: AsyncSession, member: Member, month: date) -> MonthView:
    household = await db.get(Household, member.household_id)
    zone = ZoneInfo(household.timezone)
    first = month.replace(day=1)
    nxt = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    window_start = datetime.combine(first, time.min, zone).astimezone(timezone.utc)
    window_end = datetime.combine(nxt, time.min, zone).astimezone(timezone.utc)

    events = await repository.candidates(db, member.household_id, window_start, window_end)
    exceptions = await repository.exceptions_for(db, member.household_id, [e.id for e in events])
    grouped: dict[date, list[Occurrence]] = defaultdict(list)
    for occ in occurrences(events, exceptions, window_start, window_end, household.timezone):
        grouped[occ.start.date()].append(occ)

    days = []
    d = first
    while d < nxt:
        days.append(Day(day=d, items=grouped.get(d, [])))
        d += timedelta(days=1)
    return MonthView(month=first, timezone=household.timezone, days=days)


async def create_event(db: AsyncSession, member: Member, body: EventIn) -> Event:
    if body.kind in (ItemKind.chore, ItemKind.bill):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Chores and bills come from their own modules")
    data = body.model_dump(exclude={"attendee_ids"})
    data["dtstart"] = body.dtstart.astimezone(timezone.utc)
    event = Event(household_id=member.household_id, created_by=member.user_id, **data)
    db.add(event)
    await db.flush()
    for uid in body.attendee_ids:
        db.add(EventAttendee(household_id=member.household_id, event_id=event.id, user_id=uid))
    await publish(db, _event_envelope(EventTypes.EVENT_CREATED, event, member.user_id))
    await db.commit()
    return event


def can_edit(member: Member, event: Event) -> bool:
    """Children may only edit events they created; derived items are never editable here."""
    if event.read_only:
        return False
    return member.role != Role.child or event.created_by == member.user_id


async def upsert_derived(
    db: AsyncSession,
    household_id: uuid.UUID,
    module: str,
    source_id: str,
    kind: ItemKind,
    title: str,
    dtstart: datetime,
    rrule: str | None = None,
    all_day: bool = True,
    amount_cents: int | None = None,
) -> Event:
    event = await repository.get_derived(db, household_id, module, source_id)
    if event is None:
        event = Event(household_id=household_id, source_module=module, source_id=source_id)
        db.add(event)
    event.kind, event.title, event.dtstart = kind, title, dtstart
    event.rrule, event.all_day, event.amount_cents = rrule, all_day, amount_cents
    event.duration_minutes = 0 if all_day else event.duration_minutes or 60
    return event


def _event_envelope(type_: str, event: Event, actor) -> EventEnvelope:
    return EventEnvelope(
        type=type_,
        household_id=event.household_id,
        actor_user_id=actor,
        payload={
            "event_id": str(event.id),
            "kind": event.kind.value,
            "dtstart": event.dtstart.isoformat(),
            "duration_minutes": event.duration_minutes,
            "rrule": event.rrule,
        },
    )


def _aware(dt: datetime) -> datetime:
    """SQLite drops tzinfo; PostgreSQL keeps it. Treat naive values as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
