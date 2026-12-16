"""Calendar worker jobs: publish EventReminderDue so notifications can alert people."""
from datetime import datetime, timedelta, timezone

from arq.cron import cron
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.events import EventEnvelope, EventTypes, period_id, publish

from .models import Event
from .service import occurrences

WINDOW = timedelta(minutes=5)


async def publish_event_reminders(ctx) -> int:
    """Every 5 minutes: find occurrences whose reminder time falls in the last window."""
    now = datetime.now(timezone.utc)
    count = 0
    async with SessionLocal() as db:
        events = list(await db.scalars(select(Event).where(Event.remind_minutes_before.is_not(None))))
        for ev in events:
            lead = timedelta(minutes=ev.remind_minutes_before)
            for occ in occurrences([ev], [], now + lead - WINDOW, now + lead, "UTC"):
                await publish(
                    db,
                    EventEnvelope(
                        id=period_id(f"reminder:{ev.id}:{occ.start.isoformat()}"),
                        type=EventTypes.EVENT_REMINDER_DUE,
                        household_id=ev.household_id,
                        payload={"event_id": str(ev.id), "title": ev.title, "start": occ.start.isoformat()},
                    ),
                )
                count += 1
        await db.commit()
    return count


JOBS = [publish_event_reminders]
CRON_JOBS = [cron(publish_event_reminders, minute=set(range(0, 60, 5)), unique=True)]
