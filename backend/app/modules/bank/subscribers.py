"""Bank reactions to other modules' events."""
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import EventEnvelope, EventTypes, on

from . import client, repository, service

log = logging.getLogger(__name__)


@on(EventTypes.MEMBER_REMOVED)
async def disconnect_banks(event: EventEnvelope, db: AsyncSession) -> None:
    """Someone who leaves the household stops sharing their banks. What is in the budget stays."""
    member_id = uuid.UUID(event.payload["member_id"])
    for connection in await repository.member_connections(db, event.household_id, member_id):
        try:
            await service.disconnect(db, connection)
        except client.PlaidError as exc:
            # Nobody is left to try again, so stop reading here even if Plaid wasn't told.
            log.warning("Plaid wasn't told to end item %s (%s). End it in Plaid's dashboard", connection.item_id, exc.code)
            await db.delete(connection)
            await db.commit()
