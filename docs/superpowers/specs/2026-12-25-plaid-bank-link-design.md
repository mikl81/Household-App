# Plaid bank link: design

Status: Michael chose Plaid's free plan on 2026-12-25. Plan tasks 1 to 7 are built; 8, the run in Sandbox, needs Michael's keys. The readable version is https://claude.ai/artifact/SuZZbjQKpqyTb8Kkiehpv1.
Plaid facts were read from its docs on 2026-12-25 (links in that document).

## Intent

Michael asked to link Plaid for live transaction data. Today transactions are typed in or imported from a
spreadsheet. Bank transactions should reach the Budget with little work, without counting any money twice.

**Goals:** connect banks in Settings; new transactions within an hour of Plaid having them; familiar merchants file
themselves; doubtful ones wait for a person.
**Non-goals:** balances, investments, moving money, webhooks, paid on-demand refresh, splitting a transaction,
Plaid's recurring-transactions add-on.
**Anti-goals:** double counting; undoing a person's edit; a public address into the PC; keys or tokens in the repo,
logs or a chat.

## Constraints

- The app has no public address (Tailscale only), so Plaid can't call it. A redirect still works, because it happens in
  the person's own browser, as with Google.
- Trial plan: 10 connections ever; removing one doesn't free it. Build and test only in Sandbox.
- Plaid refreshes from the bank one to four times a day. `/transactions/refresh` is billed separately and isn't used.
- Every budget row has a category or is income (`ck_transactions_income_or_category`), so an unfiled bank transaction
  can't be a `transactions` row.
- `days_requested` is fixed when a connection is made.

## Approaches

Recommended and planned for, pending Michael's pick:

1. **Automatic for familiar merchants, the rest wait** (picked by default). Little work after the first weeks. A store
   used for several things can be filed wrongly until corrected.
2. Review everything. Safest, but a daily chore. To switch: drop auto-filing from plan task 5.
3. Add everything at once. No effort, but guesses categories and double counts.

Polling hourly was chosen over webhooks (these need a public address) because Plaid's own data changes only a few
times a day and the sync cursor catches up after the PC sleeps.

## Behaviour

- **Connect:** the person picks a start (today, start of this month, last 90 days), then Plaid's window opens. Older
  transactions are ignored. Everyone at home sees the transactions; only the person who connected manages it.
- **States of a bank transaction:** `pending` (shown, not counted), `review`, `added` (has or had a budget row), `aside`.
- **On posting**, in this order: a possible match waits in review; a transfer goes aside; a familiar merchant is added;
  the rest wait in review.
- **Possible match:** a budget row not linked to a bank transaction, dated within 5 days, same income/spending
  direction, and the same amount, or for income within 5%. Linking keeps the row's description, category and date, and
  takes the bank's amount.
- **Aside:** Plaid's `TRANSFER_IN_ACCOUNT_TRANSFER`, `TRANSFER_IN_SAVINGS`,
  `TRANSFER_IN_INVESTMENT_AND_RETIREMENT_FUNDS` and their `TRANSFER_OUT_` twins; and
  `LOAN_PAYMENTS_CREDIT_CARD_PAYMENT` only when the same payment also arrived on a connected credit account. Payment apps, cash
  withdrawals, wires and deposits go to review: they can be real spending or income. Anything aside can be moved back.
- **Familiar:** the last two transactions added from this merchant in the same direction have the same category now.
  Editing a category in the table therefore teaches it. Payment apps, cash and other transfers never file themselves.
- **Bank corrections** change a budget row only where it still equals what the bank link last saved. A posted
  transaction the bank withdraws takes its row with it on the same condition, and only if the link created the row.
- **Deleted in the Budget:** stays deleted.
- **Lost access** (`ITEM_LOGIN_REQUIRED`, or a changed `HH_SECRET_KEY`): Settings says to reconnect. A bank's own
  sign-in problem uses Plaid's update mode, which doesn't use another of the 10 connections.
- **Dates** use `authorized_date`, else `date`. **Descriptions** use `merchant_name`, else `name`.
- **An account two people share** (same bank, kind, last digits and name) comes in only through the connection read first. Plaid gives
  it different ids in each, so it would otherwise be counted twice. If the bank shows it under two names, its owner says so in
  Settings; that takes out what it added, except rows someone changed.
- **Disconnecting** tells Plaid first and fails if Plaid can't be reached. Forgetting the token would leave the access running.
- **A changed `HH_SECRET_KEY`** loses the access for good: the bank has to be disconnected and connected again, which
  uses another of the 10 connections. The old access has to be ended at my.plaid.com.
- **The same bank twice** is accepted, not refused: Plaid has made the connection by then, and only its token can end it.
- **Someone removed from the household** loses their banks after five minutes, so that Undo still works.
- **Only US dollars** are handled; other currencies wait in review with no suggestion and can only be set aside.

## Storage

- `bank_connections`: member, institution id and name, encrypted access token, Plaid item id, cursor, start date,
  accounts (JSON: id, name, mask, type), needs_reconnect, synced_at.
- `bank_transactions`: connection, Plaid transaction id, account id, date, description, merchant key, amount in cents
  with the app's sign (money out is negative; Plaid's sign is the opposite), currency, Plaid category, state,
  transaction_id (nullable), created_row, saved (JSON).
- `transactions.source`: nullable, `"bank"` once the bank created or confirmed the row.

## Left to the builder

Layout details of the card and Settings section, following the Google Calendar section and import dialog.
