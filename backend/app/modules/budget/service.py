"""Budget rules: recording transactions, the month summary, bills."""
from collections import Counter
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Member
from app.core.events import EventEnvelope, EventTypes, publish
from app.core.recurrence import expand_dates

from . import repository
from .models import RecurringBill, Transaction, TransactionSource
from .schemas import CategorySpend, DailyTotal, MonthSummary, RecurringBillIn, TransactionIn


def month_bounds(month: date) -> tuple[date, date]:
    start = month.replace(day=1)
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return start, end


async def record_transaction(
    db: AsyncSession,
    member: Member,
    body: TransactionIn,
    source: TransactionSource = TransactionSource.manual,
    external_id: str | None = None,
    commit: bool = True,
) -> Transaction:
    if not await repository.get_account(db, member.household_id, body.account_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    tx = Transaction(
        household_id=member.household_id, source=source, external_id=external_id, **body.model_dump()
    )
    db.add(tx)
    await db.flush()
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.TRANSACTION_RECORDED,
            household_id=member.household_id,
            actor_user_id=member.user_id,
            payload={
                "transaction_id": str(tx.id),
                "posted_on": tx.posted_on.isoformat(),
                "amount_cents": tx.amount_cents,
            },
        ),
    )
    if commit:
        await db.commit()
    return tx


async def month_summary(db: AsyncSession, member: Member, month: date) -> MonthSummary:
    start, end = month_bounds(month)
    names = {c.id: c.name for c in await repository.list_categories(db, member.household_id)}
    budgeted = {a.category_id: a.amount_cents + a.carried_over_cents
                for a in await repository.list_allocations(db, member.household_id, start)}
    by_category = [
        CategorySpend(
            category_id=cid,
            name=names.get(cid, "Uncategorized"),
            spent_cents=-int(total),
            budgeted_cents=budgeted.get(cid, 0),
        )
        for cid, total in await repository.spend_by_category(db, member.household_id, start, end)
    ]
    by_day = [
        DailyTotal(day=d, income_cents=int(i), expense_cents=int(e))
        for d, i, e in await repository.totals_by_day(db, member.household_id, start, end)
    ]
    return MonthSummary(
        month=start,
        income_cents=sum(d.income_cents for d in by_day),
        expense_cents=sum(d.expense_cents for d in by_day),
        by_category=sorted(by_category, key=lambda c: -c.spent_cents),
        by_day=by_day,
    )


async def create_bill(db: AsyncSession, member: Member, body: RecurringBillIn) -> RecurringBill:
    bill = RecurringBill(household_id=member.household_id, **body.model_dump())
    db.add(bill)
    await db.flush()
    # The calendar subscribes and shows each due date as a read-only item.
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.BILL_SCHEDULED,
            household_id=member.household_id,
            actor_user_id=member.user_id,
            payload={
                "bill_id": str(bill.id),
                "name": bill.name,
                "amount_cents": bill.amount_cents,
                "dtstart": bill.dtstart.isoformat(),
                "rrule": bill.rrule,
            },
        ),
    )
    await db.commit()
    return bill


def bill_due_dates(bill: RecurringBill, start: date, end: date) -> list[date]:
    return expand_dates(bill.rrule, bill.dtstart, start, end)


async def import_rows(
    db: AsyncSession,
    household_id,
    account_id,
    rows,
    source: TransactionSource,
    actor_user_id=None,
) -> int:
    """Insert imported rows, skipping ones already imported. Caller commits. Returns count added."""
    if not await repository.get_account(db, household_id, account_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    # Two real identical purchases on one day share a fingerprint, so the 2nd, 3rd... copy in this
    # import gets "-2", "-3". The 1st keeps the plain key, so re-importing a file still skips every row.
    repeats: Counter[str] = Counter()
    keyed = []
    for r in rows:
        repeats[r.external_id] += 1
        n = repeats[r.external_id]
        keyed.append((r, r.external_id if n == 1 else f"{r.external_id}-{n}"))
    seen = await repository.external_ids(db, household_id, [key for _, key in keyed])
    added = 0
    for r, key in keyed:
        if key in seen:
            continue
        db.add(
            Transaction(
                household_id=household_id,
                account_id=account_id,
                posted_on=r.posted_on,
                amount_cents=r.amount_cents,
                description=r.description,
                source=source,
                external_id=key,
            )
        )
        added += 1
    if added:
        await publish(
            db,
            EventEnvelope(
                type=EventTypes.TRANSACTION_RECORDED,
                household_id=household_id,
                actor_user_id=actor_user_id,
                payload={"imported": added, "source": source.value},
            ),
        )
    return added
