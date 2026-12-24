"""Upload routes: a statement picture in, rows found, kept rows out to the budget."""
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Caller, require_member

from . import repository, service
from .readers import reader_ready
from .schemas import AddIn, UploadOut

router = APIRouter(prefix="/api/h/{household_id}/uploads", tags=["uploads"])
anyone = require_member()


@router.post("", response_model=UploadOut, status_code=202)
async def upload_statement(
    request: Request,
    file: UploadFile = File(...),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    if not reader_ready():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Reading statement pictures isn't set up yet, so nothing was saved. Add transactions by hand for now.",
        )
    upload = await service.store(db, caller, file)
    queue = getattr(request.app.state, "arq", None)
    if queue is not None:
        await queue.enqueue_job("parse_statement", str(upload.id), _job_id=f"parse:{upload.id}")
    return upload


@router.get("", response_model=list[UploadOut])
async def list_uploads(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await repository.list_uploads(db, caller.household_id)


@router.get("/{upload_id}", response_model=UploadOut)
async def get_upload(upload_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    upload = await repository.get_upload(db, caller.household_id, upload_id)
    if upload is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload not found")
    return upload


@router.post("/{upload_id}/add", response_model=UploadOut)
async def add_rows(upload_id: uuid.UUID, body: AddIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await service.add(db, caller, upload_id, body.rows)


@router.delete("/{upload_id}", status_code=204)
async def close_upload(upload_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.close(db, caller, upload_id)
