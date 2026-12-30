# Plaid Bank Link Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring posted bank transactions into the Budget through Plaid without counting money twice.

**Architecture:** A new backend module `bank` mirrors `google_calendar`: a thin httpx client, encrypted tokens, an ARQ cron job. Bank transactions live in their own table and become ordinary `transactions` rows when filed. The React app opens Plaid Link from Settings and shows a review card on the Budget page.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, ARQ, httpx, React 19 + TypeScript, Plaid Link web script. No new packages.

**Spec:** `docs/superpowers/specs/2026-12-25-plaid-bank-link-design.md`

## Global Constraints

- Settings: `HH_PLAID_CLIENT_ID`, `HH_PLAID_SECRET`, `HH_PLAID_ENV` (`sandbox` or `production`, default `sandbox`). `plaid_ready` needs both keys, `public_url` and a real `secret_key`.
- Never log or return an access token, public token, secret or Plaid response body. Log only `error_code` and `request_id`.
- Tests never call Plaid: `client.transport` takes an `httpx.MockTransport`, as in `tests/test_google_calendar.py`.
- Use Sandbox for all manual checks. A Production connection uses one of 10 for good.
- Amounts: integer cents, money out negative. `cents = -round(Decimal(str(amount)) * 100)`.
- Every query filters on `household_id`. Another household's ids answer 404.
- The migration takes the next number after main's head at merge time (PR 22 is 0006; the Income kind may take 0007).
- Agreed with the Income kind (its own thread): received income is an ordinary `transactions` row that the calendar item points at, so linking updates that row in place and never replaces it. Unticking a paycheck must not delete a row whose `source` is `"bank"`; if the Income kind merges first, task 5 adds that check and a test for it.
- Backend check: `pytest` in `backend/`. Frontend check: `npm run build` in `frontend/` (it has no unit tests).
- Merge as two PRs: tasks 1 to 4, then 5 to 8.

## Review Focus

1. The PC sleeps through several days: the next check catches up from the cursor with nothing missed or repeated (task 3).
2. Two equal purchases on one day: one typed row matches only one of them (task 5).
3. A person files a transaction while a check is running: it is added once (task 5).
4. A bank wants a new sign-in: Settings says so, other banks keep working, reconnecting keeps the cursor (tasks 2, 3).
5. Plaid opened from the iPad Home Screen app returns in another browser: the app explains instead of showing an error (task 4).

## Files

| File | Responsibility |
|---|---|
| `backend/app/modules/bank/client.py` | Plaid calls and errors |
| `backend/app/modules/bank/models.py`, `schemas.py`, `repository.py`, `router.py`, `jobs.py`, `subscribers.py` | As in every module |
| `backend/app/modules/bank/service.py` | Connecting, disconnecting, applying a sync |
| `backend/app/modules/bank/filing.py` | Matches, transfers, familiar merchants, adding to the budget |
| `backend/tests/test_bank.py` | All bank tests, with a `FakePlaid` |
| `frontend/src/features/bank/BankAccounts.tsx` | Settings section |
| `frontend/src/features/bank/plaidLink.ts` | Loads Plaid's script, opens it, resumes after a redirect |
| `frontend/src/features/bank/BankReview.tsx` | Budget card |

---

### Task 1: Plaid client, settings and tables

**Files:** Create the module's `client.py`, `models.py`, and empty parts copied from `_template`; `backend/alembic/versions/00NN_bank_link.py`; `backend/tests/test_bank.py`. Modify `app/core/config.py`, `app/modules/__init__.py` (add `"bank"`), `app/modules/budget/models.py`, `budget/schemas.py`, `.env.example`, `backend/.env.example`.

**Interfaces (produces):**
- `class PlaidError(Exception)` with `code: str`; `class NeedsLogin(PlaidError)` for `ITEM_LOGIN_REQUIRED`; `class SyncMoved(PlaidError)` for `TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION`
- `async create_link_token(member_id: uuid.UUID, access_token: str | None = None) -> str`
- `async exchange(public_token: str) -> tuple[str, str]` (access token, item id)
- `async sync(access_token: str, cursor: str | None) -> SyncResult`; `SyncResult(added: list[dict], modified: list[dict], removed: list[str], accounts: list[dict], cursor: str, ready: bool)`
- `async remove(access_token: str) -> None`
- Models `BankConnection`, `BankTransaction`, `BankState` (`pending`, `review`, `added`, `aside`), with the spec's columns; `Transaction.source: str | None`, also on `TransactionOut`

- [ ] **Step 1: Write the failing tests** with a `FakePlaid` that serves pages from a list and records requests:

