"""Uploads rules: store the picture, read it in the worker, delete it, then add the kept rows.

The picture holds bank details, so it is deleted as soon as it has been read,
whether or not reading worked. Only the rows found are kept for review.
"""
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.deps import Caller
from app.core.events import EventEnvelope, EventTypes, publish

from . import repository
from .models import Upload, UploadStatus
from .readers import StatementReader
from .schemas import KeptRow

ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic", "application/pdf"}


async def store(db: AsyncSession, caller: Caller, file: UploadFile) -> Upload:
    settings = get_settings()
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PNG, JPEG, WebP, HEIC or PDF")
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
    upload_id = uuid.uuid4()
    folder = Path(settings.upload_dir) / str(caller.household_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{upload_id}{Path(file.filename or '').suffix.lower()}"
    path.write_bytes(data)
    upload = Upload(
        id=upload_id, household_id=caller.household_id, uploaded_by=caller.member_id,
        filename=file.filename or path.name, content_type=file.content_type, storage_path=str(path),
        status=UploadStatus.reading, found=[],
    )
    db.add(upload)
    await db.commit()
    return upload


def delete_picture(upload: Upload) -> None:
    if upload.storage_path:
        Path(upload.storage_path).unlink(missing_ok=True)
        upload.storage_path = None
        upload.picture_deleted_at = utcnow()


async def parse(db: AsyncSession, upload: Upload, reader: StatementReader) -> None:
    try:
        rows = await reader.read(Path(upload.storage_path), upload.content_type)
        upload.found = [r.model_dump(mode="json") for r in rows]
        upload.status = UploadStatus.ready
    except Exception as exc:  # noqa: BLE001 - surface any reader failure to the person
        upload.status, upload.error = UploadStatus.failed, str(exc)
    finally:
        delete_picture(upload)


async def _get(db: AsyncSession, caller: Caller, upload_id: uuid.UUID) -> Upload:
    upload = await repository.get_upload(db, caller.household_id, upload_id)
    if upload is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload not found")
    return upload


async def add(db: AsyncSession, caller: Caller, upload_id: uuid.UUID, rows: list[KeptRow]) -> Upload:
    """Send the rows the person kept to the budget. The found rows are cleared: they now live as transactions."""
    upload = await _get(db, caller, upload_id)
    if upload.status != UploadStatus.ready:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Upload is {upload.status.value}")
    known = await repository.category_ids(db, caller.household_id)
    if any(not r.is_income and r.category_id not in known for r in rows):
        raise HTTPException(422, "Category not found")
    upload.status, upload.found = UploadStatus.added, []
    await publish(db, EventEnvelope(
        type=EventTypes.STATEMENT_REVIEWED,
        household_id=caller.household_id,
        actor_member_id=caller.member_id,
        payload={"upload_id": str(upload.id), "rows": [r.model_dump(mode="json") for r in rows]},
    ))
    await db.commit()
    return upload


async def close(db: AsyncSession, caller: Caller, upload_id: uuid.UUID) -> None:
    """Throw an upload away, deleting its picture if it is still being read."""
    upload = await _get(db, caller, upload_id)
    delete_picture(upload)
    await db.delete(upload)
    await db.commit()
