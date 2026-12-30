"""Importing a filled-in spreadsheet: work out what it would change, then save what the person kept.

The file is read and forgotten. Nothing is stored until the person has seen the changes, and then
they are saved together or not at all.
"""
import asyncio
import datetime as dt
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Caller
from app.core.models import Household

from . import repository, service, spreadsheets
from .models import BudgetAmount, Category, Transaction
from .schemas import ImportBudgetRow, ImportIn, ImportPreview, ImportTransactionRow, TransactionIn

Plan = dict[dt.date | None, int]


def _in_force(plan: Plan, month: dt.date) -> int | None:
    """The amount a category gets in a month: the latest that started by then."""
    started = [m for m in plan if m is None or m <= month]
    return plan[max(started, key=lambda m: m or dt.date.min)] if started else None


async def _this_month(db: AsyncSession, household_id: uuid.UUID) -> dt.date:
    zone = await db.scalar(select(Household.timezone).where(Household.id == household_id))
    return dt.datetime.now(ZoneInfo(zone)).date().replace(day=1)


async def _plans(db: AsyncSession, household_id: uuid.UUID) -> dict[uuid.UUID, Plan]:
    plans: dict[uuid.UUID, Plan] = defaultdict(dict)
    for a in await repository.list_amounts(db, household_id):
        plans[a.category_id][a.from_month] = a.amount_cents
    return plans


async def current_budget(db: AsyncSession, household_id: uuid.UUID) -> spreadsheets.BudgetRows:
    """Every category with this month's amount, to fill in the templates."""
    month = await _this_month(db, household_id)
    plans = await _plans(db, household_id)
    return [(c.name, _in_force(plans[c.id], month) or 0) for c in await repository.list_categories(db, household_id)]


def _same(date: dt.date, description: str, amount_cents: int) -> tuple:
    """What makes two transactions look like the same one. The category doesn't count, because people refile things."""
    return date, " ".join(description.split()).lower(), amount_cents


async def _existing(db: AsyncSession, household_id: uuid.UUID, dates: Iterable[dt.date]) -> Counter:
    days = set(dates)
    if not days:
        return Counter()
    rows = await repository.list_transactions(db, household_id, min(days), max(days))
    return Counter(_same(t.date, t.description, t.amount_cents) for t in rows)


async def _ticked(db: AsyncSession, household_id: uuid.UUID, dates: Iterable[dt.date]) -> list[Transaction]:
    """Paychecks ticked as received around these days. The file has them under the bank's words and date."""
    days, around = set(dates), dt.timedelta(days=service.PAY_DAYS)
    return await service.ticked_income(db, household_id, min(days) - around, max(days) + around) if days else []


async def _banked(db: AsyncSession, household_id: uuid.UUID, dates: Iterable[dt.date]) -> list[Transaction]:
    """Rows a bank reported around these days. A file can have them in other words and on another day."""
    days, around = set(dates), dt.timedelta(days=service.PAY_DAYS)
    rows = await repository.list_transactions(db, household_id, min(days) - around, max(days) + around) if days else []
    return [t for t in rows if t.source == "bank"]


def _bank_rows_for(banked: list[Transaction], date: dt.date, description: str, amount_cents: int) -> list[Transaction]:
    """The bank's rows this one could be, nearest day first. One that looks the same in every way is already counted."""
    row = _same(date, description, amount_cents)
    fits = [
        t for t in banked
        if t.amount_cents == amount_cents and abs((t.date - date).days) <= service.PAY_DAYS
        and _same(t.date, t.description, t.amount_cents) != row
    ]
    return sorted(fits, key=lambda t: abs((t.date - date).days))


def _pay_for(ticked: list[Transaction], date: dt.date, description: str, amount_cents: int) -> list[Transaction]:
    """The ticked paychecks this row could be: the same amount first, then nearly the same. One that looks the same in every way is already counted."""
    row = _same(date, description, amount_cents)
    fits = [
        t for t in ticked
        if abs(t.amount_cents - amount_cents) <= t.amount_cents * service.PAY_CLOSE and abs((t.date - date).days) <= service.PAY_DAYS
        and _same(t.date, t.description, t.amount_cents) != row
    ]
    return sorted(fits, key=lambda t: (t.amount_cents != amount_cents, abs((t.date - date).days)))


