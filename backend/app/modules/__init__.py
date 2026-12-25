"""Feature modules. Each owns its tables, schemas, router, subscribers and jobs.

Rules (from the architecture doc):
- A module may import from app.core, never from another module's internals.
- Cross-module communication goes through domain events (app.core.events).

Every module has the same layout, copied from `_template/`:

    models.py       SQLAlchemy tables (all HouseholdScoped)
    schemas.py      Pydantic request/response models
    repository.py   Queries; every function takes household_id and filters on it
    service.py      Business rules; writes + publish() in one transaction
    router.py       FastAPI routes under /api/h/{household_id}/<module>
    subscribers.py  Handlers for other modules' events
    jobs.py         ARQ worker jobs (cron + deferred)
"""
import importlib
from types import ModuleType

MODULES = ["bank", "budget", "calendar", "google_calendar", "uploads"]


def load(part: str) -> list[ModuleType]:
    """Import `app.modules.<name>.<part>` for every module (e.g. 'router', 'subscribers')."""
    return [importlib.import_module(f"app.modules.{name}.{part}") for name in MODULES]
