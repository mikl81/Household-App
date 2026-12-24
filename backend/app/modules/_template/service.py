"""Business rules. Write the change and publish its event in one transaction."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Caller

from .models import Item
from .schemas import ItemIn


async def create_item(db: AsyncSession, caller: Caller, body: ItemIn) -> Item:
    item = Item(household_id=caller.household_id, **body.model_dump())
    db.add(item)
    # await publish(db, EventEnvelope(type=..., household_id=caller.household_id, ...))
    await db.commit()
    return item
