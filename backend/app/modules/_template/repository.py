"""Queries. Every function takes household_id first and always filters on it."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Item


async def list_items(db: AsyncSession, household_id: uuid.UUID) -> list[Item]:
    return list(await db.scalars(select(Item).where(Item.household_id == household_id)))


async def get_item(db: AsyncSession, household_id: uuid.UUID, item_id: uuid.UUID) -> Item | None:
    return await db.scalar(
        select(Item).where(Item.household_id == household_id, Item.id == item_id)
    )
