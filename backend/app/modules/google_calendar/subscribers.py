"""Google Calendar reactions to other modules' events."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, on

from . import service


@on(EventTypes.MEMBER_REMOVED)
async def forget_google_accounts(event: EventEnvelope, db: AsyncSession) -> None:
    """Someone who leaves the household stops sharing their calendars. What they brought in stays."""
    await service.disconnect_member(db, event.household_id, uuid.UUID(event.payload["member_id"]))
