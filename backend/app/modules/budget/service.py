"""Budget rules: categories, their monthly amounts, and transactions."""
import datetime as dt
import uuid
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import Boolean, String, Uuid, cast, column, delete, func, select, table, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Caller
from app.core.events import EventEnvelope, EventTypes, publish
from app.core.models import Household

from . import repository
from .models import INCOME, BudgetAmount, Category, Transaction
from .schemas import AmountIn, CategoryIn, CategoryPatch, CategoryUsage, TransactionIn, TransactionPatch

# Bills on the calendar are filed under a category too. They belong to the calendar
# module, so removing a category refiles them through the table, not its model.
# Income there points at the transaction it became.
_items = table(
    "items", column("id", Uuid), column("household_id", Uuid), column("category_id", Uuid), column("type"), column("done", Boolean),
    column("transaction_id", Uuid), column("made_transaction", Boolean),
)

# How far from the day it was expected money can arrive, and by how much it can differ before nobody is asked.
PAY_DAYS = 5
PAY_CLOSE = 0.05

NO_INCOME = "Income has to be more than $0.00"


def _bad(code: int, msg: str) -> HTTPException:
    return HTTPException(code, msg)


def category_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise _bad(422, "Name the category first")
    if name.lower() == INCOME.lower():
        raise _bad(422, f"{INCOME} is already a choice")
    return name


async def _check_name(db: AsyncSession, caller: Caller, name: str, but: uuid.UUID | None = None) -> str:
    name = category_name(name)
    if await repository.name_taken(db, caller.household_id, name, but):
        raise _bad(status.HTTP_409_CONFLICT, f"There is already a category called {name}")
    return name


async def get_category(db: AsyncSession, caller: Caller, category_id: uuid.UUID) -> Category:
    category = await repository.get_category(db, caller.household_id, category_id)
    if category is None:
        raise _bad(status.HTTP_404_NOT_FOUND, "Category not found")
    return category


async def add_category(db: AsyncSession, caller: Caller, body: CategoryIn) -> Category:
    category = Category(
        household_id=caller.household_id,
        name=await _check_name(db, caller, body.name),
        sort_order=await repository.next_sort_order(db, caller.household_id),
    )
    db.add(category)
    await db.flush()
    db.add(BudgetAmount(category_id=category.id, from_month=body.from_month, amount_cents=body.amount_cents))
    await db.commit()
    return category


async def add_starter_categories(db: AsyncSession, household_id: uuid.UUID, names: list[str]) -> None:
    # One of each, as the database insists, and never the built-in Income.
    unique = {n.strip().lower(): n.strip() for n in names if n.strip() and n.strip().lower() != INCOME.lower()}
    rows = [Category(household_id=household_id, name=n, sort_order=i + 1) for i, n in enumerate(unique.values())]
    db.add_all(rows)
    await db.flush()
    db.add_all(BudgetAmount(category_id=c.id, from_month=None, amount_cents=0) for c in rows)
    await db.commit()


async def category_usage(db: AsyncSession, caller: Caller, category_id: uuid.UUID) -> CategoryUsage:
    await get_category(db, caller, category_id)

    async def count(cols) -> int:
        q = select(func.count()).where(cols.household_id == caller.household_id, cols.category_id == category_id)
        return await db.scalar(q) or 0

    return CategoryUsage(transactions=await count(Transaction), bills=await count(_items.c))


async def update_category(db: AsyncSession, caller: Caller, category_id: uuid.UUID, body: CategoryPatch) -> Category:
    """Rename or reorder. Transactions and bills follow by id, so a rename is one update."""
    category = await get_category(db, caller, category_id)
    if body.name is not None:
        category.name = await _check_name(db, caller, body.name, but=category.id)
    if body.sort_order is not None:
        category.sort_order = body.sort_order
    await db.commit()
    return category


async def remove_category(db: AsyncSession, caller: Caller, category_id: uuid.UUID, move_to: uuid.UUID) -> None:
    """Refile its transactions and bills under another category, then remove it and its amounts."""
    category = await get_category(db, caller, category_id)
    target = await get_category(db, caller, move_to)
    if target.id == category.id:
        raise _bad(422, "Pick a different category to move things to")
    await db.execute(
        update(Transaction)
        .where(Transaction.household_id == caller.household_id, Transaction.category_id == category.id)
        .values(category_id=target.id)
    )
    await db.execute(
        update(_items)
        .where(_items.c.household_id == caller.household_id, _items.c.category_id == category.id)
        .values(category_id=target.id)
    )
    await db.execute(delete(BudgetAmount).where(BudgetAmount.category_id == category.id))
    await db.delete(category)
    await db.commit()


