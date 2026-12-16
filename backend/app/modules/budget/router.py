"""Budget routes. Viewing and editing are adults-only (children can't see the budget)."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import ADULTS, Member, require_member

from . import repository, service
from .importers import CsvImportSource
from .models import Account, Category, TransactionSource
from .schemas import (
    AccountIn, AccountOut, CategoryIn, CategoryOut, MonthSummary,
    RecurringBillIn, RecurringBillOut, TransactionIn, TransactionOut,
)

router = APIRouter(prefix="/api/h/{household_id}/budget", tags=["budget"])
adult = require_member(*ADULTS)


@router.get("/accounts", response_model=list[AccountOut])
async def list_accounts(member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    return await repository.list_accounts(db, member.household_id)


@router.post("/accounts", response_model=AccountOut, status_code=201)
async def create_account(body: AccountIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    account = Account(household_id=member.household_id, **body.model_dump())
    db.add(account)
    await db.commit()
    return account


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    return await repository.list_categories(db, member.household_id)


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(body: CategoryIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    category = Category(household_id=member.household_id, **body.model_dump())
    db.add(category)
    await db.commit()
    return category


@router.get("/transactions", response_model=list[TransactionOut])
async def list_transactions(
    month: date = Query(description="Any day in the month"),
    member: Member = Depends(adult),
    db: AsyncSession = Depends(get_db),
):
    start, end = service.month_bounds(month)
    return await repository.list_transactions(db, member.household_id, start, end)


@router.post("/transactions", response_model=TransactionOut, status_code=201)
async def create_transaction(
    body: TransactionIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)
):
    return await service.record_transaction(db, member, body)


@router.post("/transactions/import-csv")
async def import_csv(
    account_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    member: Member = Depends(adult),
    db: AsyncSession = Depends(get_db),
):
    rows = CsvImportSource((await file.read()).decode("utf-8-sig")).rows()
    added = await service.import_rows(
        db, member.household_id, account_id, rows, TransactionSource.csv, member.user_id
    )
    await db.commit()
    return {"imported": added, "skipped": len(rows) - added}


@router.get("/summary", response_model=MonthSummary)
async def summary(
    month: date = Query(description="Any day in the month"),
    member: Member = Depends(adult),
    db: AsyncSession = Depends(get_db),
):
    """Pie chart (by_category), heat map and calendar day totals (by_day)."""
    return await service.month_summary(db, member, month)


@router.get("/bills", response_model=list[RecurringBillOut])
async def list_bills(member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    return await repository.list_bills(db, member.household_id)


@router.post("/bills", response_model=RecurringBillOut, status_code=201)
async def create_bill(body: RecurringBillIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    return await service.create_bill(db, member, body)

# TODO: PUT /allocations (spreadsheet-style grid edit), PATCH/DELETE transactions.
