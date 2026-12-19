"""Outbox dispatcher and the generic durable-handler job."""
import json
import uuid

from sqlalchemy import select

from app.core.db import SessionLocal, utcnow
from app.core.events import EventEnvelope, durable_handlers, find_handler, handler_name
from app.core.models import OutboxEvent
from app.core.redis import household_channel

BATCH = 100


async def dispatch_outbox(ctx) -> int:
    """Enqueue one job per durable subscriber, publish to pub/sub, mark dispatched."""
    redis = ctx["redis"]
    async with SessionLocal() as db:
        rows = list(await db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.dispatched_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        ))
        for row in rows:
            for fn in durable_handlers(row.type):
                name = handler_name(fn)
                # _job_id dedupes: a re-dispatch of the same row enqueues nothing new.
                await redis.enqueue_job("handle_event", str(row.id), name, _job_id=f"{row.id}:{name}")
            # Only what happened, never the data: any member (children too) can open the stream,
            # so the app re-fetches through the role-checked routes instead.
            note = json.dumps({"type": row.type, "id": str(row.id)})
            await redis.publish(household_channel(row.household_id), note)
            row.dispatched_at = utcnow()
        await db.commit()
    return len(rows)


async def handle_event(ctx, event_id: str, name: str) -> str:
    fn = find_handler(name)
    if fn is None:
        return f"no handler {name}"
    async with SessionLocal() as db:
        row = await db.get(OutboxEvent, uuid.UUID(event_id))
        if row is None:
            return "missing event"
        await fn(EventEnvelope.model_validate(row.payload), db)
        await db.commit()
    return "ok"
