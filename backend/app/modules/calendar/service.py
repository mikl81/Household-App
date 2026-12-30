"""Calendar rules: adding (with repeats), editing, ticking off and deleting items."""
import calendar
import datetime as dt
import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Caller
from app.modules.budget import service as budget

from . import repository
from .models import Item, ItemPerson, ItemType
from .schemas import ItemIn, ItemPatch, PersonIn, Received, Repeat

MAX_REPEATS = 400  # a little over a year of weekly items, more than the form offers

REPEATS = {"weekly": "Every week", "biweekly": "Every 2 weeks", "monthly": "Every month"}


def occurrences(start: dt.date, repeat: Repeat | None) -> list[dt.date]:
    """Every date from start to repeat.until (inclusive). Monthly keeps the day of the month where it can."""
    if repeat is None or repeat.until < start:
        return [start]
    out: list[dt.date] = []
    n = 0
    while len(out) < MAX_REPEATS:
        if repeat.every == "monthly":
            y, m = divmod(start.month - 1 + n, 12)
            year, month = start.year + y, m + 1
            k = dt.date(year, month, min(start.day, calendar.monthrange(year, month)[1]))
        else:
            k = start + dt.timedelta(days=n * (7 if repeat.every == "weekly" else 14))
        if k > repeat.until:
            break
        out.append(k)
        n += 1
    return out


def _bad(msg: str) -> HTTPException:
    return HTTPException(422, msg)


async def _people(db: AsyncSession, caller: Caller, people: list[PersonIn]) -> list[ItemPerson]:
    """Resolve each person to a member where possible, keeping the name as written."""
    members = await repository.current_members(db, caller.household_id)
    by_name = {m.name.lower(): m for m in members}
    out: list[ItemPerson] = []
    for n, p in enumerate(people):
        if p.member_id is not None:
            m = await repository.member(db, caller.household_id, p.member_id)
            if m is None:
                raise _bad("That person isn't in this household")
            out.append(ItemPerson(position=n, member_id=m.id, name=m.name))
        else:
            name = p.name.strip()
            m = by_name.get(name.lower())
            out.append(ItemPerson(position=n, member_id=m.id if m else None, name=m.name if m else name))
    return out


async def _check(db: AsyncSession, caller: Caller, item: Item) -> None:
    """The rules the form enforces, plus the ones the database checks, with readable errors."""
    if item.type == ItemType.bill:
        # An imported bill may still be waiting for these.
        imported = item.source is not None
        if not (item.amount_cents is None and imported) and (item.amount_cents or 0) <= 0:
            raise _bad("Enter the amount due")
        if not (item.category_id is None and imported) and not await repository.category_exists(db, caller.household_id, item.category_id):
            raise _bad("Pick the budget category this bill comes out of")
        item.time, item.where, item.everyone, item.picture = None, "", False, None
        item.people = []
    elif item.type == ItemType.income:
        if not (item.amount_cents is None and item.source is not None) and (item.amount_cents or 0) <= 0:
            raise _bad("Enter the amount you expect")
        item.category_id = item.time = item.picture = None
        item.where = ""
    else:
        item.amount_cents = item.category_id = None
        if item.type == ItemType.event:
            item.done = False  # events aren't ticked off
        if item.type != ItemType.chore:
            item.picture = None


async def _receive(db: AsyncSession, caller: Caller, item: Item, how: Received) -> None:
    """Income arrived: point it at its transaction, adding one unless the budget has it already."""
    amount = how.amount_cents or item.amount_cents
    if amount is None and how.transaction_id is None:
        raise _bad("Enter the amount that arrived")
    tx, item.made_transaction = await budget.receive(
        db, caller, item.date, item.title, amount, how.date, how.transaction_id, how.separate
    )
    item.transaction_id = tx.id
    if item.amount_cents is None:
        item.amount_cents = tx.amount_cents
    await db.flush()


