"""Queries. Every function takes household_id first and always filters on it."""
import datetime as dt
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BudgetAmount, Category, Transaction


async def list_categories(db: AsyncSession, household_id: uuid.UUID) -> list[Category]:
    q = select(Category).where(Category.household_id == household_id).order_by(Category.sort_order, Category.name)
    return list(await db.scalars(q))


async def get_category(db: AsyncSession, household_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
    return await db.scalar(select(Category).where(Category.household_id == household_id, Category.id == category_id))


async def name_taken(db: AsyncSession, household_id: uuid.UUID, name: str, but: uuid.UUID | None = None) -> bool:
    q = select(Category.id).where(Category.household_id == household_id, func.lower(Category.name) == name.lower())
    if but is not None:
        q = q.where(Category.id != but)
    return await db.scalar(q) is not None


async def next_sort_order(db: AsyncSession, household_id: uuid.UUID) -> int:
    last = await db.scalar(select(func.max(Category.sort_order)).where(Category.household_id == household_id))
    return (last or 0) + 1


async def list_amounts(db: AsyncSession, household_id: uuid.UUID) -> list[BudgetAmount]:
    q = (
        select(BudgetAmount)
        .join(Category, Category.id == BudgetAmount.category_id)
        .where(Category.household_id == household_id)
        .order_by(BudgetAmount.category_id, BudgetAmount.from_month.is_not(None), BudgetAmount.from_month)
    )
    return list(await db.scalars(q))


async def amounts_for(db: AsyncSession, category_id: uuid.UUID) -> list[BudgetAmount]:
    return list(await db.scalars(select(BudgetAmount).where(BudgetAmount.category_id == category_id)))


async def list_transactions(db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date) -> list[Transaction]:
    q = (
        select(Transaction)
        .where(Transaction.household_id == household_id, Transaction.date >= start, Transaction.date <= end)
        .order_by(Transaction.date, Transaction.created_at)
    )
    return list(await db.scalars(q))


async def get_transaction(db: AsyncSession, household_id: uuid.UUID, tx_id: uuid.UUID) -> Transaction | None:
    return await db.scalar(select(Transaction).where(Transaction.household_id == household_id, Transaction.id == tx_id))
