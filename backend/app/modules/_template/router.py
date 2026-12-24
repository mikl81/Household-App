from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Caller, require_member

from . import repository, service
from .schemas import ItemIn, ItemOut

router = APIRouter(prefix="/api/h/{household_id}/template", tags=["template"])


@router.get("/items", response_model=list[ItemOut])
async def list_items(caller: Caller = Depends(require_member()), db: AsyncSession = Depends(get_db)):
    return await repository.list_items(db, caller.household_id)


@router.post("/items", response_model=ItemOut, status_code=201)
async def create_item(
    body: ItemIn, caller: Caller = Depends(require_member()), db: AsyncSession = Depends(get_db)
):
    return await service.create_item(db, caller, body)
