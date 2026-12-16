"""Uploads rules: store the picture, parse it in the worker, publish on confirm."""
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Member
from app.core.events import EventEnvelope, EventTypes, publish

from . import repository
from .models import StatementUpload, UploadStatus
from .readers import StatementReader
from .schemas import ParsedRow

ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic", "application/pdf"}


async def store(db: AsyncSession, member: Member, account_id: uuid.UUID, file: UploadFile) -> StatementUpload:
    settings = get_settings()
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PNG, JPEG, WebP, HEIC or PDF")
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
    upload_id = uuid.uuid4()
    folder = Path(settings.upload_dir) / str(member.household_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{upload_id}{Path(file.filename or '').suffix.lower()}"
    path.write_bytes(data)
    upload = StatementUpload(
        id=upload_id, household_id=member.household_id, uploaded_by=member.user_id,
        account_id=account_id, filename=file.filename or path.name,
        content_type=file.content_type, storage_path=str(path),
    )
    db.add(upload)
    await db.commit()
    return upload


async def parse(db: AsyncSession, upload: StatementUpload, reader: StatementReader) -> None:
    try:
        rows = await reader.read(Path(upload.storage_path), upload.content_type)
        upload.rows = [r.model_dump(mode="json") for r in rows]
        upload.status = UploadStatus.parsed
    except Exception as exc:  # noqa: BLE001 - surface any reader failure to the user
        upload.status, upload.error = UploadStatus.failed, str(exc)


async def confirm(db: AsyncSession, member: Member, upload_id: uuid.UUID, rows: list[ParsedRow]) -> StatementUpload:
    upload = await repository.get_upload(db, member.household_id, upload_id)
    if upload is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload not found")
    if upload.status != UploadStatus.parsed:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Upload is {upload.status.value}")
    upload.rows = [r.model_dump(mode="json") for r in rows]
    upload.status = UploadStatus.confirmed
    await publish(db, EventEnvelope(
        type=EventTypes.STATEMENT_PARSED,
        household_id=member.household_id,
        actor_user_id=member.user_id,
        payload={"upload_id": str(upload.id), "account_id": str(upload.account_id), "rows": upload.rows},
    ))
    await db.commit()
    return upload