async def set_amount(db: AsyncSession, caller: Caller, category_id: uuid.UUID, body: AmountIn) -> BudgetAmount:
    """Sets a category's amount from a month on. Later months that set their own keep it."""
    await get_category(db, caller, category_id)
    row = await db.scalar(
        select(BudgetAmount).where(
            BudgetAmount.category_id == category_id,
            BudgetAmount.from_month.is_(None) if body.from_month is None else BudgetAmount.from_month == body.from_month,
        )
    )
    if row is None:
        row = BudgetAmount(category_id=category_id, from_month=body.from_month, amount_cents=body.amount_cents)
        db.add(row)
    else:
        row.amount_cents = body.amount_cents
    await db.commit()
    return row


async def replace_amounts(
    db: AsyncSession, caller: Caller, category_id: uuid.UUID, rows: list[AmountIn]
) -> list[BudgetAmount]:
    """Puts back a category's whole plan, which is how the app undoes a change."""
    await get_category(db, caller, category_id)
    months = [r.from_month for r in rows]
    if len(set(months)) != len(months):
        raise _bad(422, "Each month can appear once")
    await db.execute(delete(BudgetAmount).where(BudgetAmount.category_id == category_id))
    out = [BudgetAmount(category_id=category_id, from_month=r.from_month, amount_cents=r.amount_cents) for r in rows]
    db.add_all(out)
    await db.commit()
    return out


async def _check_category(db: AsyncSession, caller: Caller, tx: Transaction) -> None:
    if tx.is_income:
        tx.category_id = None
        tx.amount_cents = abs(tx.amount_cents)
        if tx.amount_cents == 0:
            raise _bad(422, NO_INCOME)
    elif tx.category_id is None:
        raise _bad(422, "Pick a category, or mark it as income")
    else:
        await get_category(db, caller, tx.category_id)


async def add_transactions(
    db: AsyncSession,
    household_id: uuid.UUID,
    rows: list[TransactionIn],
    actor_member_id: uuid.UUID | None,
    upload_id: uuid.UUID | None = None,
) -> list[Transaction]:
    """Adds one or more transactions in one go (typed in, or kept from a statement picture). Caller commits."""
    known = {c.id for c in await repository.list_categories(db, household_id)}
    txs = []
    for body in rows:
        if not body.is_income and body.category_id not in known:
            raise _bad(422, "One of the categories is no longer there. Pick another")
        if body.is_income and body.amount_cents == 0:
            raise _bad(422, NO_INCOME)
        tx = Transaction(household_id=household_id, upload_id=upload_id, **body.model_dump(exclude={"pay_for", "made_for_pay"}))
        db.add(tx)
        txs.append(tx)
    await db.flush()
    for body, tx in zip(rows, txs):
        if body.is_income and body.pay_for is not None:
            await db.execute(
                update(_items)
                .where(
                    _items.c.household_id == household_id, _items.c.id == body.pay_for, _items.c.done,
                    cast(_items.c.type, String) == "income", _items.c.transaction_id.is_(None),
                )
                .values(transaction_id=tx.id, made_transaction=body.made_for_pay)
            )
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.TRANSACTIONS_RECORDED,
            household_id=household_id,
            actor_member_id=actor_member_id,
            payload={"transaction_ids": [str(t.id) for t in txs], "dates": sorted({t.date.isoformat() for t in txs})},
        ),
    )
    return txs


