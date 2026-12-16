# Household App backend

FastAPI modular monolith from the architecture doc: one shared core, five feature
modules, PostgreSQL, Redis and an ARQ worker. This is a scaffold: each part has
working models, routes and tests for its main flow, with `TODO`s marking what's next.

## Run it

```bash
cd backend
cp .env.example .env
docker compose up --build          # api on :8000, worker, postgres, redis
# or, locally:
pip install -e ".[dev]"
uvicorn app.main:app --reload      # API docs at http://localhost:8000/docs
arq app.worker.settings.WorkerSettings
pytest                             # uses SQLite; set HH_DATABASE_URL to run on Postgres
```

Migrations: `alembic/versions/0001_initial_schema.py` creates every table. Run
`alembic upgrade head` (the root `compose.yaml` does this for you). For new tables,
`alembic revision --autogenerate -m "..."` against Postgres. Row-level-security
policies are still a TODO (the template in `alembic/script.py.mako` shows how).

To host the whole app (front end included) on a PC, use the root `compose.yaml`:
see [../HOSTING.md](../HOSTING.md). The `docker-compose.yml` here is for backend
development only.

## Layout

```
app/
  main.py               app factory; mounts core + every module router
  core/                 shared core (every module depends on it; it depends on none)
    config.py           settings (HH_* env vars)
    db.py               engine, Base, HouseholdScoped mixin, RLS set_household()
    models.py           users, oauth_identities, households, memberships, invites, sessions, outbox_events
    deps.py             require_member(*roles): session cookie, CSRF, membership, role check
    events.py           event envelope, catalogue, publish() to outbox, @on subscribers, @idempotent
    recurrence.py       RRULE expansion shared by calendar events and recurring bills
    security.py         Argon2id passwords, opaque tokens
    router.py           /api/auth, /api/households, /api/h/{id}/members|invites
  modules/
    _template/          copy this to start a new module
    budget/             accounts, categories, transactions, allocations, bills, CSV import, month summary
    calendar/           events/tasks/errands, RRULE month view, derived chore/bill items, iCal feed
    chores/             chores, rotation strategies (backtracking, round-robin, least-recent), completions
    uploads/            bank statement pictures -> review -> StatementParsed -> budget transactions
    notifications/      bill-due, event-reminder and chore notifications, web push, SSE live stream
  worker/
    settings.py         ARQ WorkerSettings: every module's jobs and cron schedules
    dispatcher.py       outbox -> one job per durable subscriber + Redis pub/sub
```

Every module has the same files: `models`, `schemas`, `repository` (always filters
on `household_id`), `service` (writes + `publish()` in one transaction), `router`,
`subscribers` and `jobs`. Modules never import each other; they talk through events.

## Events

| Event | Publisher | Subscribers |
|---|---|---|
| MemberJoined / MemberRemoved | core | chores |
| ChoreAssigned | chores | calendar, notifications |
| ChoreCompleted | chores | budget (allowance) |
| BillScheduled | budget | calendar |
| BillDue | budget worker job | notifications |
| TransactionRecorded | budget | live updates |
| EventCreated / EventUpdated | calendar | chores |
| EventReminderDue | calendar worker job | notifications |
| StatementParsed | uploads | budget |

Every event also goes to the household's Redis channel, which feeds
`GET /api/h/{id}/notifications/stream` (SSE) for live updates in open browsers.

## How the requirements map to endpoints

| Requirement | Where |
|---|---|
| Spreadsheet-style budget | `budget` categories, transactions, `budget_allocations` (one per category per month) |
| Month calendar with daily income/expense | `GET calendar/month` + `GET budget/summary` → `by_day` |
| Statement / screenshot upload | `POST uploads/statements`, worker `parse_statement`, `POST .../confirm` |
| Events, tasks, errands and chores per day | calendar item `kind`: event, task, errand, chore, bill |
| Click an item for detail | `GET calendar/events/{id}` |
| Budget pie chart and heat map | `GET budget/summary` → `by_category`, `by_day` |
| Notifications | `notifications` module, SSE stream, worker delivery |

## Main TODOs

- Google OIDC sign-in, invite acceptance, allocation grid editing, event edits and exceptions
- A real `StatementReader` (vision model or OCR) in `uploads/readers.py`
- Port the existing dinner-duty scheduler into `chores/strategies.py` `Backtracking`
- Web push/email delivery, month rollover and autopost jobs
- Initial Alembic migration with RLS policies, and the two-household tenancy suite on Postgres
