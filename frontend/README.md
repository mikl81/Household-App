# Household app: React front end

The clickable front end of the Household App, built with React 19, TypeScript and Vite. It runs on sample data in the browser; nothing is saved yet. It covers the calendar, Events and Chores pages, budget, statement upload and the count of what needs attention on each tab, with the same look as the static prototype at the repo root.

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
    household.tsx        data store: items, transactions, budgets, categories and their actions
    ui.tsx               UI state: open pop-up, selected month, calendar mode, toasts
    useHeldTicks.ts      ticking in lists of unfinished things: a ticked row stays until Undo ends
    session.tsx          who is signed in on this device (a stand-in: any password works)
    useRoute.ts          hash routing: #calendar, #events, #chores, #budget
  components/            Header, Modal, DialogHost, Toasts, Tooltip, PullToRefresh, and the parts pages share
                         (Status pills, People, ChoreIcon pictures, TypeIcon, MoneyCell)
  features/
    calendar/            month grid (a week list on phones), day and item pop-ups, add/edit form, colour wheel
    events/              Events page
    chores/              Chores page: filter by person, today first, missed, coming up
    budget/              budget page, bills, editable tables, category pop-up, pie chart, heat map
    signin/              sign-in screen, shown while no one is signed in
    upload/              statement upload (reading is simulated)
```

## Connecting the backend later

The store in `state/household.tsx` is the one place data changes. Its actions (`addItem`, `updateItem`, `setDone`, `addTransactions`, `updateTransaction`, `deleteTransaction`, `setBudget`, `addCategory`, `renameCategory`, `removeCategory`) map onto the FastAPI modules in the architecture doc (`/api/h/{household_id}/calendar`, `/chores`, `/budget`). Budgets are stored by the month each amount starts in (`BudgetPlan` in `data/types.ts`), so a change never alters earlier months; read one month with `budgetsIn()`. Swap the in-memory reducer for API calls and replace `createSampleData()` with fetched data. The upload dialog's simulated reading becomes a call to the budget module's import endpoint. `useAttention()` in `state/useAttention.ts` works out the count on each tab from the same data.

Sign-in is only a look and feel for now. `state/session.tsx` signs Michael in on first open and accepts any name with any password, so it protects nothing. Settings > Account has Sign out. Swap its `signIn` and `signOut` for API calls when accounts exist.

## Installing on iPad (PWA)

The built app is an installable web app. Host `dist/` over HTTPS, open it in Safari on the iPad, tap Share, then **Add to Home Screen**. It then opens full screen with its own icon.

- `public/manifest.webmanifest` and `public/icons/` give the name, colours and icons; `index.html` has the Apple home-screen tags.
- Settings > Home Screen icon lets each person pick an icon, one per palette. iPad and iPhone copy the icon when the app is added, so a new icon shows after removing the app and adding it again. The choices are in `src/data/appIcons.json`; `npm run icons` rebuilds `public/icons/<palette>/`. Keep them in step with the palettes in Settings > Colour palette (`ACCENTS` in `src/lib/theme.ts`, see `CLAUDE.md`).
- `public/sw.js` caches the app so it opens offline (API calls always go to the network). Bump `VERSION` in it when you change it.
- The service worker only registers in production builds (`npm run build && npm run preview`), not in `npm run dev`.