async def get_transaction(db: AsyncSession, caller: Caller, tx_id: uuid.UUID) -> Transaction:
    tx = await repository.get_transaction(db, caller.household_id, tx_id)
    if tx is None:
        raise _bad(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return tx


async def update_transaction(db: AsyncSession, caller: Caller, tx_id: uuid.UUID, body: TransactionPatch) -> Transaction:
    tx = await get_transaction(db, caller, tx_id)
    for k, v in body.model_dump(include=body.model_fields_set).items():
        setattr(tx, k, v)
    if "category_id" in body.model_fields_set and body.category_id is not None and "is_income" not in body.model_fields_set:
        tx.is_income = False  # picking a category means it is no longer income
    await _check_category(db, caller, tx)
    if not tx.is_income:  # so it can't be anyone's pay any more
        await db.execute(
            update(_items)
            .where(_items.c.household_id == caller.household_id, _items.c.transaction_id == tx.id)
            .values(transaction_id=None, made_transaction=False)
        )
    await db.commit()
    return tx


async def delete_transaction(db: AsyncSession, caller: Caller, tx_id: uuid.UUID) -> None:
    await db.delete(await get_transaction(db, caller, tx_id))
    await db.commit()


# --- income on the calendar ---


async def find_transaction(db: AsyncSession, caller: Caller, tx_id: uuid.UUID) -> Transaction | None:
    return await repository.get_transaction(db, caller.household_id, tx_id)


async def is_free_income(db: AsyncSession, household_id: uuid.UUID, tx_id: uuid.UUID) -> bool:
    """Whether this is income that no other paycheck on the calendar has taken."""
    tx = await repository.get_transaction(db, household_id, tx_id)
    taken = await db.scalar(select(func.count()).where(_items.c.transaction_id == tx_id))
    return tx is not None and tx.is_income and not taken


async def receive(
    db: AsyncSession, caller: Caller, expected: dt.date, title: str, amount_cents: int | None,
    arrived: dt.date | None, tx_id: uuid.UUID | None, separate: bool,
) -> tuple[Transaction, bool]:
    """The transaction for income that arrived, and whether it was added for it. Caller commits.

    Income of the same amount around that day is taken to be it. With nearly the same amount, or for pay
    that came early or late, it could also be other pay, so the person has to say (tx_id or separate).
    The amount is only needed without tx_id.
    """
    if tx_id is not None:
        if not await is_free_income(db, caller.household_id, tx_id):
            raise _bad(422, "That income is no longer free to use. Look at it again")
        return await repository.get_transaction(db, caller.household_id, tx_id), False
    zone = await db.scalar(select(Household.timezone).where(Household.id == caller.household_id))
    today = dt.datetime.now(ZoneInfo(zone)).date()
    around = dt.timedelta(days=PAY_DAYS)
    if arrived is not None and arrived > today:
        raise _bad(422, "The day it arrived can't be after today")
    # A few days late usually means it was ticked late. Longer than that, it probably came late.
    day = arrived or (expected if today - around <= expected <= today else today)
    taken = select(_items.c.transaction_id).where(
        _items.c.household_id == caller.household_id, _items.c.transaction_id.is_not(None)
    )
    q = select(Transaction).where(
        Transaction.household_id == caller.household_id, Transaction.is_income,
        Transaction.date >= min(day, expected) - around, Transaction.date <= max(day, expected) + around, Transaction.id.not_in(taken),
    )
    found = sorted(await db.scalars(q), key=lambda t: abs((t.date - expected).days))
    equal = [t for t in found if t.amount_cents == amount_cents]
    if equal and abs(equal[0].date - expected) <= around:
        return equal[0], False
    close = next((t for t in equal + found if abs(t.amount_cents - amount_cents) <= amount_cents * PAY_CLOSE), None)
    if close and not separate:
        raise _bad(409, f"The Budget has income of ${close.amount_cents / 100:,.2f} on {close.date:%b} {close.date.day}. Open {title} to say if it's the same.")
    row = TransactionIn(date=day, description=title, is_income=True, amount_cents=amount_cents)
    [tx] = await add_transactions(db, caller.household_id, [row], caller.member_id)
    return tx, True


async def take_back(db: AsyncSession, caller: Caller, tx_id: uuid.UUID) -> None:
    """Remove the transaction a tick added, unless a bank has reported that money since. Caller commits."""
    tx = await repository.get_transaction(db, caller.household_id, tx_id)
    if tx is not None and tx.source != "bank":
        await db.delete(tx)
        await db.flush()


async def confirm_pay(db: AsyncSession, household_id: uuid.UUID, tx_id: uuid.UUID) -> str | None:
    """The bank has this money too, so unticking the paycheck that added it must not remove it. Gives that paycheck. Caller commits."""
    mine = (_items.c.household_id == household_id, _items.c.transaction_id == tx_id, _items.c.made_transaction)
    item_id = await db.scalar(select(_items.c.id).where(*mine))
    if item_id is not None:
        await db.execute(update(_items).where(*mine).values(made_transaction=False))
    return str(item_id) if item_id else None


async def unconfirm_pay(db: AsyncSession, household_id: uuid.UUID, item_id: uuid.UUID, tx_id: uuid.UUID) -> None:
    """Undoes confirm_pay, if the paycheck still has that transaction. Caller commits."""
    await db.execute(
        update(_items)
        .where(_items.c.household_id == household_id, _items.c.id == item_id, _items.c.transaction_id == tx_id)
        .values(made_transaction=True)
    )


async def ticked_income(db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date) -> list[Transaction]:
    """Income that ticking a paycheck added, so a bank's or file's own row for it can be told apart from new money."""
    added = select(_items.c.transaction_id).where(_items.c.household_id == household_id, _items.c.made_transaction)
    q = select(Transaction).where(
        Transaction.household_id == household_id, Transaction.is_income, Transaction.id.in_(added),
        Transaction.date >= start, Transaction.date <= end,
    )
    return list(await db.scalars(q.order_by(Transaction.date)))
