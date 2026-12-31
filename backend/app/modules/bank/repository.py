"""Queries. Every function takes household_id first and always filters on it."""
import datetime as dt
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Member

from .models import BankConnection, BankState, BankTransaction


async def list_connections(db: AsyncSession, household_id: uuid.UUID) -> list[tuple[BankConnection, Member]]:
    q = (
        select(BankConnection, Member)
        .join(Member, Member.id == BankConnection.member_id)
        .where(BankConnection.household_id == household_id, Member.removed_at.is_(None))
        .order_by(BankConnection.created_at, BankConnection.id)
    )
    return [(c, m) for c, m in (await db.execute(q)).all()]


async def every_connection(db: AsyncSession, household_id: uuid.UUID) -> list[BankConnection]:
    return list(await db.scalars(select(BankConnection).where(BankConnection.household_id == household_id)))


async def transactions_in(db: AsyncSession, household_id: uuid.UUID, *states: BankState) -> list[BankTransaction]:
    """Newest first."""
    q = select(BankTransaction).where(BankTransaction.household_id == household_id, BankTransaction.state.in_(states))
    return list(await db.scalars(q.order_by(BankTransaction.date.desc(), BankTransaction.created_at.desc(), BankTransaction.id)))


async def card_payments(db: AsyncSession, household_id: uuid.UUID, category: str, since: dt.date) -> list[BankTransaction]:
    """Final ones, both the bank's side and the card's."""
    q = select(BankTransaction).where(
        BankTransaction.household_id == household_id, BankTransaction.category == category, BankTransaction.date >= since,
        BankTransaction.state != BankState.pending,
    )
    return list(await db.scalars(q))


async def deleted_rows(db: AsyncSession, household_id: uuid.UUID) -> list[BankTransaction]:
    """Filed ones whose budget row was deleted."""
    q = select(BankTransaction).where(
        BankTransaction.household_id == household_id, BankTransaction.state == BankState.added,
        BankTransaction.transaction_id.is_(None),
    )
    return list(await db.scalars(q))


async def connection_transactions(db: AsyncSession, connection: BankConnection) -> list[BankTransaction]:
    q = select(BankTransaction).where(
        BankTransaction.household_id == connection.household_id, BankTransaction.connection_id == connection.id
    )
    return list(await db.scalars(q))


async def account_transactions(db: AsyncSession, connection: BankConnection, account_id: str) -> list[BankTransaction]:
    q = select(BankTransaction).where(
        BankTransaction.household_id == connection.household_id, BankTransaction.connection_id == connection.id,
        BankTransaction.account_id == account_id,
    )
    return list(await db.scalars(q))


async def same_bank(db: AsyncSession, connection: BankConnection) -> list[BankConnection]:
    """The household's other connections to this one's bank."""
    q = select(BankConnection).where(
        BankConnection.household_id == connection.household_id,
        BankConnection.institution_id == connection.institution_id,
        BankConnection.id != connection.id,
    )
    return list(await db.scalars(q))


async def member_connections(db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID) -> list[BankConnection]:
    q = select(BankConnection).where(BankConnection.household_id == household_id, BankConnection.member_id == member_id)
    return list(await db.scalars(q))


async def transactions_by_plaid_id(
    db: AsyncSession, household_id: uuid.UUID, connection_id: uuid.UUID, plaid_ids: list[str]
) -> dict[str, BankTransaction]:
    found: dict[str, BankTransaction] = {}
    for at in range(0, len(plaid_ids), 1000):  # databases limit how many values one query takes
        q = select(BankTransaction).where(
            BankTransaction.household_id == household_id,
            BankTransaction.connection_id == connection_id,
            BankTransaction.plaid_id.in_(plaid_ids[at:at + 1000]),
        )
        found |= {r.plaid_id: r for r in await db.scalars(q)}
    return found
