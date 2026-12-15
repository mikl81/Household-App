# Household App: clickable prototype

A single-file, front-end-only prototype of the Household App (calendar, budget, chores, notifications). It uses no build step or backend. All data is sample data generated relative to the current month, and nothing is saved.

## How to open it

- **Simplest:** double-click `index.html` (or open it from your browser with File > Open).
- **From VS Code:** right-click `index.html` and choose "Open with Live Server" (Live Server extension), or run a quick local server from the repo root:

  ```bash
  python -m http.server 8000
  # then visit http://localhost:8000/prototype/
  ```

An internet connection is only needed for the Google Fonts; the page works without it using fallback fonts.

## What it covers

- Month-by-month calendar with each day's income and expenses next to its events
- Events, tasks, errands, chores and bills on each day, each opening a detail pop-up
- Separate budget view: spreadsheet-style editable tables, a spending-by-category pie chart, a daily spending heat map and upcoming bills
- Bank statement / screenshot upload (mocked: any image adds 5 sample transactions)
- Notification bell and toast pop-ups for bills, reminders and chores

Household members shown (Michael, Jordan, Ava) are sample names.

## Status

This is a design reference only. The production app is planned as a FastAPI modular monolith (budget, calendar and chores modules) with a React PWA front end, Postgres and a Redis worker.
