import uuid

from sqlalchemy import Uuid, column, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Upload

# The budget module owns categories; uploads only checks that the kept rows use this household's.
_categories = table("categories", column("id", Uuid), column("household_id", Uuid))


async def get_upload(db: AsyncSession, household_id: uuid.UUID, upload_id: uuid.UUID) -> Upload | None:
    return await db.scalar(select(Upload).where(Upload.household_id == household_id, Upload.id == upload_id))


async def list_uploads(db: AsyncSession, household_id: uuid.UUID) -> list[Upload]:
    q = select(Upload).where(Upload.household_id == household_id).order_by(Upload.created_at.desc())
    return list(await db.scalars(q))


async def category_ids(db: AsyncSession, household_id: uuid.UUID) -> set[uuid.UUID]:
    q = select(_categories.c.id).where(_categories.c.household_id == household_id)
    return set(await db.scalars(q))