```python
async def test_link_token_asks_only_for_transactions(fake):
    await plaid.create_link_token(uuid.uuid4())
    body = fake.requests[-1]
    assert body["products"] == ["transactions"] and body["country_codes"] == ["US"]
    assert body["transactions"] == {"days_requested": 90}
    assert body["redirect_uri"] == "http://test/" and "webhook" not in body

async def test_reconnecting_uses_update_mode(fake):
    await plaid.create_link_token(uuid.uuid4(), "access-1")
    assert fake.requests[-1]["access_token"] == "access-1" and "products" not in fake.requests[-1]

async def test_sync_joins_pages(fake):  # 3 transactions, 2 a page
    r = await plaid.sync("access-1", None)
    assert [t["transaction_id"] for t in r.added] == ["t1", "t2", "t3"] and r.cursor == "c2"

async def test_sync_starts_over_when_data_moves(fake):  # the second page fails once
    fake.move_once = True
    r = await plaid.sync("access-1", "c0")
    assert len(r.added) == 3 and fake.cursors == ["c0", "c1", "c0", "c1"]

async def test_errors_never_carry_the_secret(fake, caplog):
    fake.error = "INTERNAL_SERVER_ERROR"
    with pytest.raises(plaid.PlaidError) as e:
        await plaid.sync("access-1", None)
    assert "access-1" not in caplog.text + str(e.value) and "secret" not in caplog.text
```

- [ ] **Step 2:** Run `pytest tests/test_bank.py -v`. Expected: FAIL, no module `app.modules.bank`.
- [ ] **Step 3: Implement.** Hosts are `https://{env}.plaid.com`; ids go in the `PLAID-CLIENT-ID` and `PLAID-SECRET` headers. `sync` sends `count: 500` and `options.personal_finance_category_version: "v2"`, restarts from the first cursor on `SyncMoved` at most 3 times, and sets `ready` false for `NOT_READY`. `redirect_uri` is `public_url` plus `/`. Unique indexes: `(household_id, plaid_id)` on `bank_transactions`, `item_id` on `bank_connections`. `transaction_id` is `ON DELETE SET NULL`; the connection is `ON DELETE CASCADE`.
- [ ] **Step 4:** Run `pytest`. Expected: all pass. On Postgres 16 run `alembic upgrade head`, `alembic check`, `alembic downgrade -1`, `alembic upgrade head`. Expected: no errors and no new operations.
- [ ] **Step 5:** Commit: `Add the Plaid client and bank tables`.

### Task 2: Connect, reconnect and disconnect

**Files:** Modify `bank/service.py`, `router.py`, `schemas.py`, `repository.py`, `subscribers.py`; `tests/test_bank.py`.

**Interfaces:**
- Consumes: task 1's client and models; `encrypt`, `decrypt` from `app.core.security`
- Produces, under `/api/h/{household_id}/bank`:
  - `GET ""` returns `StatusOut(ready: bool, app_url: str, sandbox: bool, connections: list[ConnectionOut])`; `ConnectionOut(id, member_name, mine, institution, accounts: list[AccountOut(name, mask, type)], needs_reconnect, synced_at)`
  - `POST /link` with `LinkIn(connection_id: UUID | None)` returns `LinkOut(link_token: str)`
  - `POST /connections` with `ConnectIn(public_token, institution_id, institution_name, start: Literal["today", "month", "90days"])` returns `StatusOut`
  - `POST /connections/{id}/reconnected` returns `StatusOut`
  - `DELETE /connections/{id}` answers 204

- [ ] **Step 1: Write the failing tests.** `connect(api)` posts `/connections` for a member:

```python
async def test_token_is_encrypted_and_never_returned(owner, fake):
    r = await connect(owner)
    assert "access-1" not in r.text and "access-1" not in await stored_token()

async def test_same_bank_twice_is_refused(owner, fake):  # same member and institution_id
    await connect(owner)
    assert (await connect(owner)).status_code == 409 and fake.exchanged == 1

async def test_only_the_person_who_connected_manages_it(owner, danny, fake):
    [c] = (await connect(owner)).json()["connections"]
    assert (await danny.get("h/bank")).json()["connections"][0]["mine"] is False
    assert (await danny.delete(f"h/bank/connections/{c['id']}")).status_code == 404

async def test_disconnect_keeps_budget_rows_and_tells_plaid(owner, fake): ...
    # one filed row before; after DELETE: the budget row remains, fake.removed == ["access-1"]

async def test_reconnecting_keeps_the_cursor(owner, fake): ...
    # needs_reconnect True and cursor "c2" before; afterwards False and "c2"

async def test_off_without_keys(owner):
    assert (await owner.post("h/bank/link", json={})).status_code == 503
```

