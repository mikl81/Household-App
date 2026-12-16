"""Budget queries. Every function takes household_id and filters on it."""
import uuid
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Account, BudgetAllocation, Category, RecurringBill, Transaction


async def list_accounts(db: AsyncSession, household_id: uuid.UUID) -> list[Account]:
    return list(await db.scalars(select(Account).where(Account.household_id == household_id)))


async def list_categories(db: AsyncSession, household_id: uuid.UUID) -> list[Category]:
    q = select(Category).where(Category.household_id == household_id).order_by(Category.name)
    return list(await db.scalars(q))


async def list_transactions(
    db: AsyncSession, household_id: uuid.UUID, start: date, end: date
) -> list[Transaction]:
    q = (
        select(Transaction)
        .where(
            Transaction.household_id == household_id,
            Transaction.posted_on >= start,
            Transaction.posted_on < end,
        )
        .order_by(Transaction.posted_on.desc())
    )
    return list(await db.scalars(q))


async def get_account(db: AsyncSession, household_id: uuid.UUID, account_id: uuid.UUID) -> Account | None:
    return await db.scalar(
        select(Account).where(Account.household_id == household_id, Account.id == account_id)
    )


async def list_allocations(db: AsyncSession, household_id: uuid.UUID, month: date) -> list[BudgetAllocation]:
    q = select(BudgetAllocation).where(
        BudgetAllocation.household_id == household_id, BudgetAllocation.month == month
    )
    return list(await db.scalars(q))


async def list_bills(db: AsyncSession, household_id: uuid.UUID) -> list[RecurringBill]:
    return list(await db.scalars(select(RecurringBill).where(RecurringBill.household_id == household_id)))


async def external_ids(db: AsyncSession, household_id: uuid.UUID, ids: list[str]) -> set[str]:
    """Which import dedupe keys already exist."""
    if not ids:
        return set()
    q = select(Transaction.external_id).where(
        Transaction.household_id == household_id, Transaction.external_id.in_(ids)
    )
    return set(await db.scalars(q))


async def spend_by_category(db: AsyncSession, household_id: uuid.UUID, start: date, end: date):
    q = (
        select(Transaction.category_id, func.sum(Transaction.amount_cents))
        .where(
            Transaction.household_id == household_id,
            Transaction.posted_on >= start,
            Transaction.posted_on < end,
            Transaction.amount_cents < 0,
        )
        .group_by(Transaction.category_id)
    )
    return (await db.execute(q)).all()


async def totals_by_day(db: AsyncSession, household_id: uuid.UUID, start: date, end: date):
    income = func.sum(case((Transaction.amount_cents > 0, Transaction.amount_cents), else_=0))
    expense = func.sum(case((Transaction.amount_cents < 0, -Transaction.amount_cents), else_=0))
    q = (
        select(Transaction.posted_on, income, expense)
        .where(
            Transaction.household_id == household_id,
            Transaction.posted_on >= start,
            Transaction.posted_on < end,
        )
        .group_by(Transaction.posted_on)
        .order_by(Transaction.posted_on)
    )
    return (await db.execute(q)).all()
