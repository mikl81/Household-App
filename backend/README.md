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
| `google_accounts` | A Google account a member connected (its refresh token is encrypted with `HH_SECRET_KEY`) |
| `google_calendars` | The calendars in it, and which ones the household sees |
| `google_events` | A copy of the events in the shown calendars, one row per date of a repeating event |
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
    google_calendar/    connected Google accounts, and the worker's read-only copy of their events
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
| MemberRemoved | core | google_calendar: disconnects their Google accounts |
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
| Import a spreadsheet | `GET budget/import/{file}` (templates: `household-budget.xlsx`, `household-budget.csv`, `household-transactions.csv`), `POST budget/import/preview` (what a file would change; saves nothing), `POST budget/import` (saves the rows that were kept) |
| Settings: Google Calendar | `GET google`, `POST google/connect` (gives Google's page to go to), `GET /api/google/callback` (where Google sends people back), `PATCH google/calendars/{id}`, `POST google/sync`, `DELETE google/accounts/{id}` |
| Google events on every screen | `GET google/events?start&end` (one row per day) |
| Upload statement | `POST uploads`, `GET uploads/{id}`, `POST uploads/{id}/add`, `DELETE uploads/{id}` |

## Importing a spreadsheet

`budget/spreadsheets.py` holds the format (writing the templates, reading files) and `budget/importing.py` the rules.

- A workbook has a Budget and a Transactions sheet; a CSV file holds one of them. They are told apart by their headings.
- Any row that can't be read stops the whole file. The rows are listed for the person to fix, and saving is all or nothing.
- A transaction with the same date, description and amount as a saved one is marked `already`, and the app leaves it
  unchecked. Each saved one accounts for one row, so two equal purchases on a day can both be added.
- `saved_matches` goes back with each row when saving. If it no longer holds, someone saved the rows meanwhile (or the
  same save was sent twice), and the import is refused.
- An empty starting month means this month. Earlier months, and later months with their own amount, keep theirs.
- The file is never stored.

## Google Calendar

Setup is in [../HOSTING.md](../HOSTING.md), step 7; without it the feature is off. Access is read-only.

- The worker copies last year, this year and next year from every shown calendar every five minutes, and
  matches the copy to what Google sent. Google can't push changes, because the server isn't on the internet.
- An account belongs to a member's id, never to a matching email address. Only its owner can change or disconnect it.
- Calendars start hidden. Events marked private are stored as "Busy", and declined ones are left out.
- An event in several shown calendars appears once, matched by its iCalendar id.

Writing back later needs: the `calendar.events` scope in place of the read-only one in `client.py` (everyone
connects again to agree to it), a choice of which calendar new events go to, and a link from an `items` row to its
Google event so the copy doesn't show it twice. `google_events` already keeps Google's own event and calendar ids.
For repeating events, decide between changing one date and changing them all.

## Main TODOs

- A real `StatementReader` (vision model or OCR) in `uploads/readers.py`. Until there is one, uploading answers 503 and stores nothing
- Row-level security policies in a migration, and the two-household tenancy suite on Postgres
