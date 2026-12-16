"""Upload routes: adults only, since the result lands in the budget."""
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import ADULTS, Member, require_member

from . import repository, service
from .schemas import ConfirmIn, UploadOut

router = APIRouter(prefix="/api/h/{household_id}/uploads", tags=["uploads"])
adult = require_member(*ADULTS)


@router.post("/statements", response_model=UploadOut, status_code=202)
async def upload_statement(
    request: Request,
    account_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    member: Member = Depends(adult),
    db: AsyncSession = Depends(get_db),
):
    upload = await service.store(db, member, account_id, file)
    queue = getattr(request.app.state, "arq", None)
    if queue is not None:
        await queue.enqueue_job("parse_statement", str(upload.id), _job_id=f"parse:{upload.id}")
    return upload


@router.get("/statements", response_model=list[UploadOut])
async def list_statements(member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    return await repository.list_uploads(db, member.household_id)


@router.get("/statements/{upload_id}", response_model=UploadOut)
async def get_statement(upload_id: uuid.UUID, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    upload = await repository.get_upload(db, member.household_id, upload_id)
    if upload is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload not found")
    return upload


@router.post("/statements/{upload_id}/confirm", response_model=UploadOut)
async def confirm_statement(
    upload_id: uuid.UUID, body: ConfirmIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)
):
    return await service.confirm(db, member, upload_id, body.rows)
