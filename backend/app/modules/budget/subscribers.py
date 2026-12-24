"""Budget reactions to other modules' events."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, on

from . import service


@on(EventTypes.HOUSEHOLD_CREATED, durable=False)
async def add_starter_categories(event: EventEnvelope, db: AsyncSession) -> None:
    """A new household starts with a few categories, each with no budget yet."""
    await service.add_starter_categories(db, event.household_id, event.payload["starter_categories"])
