"""Bank routes: connect a bank through Plaid, and check it for new transactions.

Connecting takes three steps: /link gives the app a token to open Plaid's window with, the person signs
in to their bank there, and the window's answer goes to /connections. The app never sees the bank password.
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Caller, require_member

from . import service
from .schemas import ConnectIn, LinkIn, LinkOut, StatusOut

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


@router.delete("/connections/{connection_id}", status_code=204)
async def disconnect(connection_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    await service.disconnect_mine(db, caller, connection_id)


@router.post("/sync", response_model=StatusOut)
async def sync(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Check the household's banks now instead of at the worker's next round."""
    service.require_ready()
    await service.sync_household(db, caller.household_id)
    return await service.overview(db, caller)
