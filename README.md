# Household App

- **React app:** [`frontend/`](frontend/README.md), the clickable React + TypeScript front end. Start here for new work.
- **Static prototype:** `index.html`, `css/` and `js/` at the root, the original design reference described below.
- **Host it on your PC:** [`HOSTING.md`](HOSTING.md), Docker Compose for the React app, backend, Postgres and Redis, with HTTPS through Tailscale.
- **Backend:** [`backend/`](backend/README.md), the FastAPI modular monolith.

## Static prototype

A front-end-only prototype of the Household App (calendar, budget, chores, notifications). It uses no build step or backend. All data is sample data generated relative to the current month, and nothing is saved.

### Files

- `index.html`: the page structure
- `css/styles.css`: all styles
- `js/app.js`: sample data and all behaviour (calendar, events, chores, budget, upload, notifications)

### How to open it

- **Simplest:** double-click `index.html` (or open it from your browser with File > Open).
- **From VS Code:** right-click `index.html` and choose "Open with Live Server" (Live Server extension), or run a quick local server from the repo root:

  ```bash
  python -m http.server 8000
  # then visit http://localhost:8000/
  ```

An internet connection is only needed for the Google Fonts; the page works without it using fallback fonts.

### What it covers

- Month-by-month calendar with each day's income and expenses next to its events
- Events, tasks, errands, chores and bills on each day. One click opens an item's detail pop-up, a double click opens the whole day, and a click on an empty part of a day adds a new item
- Add and edit form for any event, task, errand or chore, with a rainbow colour wheel to set its colour on the calendar, plus delete
- Calendar toggle between the events view and a spending heat map
- Events page: next event, counts for the week and the next 14 days, and each upcoming day's events with Edit
- Chores page: chores left this week, progress by person, missed chores, and the next 14 days with check-offs that cross the chore out on the calendar
- Separate budget view: daily spending heat map at the top, spreadsheet-style editable tables, a spending-by-category pie chart and upcoming bills
- Bank statement / screenshot upload (mocked: any image adds 5 sample transactions)
- Notification bell and toast pop-ups for bills, reminders and chores

Household members shown (Michael, Jordan, Ava) are sample names.

### Status

This is a design reference only. The production app is planned as a FastAPI modular monolith (budget, calendar and chores modules) with a React PWA front end, Postgres and a Redis worker.
