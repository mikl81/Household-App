"""Budget reactions to other modules' events."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, idempotent, on

from . import service
from .schemas import TransactionIn


@on(EventTypes.HOUSEHOLD_CREATED, durable=False)
async def add_starter_categories(event: EventEnvelope, db: AsyncSession) -> None:
    """A new household starts with a few categories, each with no budget yet."""
    await service.add_starter_categories(db, event.household_id, event.payload["starter_categories"])


@on(EventTypes.STATEMENT_REVIEWED)
@idempotent
async def add_transactions_from_statement(event: EventEnvelope, db: AsyncSession) -> None:
    """The rows someone kept from a statement picture become transactions."""
    p = event.payload
    rows = [TransactionIn.model_validate(r) for r in p["rows"]]
    await service.add_transactions(
        db, event.household_id, rows, event.actor_member_id, upload_id=uuid.UUID(p["upload_id"])
    )
