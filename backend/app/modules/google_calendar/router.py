"""Google routes: connect an account, choose its calendars, and read the copied events."""
import datetime as dt
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import Caller, current_member, current_session, require_member
from app.core.models import Session

from . import client, repository, service
from .schemas import CalendarPatch, ConnectOut, EventOut, StatusOut

log = logging.getLogger(__name__)
router = APIRouter(tags=["google calendar"])
BASE = "/api/h/{household_id}/google"
anyone = require_member()


@router.get(BASE, response_model=StatusOut)
async def overview(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await service.overview(db, caller)


@router.post(BASE + "/connect", response_model=ConnectOut)
async def connect(caller: Caller = Depends(anyone), session: Session = Depends(current_session)):
    """The Google page to send this person to."""
    if not get_settings().google_ready:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google Calendar isn't set up on this server yet")
    return ConnectOut(url=client.consent_url(service.make_state(session)))


@router.get("/api/google/callback", include_in_schema=False)
async def callback(
    request: Request, state: str = "", code: str = "", error: str = "", db: AsyncSession = Depends(get_db)
):
    """Where Google sends people back. Always ends in the app, which says how it went."""

    def back(outcome: str) -> RedirectResponse:
        return RedirectResponse(f"{get_settings().public_url.rstrip('/')}/?google={outcome}", status.HTTP_303_SEE_OTHER)

    if not get_settings().google_ready:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        session = await current_session(request, db)
        member = await current_member(session, db)
    except HTTPException:
        return back("signed-out")
    if not service.state_ok(session, state):
        return back("expired")
    if error or not code:
        return back("cancelled")
    try:
        return back(await service.connect(db, member, code))
    except client.GoogleError as exc:
        log.warning("Connecting a Google account failed: %s", exc)
        return back("failed")


@router.patch(BASE + "/calendars/{calendar_id}", response_model=StatusOut)
async def show_calendar(
    calendar_id: uuid.UUID,
    body: CalendarPatch,
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    """Show one of your calendars to the household, or stop."""
    await service.show(db, caller, calendar_id, body.shown)
    return await service.overview(db, caller)


@router.post(BASE + "/sync", response_model=StatusOut)
async def sync(caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Copy your calendars now instead of at the worker's next round."""
    await service.sync_member(db, caller)
    return await service.overview(db, caller)


@router.delete(BASE + "/accounts/{account_id}", status_code=204)
async def disconnect(account_id: uuid.UUID, caller: Caller = Depends(anyone), db: AsyncSession = Depends(get_db)):
    for account in await repository.member_accounts(db, caller.household_id, caller.member_id):
        if account.id == account_id:
            return await service.disconnect(db, account)
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")


@router.get(BASE + "/events", response_model=list[EventOut])
async def list_events(
    start: dt.date = Query(description="First day, inclusive"),
    end: dt.date = Query(description="Last day, inclusive"),
    caller: Caller = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    if (end - start).days > 400:
        raise HTTPException(422, "Ask for at most about a year at a time")
    return await service.events(db, caller.household_id, start, end)
