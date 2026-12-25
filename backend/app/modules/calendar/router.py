"""Calendar routes: every item on a day (events, tasks, errands, chores, bills, income)."""
import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Caller, require_member

from . import repository, service
from .schemas import ItemIn, ItemOut, ItemPatch

router = APIRouter(prefix="/api/h/{household_id}/calendar", tags=["calendar"])
anyone = require_member()


@router.get("/items", response_model=list[ItemOut])
async def list_items(
    start: dt.date = Query(description="First day, inclusive"),
    end: dt.date = Query(description="Last day, inclusive"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    if (end - start).days > 400:
        raise HTTPException(422, "Ask for at most about a year at a time")
    return await repository.list_items(db, caller.household_id, start, end)


@router.post("/items", response_model=list[ItemOut], status_code=201)
async def create_item(body: ItemIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Adds an item, or one per date when it repeats. Returns every item made."""
    return await service.create(db, caller, body)


@router.patch("/items/{item_id}", response_model=list[ItemOut])
async def update_item(
    item_id: uuid.UUID,
    body: ItemPatch,
    series: bool = Query(False, description="Also change the later items in its series"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    """Edits or ticks off an item. Returns every item changed."""
    return await service.update(db, caller, item_id, body, series)


@router.delete("/items/{item_id}", status_code=204)
async def delete_item(
    item_id: uuid.UUID,
    series: bool = Query(False, description="Also delete the later items in its series"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    await service.delete(db, caller, item_id, series)