- [ ] **Step 2:** Run `pytest tests/test_bank.py -v`. Expected: the new tests FAIL with 404.
- [ ] **Step 3: Implement.** Check for the duplicate before exchanging the token; if saving fails after the exchange, call `client.remove`. Start dates use the household's time zone; `90days` is today minus 89. The `MEMBER_REMOVED` subscriber disconnects that member's banks. Disconnecting deletes locally even when Plaid can't be reached.
- [ ] **Step 4:** Run `pytest`. Expected: all pass.
- [ ] **Step 5:** Commit: `Connect and disconnect banks through Plaid`.

### Task 3: Hourly check

**Files:** Modify `bank/service.py`, `jobs.py`, `router.py`; `tests/test_bank.py`.

**Interfaces:**
- Consumes: `client.sync`, models
- Produces: `async sync_connection(db, connection_id: uuid.UUID) -> bool`; job `sync_banks(ctx) -> int`, cron at minute 7 of every hour; `POST /bank/sync` returns `StatusOut`; `merchant_key(raw: dict) -> str` (`merchant_entity_id`, else the lower-cased, space-collapsed description)
- Until task 5, posted transactions stop at `review`

- [ ] **Step 1: Write the failing tests:**

```python
async def test_signs_and_dates(owner, fake): ...
    # Plaid 42.50, date 12-24, authorized_date 12-22 -> amount_cents -4250, date 12-22
    # Plaid -2500 -> +250000

async def test_before_the_start_date_is_ignored(owner, fake): ...
async def test_pending_then_posted_is_one_row(owner, fake): ...
    # sync 1: p1 pending, 20.00; sync 2: removed p1, added t1 24.00 -> one row, review, -2400
async def test_catches_up_after_days_off(owner, fake): ...
    # two syncs' worth of pages queued -> all present once; a further sync adds none
async def test_cursor_is_kept_only_with_its_rows(owner, fake): ...
    # saving raises -> cursor unchanged; the next sync brings the same rows
async def test_one_bank_needing_sign_in_does_not_stop_another(owner, danny, fake): ...
    # fake.login_required = {"access-1"} -> first needs_reconnect, second synced; sync_banks returns 1
async def test_changed_secret_key_asks_to_reconnect(owner, fake, monkeypatch): ...
```

- [ ] **Step 2:** Run them. Expected: FAIL, `sync_connection` not defined.
- [ ] **Step 3: Implement** in the order `google_calendar.service.sync_account` uses: read, commit, call Plaid, lock the household, re-read the connection and stop if its token or cursor changed, apply, save the cursor in the same commit. Apply `removed` before `added`. Upsert on `(household_id, plaid_id)`. When `ready` is false, save nothing.
- [ ] **Step 4:** Run `pytest`. Expected: all pass.
- [ ] **Step 5:** Commit: `Check banks for transactions every hour`.

### Task 4: Settings section and setup guide

**Files:** Create `frontend/src/features/bank/BankAccounts.tsx`, `plaidLink.ts`. Modify `features/settings/SettingsDialog.tsx` (or the file that exports it), `App.tsx`, `state/ui.tsx` (`at?: 'google' | 'bank'`), `styles.css`, `HOSTING.md` (new step 8), `backend/README.md`, `PRODUCT.md`, `compose.yaml` if a variable needs passing.

**Interfaces:**
- Consumes: task 2 and 3 routes
- Produces: `openPlaid(linkToken: string, receivedRedirectUri?: string): Promise<{ publicToken: string; institution: { id: string; name: string } } | null>` (null when closed); `usePlaidReturn(): void`

- [ ] **Step 1:** Implement `openPlaid`. Load `https://cdn.plaid.com/link/v2/stable/link-initialize.js` only when Connect is pressed; Plaid forbids bundling it. If it can't load, reject with "Can't reach Plaid. Check your connection."
- [ ] **Step 2:** Implement `usePlaidReturn`. Before opening, keep `{linkToken, start, connectionId}` in `localStorage`. On load with `?oauth_state_id=`, reopen Link with the full address, then clear the key and the query. With no saved token, toast: "Your bank opened in a different browser. Connect from a browser on the PC instead."
- [ ] **Step 3:** Build the section after Google Calendar in Settings: start choice (default "Start of this month"), Connect, each bank with its accounts, "Checked 3:07 PM", Check now, Reconnect, Disconnect. Disconnect confirms with: "Transactions already in the Budget stay. On Plaid's free plan this bank used one of 10 connections, and disconnecting doesn't give it back." Not set up: "Not set up on this server yet. The steps are in HOSTING.md." In Sandbox: "Test mode: only Plaid's fake banks work."
- [ ] **Step 4:** Write HOSTING.md step 8: check each bank's coverage, create the Plaid account, request the Trial plan, allow `https://….ts.net/` as a redirect URI, set the three variables, `docker compose up -d`. Say never to commit or paste the keys. In PRODUCT.md, note that Plaid sees the connected accounts' transactions.
- [ ] **Step 5:** Run `npm run build`. Expected: no errors. With Playwright and a stubbed `window.Plaid`, check connect, cancel, reconnect, disconnect and the return without a saved token, at 390, 820 and 1280 px wide. Expected: no sideways scrolling and no console errors.
- [ ] **Step 6:** Commit: `Add bank accounts to Settings`. Open PR 1.

