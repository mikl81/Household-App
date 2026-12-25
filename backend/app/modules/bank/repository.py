"""Queries. Every function takes household_id first and always filters on it."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Member

from .models import BankConnection, BankTransaction


async def list_connections(db: AsyncSession, household_id: uuid.UUID) -> list[tuple[BankConnection, Member]]:
    """Oldest first: when two reach the same account, the oldest brings it in."""
    q = (
        select(BankConnection, Member)
        .join(Member, Member.id == BankConnection.member_id)
        .where(BankConnection.household_id == household_id)
        .order_by(BankConnection.created_at, BankConnection.id)
    )
    return [(c, m) for c, m in (await db.execute(q)).all()]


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
