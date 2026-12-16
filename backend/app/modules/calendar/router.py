"""Calendar routes. Everyone can view; children can create and edit only their own events."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import Member, require_member
from app.core.models import Household
from app.core.security import hash_token, new_token

from . import ical, repository, service
from .models import CalendarFeed, Event
from .schemas import EventIn, EventOut, MonthView

router = APIRouter(prefix="/api/h/{household_id}/calendar", tags=["calendar"])
feed_router = APIRouter(prefix="/api/calendar", tags=["calendar"])
anyone = require_member()


@router.get("/month", response_model=MonthView)
async def month(
    month: date = Query(description="Any day in the month"),
    member: Member = Depends(anyone),
    db: AsyncSession = Depends(get_db),
):
    """Month grid: every day with its events, tasks, errands, chores and bills.

    Daily income/expense comes from GET /budget/summary (by_day); the client merges them.
    """
    return await service.month_view(db, member, month)


@router.get("/events/{event_id}", response_model=EventOut)
async def get_event(event_id: uuid.UUID, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Detail for the pop-up when an item on a day is clicked."""
    event = await repository.get_event(db, member.household_id, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return event


@router.post("/events", response_model=EventOut, status_code=201)
async def create_event(body: EventIn, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await service.create_event(db, member, body)


@router.delete("/events/{event_id}", status_code=204)
async def delete_event(event_id: uuid.UUID, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    event = await repository.get_event(db, member.household_id, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    if not service.can_edit(member, event):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't edit this item")
    await db.delete(event)
    await db.commit()

# TODO: PATCH /events/{id} (publish EventUpdated), POST /events/{id}/exceptions
# (move/cancel/complete one occurrence).


@router.post("/feeds", status_code=201)
async def create_feed(member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    """Create a read-only iCal subscription URL. The token is shown once."""
    token = new_token()
    db.add(CalendarFeed(household_id=member.household_id, token_hash=hash_token(token)))
    await db.commit()
    return {"url": f"/api/calendar/{token}/calendar.ics"}


@feed_router.get("/{token}/calendar.ics")
async def ics_feed(token: str, db: AsyncSession = Depends(get_db)):
    """No session: the token is the credential, so Google/Apple Calendar can subscribe."""
    feed = await db.scalar(
        select(CalendarFeed).where(CalendarFeed.token_hash == hash_token(token), CalendarFeed.revoked.is_(False))
    )
    if feed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Feed not found")
    household = await db.get(Household, feed.household_id)
    events = list(await db.scalars(select(Event).where(Event.household_id == feed.household_id)))
    return Response(ical.render(events, household.name), media_type="text/calendar")