async def _check_same_pay(db: AsyncSession, caller: Caller, item: Item, how: Received) -> None:
    """Ticked again, maybe because the first answer got lost. Saying something else arrived isn't ignored quietly."""
    tx = await budget.find_transaction(db, caller, item.transaction_id) if item.transaction_id else None
    if tx and (how.transaction_id not in (None, tx.id) or how.amount_cents not in (None, tx.amount_cents)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{item.title} is already marked as received, for ${tx.amount_cents / 100:,.2f}. You can change that in the Budget.",
        )


async def _take_back(db: AsyncSession, caller: Caller, item: Item) -> None:
    """Not received after all. A transaction that was there before the tick stays."""
    tx_id, made = item.transaction_id, item.made_transaction
    item.transaction_id, item.made_transaction = None, False
    await db.flush()
    if tx_id is not None and made:
        await budget.take_back(db, caller, tx_id)


async def create(db: AsyncSession, caller: Caller, body: ItemIn) -> list[Item]:
    dates = occurrences(body.date, body.repeat)
    fields = body.model_dump(exclude={"date", "repeat", "people"})
    # Income put back after deleting it finds its transaction again, if that is still there and free.
    if not (
        body.transaction_id is not None and body.type == ItemType.income and body.done and len(dates) == 1
        and await budget.is_free_income(db, caller.household_id, body.transaction_id)
    ):
        fields |= {"transaction_id": None, "made_transaction": False}
    if len(dates) > 1:
        fields |= {"series_id": uuid.uuid4(), "repeats": REPEATS[body.repeat.every]}
    items = []
    for k in dates:
        item = Item(household_id=caller.household_id, date=k, **fields)
        item.people = await _people(db, caller, body.people)
        await _check(db, caller, item)
        db.add(item)
        items.append(item)
    await db.commit()
    return items


async def _get(db: AsyncSession, caller: Caller, item_id: uuid.UUID) -> Item:
    item = await repository.get_item(db, caller.household_id, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return item


async def update(db: AsyncSession, caller: Caller, item_id: uuid.UUID, body: ItemPatch, series: bool) -> list[Item]:
    """Change one item, or with series=True this one and the later ones in its series.

    A new date applies to this item only, since each repeat has its own date.
    """
    item = await _get(db, caller, item_id)
    if ItemType.income in (item.type, body.type):
        # Two people ticking at once would add the money twice, so the second one waits and looks again.
        await repository.lock_household(db, caller.household_id)
        db.expire(item)
        item = await _get(db, caller, item_id)
    targets = await repository.rest_of_series(db, caller.household_id, item) if series else [item]
    changes = body.model_dump(include=body.model_fields_set - {"people", "received"})
    # The lookups below would otherwise save an item halfway through its change, such as an event
    # that still has its bill amount, which the database refuses.
    with db.no_autoflush:
        for t in targets:
            was_income = t.type == ItemType.income
            was_received = was_income and t.done
            for k, v in changes.items():
                if k == "date" and t is not item:
                    continue
                setattr(t, k, v)
            if body.people is not None:
                t.people = await _people(db, caller, body.people)
            if was_income and t.type != ItemType.income:
                t.done = False  # received says nothing about paid or done
            await _check(db, caller, t)
            if was_received and not (t.type == ItemType.income and t.done):
                await _take_back(db, caller, t)
            elif t.type == ItemType.income and body.done and not was_received:
                await _receive(db, caller, t, body.received or Received())
            elif was_received and body.done and body.received:
                await _check_same_pay(db, caller, t, body.received)
    await db.commit()
    return targets


async def delete(db: AsyncSession, caller: Caller, item_id: uuid.UUID, series: bool) -> int:
    item = await _get(db, caller, item_id)
    targets = await repository.rest_of_series(db, caller.household_id, item) if series else [item]
    for t in targets:
        await db.delete(t)
    await db.commit()
    return len(targets)
