"""Business rules. Write the change and publish its event in one transaction."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Member

from .models import Item
from .schemas import ItemIn


async def create_item(db: AsyncSession, member: Member, body: ItemIn) -> Item:
    item = Item(household_id=member.household_id, **body.model_dump())
    db.add(item)
    # await publish(db, EventEnvelope(type=..., household_id=member.household_id, ...))
    await db.commit()
    return item
