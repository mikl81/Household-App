"""Bank worker job: read new transactions from every connected bank once an hour."""
import logging

from arq.cron import cron
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal

from . import service
from .models import BankConnection

log = logging.getLogger(__name__)


async def sync_banks(ctx) -> int:
    if not get_settings().plaid_ready:
        return 0
    async with SessionLocal() as db:
        ids = list(await db.scalars(select(BankConnection.id).where(BankConnection.needs_reconnect.is_(False))))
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
