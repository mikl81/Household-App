# Household App

One place for a household's calendar, budget and chores. It shows each day's events, tasks, errands, chores and bills next to that day's income and spending, keeps a spreadsheet-style budget with a pie chart and spending heat map, reads pictures of bank statements into the budget, and reminds people about bills, events and chores. It installs on an iPad as a home-screen app.

## What's in this repo

| Folder | What it is | Docs |
|---|---|---|
| `frontend/` | The app: React 19 + TypeScript + Vite, installable as a PWA. **All new work goes here.** | [frontend/README.md](frontend/README.md) |
| `backend/` | FastAPI modular monolith (calendar, budget, statement uploads) with PostgreSQL, Redis and an ARQ worker | [backend/README.md](backend/README.md) |
| `compose.yaml`, `.env.example` | Runs everything on one PC with Docker, with HTTPS through Tailscale | [HOSTING.md](HOSTING.md) |
| `index.html`, `css/`, `js/` | The original static prototype, kept as a design reference only | [below](#static-prototype) |

## Quick start

**Work on the front end** (needs the backend below running on port 8000):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

**Run the backend on its own:**

```bash
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload      # API docs at http://localhost:8000/docs
pytest
```

**Host the whole app on your PC** (front end, API, worker, Postgres, Redis):

```bash
cp .env.example .env               # fill in POSTGRES_PASSWORD and HH_SECRET_KEY
docker compose up -d --build       # http://localhost:8080
```

Then follow [HOSTING.md](HOSTING.md) to add HTTPS with Tailscale and install the app on an iPad.

## Features

- Month-by-month calendar with each day's income and expenses next to its events
- Events, tasks, errands, chores, bills and expected income on each day; clicking any item opens a detail pop-up, and items can be added, edited, coloured and deleted
- Calendar toggle between the events view and a spending heat map
- Events page with what's coming up, and a Chores page with progress by person and check-offs
- Separate budget page: spreadsheet-style editable tables, spending-by-category pie chart, daily spending heat map, upcoming bills and money coming in
- Upload a picture of a bank statement or transaction screenshot to add its transactions (the screens are ready; the reader itself isn't set up yet)
- Import a budget and transactions from Excel or CSV: download a template, fill it in, and check the changes before they are saved
- A count on each tab of what needs attention there, and pull down to refresh on phones and iPad

## Status

- **Front end:** connected to the backend. People sign in with an email and password, and everything they change is saved.
- **Backend:** models, routes, migrations and tests for every screen. Still to do: real statement reading and row-level security.
- **Hosting:** Docker Compose + Tailscale setup is ready (see [HOSTING.md](HOSTING.md)).
- **Next step:** choose and add a statement reader (`backend/app/modules/uploads/readers.py`).

## Static prototype

The first, front-end-only version of the design, with no build step. Open `index.html` in a browser, or run `python -m http.server 8000` from the repo root and visit <http://localhost:8000/>. It is not updated any more; the React app in `frontend/` replaces it.
