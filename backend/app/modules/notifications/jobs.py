"""Notification delivery: web push and email, every 5 minutes."""
from arq.cron import cron


async def deliver_notifications(ctx) -> None:
    # TODO: for undelivered rows, send Web Push (pywebpush + VAPID keys) and/or
    # email, then set delivered_at. Idempotent: only rows with delivered_at NULL.
    return None


JOBS = [deliver_notifications]
CRON_JOBS = [cron(deliver_notifications, minute=set(range(0, 60, 5)), unique=True)]
