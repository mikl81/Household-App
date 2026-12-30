"""Filing bank transactions: which budget row one could be, what it is for, and keeping the two in step."""
import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.budget import repository as budget_rows
from app.modules.budget import service as budget
from app.modules.budget.models import Transaction
from app.modules.budget.schemas import TransactionIn

from . import repository
from .models import BankState, BankTransaction

DAYS = dt.timedelta(days=budget.PAY_DAYS)  # a card payment can reach the bank days after the purchase
CURRENCY = "USD"  # the budget has only one

OWN_TRANSFERS = {
    f"TRANSFER_{way}_{kind}"
    for way in ("IN", "OUT")
    for kind in ("ACCOUNT_TRANSFER", "SAVINGS", "INVESTMENT_AND_RETIREMENT_FUNDS")
}
# Plaid's categories in terms of the ones a new household starts with. The first that fits counts.
USUAL = [
    ("FOOD_AND_DRINK_GROCERIES", "groceries"), ("FOOD_AND_DRINK", "dining"), ("TRANSPORTATION", "transport"),
    ("RENT_AND_UTILITIES_RENT", "housing"), ("LOAN_PAYMENTS_MORTGAGE_PAYMENT", "housing"),
    ("RENT_AND_UTILITIES", "utilities"), ("ENTERTAINMENT", "fun"),
]


@dataclass(frozen=True)
class Filing:
    category_id: uuid.UUID | None
    is_income: bool


CARD_PAYMENT = "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"


def is_own_transfer(category: str, card_is_ours: bool) -> bool:
    """Money moved between the household's own accounts, which is neither spent nor earned.

    A card payment is one only if that card's purchases come in as well.
    """
    return category in OWN_TRANSFERS or (category == CARD_PAYMENT and card_is_ours)


def _could_be(row: BankTransaction, tx: Transaction) -> bool:
    if abs(tx.date - row.date) > DAYS:
        return False
    if tx.is_income:
        # What arrives can differ a little from what was expected.
        return row.amount_cents > 0 and abs(tx.amount_cents - row.amount_cents) <= tx.amount_cents * budget.PAY_CLOSE
    return tx.amount_cents == row.amount_cents


