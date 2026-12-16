import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Membership, Role

from .models import Notification


async def list_for_user(db: AsyncSession, household_id: uuid.UUID, user_id: uuid.UUID, unread_only: bool):
    q = select(Notification).where(Notification.household_id == household_id, Notification.user_id == user_id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    return list(await db.scalars(q.order_by(Notification.created_at.desc()).limit(100)))


async def get_for_user(db: AsyncSession, household_id: uuid.UUID, user_id: uuid.UUID, nid: uuid.UUID):
    return await db.scalar(
        select(Notification).where(
            Notification.household_id == household_id, Notification.user_id == user_id, Notification.id == nid
        )
    )


async def member_ids(db: AsyncSession, household_id: uuid.UUID, roles: tuple[Role, ...] = ()) -> list[uuid.UUID]:
    q = select(Membership.user_id).where(Membership.household_id == household_id)
    if roles:
        q = q.where(Membership.role.in_(roles))
    return list(await db.scalars(q))
