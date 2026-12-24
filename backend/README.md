# Household App backend

FastAPI modular monolith: one shared core, three feature modules, PostgreSQL,
Redis and an ARQ worker. The database holds what the React app's screens need and
nothing more: see the reviewed ERD (https://claude.ai/artifact/69sCzGWLgrRHoWQf6aTEdG).
Counts on the tabs, month totals, the pie chart and the heat maps are worked out by
the app from these tables, so none of them is stored.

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

Migrations: `0001_initial_schema.py` was the first scaffold; `0002_schema_from_the_app.py`
drops it and creates the current tables (the app only ever ran on sample data);
`0003_member_email.py` adds emails and keeps every account. Run
`alembic upgrade head` (the root `compose.yaml` does this for you). For new tables,
`alembic revision --autogenerate -m "..."` against Postgres. Row-level-security
policies are still a TODO (the template in `alembic/script.py.mako` shows how).

To host the whole app (front end included) on a PC, use the root `compose.yaml`:
see [../HOSTING.md](../HOSTING.md). The `docker-compose.yml` here is for backend
development only.

## Tables

| Table | What it holds |
|---|---|
| `households` | One family, and the time zone that decides what "today" is |
| `members` | The people in it. They sign in with email and password, and an email is unique across the whole server; `email` is empty for people who don't sign in. Accounts from before 0003 sign in by name until the app has asked for their email. Removing someone sets `removed_at` so their name stays on old items |
| `sessions` | Who is signed in on a device (hash of the cookie) |
| `items` | Everything on a day: events, tasks, errands, chores and bills. Repeats are one row per date sharing `series_id`. Bills need `amount_cents` and `category_id`; only chores have a `picture`. `done` is the tick (paid, for a bill) |
| `item_people` | The Who on an item: a member, or any name as written |
| `categories` | Budget categories, in the household's order. "Income" is a fixed choice, not a row |
| `budget_amounts` | A category's monthly amount from `from_month` on (empty = from the start), until a later row changes it |
| `transactions` | Money in and out. Income has no category and is positive; `upload_id` marks rows from a statement picture |
| `uploads` | A statement picture being read. The picture is deleted as soon as it has been read, and the found rows once they are added |
| `outbox_events`, `processed_events` | Worker plumbing for events between modules |

Settings (light or dark, colour palette, Home Screen icon) stay on each device and are not stored.

## Layout

```
app/
  main.py               app factory; mounts core + every module router
  core/                 shared core (every module depends on it; it depends on none)
    config.py           settings (HH_* env vars)
    db.py               engine, Base, HouseholdScoped mixin, RLS set_household()
    models.py           households, members, sessions, outbox_events, processed_events
    deps.py             require_member(): session cookie, CSRF, household check
    events.py           event envelope, catalogue, publish() to outbox, @on subscribers, @idempotent
    security.py         Argon2id passwords, opaque tokens
    router.py           /api/households, /api/auth (sign-in by email), /api/h/{id}/members
  modules/
    _template/          copy this to start a new module
    calendar/           items and the people on them, repeats as a series
    budget/             categories, monthly amounts, transactions
    uploads/            statement pictures -> rows to review -> transactions
  worker/
    settings.py         ARQ WorkerSettings: every module's jobs
    dispatcher.py       outbox -> one job per durable subscriber + Redis pub/sub
```

Every module has the same files: `models`, `schemas`, `repository` (always filters
on `household_id`), `service`, `router`, `subscribers` and `jobs`. Modules
talk through events and don't import each other, with one exception: uploads calls the
budget's service to add the kept rows, so they and the upload are saved together or not at all. Where one table points at another
module's (a bill's category, a transaction's upload) the foreign key is by table
name only.

## Events

| Event | Publisher | Subscribers |
|---|---|---|
| HouseholdCreated | core | budget: adds the starter categories, before the request answers |
| MemberRemoved | core | (live updates) |
| TransactionsRecorded | budget | (live updates) |

Every event also goes to the household's Redis channel for live updates.

## Endpoints

All under `/api/h/{household_id}` unless noted.

| Screen | Endpoints |
|---|---|
| Create household, sign in, sign out | `POST /api/households`, `POST /api/auth/sign-in`, `POST /api/auth/sign-out`, `GET /api/auth/me` (also returns the CSRF token and renews the cookie, so the app calls it on opening) |
| Settings: people | `GET/POST members`, `PATCH/DELETE members/{id}` |
| Home, Calendar, Events, Chores, item pop-up and form | `GET calendar/items?start&end`, `POST calendar/items` (with `repeat`), `PATCH/DELETE calendar/items/{id}?series=` |
| Budget sheet and categories | `GET/POST budget/categories`, `PATCH budget/categories/{id}`, `GET budget/categories/{id}/usage`, `DELETE budget/categories/{id}?move_to=` |
| Monthly amounts | `GET budget/amounts`, `PUT budget/categories/{id}/amounts`, `PUT budget/categories/{id}/plan` (undo) |
| Transactions | `GET budget/transactions?start&end`, `POST budget/transactions` (one or many), `PATCH/DELETE budget/transactions/{id}` |
| Upload statement | `POST uploads`, `GET uploads/{id}`, `POST uploads/{id}/add`, `DELETE uploads/{id}` |

## Main TODOs

- A real `StatementReader` (vision model or OCR) in `uploads/readers.py`. Until there is one, uploading answers 503 and stores nothing
- Row-level security policies in a migration, and the two-household tenancy suite on Postgres
