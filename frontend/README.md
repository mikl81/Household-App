# Household app: React front end

The clickable front end of the Household App, built with React 19, TypeScript and Vite. It shows and saves the household's data through the backend. It covers the calendar, Events and Chores pages, budget, statement upload and the count of what needs attention on each tab, with the same look as the static prototype at the repo root.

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
  lib/                   API calls, date and money helpers (dates are local YYYY-MM-DD keys, money is integer cents)
  data/                  types, constants, selectors, and remote.ts (what the backend sends)
  state/
    household.tsx        data store: items, transactions, budgets, categories and their actions
    ui.tsx               UI state: open pop-up, selected month, calendar mode, toasts
    useHeldTicks.ts      ticking in lists of unfinished things: a ticked row stays until Undo ends
    session.tsx          who is signed in on this device (asked of the backend when the app opens)
    useRoute.ts          hash routing: #calendar, #events, #chores, #budget
  components/            Header, Modal, DialogHost, Toasts, Tooltip, PullToRefresh, and the parts pages share
                         (Status pills, People, ChoreIcon pictures, TypeIcon, MoneyCell)
  features/
    calendar/            month grid (a week list on phones), day and item pop-ups, add/edit form, colour wheel
    events/              Events page
    chores/              Chores page: filter by person, today first, missed, coming up
    budget/              budget page, bills, editable tables, category pop-up, pie chart, heat map, spreadsheet import
    signin/              sign-in screen and first-time household setup
    google/              Settings > Google Calendar: connect an account, choose calendars
    upload/              statement upload: check what was read, then add it
```

## How it talks to the backend

`npm run dev` and `npm run preview` forward `/api` to `http://localhost:8000`, as `nginx.conf` does in production. Start the backend first (see `../backend/README.md`).

- `lib/api.ts` makes every call. `data/remote.ts` holds the shapes the backend sends and turns them into the ones the screens use.
- `state/session.tsx` asks `/api/auth/me` who is signed in when the app opens. Nothing about the person is kept on the device.
- `state/household.tsx` is the one place data changes. Edits show at once and are taken back, with a message, if the server refuses them. New things appear once the server has saved them, so a form stays open if saving fails. All calls go through one queue, so a refresh can't undo a change halfway.
- Items and transactions are fetched a calendar year at a time, as you move around. Everything is fetched again every 5 minutes, when the app comes back to the front, and when the device comes back online.
- Items imported from Google Calendar are ordinary items with `source: 'google'`. The pop-up offers a quick way to change their kind, and their bills can be without an amount (`billMoney()` in `lib/money.ts`).
- Budgets are stored by the month each amount starts in (`BudgetPlan` in `data/types.ts`), so a change never alters earlier months; read one month with `budgetsIn()`. `useAttention()` works out the count on each tab from the same data.

## Installing on iPad (PWA)

The built app is an installable web app. Host `dist/` over HTTPS, open it in Safari on the iPad, tap Share, then **Add to Home Screen**. It then opens full screen with its own icon.

- `public/manifest.webmanifest` and `public/icons/` give the name, colours and icons; `index.html` has the Apple home-screen tags.
- Settings > Home Screen icon lets each person pick an icon, one per palette. iPad and iPhone copy the icon when the app is added, so a new icon shows after removing the app and adding it again. The choices are in `src/data/appIcons.json`; `npm run icons` rebuilds `public/icons/<palette>/`. Keep them in step with the palettes in Settings > Colour palette (`ACCENTS` in `src/lib/theme.ts`, see `CLAUDE.md`).
- `public/sw.js` caches the app so it opens offline (API calls always go to the network). Bump `VERSION` in it when you change it.
- The service worker only registers in production builds (`npm run build && npm run preview`), not in `npm run dev`.