### Task 5: File transactions in the Budget

**Files:** Create `bank/filing.py`. Modify `bank/service.py`, `router.py`, `schemas.py`, `repository.py`; `tests/test_bank.py`.

**Interfaces:**
- Consumes: `budget.service.add_transactions(db, household_id, rows, actor_member_id)`, `budget.models.Transaction`, task 3's sync
- Produces:
  - `async matches(db, household_id, rows: list[BankTransaction]) -> dict[uuid.UUID, Transaction]`, using each budget row once, nearest date first
  - `is_own_transfer(category: str, has_credit_account: bool) -> bool`
  - `async familiar(db, household_id, row) -> Filing | None`; `Filing(category_id: UUID | None, is_income: bool)`
  - `async file_new(db, household_id, rows) -> None`, called by the sync inside its lock
  - `GET /bank/review` returns `ReviewOut(waiting, pending, aside: list[BankRowOut])`; `BankRowOut(id, date, description, account, amount_cents, currency, match: MatchOut | None, suggestion: Filing | None)`; `aside` covers the last 60 days
  - `POST /bank/review/{id}` with `FileIn(action: Literal["add", "link", "aside", "restore"], category_id: UUID | None, is_income: bool, transaction_id: UUID | None)`; answers 409 if the row is no longer in the state it is shown in

- [ ] **Step 1: Write the failing tests:**

```python
@pytest.mark.parametrize("category,credit,aside", [
    ("TRANSFER_OUT_SAVINGS", False, True),
    ("TRANSFER_IN_ACCOUNT_TRANSFER", False, True),
    ("LOAN_PAYMENTS_CREDIT_CARD_PAYMENT", True, True),
    ("LOAN_PAYMENTS_CREDIT_CARD_PAYMENT", False, False),
    ("TRANSFER_OUT_TRANSFER_OUT_FROM_APPS", True, False),
    ("TRANSFER_OUT_WITHDRAWAL", True, False),
])
def test_own_transfers(category, credit, aside):
    assert is_own_transfer(category, credit) is aside

async def test_a_typed_row_is_offered_not_merged(owner, fake): ...
    # typed "Groceries run" -42.50 on 12-20; bank 42.50 on 12-24 -> waiting with a match, one budget row
async def test_a_match_beats_a_familiar_merchant(owner, fake): ...
async def test_two_equal_purchases_match_one_typed_row_once(owner, fake): ...
    # one typed -5.00, two bank 5.00 that day -> exactly one has a match
async def test_six_days_apart_is_no_match(owner, fake): ...
async def test_paycheck_near_the_expected_amount(owner, fake): ...
    # income row 250000; bank 248713 -> match; linking makes the row 248713, one income row
    # bank 230000 -> no match
async def test_third_time_files_itself(owner, fake): ...
    # Safeway added twice as Groceries; the third is added, source "bank"
async def test_different_categories_keep_waiting(owner, fake): ...
async def test_recategorising_teaches(owner, fake): ...
    # both rows moved to Dining in the table -> the next one goes to Dining
async def test_filing_twice_adds_one(owner, fake): ...
    # two "add" calls -> 200 then 409, one budget row
async def test_deleted_rows_stay_deleted(owner, fake): ...
async def test_bank_correction_respects_edits(owner, fake): ...
    # untouched row follows a modified amount; an edited description stays while the amount follows
async def test_withdrawn_transaction(owner, fake): ...
    # untouched created row goes; a linked or edited row stays
async def test_other_currency_only_waits(owner, fake): ...
    # CAD: no match, no suggestion, "add" answers 422
async def test_other_households_are_out_of_reach(owner, new_household, fake): ...
```

