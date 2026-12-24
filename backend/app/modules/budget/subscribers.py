"""Budget reactions to other modules' events."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, idempotent, on

from . import service
from .schemas import TransactionIn


@on(EventTypes.STATEMENT_REVIEWED)
@idempotent
async def add_transactions_from_statement(event: EventEnvelope, db: AsyncSession) -> None:
    """The rows someone kept from a statement picture become transactions."""
    p = event.payload
    rows = [TransactionIn.model_validate(r) for r in p["rows"]]
    await service.add_transactions(
        db, event.household_id, rows, event.actor_member_id, upload_id=uuid.UUID(p["upload_id"])
    )
