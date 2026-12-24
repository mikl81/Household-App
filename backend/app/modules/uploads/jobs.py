"""Uploads worker job: read a stored statement picture into rows for review, then delete it."""
import uuid

from app.core.db import SessionLocal

from . import service
from .models import Upload, UploadStatus
from .readers import get_reader


async def parse_statement(ctx, upload_id: str) -> str:
    async with SessionLocal() as db:
        upload = await db.get(Upload, uuid.UUID(upload_id))
        if upload is None or upload.status != UploadStatus.reading:
            return "skipped"  # idempotent: already handled
        await service.parse(db, upload, get_reader())
        await db.commit()
        return upload.status.value


JOBS = [parse_statement]
CRON_JOBS = []
