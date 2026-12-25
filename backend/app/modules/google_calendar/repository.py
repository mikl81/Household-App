"""Queries. Every function takes household_id first and always filters on it."""
import datetime as dt
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Member
from app.modules.budget.models import Category
from app.modules.calendar.models import Item

from .models import GoogleAccount, GoogleCalendar, GoogleImport


async def list_accounts(db: AsyncSession, household_id: uuid.UUID) -> list[tuple[GoogleAccount, Member]]:
    q = (
        select(GoogleAccount, Member)
        .join(Member, Member.id == GoogleAccount.member_id)
        .where(GoogleAccount.household_id == household_id, Member.removed_at.is_(None))
        .order_by(Member.sort_order, Member.created_at, GoogleAccount.created_at)
    )
    return [(a, m) for a, m in (await db.execute(q)).all()]


async def member_accounts(db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID) -> list[GoogleAccount]:
    q = select(GoogleAccount).where(GoogleAccount.household_id == household_id, GoogleAccount.member_id == member_id)
    return list(await db.scalars(q))


async def member_calendar(
    db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID, calendar_id: uuid.UUID
) -> GoogleCalendar | None:
    q = (
        select(GoogleCalendar)
        .join(GoogleAccount, GoogleAccount.id == GoogleCalendar.account_id)
        .where(
            GoogleAccount.household_id == household_id,
            GoogleAccount.member_id == member_id,
            GoogleCalendar.id == calendar_id,
        )
    )
    return await db.scalar(q)


async def import_counts(db: AsyncSession, household_id: uuid.UUID) -> dict[uuid.UUID, dict[str, int]]:
    """How many items each calendar has brought in, by kind. A repeating one counts once."""
    q = (
        select(GoogleImport.calendar_id, Item.type, func.count(func.coalesce(Item.series_id, Item.id).distinct()))
        .join(Item, Item.id == GoogleImport.item_id)
        .where(GoogleImport.household_id == household_id, GoogleImport.calendar_id.is_not(None))
        .group_by(GoogleImport.calendar_id, Item.type)
    )
    out: dict[uuid.UUID, dict[str, int]] = {}
    for calendar_id, kind, n in (await db.execute(q)).all():
        out.setdefault(calendar_id, {})[kind.value] = n
    return out


async def imports(db: AsyncSession, household_id: uuid.UUID) -> list[tuple[GoogleImport, Item | None]]:
    q = (
        select(GoogleImport, Item)
        .outerjoin(Item, Item.id == GoogleImport.item_id)
        .where(GoogleImport.household_id == household_id)
    )
    return [(link, item) for link, item in (await db.execute(q)).all()]


async def items_between(db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date) -> list[Item]:
    q = select(Item).where(Item.household_id == household_id, Item.date >= start, Item.date < end)
    return list(await db.scalars(q))


async def members(db: AsyncSession, household_id: uuid.UUID) -> list[Member]:
    q = select(Member).where(Member.household_id == household_id, Member.removed_at.is_(None))
    return list(await db.scalars(q.order_by(Member.sort_order, Member.created_at)))


async def categories(db: AsyncSession, household_id: uuid.UUID) -> dict[str, uuid.UUID]:
    """The budget categories by name, in small letters."""
    q = select(Category.name, Category.id).where(Category.household_id == household_id)
    return {name.lower(): id for name, id in (await db.execute(q)).all()}
