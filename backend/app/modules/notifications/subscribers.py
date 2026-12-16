"""Turn domain events into notifications."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ADULTS
from app.core.events import EventEnvelope, EventTypes, idempotent, on

from . import repository
from .models import NotificationKind
from .service import money, notify


@on(EventTypes.BILL_DUE)
@idempotent
async def bill_due(event: EventEnvelope, db: AsyncSession) -> None:
    p = event.payload
    notify(
        db, event.household_id, await repository.member_ids(db, event.household_id, ADULTS),
        NotificationKind.bill_due, f"{p['name']} due {p['due_on']}", event.id,
        body=f"{money(p['amount_cents'])} is due on {p['due_on']}.", link="/budget/bills",
    )


@on(EventTypes.CHORE_ASSIGNED)
@idempotent
async def chore_assigned(event: EventEnvelope, db: AsyncSession) -> None:
    p = event.payload
    notify(
        db, event.household_id, [uuid.UUID(p["user_id"])], NotificationKind.chore_assigned,
        f"New chore: {p['chore_name']}", event.id, body=f"Due {p['due_on']}.", link="/chores",
    )


@on(EventTypes.EVENT_REMINDER_DUE)
@idempotent
async def event_reminder(event: EventEnvelope, db: AsyncSession) -> None:
    p = event.payload
    # TODO: narrow to attendees once the payload carries them.
    notify(
        db, event.household_id, await repository.member_ids(db, event.household_id),
        NotificationKind.event_reminder, f"Coming up: {p['title']}", event.id,
        link=f"/calendar/events/{p['event_id']}",
    )
