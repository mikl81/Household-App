# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

An installable PWA (React 19 + TypeScript + Vite in `frontend/`). It runs as a web app on phones, PCs and iPads. On iPad it is added to the Home Screen and opens full screen.

## Users

One household of adults and children of mixed ages.

- **Adults** run the household: the budget, bills, statement uploads, the calendar, and handing out chores and errands.
- **Children** mostly see and tick off their own chores and check upcoming events. The ages are mixed, so chore views must work for the youngest child, including early readers.
- **Setting:** a shared iPad at home that people glance at and tap in passing, plus each person's phone and the household PC.

## Product Purpose

One place for a household's calendar, budget and chores. It shows each day's events, tasks, errands, chores, bills and expected income next to that day's income and spending, so the household can plan its time and money together and see who is doing what.

Success means the household uses it in place of a separate calendar, budget spreadsheet and chore chart. Money stays visible next to plans, and everyone can see and finish their share of the work.

## Positioning

Three things matter equally, and a calendar, a budget app and a chore chart used side by side can't offer them together:

1. **One view of a day:** each day's money (income, spending, bills due) sits next to its events and chores on the same calendar.
2. **Private and self-hosted:** the household's data, including its finances, stays on its own PC. Tailscale makes it reachable, and nothing is open to the public internet. The exception is a choice: someone who connects a bank lets Plaid see that bank's transactions.
3. **Shared accountability:** chores and errands are assigned to people, and progress is visible to the whole household.

## Operating Context

- Used day to day on a shared iPad (glanced at from across a room, tapped by adults and children), on personal phones, and on a PC.
- Hosted on one household PC with Docker Compose (nginx, FastAPI, ARQ worker, PostgreSQL, Redis), served over HTTPS through Tailscale. See `HOSTING.md`.
- Inputs: pictures of bank statements and transaction screenshots, which become budget transactions.
- What needs attention shows as a count on the Calendar, Events, Chores and Budget tabs. There are no pop-up reminders, bell or push notifications.

## Capabilities and Constraints

**Capabilities (front end feature-complete on sample data):**
- Month calendar with each day's income and expenses beside its items. It switches between the events view and a spending heat map.
- Item types: event, task, errand, chore, bill due and income. Items can be added, edited, coloured, deleted and checked off (tasks, errands and chores), and each opens in a detail pop-up.
- Income, such as a paycheck, shows the amount expected. Ticking it as received adds it to the budget, or uses the income already there. Expected income is never counted as money the household has.
- Events page (what's coming up), Chores page (progress by person, check-offs), and Budget page (spreadsheet-style editable tables, spending-by-category pie chart, daily spending heat map, upcoming bills, money coming in).
- Import from Google Calendar: each person can connect their account and tick calendars. Their entries are sorted into the five item types and saved in the app, where they work like any other item. Repeating entries keep Google's pattern and can be changed or deleted for one date or for that date and all later ones, as can repeats made in the app. Nothing is written to Google. Off until it is set up (`HOSTING.md` step 7).
- Bank transactions through Plaid: each person can connect their banks in Settings, and the app reads new transactions every hour. A store filed the same way twice is added by itself; the rest wait on the Budget page, with likely repeats of something already there pointed out. Off until it is set up (`HOSTING.md` step 8).
- Statement upload, which is still simulated in the front end.
- Spreadsheet import: an Excel or CSV template to download, fill in and upload, which updates monthly amounts and adds transactions after a check.
- A count on each tab of what needs attention there: late or missed chores, tasks and errands, bills due or past due, a month over budget, and events about to start. The Calendar lists what its count is made of and marks the same items in red.

**Constraints:**
- **Works on phone, PC and iPad.** Every surface has to work well on all three. None of them is an afterthought.
- **Touch first on iPad.** Every action works with a finger: targets large enough to tap, and nothing that only works on hover.
- **Readable at a glance.** The key information on the shared iPad can be read from a few feet away.
- Money is stored as integer cents and dates as local `YYYY-MM-DD` keys (`frontend/src/lib/`).
- Routing is hash-based: `#calendar`, `#events`, `#chores`, `#budget`.
- All data changes go through the store in `frontend/src/state/household.tsx`, which is where the backend API will be connected.

**Undecided / not built yet:**
- Google sign-in, and whether children get their own logins. (People sign in with an email, unique across the server, and a password. Someone without an email is in the household but can't sign in.)
- Real statement reading and row-level security.
- Whether children can see the budget.

## Brand Commitments

None confirmed as binding. Existing assets: the app name "Household", the mint theme colour `#b8f5d0` and the icons in `frontend/public/icons/`, as defined in `frontend/public/manifest.webmanifest`. The static prototype at the repo root (`index.html`, `css/`, `js/`) is kept as a design reference only.

## Evidence on Hand

- Sample household data in `frontend/src/data/sampleData.ts` (people in `constants.ts`: Michael, Jordan, Ava). It is placeholder data, not real household records.
- No real user research, testimonials or usage data. Don't make any up.

## Product Principles

1. **Time and money together.** A day's plans and its money belong in the same view; don't split them into separate tools.
2. **Built for everyone in the house.** If a child who is still learning to read can't use the chore views, they aren't finished.
3. **Glanceable first, detailed on demand.** The shared screen answers "what's today, what's mine, what's due" at a glance; the detail is one tap away.
4. **Fair and visible.** Who is responsible for each item, and whether it's done, is always clear.
5. **The household's data stays the household's.** Nothing in the product should assume a third-party cloud.

## Accessibility & Inclusion

- **Reading difficulty** (dyslexia and early readers): plain, short words; icons alongside text labels, especially on chores and item types; meaning that doesn't depend on reading long text.
- **Children of mixed ages** use the chore views, so those views must work for the youngest.
- **Touch and distance:** large tap targets, and text and status that can be read from across a room on the shared iPad.
- WCAG AA as the baseline for everything else (contrast, keyboard use on PC, screen readers).