async def _candidates(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> list[Transaction]:
    """Budget rows around these days that no bank transaction has taken."""
    if not rows:
        return []
    taken = select(BankTransaction.transaction_id).where(
        BankTransaction.household_id == household_id, BankTransaction.transaction_id.is_not(None)
    )
    q = select(Transaction).where(
        Transaction.household_id == household_id, Transaction.id.not_in(taken),
        Transaction.date >= min(r.date for r in rows) - DAYS, Transaction.date <= max(r.date for r in rows) + DAYS,
    )
    return list(await db.scalars(q))


async def matches(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> dict[uuid.UUID, Transaction]:
    """The budget row each of these could be. Each budget row is used once: equal amounts first, then the nearest day."""
    rows = [r for r in rows if r.currency == CURRENCY]
    pairs = [(r, t) for t in await _candidates(db, household_id, rows) for r in rows if _could_be(r, t)]
    pairs.sort(key=lambda p: (p[0].amount_cents != p[1].amount_cents, abs(p[0].date - p[1].date), p[0].date, str(p[0].id), str(p[1].id)))
    found: dict[uuid.UUID, Transaction] = {}
    used: set[uuid.UUID] = set()
    for row, tx in pairs:
        if row.id not in found and tx.id not in used:
            found[row.id] = tx
            used.add(tx.id)
    return found


async def match(db: AsyncSession, row: BankTransaction, tx_id: uuid.UUID) -> Transaction | None:
    """This budget row, if the bank transaction could still be it."""
    if row.currency != CURRENCY:
        return None
    return next((t for t in await _candidates(db, row.household_id, [row]) if t.id == tx_id and _could_be(row, t)), None)


# --- what a transaction is for ---


async def _history(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> dict[tuple[str, bool], list[Filing]]:
    """How these merchants' last two transactions are filed now, money in and out apart. Newest first."""
    found: dict[tuple[str, bool], list[Filing]] = defaultdict(list)
    q = (
        select(BankTransaction.merchant_key, BankTransaction.amount_cents, Transaction.category_id, Transaction.is_income)
        .join(Transaction, Transaction.id == BankTransaction.transaction_id)
        .where(
            BankTransaction.household_id == household_id, BankTransaction.state == BankState.added,
            BankTransaction.merchant_key.in_({r.merchant_key for r in rows} - {""}),  # nameless ones have nothing in common
        )
        .order_by(BankTransaction.date.desc(), BankTransaction.created_at.desc())
    )
    for key, cents, category_id, is_income in await db.execute(q):
        if is_income and cents <= 0:
            continue  # someone's correction of one purchase, and no reason to count the next as income
        if len(last := found[key, cents > 0]) < 2:
            last.append(Filing(category_id, is_income))
    return found


async def suggestions(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> dict[uuid.UUID, Filing]:
    """What each is probably for: as last time, else by the bank's own category."""
    rows = [r for r in rows if r.currency == CURRENCY]
    if not rows:
        return {}
    history = await _history(db, household_id, rows)
    names = {c.name.lower(): c.id for c in await budget_rows.list_categories(db, household_id)}
    found = {}
    for r in rows:
        usual = next((names.get(name) for start, name in USUAL if r.category.startswith(start)), None)
        if last := history[r.merchant_key, r.amount_cents > 0]:
            found[r.id] = last[0]
        elif r.category.startswith("INCOME") and r.amount_cents > 0:
            found[r.id] = Filing(None, True)
        elif usual:
            found[r.id] = Filing(usual, False)
    return found


# --- filing ---


async def add(db: AsyncSession, row: BankTransaction, filing: Filing, actor_member_id: uuid.UUID | None = None) -> Transaction:
    """Give it a budget row of its own. Caller commits."""
    body = TransactionIn(
        date=row.date, description=row.description, category_id=filing.category_id, is_income=filing.is_income,
        amount_cents=row.amount_cents,
    )
    [tx] = await budget.add_transactions(db, row.household_id, [body], actor_member_id)
    tx.source = "bank"
    row.state, row.transaction_id, row.created_row = BankState.added, tx.id, True
    row.saved = {**_now(tx), "row": str(tx.id)}
    return tx


async def link(db: AsyncSession, row: BankTransaction, tx: Transaction) -> None:
    """It is this budget row, which keeps its words, day and category and takes the bank's amount. Caller commits."""
    before = {"amount_cents": tx.amount_cents, "source": tx.source, "pay": await budget.confirm_pay(db, row.household_id, tx.id)}
    tx.source, tx.amount_cents = "bank", row.amount_cents
    row.state, row.transaction_id, row.created_row = BankState.added, tx.id, False
    row.saved = {"amount_cents": tx.amount_cents, "before": before, "row": str(tx.id)}


async def _unlink(db: AsyncSession, row: BankTransaction, tx: Transaction) -> None:
    """Undoes link() in the budget row."""
    before = row.saved["before"]
    if tx.amount_cents == row.saved["amount_cents"]:
        tx.amount_cents = before["amount_cents"]
    tx.source = before["source"]
    if before["pay"]:
        await budget.unconfirm_pay(db, row.household_id, uuid.UUID(before["pay"]), tx.id)


async def undo(db: AsyncSession, row: BankTransaction) -> tuple[Transaction | None, uuid.UUID | None]:
    """Back to waiting. Gives the budget row that was put back, or the id of the one that was removed. Caller commits."""
    tx = await _row_of(db, row)
    removed = None
    if tx is not None and row.created_row:
        await db.delete(tx)
        removed, tx = tx.id, None
    elif tx is not None:
        await _unlink(db, row, tx)
    row.state, row.transaction_id, row.created_row, row.saved = BankState.review, None, False, None
    await db.flush()
    return tx, removed


async def _card_payments(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> set[uuid.UUID]:
    """Payments that arrived on one of the household's own cards, on both sides. `rows` are the new ones.

    A payment to a card that isn't connected has no other side here, and is the only sign of what was spent on it.
    """
    credit = {a["id"] for c in await repository.every_connection(db, household_id) for a in c.accounts if a["type"] == "credit"}
    all_rows = await repository.card_payments(db, household_id, CARD_PAYMENT, min(r.date for r in rows) - 2 * DAYS)
    got = [r for r in all_rows if r.account_id in credit and r.amount_cents > 0]
    paid = [r for r in all_rows if r.account_id not in credit and r.amount_cents < 0]
    pairs = [(p, g) for p in paid for g in got if p.amount_cents == -g.amount_cents and abs(p.date - g.date) <= DAYS]
    # Ones set aside before keep their other side, so an equal payment to another card doesn't take it.
    pairs.sort(key=lambda x: (x[0].state is not BankState.aside, abs(x[0].date - x[1].date), x[0].date, str(x[0].id), str(x[1].id)))
    new = {r.id for r in rows}
    ours, used = {g.id for g in got if g.id in new}, set()
    for p, g in pairs:
        if p.id in used or g.id in used:
            continue
        used |= {p.id, g.id}
        # Nothing new about a pair means a person moved it back.
        if new & {p.id, g.id}:
            ours.add(p.id)
    return ours


async def file_new(db: AsyncSession, household_id: uuid.UUID, rows: list[BankTransaction]) -> None:
    """Sort what just became final at the bank. Whatever isn't certain stays for a person. Caller holds the lock and commits."""
    rows = [r for r in rows if r.currency == CURRENCY]
    if not rows:
        return
    # Together with what waits already, so that one typed row isn't offered to two of them.
    waiting = await repository.transactions_in(db, household_id, BankState.review)
    could_be = await matches(db, household_id, waiting)
    history = await _history(db, household_id, rows)
    ours = await _card_payments(db, household_id, rows)
    # The other side of a card payment can come in days later, so the ones already waiting count too.
    new = {r.id for r in rows}
    rows += [r for r in waiting if r.id in ours and r.id not in new]
    for row in sorted(rows, key=lambda r: r.date):
        last = history[row.merchant_key, row.amount_cents > 0]
        if row.id in could_be:
            continue
        if is_own_transfer(row.category, row.id in ours):
            row.state = BankState.aside
        # A payment app or cash can be for anything, however the last two were filed.
        elif len(last) == 2 and last[0] == last[1] and row.amount_cents and not row.category.startswith("TRANSFER_"):
            await add(db, row, last[0])


# --- when the bank changes its mind ---


async def _row_of(db: AsyncSession, row: BankTransaction) -> Transaction | None:
    return await budget_rows.get_transaction(db, row.household_id, row.transaction_id) if row.transaction_id else None


def _now(tx: Transaction) -> dict[str, Any]:
    return {
        "date": tx.date.isoformat(), "description": tx.description, "amount_cents": tx.amount_cents,
        "category_id": str(tx.category_id) if tx.category_id else None,
    }


async def correct(db: AsyncSession, row: BankTransaction) -> None:
    """The bank changed a filed transaction. The budget follows only where nobody changed it since."""
    tx = await _row_of(db, row)
    if tx is None or not row.saved:
        return
    now, saved = _now(tx), dict(row.saved)
    for k in ("date", "description", "amount_cents"):
        new = getattr(row, k)
        if k not in saved or now[k] != saved[k] or (k == "amount_cents" and tx.is_income and new <= 0):
            continue
        setattr(tx, k, new)
        saved[k] = new.isoformat() if k == "date" else new
    row.saved = saved


async def withdraw(db: AsyncSession, row: BankTransaction) -> None:
    """Forget a bank transaction and what it did to the budget: a row the bank link made goes, unless someone changed it."""
    tx = await _row_of(db, row)
    if tx is not None and not row.created_row:
        await _unlink(db, row, tx)
    elif tx is not None and _now(tx).items() <= row.saved.items():
        await db.delete(tx)
    await db.delete(row)
