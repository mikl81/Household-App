"""Calendar queries. Every function takes household_id and filters on it."""
import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Event, EventException


async def get_event(db: AsyncSession, household_id: uuid.UUID, event_id: uuid.UUID) -> Event | None:
    return await db.scalar(select(Event).where(Event.household_id == household_id, Event.id == event_id))


async def get_derived(db: AsyncSession, household_id: uuid.UUID, module: str, source_id: str) -> Event | None:
    return await db.scalar(
        select(Event).where(
            Event.household_id == household_id,
            Event.source_module == module,
            Event.source_id == source_id,
        )
    )


async def candidates(
    db: AsyncSession, household_id: uuid.UUID, start: datetime, end: datetime
) -> list[Event]:
    """Events that could occur in [start, end): recurring ones that began before `end`,
    plus one-offs inside the window. Expansion filters the recurring ones precisely."""
    q = select(Event).where(
        Event.household_id == household_id,
        Event.dtstart < end,
        or_(Event.rrule.is_not(None), Event.dtstart >= start),
    )
    return list(await db.scalars(q))


async def exceptions_for(db: AsyncSession, household_id: uuid.UUID, event_ids: list[uuid.UUID]) -> list[EventException]:
    if not event_ids:
        return []
    q = select(EventException).where(
        EventException.household_id == household_id, EventException.event_id.in_(event_ids)
    )
    return list(await db.scalars(q))
