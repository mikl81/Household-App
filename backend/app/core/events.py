"""Domain event bus (transactional outbox).

Modules publish facts; other modules react. Publishers never know who listens.

1. `publish()` adds an outbox_events row in the caller's transaction, so the
   event exists only if the change commits.
2. In-process subscribers (`on(..., durable=False)`) run right after commit via
   `run_inprocess()`, for fast non-critical work such as cache invalidation.
3. The worker's dispatcher reads undispatched rows and enqueues one job per
   durable subscriber, then marks the row dispatched (see app/worker/dispatcher.py).
4. The dispatcher also publishes to Redis channel `household:{id}` for the SSE stream.

Handlers must be idempotent: wrap them with `idempotent()` so a redelivered
event changes nothing.
"""
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.models import OutboxEvent, ProcessedEvent


class EventEnvelope(BaseModel):
    """The one envelope every event uses."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: str
    household_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    occurred_at: datetime = Field(default_factory=utcnow)
    version: int = 1
    payload: dict[str, Any] = Field(default_factory=dict)


class EventTypes:
    """Every event in the system. Add new ones here so the catalogue stays in one place."""

    # Core
    MEMBER_JOINED = "MemberJoined"
    MEMBER_REMOVED = "MemberRemoved"
    # Chores
    CHORE_ASSIGNED = "ChoreAssigned"
    CHORE_COMPLETED = "ChoreCompleted"
    # Budget
    BILL_SCHEDULED = "BillScheduled"
    BILL_DUE = "BillDue"  # published by the worker
    TRANSACTION_RECORDED = "TransactionRecorded"
    # Calendar
    EVENT_CREATED = "EventCreated"
    EVENT_UPDATED = "EventUpdated"
    EVENT_REMINDER_DUE = "EventReminderDue"  # published by the worker
    # Uploads
    STATEMENT_PARSED = "StatementParsed"


Handler = Callable[[EventEnvelope, AsyncSession], Awaitable[None]]

_durable: dict[str, list[Handler]] = defaultdict(list)
_inprocess: dict[str, list[Handler]] = defaultdict(list)


def period_id(key: str) -> uuid.UUID:
    """Deterministic event ID for worker-published events, e.g. 'billdue:{bill}:{date}'.

    A retried job republishes the same ID, and idempotent handlers ignore it.
    """
    return uuid.uuid5(uuid.NAMESPACE_URL, f"household-app:{key}")


def on(event_type: str, *, durable: bool = True) -> Callable[[Handler], Handler]:
    """Decorator to subscribe a handler to an event type."""

    def register(fn: Handler) -> Handler:
        (_durable if durable else _inprocess)[event_type].append(fn)
        return fn

    return register


def durable_handlers(event_type: str) -> list[Handler]:
    return list(_durable.get(event_type, []))


def handler_name(fn: Handler) -> str:
    return f"{fn.__module__}.{fn.__qualname__}"


def find_handler(name: str) -> Handler | None:
    for handlers in _durable.values():
        for fn in handlers:
            if handler_name(fn) == name:
                return fn
    return None


async def publish(session: AsyncSession, event: EventEnvelope) -> EventEnvelope:
    """Write the event to the outbox in the caller's transaction. Caller commits.

    Publishing an ID that already exists (a retried job using period_id) is a no-op.
    """
    if await session.get(OutboxEvent, event.id) is not None:
        return event
    session.add(
        OutboxEvent(
            id=event.id,
            household_id=event.household_id,
            type=event.type,
            payload=event.model_dump(mode="json"),
            created_at=event.occurred_at,
        )
    )
    return event


async def run_inprocess(session: AsyncSession, events: list[EventEnvelope]) -> None:
    """Run non-durable subscribers. Call after commit; failures must not break the request."""
    for event in events:
        for fn in _inprocess.get(event.type, []):
            try:
                await fn(event, session)
            except Exception:  # noqa: BLE001 - best effort by design
                pass


def idempotent(fn: Handler) -> Handler:
    """Skip the handler if it already processed this event ID."""

    async def wrapper(event: EventEnvelope, session: AsyncSession) -> None:
        name = handler_name(fn)
        seen = await session.scalar(
            select(ProcessedEvent).where(
                ProcessedEvent.event_id == event.id, ProcessedEvent.handler == name
            )
        )
        if seen:
            return
        await fn(event, session)
        session.add(ProcessedEvent(event_id=event.id, handler=name))

    wrapper.__module__ = fn.__module__
    wrapper.__qualname__ = fn.__qualname__
    return wrapper
