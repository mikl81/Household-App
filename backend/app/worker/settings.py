"""ARQ worker. Run with: arq app.worker.settings.WorkerSettings

| Job                          | Schedule                              |
|------------------------------|---------------------------------------|
| Outbox dispatch              | Every few seconds (loop below)        |
| Chore rotation               | Weekly, Sunday evening household time |
| Reminders (events, delivery) | Every 5 minutes                       |
| Recurring transaction posting| Daily                                 |
| Budget month rollover        | Nightly                               |
"""
import asyncio

from arq.cron import cron

from app.core.redis import redis_settings
from app.modules import load
from app.worker.dispatcher import dispatch_outbox, handle_event

load("subscribers")  # register every module's event handlers
_jobs = load("jobs")

DISPATCH_INTERVAL_SECONDS = 3


async def startup(ctx) -> None:
    async def loop():
        while True:
            try:
                await dispatch_outbox(ctx)
            except Exception:  # noqa: BLE001 - keep dispatching; errors are logged by ARQ
                pass
            await asyncio.sleep(DISPATCH_INTERVAL_SECONDS)

    ctx["dispatch_task"] = asyncio.create_task(loop())


async def shutdown(ctx) -> None:
    ctx["dispatch_task"].cancel()


class WorkerSettings:
    redis_settings = redis_settings()
    on_startup = startup
    on_shutdown = shutdown
    functions = [handle_event, dispatch_outbox] + [fn for m in _jobs for fn in m.JOBS]
    cron_jobs = [cron(dispatch_outbox, second={0, 30}, unique=True)] + [c for m in _jobs for c in m.CRON_JOBS]
