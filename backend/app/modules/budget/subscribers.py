"""Budget reactions to other modules' events."""
import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, idempotent, on

from . import service
from .importers import ImportedRow
from .models import TransactionSource


@on(EventTypes.STATEMENT_PARSED)
@idempotent
async def add_transactions_from_statement(event: EventEnvelope, db: AsyncSession) -> None:
    """A bank statement picture was read: add its rows as transactions (deduped)."""
    p = event.payload
    rows = [
        ImportedRow(
            posted_on=date.fromisoformat(r["posted_on"]),
            amount_cents=int(r["amount_cents"]),
            description=r["description"],
        )
        for r in p["rows"]
    ]
    await service.import_rows(
        db,
        event.household_id,
        uuid.UUID(p["account_id"]),
        rows,
        TransactionSource.statement_image,
        event.actor_user_id,
    )


@on(EventTypes.CHORE_COMPLETED)
@idempotent
async def credit_allowance(event: EventEnvelope, db: AsyncSession) -> None:
    # TODO: if the household configured an allowance for this chore, post a credit.
    return None
