# Household app: React front end

The clickable front end of the Household App, built with React 19, TypeScript and Vite. It runs on sample data in the browser; nothing is saved yet. It covers the calendar, Events and Chores pages, budget, statement upload and notifications, with the same look as the static prototype at the repo root.

## Run it

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Other scripts: `npm run build` (type-checks, then builds into `dist/`), `npm run typecheck`, `npm run preview` (serves the build).

## How it's organised

```
src/
  main.tsx, App.tsx      entry point and page shell (header, page, pop-ups, toasts)
  styles.css             all styles (shared with the static prototype)
  lib/                   date and money helpers (dates are local YYYY-MM-DD keys, money is integer cents)
  data/                  types, constants, sample data, selectors
  state/
    household.tsx        data store: items, transactions, budgets and their actions
    ui.tsx               UI state: open pop-up, selected month, calendar mode, toasts
    useRoute.ts          hash routing: #calendar, #events, #chores, #budget
  components/            Header, Modal, DialogHost, Toasts, Tooltip
  features/
    calendar/            month grid, day and item pop-ups, add/edit form, colour wheel
    events/              Events page
    chores/              Chores page with check-offs
    budget/              budget page, editable tables, pie chart, heat map
    upload/              statement upload (reading is simulated)
    notifications/       bell panel, upcoming items, pop-up reminders
```

## Connecting the backend later

The store in `state/household.tsx` is the one place data changes. Its actions (`addItem`, `updateItem`, `setDone`, `addTransactions`, `updateTransaction`, `setBudget`) map onto the FastAPI modules in the architecture doc (`/api/h/{household_id}/calendar`, `/chores`, `/budget`). Swap the in-memory reducer for API calls and replace `createSampleData()` with fetched data. The upload dialog's simulated reading becomes a call to the budget module's import endpoint, and reminders come from the worker instead of page timers.
