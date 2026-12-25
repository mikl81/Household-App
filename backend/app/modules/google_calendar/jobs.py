"""Google Calendar worker job: import every connected account's calendars every five minutes."""
import logging

from arq.cron import cron
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal

from . import service
from .models import GoogleAccount

log = logging.getLogger(__name__)


async def sync_google_calendars(ctx) -> int:
    if not get_settings().google_ready:
        return 0
    async with SessionLocal() as db:
        ids = list(await db.scalars(select(GoogleAccount.id).where(GoogleAccount.needs_reconnect.is_(False))))
    done = 0
    for account_id in ids:
        try:
            async with SessionLocal() as db:
                done += await service.sync_account(db, account_id)
        except Exception:  # noqa: BLE001 - one account's trouble mustn't stop the others
            log.exception("Importing Google account %s failed", account_id)
    return done


JOBS = [sync_google_calendars]
CRON_JOBS = [cron(sync_google_calendars, minute=set(range(0, 60, 5)), unique=True)]
