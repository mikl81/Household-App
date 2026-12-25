"""Queries. Every function takes household_id first and always filters on it."""
import datetime as dt
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Member

from .models import GoogleAccount, GoogleCalendar, GoogleEvent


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


async def list_events(
    db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date
) -> list[tuple[GoogleEvent, GoogleCalendar, str]]:
    """Events that touch these days, each with its calendar and the name of the member who shares it."""
    q = (
        select(GoogleEvent, GoogleCalendar, Member.name)
        .join(GoogleCalendar, GoogleCalendar.id == GoogleEvent.calendar_id)
        .join(GoogleAccount, GoogleAccount.id == GoogleCalendar.account_id)
        .join(Member, Member.id == GoogleAccount.member_id)
        .where(
            GoogleEvent.household_id == household_id,
            GoogleEvent.starts_on <= end,
            GoogleEvent.ends_on >= start,
            GoogleCalendar.shown,
            Member.removed_at.is_(None),
        )
        .order_by(GoogleEvent.starts_on, GoogleEvent.start_time, GoogleAccount.created_at, GoogleCalendar.name, GoogleEvent.id)
    )
    return [tuple(row) for row in (await db.execute(q)).all()]
