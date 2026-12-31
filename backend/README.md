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
| `items` | Everything on a day: events, tasks, errands, chores, bills and income. Repeats are one row per date sharing `series_id`. Bills need `amount_cents` and `category_id` (imported ones can wait for them); only chores have a `picture`. `done` is the tick (paid, for a bill; received, for income). Income has the amount expected in `amount_cents`, and once received its `transaction_id` (empty if it isn't in the budget) and whether the tick added that (`made_transaction`) |
| `item_people` | The Who on an item: a member, or any name as written |
| `categories` | Budget categories, in the household's order. "Income" is a fixed choice, not a row |
| `budget_amounts` | A category's monthly amount from `from_month` on (empty = from the start), until a later row changes it |
| `transactions` | Money in and out. Income has no category and is positive; `upload_id` marks rows from a statement picture |
| `uploads` | A statement picture being read. The picture is deleted as soon as it has been read, and the found rows once they are added |
| `google_accounts` | A Google account a member connected (its refresh token is encrypted with `HH_SECRET_KEY`) |
| `google_calendars` | The calendars in it, and which ones are imported |
| `google_imports` | Which item each Google entry became and what was last put in it, so importing again never adds it twice or undoes an edit |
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
    google_calendar/    connected Google accounts, and the import that turns their entries into items
    uploads/            statement pictures -> rows to review -> transactions
  worker/
    settings.py         ARQ WorkerSettings: every module's jobs
    dispatcher.py       outbox -> one job per durable subscriber + Redis pub/sub
```

Every module has the same files: `models`, `schemas`, `repository` (always filters
on `household_id`), `service`, `router`, `subscribers` and `jobs`. Modules
talk through events and don't import each other, with three exceptions: ticking income calls the budget's service, so the tick and its transaction are saved together; uploads calls the
budget's service to add the kept rows, so they and the upload are saved together or not at all. The Google import writes `items` itself, for the same reason. Where one table points at another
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
| Settings: Google Calendar | `GET google`, `POST google/connect` (gives Google's page to go to), `GET /api/google/callback` (where Google sends people back), `PATCH google/calendars/{id}` (`shown`, `remove`), `POST google/sync`, `DELETE google/accounts/{id}?remove=` |
| Upload statement | `POST uploads`, `GET uploads/{id}`, `POST uploads/{id}/add`, `DELETE uploads/{id}` |

## Income

A paycheck is an item of type `income`. The budget only ever counts transactions, so an unticked one is never money the household has.

- Ticking it (`PATCH calendar/items/{id}` with `done`, and `received` for what arrived) looks for income in the budget of the same
  amount within 5 days that no other paycheck has. If there is one it is used; otherwise a transaction is added, dated on the
  item's day, or today if it came early or more than 5 days late, unless `received.date` says when (`receive` in `budget/service.py`).
- Income within 5%, or income of the pay's amount further from its day when it came early or late, could also be someone else's pay, so the answer is 409 until the person says: `received.transaction_id` or
  `received.separate`. The app works out the same thing beforehand (`payFound` in `selectors.ts`) and asks in the pop-up.
- Unticking, or changing the kind, removes the transaction only if the tick added it and no bank has reported it since (`source`). Deleting the item keeps it.
  Putting back a deleted transaction (`pay_for`) links the two again.
- Ticks in one household wait for each other, so two people can't add the same pay twice.
- A statement reader should skip pay that is already ticked, as the spreadsheet import does (`ticked_income`).

## Importing a spreadsheet

`budget/spreadsheets.py` holds the format (writing the templates, reading files) and `budget/importing.py` the rules.

- A workbook has a Budget and a Transactions sheet; a CSV file holds one of them. They are told apart by their headings.
- Any row that can't be read stops the whole file. The rows are listed for the person to fix, and saving is all or nothing.
- A transaction with the same date, description and amount as a saved one is marked `already`, and the app leaves it
  unchecked. Each saved one accounts for one row, so two equal purchases on a day can both be added.
- Income of the same amount within 5 days of a paycheck that ticking added is `already` too, whatever it is called in the file.
  Within 5% it is `ticked_pay`: the app leaves it unchecked and asks if it is the same pay.
- `saved_matches` goes back with each row when saving. If it no longer holds, someone saved the rows meanwhile (or the
  same save was sent twice), and the import is refused.
- An empty starting month means this month. Earlier months, and later months with their own amount, keep theirs.
- The file is never stored.

## Google Calendar

Setup is in [../HOSTING.md](../HOSTING.md), step 7; without it the feature is off. Google is only ever read.

Every five minutes the worker reads last year, this year and next year from every ticked calendar and saves each
entry as an ordinary item (`importing.py`). Google can't push changes, because the server isn't on the internet.

- **Kinds** come from the words in the title (`sorting.py`; no outside service). In order: a kind written in front
  ("Chore: dishes"), a calendar named after a kind ("Chores"), other guests (an event, unless
  the title opens with a plain bill, errand or chore, like "Pay rent"), then the word rules. Anything else is an event.
  When someone changes an item's kind, other imported items with the same title follow.
- **Bills** take their amount from a "$" in the title or notes, and their category from the title. Without them the bill
  waits; filling one in fills in the others with the same title that have none.
- **Income** (paycheck, payday, salary, direct deposit and so on) takes its amount the same way. Pay already past when first
  imported, or when it is first sorted as income, counts as received without adding anything to the budget.
- **Who** is anyone in the household named in the title, or else the owner when it is their main calendar.
- **Later changes in Google** update only the fields nobody has changed in the app. An entry deleted in Google takes its item
  with it unless someone changed or ticked it. An item deleted in the app doesn't come back.
- **No duplicates**: the same entry in two calendars, or a hand-written item with the same title and day, is one item.
- **Repeating entries** become what a repeat is everywhere in the app: an item per date, sharing a `series_id`.
  `items.repeats` says how, from Google's own rule (`repeats.py`), including patterns the app's form doesn't offer. Google
  keeps some repeats as a list of dates with no rule; their pattern is worked out from the dates ("Every 2 weeks, with
  breaks" when it skips some), and stays "Yes" when they follow none or there are fewer than three. Dates that Google moved
  or changed on their own are just items that differ. When someone changes or deletes "this and all later dates", dates that
  come into range later follow: the import looks at the last two dates before a new one.
- An entry over several days is one item a day, up to 31; a longer one is a single item on its first day. Private entries only
  say "Busy", declined ones are left out, and things already past when first imported count as done.
- An account belongs to a member's id, never to a matching email address. Only its owner can change or disconnect it.

Writing back later needs: the `calendar.events` scope in place of the read-only one in `client.py` (everyone connects again to
agree to it), Google's own event id on `google_imports` (now only a hash of it is kept), and a choice of which calendar new items
go to. For repeating entries, decide between changing one date and changing them all.

## Banks

Setup is in [../HOSTING.md](../HOSTING.md), step 8; without it the feature is off. Transactions come through Plaid and are only read.
The design is in [../docs/superpowers/specs](../docs/superpowers/specs/2026-12-25-plaid-bank-link-design.md).

- The worker asks Plaid for changes at seven minutes past every hour. Plaid can't notify the app, because the server isn't on the internet.
- Each connection remembers a cursor, saved together with the changes it covers, so a PC that slept catches up without gaps or repeats.
- Everything Plaid reports is kept in `bank_transactions`, not in the budget. Pending ones say `pending`; when one posts, Plaid
  replaces it, and the final one becomes `review`, `added` or `aside`.
- Amounts are turned round: Plaid counts money out as positive, the app as negative.
- An account that two people share comes in only through the connection that was read first. It is recognised by bank, kind, last digits
  and name, and its owner can correct that in Settings. What came before that connection's start still comes
  from the other one, and if it goes, the other one reads everything again.
- Filing is in `bank/filing.py`, in this order: something the budget may have already (within 5 days, same amount, or within 5% for
  income) waits for a person; transfers between own accounts go aside (a card payment only if it also
  arrived on a connected card); a merchant whose last two are filed the same way is added; the
  rest wait. Payment apps and cash always wait. Matches are worked out when read, not stored.
- `bank_transactions.saved` is what filing last put in the budget row. The bank's later corrections apply only where the row still
  says that, so nobody's edit is undone. A row deleted in the budget stays deleted.
- `transactions.source` is `bank` once a bank made or confirmed a row. Spreadsheet imports match those by amount and nearby day.
- Only the person who connected a bank can sign in to it again or disconnect it. Everyone in the household sees it.
- Disconnecting tells Plaid first and fails if Plaid can't be reached, so access isn't left running unseen. After a changed
  `HH_SECRET_KEY` it can't tell Plaid, and logs the connection's id instead.
- Someone who leaves the household keeps their banks for five minutes, so a removal can be undone. Then the hourly job ends them.
- `problem` says why a bank can't be read, apart from outages. Every bank is tried each round, so one that recovers clears itself.
- Tokens and Plaid's answers are never logged, only its error codes.

## Main TODOs

- A real `StatementReader` (vision model or OCR) in `uploads/readers.py`. Until there is one, uploading answers 503 and stores nothing
- Row-level security policies in a migration, and the two-household tenancy suite on Postgres
