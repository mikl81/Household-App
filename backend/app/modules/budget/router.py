"""Budget routes: the categories, their monthly amounts and transactions behind the Budget page.

Spent, left, the pie chart and the heat maps are added up by the app from these.
"""
import datetime as dt
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import Caller, require_member

from . import importing, repository, service, spreadsheets
from .schemas import (
    AmountIn, AmountOut, CategoryIn, CategoryOut, CategoryPatch, CategoryUsage, ImportIn, ImportPreview,
    TransactionIn, TransactionOut, TransactionPatch,
)

router = APIRouter(prefix="/api/h/{household_id}/budget", tags=["budget"])
anyone = require_member()


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await repository.list_categories(db, caller.household_id)


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def add_category(body: CategoryIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await service.add_category(db, caller, body)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: uuid.UUID, body: CategoryPatch, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    return await service.update_category(db, caller, category_id, body)


@router.get("/categories/{category_id}/usage", response_model=CategoryUsage)
async def category_usage(category_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """What removing the category would move."""
    return await service.category_usage(db, caller, category_id)


@router.delete("/categories/{category_id}", status_code=204)
async def remove_category(
    category_id: uuid.UUID,
    move_to: uuid.UUID = Query(description="The category its transactions and bills move to"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    await service.remove_category(db, caller, category_id, move_to)


@router.get("/amounts", response_model=list[AmountOut])
async def list_amounts(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Every category's amounts by the month each starts. The amount in force in a month is
    the latest one that started by then."""
    return await repository.list_amounts(db, caller.household_id)


@router.put("/categories/{category_id}/amounts", response_model=AmountOut)
async def set_amount(
    category_id: uuid.UUID, body: AmountIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    return await service.set_amount(db, caller, category_id, body)


@router.put("/categories/{category_id}/plan", response_model=list[AmountOut])
async def replace_plan(
    category_id: uuid.UUID, body: list[AmountIn], caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    """Replaces all of a category's amounts, to undo a change."""
    return await service.replace_amounts(db, caller, category_id, body)


@router.get("/transactions", response_model=list[TransactionOut])
async def list_transactions(
    start: dt.date = Query(description="First day, inclusive"),
    end: dt.date = Query(description="Last day, inclusive"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    return await repository.list_transactions(db, caller.household_id, start, end)


@router.post("/transactions", response_model=list[TransactionOut], status_code=201)
async def add_transactions(
    body: list[TransactionIn], caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    txs = await service.add_transactions(db, caller.household_id, body, caller.member_id)
    await db.commit()
    return txs


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
async def update_transaction(
    tx_id: uuid.UUID, body: TransactionPatch, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    return await service.update_transaction(db, caller, tx_id, body)


@router.delete("/transactions/{tx_id}", status_code=204)
async def delete_transaction(tx_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.delete_transaction(db, caller, tx_id)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Template = Literal["household-budget.xlsx", "household-budget.csv", "household-transactions.csv"]


@router.get("/import/{name}", response_class=Response)
async def import_template(name: Template, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """A file to fill in and import. The budget ones start with the household's own categories and amounts."""
    if name == "household-transactions.csv":
        content = spreadsheets.transactions_csv()
    else:
        budget = await importing.current_budget(db, caller.household_id)
        write = spreadsheets.template_xlsx if name.endswith(".xlsx") else spreadsheets.budget_csv
        content = write(budget)
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
    return Response(content, media_type=XLSX if name.endswith(".xlsx") else "text/csv; charset=utf-8", headers=headers)


@router.post("/import/preview", response_model=ImportPreview)
async def preview_import(file: UploadFile = File(...), caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """What a filled-in file would change. Nothing is saved, and the file isn't kept."""
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"That file is too big. The limit is {limit // (1024 * 1024)} MB.")
    return await importing.preview(db, caller, data)


@router.post("/import", status_code=204)
async def save_import(body: ImportIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Saves the rows that were kept: all of them, or none if one is refused."""
    await importing.save(db, caller, body)
