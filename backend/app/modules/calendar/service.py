"""Calendar rules: adding (with repeats), editing, ticking off and deleting items."""
import calendar
import datetime as dt
import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Caller

from . import repository
from .models import Item, ItemPerson, ItemType
from .schemas import ItemIn, ItemPatch, PersonIn, Repeat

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
    else:
        item.amount_cents = item.category_id = None
        if item.type == ItemType.event:
            item.done = False  # events aren't ticked off
        if item.type != ItemType.chore:
            item.picture = None


async def create(db: AsyncSession, caller: Caller, body: ItemIn) -> list[Item]:
    dates = occurrences(body.date, body.repeat)
    fields = body.model_dump(exclude={"date", "repeat", "people"})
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
    targets = await repository.rest_of_series(db, caller.household_id, item) if series else [item]
    changes = body.model_dump(include=body.model_fields_set - {"people"})
    # The lookups below would otherwise save an item halfway through its change, such as an event
    # that still has its bill amount, which the database refuses.
    with db.no_autoflush:
        for t in targets:
            for k, v in changes.items():
                if k == "date" and t is not item:
                    continue
                setattr(t, k, v)
            if body.people is not None:
                t.people = await _people(db, caller, body.people)
            await _check(db, caller, t)
    await db.commit()
    return targets


async def delete(db: AsyncSession, caller: Caller, item_id: uuid.UUID, series: bool) -> int:
    item = await _get(db, caller, item_id)
    targets = await repository.rest_of_series(db, caller.household_id, item) if series else [item]
    for t in targets:
        await db.delete(t)
    await db.commit()
    return len(targets)
