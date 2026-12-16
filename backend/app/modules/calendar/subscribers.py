"""Calendar reactions: show bills and chore assignments as read-only day items."""
from datetime import date, datetime, time, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, idempotent, on

from . import service
from .models import ItemKind


@on(EventTypes.BILL_SCHEDULED)
@idempotent
async def show_bill_due_dates(event: EventEnvelope, db: AsyncSession) -> None:
    p = event.payload
    start = datetime.combine(date.fromisoformat(p["dtstart"]), time(12), timezone.utc)
    await service.upsert_derived(
        db, event.household_id, "budget", p["bill_id"], ItemKind.bill,
        title=f"{p['name']} due", dtstart=start, rrule=p["rrule"], amount_cents=p["amount_cents"],
    )


@on(EventTypes.CHORE_ASSIGNED)
@idempotent
async def show_chore_assignment(event: EventEnvelope, db: AsyncSession) -> None:
    p = event.payload
    start = datetime.combine(date.fromisoformat(p["due_on"]), time(12), timezone.utc)
    await service.upsert_derived(
        db, event.household_id, "chores", p["assignment_id"], ItemKind.chore,
        title=f"{p['chore_name']} ({p['assignee_name']})", dtstart=start,
    )
