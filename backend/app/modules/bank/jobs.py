"""Bank worker job: read new transactions from every connected bank once an hour, and end those of people who left."""
import logging

from arq.cron import cron
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.models import Member

from . import service
from .models import BankConnection

log = logging.getLogger(__name__)


async def sync_banks(ctx) -> int:
    if not get_settings().plaid_ready:
        return 0
    async with SessionLocal() as db:
        await service.disconnect_removed(db)
        # Those with a problem too: some pass, such as a key that is put back.
        q = select(BankConnection.id).join(Member, Member.id == BankConnection.member_id).where(Member.removed_at.is_(None))
        ids = list(await db.scalars(q))
    done = 0
    for connection_id in ids:
        try:
            async with SessionLocal() as db:
                done += await service.sync_connection(db, connection_id)
        except Exception as exc:  # noqa: BLE001 - one bank's trouble mustn't stop the others
            # Only the kind: a database error's text can hold the transactions themselves.
            log.error("Checking bank connection %s failed: %s", connection_id, type(exc).__name__)
    return done


JOBS = [sync_banks]
CRON_JOBS = [cron(sync_banks, minute=7, unique=True)]
