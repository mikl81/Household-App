import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Upload

async def get_upload(db: AsyncSession, household_id: uuid.UUID, upload_id: uuid.UUID) -> Upload | None:
    return await db.scalar(select(Upload).where(Upload.household_id == household_id, Upload.id == upload_id))


async def list_uploads(db: AsyncSession, household_id: uuid.UUID) -> list[Upload]:
    q = select(Upload).where(Upload.household_id == household_id).order_by(Upload.created_at.desc())
    return list(await db.scalars(q))
