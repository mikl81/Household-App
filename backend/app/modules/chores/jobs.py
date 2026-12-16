"""Chores worker job: weekly rotation, Sunday evening household time."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from arq.cron import cron
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import Household

from .service import build_rotation


async def weekly_rotation(ctx) -> int:
    """Runs hourly on Sundays; acts for each household whose local time is 18:00-18:59.

    Keyed by ISO week (rotation:2026-W51), so a retry never duplicates work.
    """
    total = 0
    async with SessionLocal() as db:
        for h in await db.scalars(select(Household)):
            local = datetime.now(ZoneInfo(h.timezone))
            if local.weekday() == 6 and local.hour == 18:
                total += await build_rotation(db, h.id, local.date() + timedelta(days=1))
        await db.commit()
    return total


JOBS = [weekly_rotation]
CRON_JOBS = [cron(weekly_rotation, minute={0}, unique=True)]
