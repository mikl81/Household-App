"""Chores queries. Every function takes household_id and filters on it."""
import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Assignment, Chore, Completion


async def list_chores(db: AsyncSession, household_id: uuid.UUID) -> list[Chore]:
    return list(await db.scalars(select(Chore).where(Chore.household_id == household_id).order_by(Chore.name)))


async def get_assignment(db: AsyncSession, household_id: uuid.UUID, assignment_id: uuid.UUID) -> Assignment | None:
    return await db.scalar(
        select(Assignment).where(Assignment.household_id == household_id, Assignment.id == assignment_id)
    )


async def assignments_between(db: AsyncSession, household_id: uuid.UUID, start: date, end: date):
    q = (
        select(Assignment, Completion.completed_at)
        .outerjoin(Completion, Completion.assignment_id == Assignment.id)
        .where(Assignment.household_id == household_id, Assignment.due_on >= start, Assignment.due_on < end)
        .order_by(Assignment.due_on)
    )
    return (await db.execute(q)).all()


async def period_exists(db: AsyncSession, household_id: uuid.UUID, period: str) -> bool:
    q = select(Assignment.id).where(Assignment.household_id == household_id, Assignment.period == period).limit(1)
    return (await db.scalar(q)) is not None
