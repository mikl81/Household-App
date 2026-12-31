"""Bank routes: connect a bank through Plaid, and check it for new transactions.

Connecting takes three steps: /link gives the app a token to open Plaid's window with, the person signs
in to their bank there, and the window's answer goes to /connections. The app never sees the bank password.
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Caller, require_member
from app.modules.budget.schemas import TransactionOut

from . import service
from .schemas import AccountIn, ConnectIn, FiledOut, FileIn, LinkIn, LinkOut, RestoredIn, ReviewOut, StatusOut

router = APIRouter(prefix="/api/h/{household_id}/bank", tags=["bank"])
anyone = require_member()


@router.get("", response_model=StatusOut)
async def overview(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await service.overview(db, caller)


@router.post("/link", response_model=LinkOut)
async def link(body: LinkIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """A short-lived token that opens Plaid's window."""
    return LinkOut(link_token=await service.link_token(db, caller, body.connection_id))


@router.post("/connections", response_model=StatusOut)
async def connect(body: ConnectIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.connect(db, caller, body)
    return await service.overview(db, caller)


@router.post("/connections/{connection_id}/reconnected", response_model=StatusOut)
async def reconnected(connection_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.reconnected(db, caller, connection_id)
    return await service.overview(db, caller)


@router.post("/connections/{connection_id}/accounts", response_model=StatusOut)
async def set_account(
    connection_id: uuid.UUID, body: AccountIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    """Say that an account is one another connection brings in already, or that it isn't."""
    await service.set_account(db, caller, connection_id, body)
    return await service.overview(db, caller)


@router.delete("/connections/{connection_id}", status_code=204)
async def disconnect(connection_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.disconnect_mine(db, caller, connection_id)


@router.post("/sync", response_model=StatusOut)
async def sync(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Check the household's banks now instead of at the worker's next round."""
    service.require_ready()
    await service.sync_household(db, caller.household_id)
    return await service.overview(db, caller)


@router.get("/review", response_model=ReviewOut)
async def review(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Bank transactions that aren't in the budget: waiting for someone, pending at the bank, or set aside."""
    return await service.review(db, caller.household_id)


@router.post("/review/{row_id}", response_model=FiledOut)
async def file(row_id: uuid.UUID, body: FileIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """409 when someone else, or the hourly check, got to it first."""
    return await service.file(db, caller, row_id, body)


@router.post("/restored", response_model=TransactionOut, status_code=201)
async def restore_row(body: RestoredIn, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Undo deleting a budget row that a bank reported."""
    return await service.restore_row(db, caller, body)