async def preview(db: AsyncSession, caller: Caller, data: bytes) -> ImportPreview:
    """What the file would change. Saves nothing."""
    try:
        # Off the event loop: a big workbook takes a moment to read.
        found = await asyncio.to_thread(spreadsheets.read_file, data)
    except spreadsheets.SheetError as exc:
        raise HTTPException(422, str(exc)) from None

    categories = {c.name.lower(): c for c in await repository.list_categories(db, caller.household_id)}
    plans = await _plans(db, caller.household_id)
    this_month = await _this_month(db, caller.household_id)
    problems = list(found.problems)

    lines: dict[tuple[str, dt.date], spreadsheets.BudgetLine] = {}
    for line in found.budget:
        key = (line.category.lower(), line.from_month or this_month)
        if key in lines:
            problems.append(f"{line.where}: {line.category} already has an amount for {key[1]:%B %Y} ({lines[key].where}).")
        else:
            lines[key] = line

    names = {name: c.name for name, c in categories.items()}
    budget, unchanged = [], 0
    working: dict[str, Plan] = {name: dict(plans[c.id]) for name, c in categories.items()}
    # Month by month, so an amount is compared with what the earlier rows make it.
    for (name, month), line in sorted(lines.items(), key=lambda x: x[0][1]):
        names.setdefault(name, line.category)
        plan = working.setdefault(name, {})
        before = _in_force(plan, month)
        if before == line.amount_cents:
            unchanged += 1
            continue
        plan[month] = line.amount_cents
        budget.append(ImportBudgetRow(
            category=names[name], is_new=name not in categories, from_month=month,
            amount_cents=line.amount_cents, before_cents=before,
        ))

    # Each saved transaction accounts for one matching row, so buying the same thing twice in a
    # day is only taken for a repeat if both are saved already.
    existing = await _existing(db, caller.household_id, (t.date for t in found.transactions))
    left = Counter(existing)
    repeats = []
    for t in found.transactions:
        key = _same(t.date, t.description, t.amount_cents)
        repeats.append(left[key] > 0)
        if left[key]:
            left[key] -= 1
    # Then the bank's rows that weren't used up by a line in the same words.
    taken = existing - left
    free = []
    banked = await _banked(db, caller.household_id, (t.date for t in found.transactions))
    for t in banked:
        key = _same(t.date, t.description, t.amount_cents)
        if taken[key]:
            taken[key] -= 1
        else:
            free.append(t)
    # The nearest days find each other first, so a line can't take the row of one that fits better.
    pairs = [
        (abs((row.date - t.date).days), n, row) for n, t in enumerate(found.transactions) if not repeats[n]
        for row in _bank_rows_for(free, t.date, t.description, t.amount_cents)
    ]
    for _, n, row in sorted(pairs, key=lambda p: p[:2]):
        if not repeats[n] and row in free:
            free.remove(row)
            repeats[n] = True
    # A paycheck that was ticked as received accounts for one row too, unless a row above was the same in every way.
    ticked = await _ticked(db, caller.household_id, (t.date for t in found.transactions))
    unused = [t for t in ticked if left[_same(t.date, t.description, t.amount_cents)] > 0]
    # Equal amounts choose first. A close one is only a question for the person.
    could_be: dict[int, Transaction] = {}
    for equal in (True, False):
        for n, t in enumerate(found.transactions):
            if repeats[n] or n in could_be or t.category is not None:
                continue
            pay = next((p for p in _pay_for(unused, t.date, t.description, t.amount_cents) if (p.amount_cents == t.amount_cents) == equal), None)
            if pay is None:
                continue
            unused.remove(pay)
            if equal:
                repeats[n] = True
            else:
                could_be[n] = pay
    transactions = []
    for n, (t, repeat) in enumerate(zip(found.transactions, repeats)):
        key = _same(t.date, t.description, t.amount_cents)
        pay = could_be.get(n)
        transactions.append(ImportTransactionRow(
            date=t.date, description=t.description, amount_cents=t.amount_cents, is_income=t.category is None,
            category=names.get((t.category or "").lower()), written_category=t.category or "",
            already=repeat,
            ticked_pay=f"{pay.description}, ${pay.amount_cents / 100:,.2f} on {pay.date:%b} {pay.date.day}" if pay else None,
            saved_matches=existing[key] + len(_pay_for(ticked, t.date, t.description, t.amount_cents))
            + len(_bank_rows_for(banked, t.date, t.description, t.amount_cents)),
        ))
    return ImportPreview(
        budget=budget, transactions=transactions, unchanged=unchanged, problems=problems, ignored=found.ignored,
    )


async def save(db: AsyncSession, caller: Caller, body: ImportIn) -> None:
    """Saves the rows the person kept, in one go. If any is refused, nothing changes."""
    # One import at a time in a household, so the same file sent twice can't slip past the check below.
    await db.execute(select(Household.id).where(Household.id == caller.household_id).with_for_update())
    existing = await _existing(db, caller.household_id, (t.date for t in body.transactions))
    ticked = await _ticked(db, caller.household_id, (t.date for t in body.transactions))
    banked = await _banked(db, caller.household_id, (t.date for t in body.transactions))
    if any(
        existing[_same(t.date, t.description, t.read_cents)]
        + len(_pay_for(ticked, t.date, t.description, t.read_cents))
        + len(_bank_rows_for(banked, t.date, t.description, t.read_cents)) != t.saved_matches
        for t in body.transactions
    ):
        raise HTTPException(409, "Your transactions changed since you opened this file. Upload it again to check it.")

    categories = {c.name.lower(): c for c in await repository.list_categories(db, caller.household_id)}
    order = await repository.next_sort_order(db, caller.household_id)
    for row in body.budget:
        category = categories.get(row.category.lower())
        if category is None:
            category = Category(household_id=caller.household_id, name=service.category_name(row.category), sort_order=order)
            order += 1
            db.add(category)
            categories[category.name.lower()] = category
    await db.flush()

    amounts = {(a.category_id, a.from_month): a for a in await repository.list_amounts(db, caller.household_id)}
    for row in body.budget:
        key = (categories[row.category.lower()].id, row.from_month)
        if key in amounts:
            amounts[key].amount_cents = row.amount_cents
        else:
            amounts[key] = BudgetAmount(category_id=key[0], from_month=key[1], amount_cents=row.amount_cents)
            db.add(amounts[key])

    rows = []
    for t in body.transactions:
        category = categories.get((t.category or "").lower())
        if not t.is_income and category is None:
            raise HTTPException(422, f"There's no category called {t.category}. Pick another one for {t.description}.")
        rows.append(TransactionIn(
            date=t.date, description=t.description, amount_cents=t.amount_cents, is_income=t.is_income,
            category_id=None if t.is_income else category.id,
        ))
    if rows:
        await service.add_transactions(db, caller.household_id, rows, caller.member_id)
    await db.commit()
