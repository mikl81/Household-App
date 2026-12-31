"""Queries. Every function takes household_id first and always filters on it."""
import datetime as dt
import uuid

from sqlalchemy import Uuid, column, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Household, Member

from .models import Item

# The budget module owns categories; calendar only checks that one is the household's.
_categories = table("categories", column("id", Uuid), column("household_id", Uuid))


async def list_items(db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date) -> list[Item]:
    q = (
        select(Item)
        .where(Item.household_id == household_id, Item.date >= start, Item.date <= end)
        .order_by(Item.date, Item.time.is_(None), Item.time, Item.created_at)
    )
    return list(await db.scalars(q))


async def get_item(db: AsyncSession, household_id: uuid.UUID, item_id: uuid.UUID) -> Item | None:
    return await db.scalar(select(Item).where(Item.household_id == household_id, Item.id == item_id))


async def lock_household(db: AsyncSession, household_id: uuid.UUID) -> None:
    """One at a time in a household, until the commit. The Google import takes the same lock."""
    await db.scalar(select(Household.id).where(Household.id == household_id).with_for_update(key_share=True))


async def rest_of_series(db: AsyncSession, household_id: uuid.UUID, item: Item) -> list[Item]:
    """This item and the later ones in its series (just this one if it doesn't repeat)."""
    if item.series_id is None:
        return [item]
    q = select(Item).where(
        Item.household_id == household_id, Item.series_id == item.series_id, Item.date >= item.date
    )
    return list(await db.scalars(q.order_by(Item.date)))


async def category_exists(db: AsyncSession, household_id: uuid.UUID, category_id: uuid.UUID) -> bool:
    q = select(_categories.c.id).where(_categories.c.id == category_id, _categories.c.household_id == household_id)
    return await db.scalar(q) is not None


async def current_members(db: AsyncSession, household_id: uuid.UUID) -> list[Member]:
    q = select(Member).where(Member.household_id == household_id, Member.removed_at.is_(None))
    return list(await db.scalars(q))


async def member(db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID) -> Member | None:
    return await db.scalar(select(Member).where(Member.household_id == household_id, Member.id == member_id))