- [ ] **Step 2:** Run them. Expected: FAIL, no `filing`.
- [ ] **Step 3: Implement.** Compute matches when read; don't store them. `FileIn` locks the bank row and re-checks its state. Creating or linking sets `Transaction.source = "bank"`. Suggestion: `familiar`, else the last category used for the merchant, else this map when the household has a category of that name: `FOOD_AND_DRINK_GROCERIES` Groceries, other `FOOD_AND_DRINK` Dining, `TRANSPORTATION` Transport, `RENT_AND_UTILITIES_RENT` and `LOAN_PAYMENTS_MORTGAGE_PAYMENT` Housing, other `RENT_AND_UTILITIES` Utilities, `ENTERTAINMENT` Fun, `INCOME` income. The map only suggests; it never files.
- [ ] **Step 4:** Run `pytest`. Expected: all pass.
- [ ] **Step 5:** Commit: `File bank transactions in the budget`.

### Task 6: Spreadsheet check knows bank rows

**Files:** Modify `budget/importing.py`; `tests/test_import.py`; `backend/README.md`.

**Interfaces:** Consumes `Transaction.source`. Changes only how `already` and `saved_matches` are counted, in both `preview` and `save`.

- [ ] **Step 1: Write the failing tests:**

```python
async def test_bank_rows_match_by_amount_and_nearby_date(owner): ...
    # source "bank" "SAFEWAY #1234" -42.50 on 12-22; file "Groceries" -42.50 on 12-20 -> already True
async def test_a_bank_row_accounts_for_one_line(owner): ...
    # two equal lines in the file, one bank row -> already [True, False]
async def test_typed_rows_still_need_the_same_words(owner): ...
async def test_saving_after_the_bank_added_one_is_refused(owner): ...
    # bank row appears between preview and save -> 409
```

- [ ] **Step 2:** Run them. Expected: the first, second and fourth FAIL.
- [ ] **Step 3: Implement** one counting function used by both `preview` and `save`: the exact match first, then unused bank rows with the same amount within 5 days. Widen the date range read by 5 days each side.
- [ ] **Step 4:** Run `pytest`. Expected: all pass, including the existing import tests unchanged.
- [ ] **Step 5:** Commit: `Notice bank transactions in spreadsheet imports`.

### Task 7: From your bank card

**Files:** Create `frontend/src/features/bank/BankReview.tsx`. Modify `features/budget/BudgetPage.tsx`, `data/remote.ts`, `state/household.tsx`, `styles.css`, and the attention selector behind the Budget tab's count.

**Interfaces:** Consumes task 5's routes, and `KindOptions`, `kindOf`, `fromKind` from `TransactionsTable.tsx`. Produces store actions `fileBankRow(id, body)` and `bankReview`.

- [ ] **Step 1:** Build the card above the transactions table. Hidden when no bank is connected. Waiting rows, newest first, 12 then "Show all". Each has date, description, account, amount, a category list set to the suggestion, and **Add**. With a match: "Same as {description}, {date}?" with **Yes, same one** and **No, add it**. A fold for "Pending at the bank" and one for "Set aside", each with a count; aside rows have **Move back**. Empty: "Nothing waiting. New ones are checked every hour."
- [ ] **Step 2:** After filing, update the budget rows from the answer, and toast with Undo: undoing an add deletes the budget row and restores the bank row. Add the number waiting to the Budget tab's count.
- [ ] **Step 3:** Run `npm run build`. Expected: no errors. With Playwright, against the backend with `FakePlaid`, check add, link, aside, restore and undo, by keyboard and touch, at 390, 820 and 1280 px. Expected: the totals, pie chart and calendar day change once per transaction.
- [ ] **Step 4:** Commit: `Review bank transactions on the Budget page`.

### Task 8: Full run in Sandbox

**Files:** Modify whatever the run finds; `backend/README.md` (how the bank link works).

- [ ] **Step 1:** On Michael's PC, with Michael's Sandbox keys in `.env`, connect First Platypus Bank (`ins_109508`) as `user_transactions_dynamic`. Expected: transactions appear after Check now, with pending ones not counted.
- [ ] **Step 2:** Connect a Sandbox OAuth bank through the `ts.net` address on the PC and on a phone. Expected: both return to the app connected.
- [ ] **Step 3:** Use `/sandbox/item/reset_login`, then Check now. Expected: the bank asks to reconnect, and reconnecting works without a new connection.
- [ ] **Step 4:** Run `pytest` and `npm run build`. Expected: all pass. Commit, open PR 2.
- [ ] **Step 5:** After the merge, back up the database, rebuild, disconnect the Sandbox banks, switch to the Production keys, and have Michael connect one real bank before the rest.
