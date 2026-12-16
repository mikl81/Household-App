import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import StatementUpload


async def get_upload(db: AsyncSession, household_id: uuid.UUID, upload_id: uuid.UUID) -> StatementUpload | None:
    return await db.scalar(
        select(StatementUpload).where(StatementUpload.household_id == household_id, StatementUpload.id == upload_id)
    )


async def list_uploads(db: AsyncSession, household_id: uuid.UUID) -> list[StatementUpload]:
    q = (
        select(StatementUpload)
        .where(StatementUpload.household_id == household_id)
        .order_by(StatementUpload.created_at.desc())
    )
    return list(await db.scalars(q))
