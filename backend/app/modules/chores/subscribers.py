"""Chores reactions to other modules' events."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, idempotent, on


@on(EventTypes.MEMBER_JOINED)
@on(EventTypes.MEMBER_REMOVED)
@idempotent
async def rebuild_rotation_pool(event: EventEnvelope, db: AsyncSession) -> None:
    # TODO: reassign this week's open assignments held by a removed member.
    return None


@on(EventTypes.EVENT_CREATED)
@on(EventTypes.EVENT_UPDATED)
@idempotent
async def note_busy_day(event: EventEnvelope, db: AsyncSession) -> None:
    # TODO: record attendees' busy days so the next rotation avoids them.
    return None
