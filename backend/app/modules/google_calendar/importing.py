"""Turns Google entries into items, and keeps them in step without undoing anyone's work.

For every entry the import remembers what it last put in the item (GoogleImport.saved). On the next
round, a field that still holds that follows Google; a field someone changed in the app stays as they
left it. An item deleted here doesn't come back, and an entry deleted in Google takes its item with it
only if nobody has touched the item.

A repeating entry becomes what a repeat is everywhere in the app: an item per date, sharing a series_id.
"""
import datetime as dt
import hashlib
import html
import re
import uuid
from dataclasses import dataclass, field
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Member
from app.modules.calendar.models import Item, ItemPerson, ItemType

from . import repeats, repository, sorting
from .models import GoogleCalendar, GoogleImport

SOURCE = "google"
MAX_DAYS = 31  # a longer entry, such as a school year, becomes one item on its first day
CHECKABLE = {ItemType.task, ItemType.errand, ItemType.chore, ItemType.bill, ItemType.income}


def window(today: dt.date) -> tuple[dt.date, dt.date]:
    """The days read from Google: last year, this year and next year (end not included)."""
    # A day more on each side covers every time zone, since Google is asked in UTC.
    return dt.date(today.year - 1, 1, 1) - dt.timedelta(days=1), dt.date(today.year + 2, 1, 1) + dt.timedelta(days=1)


# --- reading an entry ---


@dataclass
class Entry:
    """One day of a Google entry, before it has a kind."""

    key: str
    series: uuid.UUID | None
    repeats: str | None  # in words
    date: dt.date
    time: dt.time | None
    title: str
    where: str
    notes: str
    label: ItemType | None = None  # a kind written in the title
    guests: bool = False
    fixed: bool = False  # always an event: private, or several days long


def _text(value: str) -> str:
    """Google keeps descriptions as HTML once they have a link or a list in them."""
    if re.search(r"<\w+[^>]*>", value):
        value = re.sub(r"(?i)<br\s*/?>|</(p|div|li|ul|ol)>", "\n", value)
        value = re.sub(r"</?\w[^>]*>", "", value)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(value)).strip()


def _moment(raw: dict[str, str]) -> str:
    """The same text for the same moment, whatever time zone Google writes it in."""
    if "date" in raw:
        return raw["date"]
    return dt.datetime.fromisoformat(raw["dateTime"]).astimezone(dt.timezone.utc).isoformat()


def _day(raw: dict[str, str], zone: ZoneInfo) -> dt.date:
    if "date" in raw:
        return dt.date.fromisoformat(raw["date"])
    return dt.datetime.fromisoformat(raw["dateTime"]).astimezone(zone).date()


def _patterns(found: list[dict[str, Any]], rules: dict[str, list[str]], zone: ZoneInfo) -> dict[str, str]:
    """How each repeating entry repeats, in words, by its id."""
    dates: dict[str, list[dt.date]] = {}
    for raw in found:
        if "recurringEventId" in raw and raw.get("status") != "cancelled":
            # A date that was moved still counts where it was.
            dates.setdefault(raw["recurringEventId"], []).append(_day(raw.get("originalStartTime") or raw["start"], zone))
    return {
        id: repeats.describe(rules[id]) if repeats.has_rule(rules.get(id)) else repeats.from_dates(days)
        for id, days in dates.items()
    }


def read_entry(raw: dict[str, Any], patterns: dict[str, str], zone: ZoneInfo) -> list[Entry]:
    """An item's worth for each day of one Google entry; none for one that doesn't belong on the calendar."""
    if raw.get("status") == "cancelled" or raw.get("eventType") in ("workingLocation", "focusTime"):
        return []
    guests = raw.get("attendees", [])
    if any(a.get("self") and a.get("responseStatus") == "declined" for a in guests):
        return []
    start, end = raw["start"], raw["end"]
    if "date" in start:
        first, last, time = dt.date.fromisoformat(start["date"]), dt.date.fromisoformat(end["date"]) - dt.timedelta(days=1), None
    else:
        begins = dt.datetime.fromisoformat(start["dateTime"]).astimezone(zone)
        ends = dt.datetime.fromisoformat(end["dateTime"]).astimezone(zone)
        # Ending at midnight means it doesn't reach into that day.
        first, last, time = begins.date(), (ends - dt.timedelta(microseconds=1)).date(), begins.time()
    days = max((last - first).days, 0) + 1
    # Private in Google stays private here: the household sees that the time is taken, not why.
    private = raw.get("visibility") in ("private", "confidential")
    label, title = (None, "Busy") if private else sorting.label(raw.get("summary", "").strip())
    notes = "" if private else _text(raw.get("description", ""))
    if days > MAX_DAYS:
        notes = f"Until {last:%B} {last.day}, {last.year}.\n{notes}".strip()
    # Guests' copies share the iCal id, and a date of a repeating entry keeps its original start when it is moved.
    uid = raw.get("iCalUID", raw["id"])
    original = _moment(raw["originalStartTime"]) if "originalStartTime" in raw else ""
    pattern = patterns.get(raw.get("recurringEventId"))
    out = []
    for n in range(days if days <= MAX_DAYS else 1):
        out.append(Entry(
            key=hashlib.sha256(f"{uid}|{original}|{n}|{'private' if private else ''}".encode()).hexdigest(),
            series=uuid.uuid5(uuid.NAMESPACE_URL, f"google-calendar:{uid}") if pattern or 1 < days <= MAX_DAYS else None,
            repeats=pattern,
            date=first + dt.timedelta(days=n), time=time if n == 0 else None,
            title=(title or "(No title)")[:200], where="" if private else raw.get("location", "").strip()[:255], notes=notes,
            label=label, guests=any(not a.get("self") and not a.get("resource") for a in guests), fixed=private or days > 1,
        ))
    return out


# --- deciding what the item says ---


@dataclass
class Known:
    """What the household has already taught the import, and what it can point at."""

    members: list[Member]
    owner: Member | None  # whose calendar it is, for their main calendar
    calendar: str
    categories: dict[str, uuid.UUID]
    kinds: dict[str, ItemType] = field(default_factory=dict)  # title -> the kind someone changed it to
    bills: dict[str, tuple[int, uuid.UUID]] = field(default_factory=dict)  # title -> amount and category
    pay: dict[str, int] = field(default_factory=dict)  # title -> amount, for income


def _learn(known: Known, links: list[tuple[GoogleImport, Item | None]]) -> None:
    # In date order, so the latest word on a title counts.
    for link, item in sorted(((k, i) for k, i in links if i), key=lambda x: x[1].date):
        title = link.saved["title"].lower()
        if item.type.value != link.saved["type"]:
            known.kinds[title] = item.type
        if item.type == ItemType.bill and item.amount_cents and item.category_id:
            known.bills[title] = (item.amount_cents, item.category_id)
        if item.type == ItemType.income and item.amount_cents:
            known.pay[title] = item.amount_cents


def _kind(entry: Entry, known: Known) -> ItemType:
    if entry.fixed:
        return ItemType.event
    learned = known.kinds.get(entry.title.lower())
    return learned or entry.label or sorting.sort(entry.title, known.calendar, entry.guests)


def _wanted(entry: Entry, kind: ItemType, known: Known) -> dict[str, Any]:
    """The item's fields for an entry of this kind, as they are kept in GoogleImport.saved."""
    bill, income = kind == ItemType.bill, kind == ItemType.income
    named = [m for m in known.members if re.search(rf"\b{re.escape(m.name)}\b", entry.title)]
    who = named or ([known.owner] if known.owner else [])
    amount = category = None
    if income:
        amount = sorting.amount_cents(entry.title, entry.notes) or known.pay.get(entry.title.lower())
    if bill:
        amount, category = known.bills.get(entry.title.lower(), (None, None))
        amount = sorting.amount_cents(entry.title, entry.notes) or amount
        name = None if category else sorting.category(entry.title, list(known.categories))
        category = category or known.categories.get(name)
    return {
        "type": kind.value, "date": entry.date.isoformat(), "title": entry.title, "notes": entry.notes,
        "time": entry.time.isoformat() if entry.time and not (bill or income) else None,
        "where": "" if bill or income else entry.where,
        "people": [] if bill else [m.name for m in who],
        "amount": amount, "category": str(category) if category else None, "done": False, "color": None,
        "everyone": False, "picture": None,
    }


def _state(item: Item) -> dict[str, Any]:
    """An item in the same shape, to see what someone changed."""
    return {
        "type": item.type.value, "date": item.date.isoformat(), "title": item.title, "notes": item.notes,
        "time": item.time.isoformat() if item.time else None, "where": item.where,
        "people": [p.name for p in item.people],
        "amount": item.amount_cents, "category": str(item.category_id) if item.category_id else None, "done": item.done,
        "color": item.color, "everyone": item.everyone, "picture": item.picture.value if item.picture else None,
    }


def _put(item: Item, key: str, value: Any, known: Known) -> None:
    if key == "type":
        item.type = ItemType(value)
    elif key == "date":
        item.date = dt.date.fromisoformat(value)
    elif key == "time":
        item.time = dt.time.fromisoformat(value) if value else None
    elif key == "amount":
        item.amount_cents = value
    elif key == "category":
        item.category_id = uuid.UUID(value) if value else None
    elif key == "people":
        ids = {m.name: m.id for m in known.members}
        item.people = [ItemPerson(position=n, name=name, member_id=ids.get(name)) for n, name in enumerate(value)]
    else:
        setattr(item, key, value)


# --- saving ---


def _create(db: AsyncSession, household_id: uuid.UUID, entry: Entry, known: Known, today: dt.date) -> tuple[Item, dict]:
    kind = _kind(entry, known)
    wanted = _wanted(entry, kind, known)
    # Things already past when they first arrive aren't reported as missed.
    wanted["done"] = kind in CHECKABLE and entry.date < today
    item = Item(id=uuid.uuid4(), household_id=household_id, series_id=entry.series, repeats=entry.repeats, source=SOURCE, people=[])
    for key, value in wanted.items():
        _put(item, key, value, known)
    db.add(item)
    return item, wanted


def _update(link: GoogleImport, item: Item, entry: Entry, known: Known, today: dt.date) -> None:
    if item.source == SOURCE:
        item.series_id, item.repeats = entry.series, entry.repeats
    saved, now = link.saved, _state(item)
    chosen = now["type"] != saved["type"]  # someone changed the kind, so it stays
    ticked = now["done"] != saved["done"] or item.transaction_id is not None  # a finished thing isn't sorted again
    kind = item.type if chosen or ticked else _kind(entry, known)
    wanted = _wanted(entry, kind, known)
    retyped = kind.value != now["type"]
    keep = {k: saved[k] for k in ("done", "color", "everyone", "picture")}  # only ever changed here
    if chosen:
        keep["type"] = saved["type"]
    if not retyped:
        keep["people"] = saved["people"]
    for k in ("amount", "category"):
        # What was learned from another bill fills a gap; it never changes an amount that is there.
        if now[k] is not None and not (k == "amount" and sorting.amount_cents(entry.title, entry.notes)):
            keep[k] = saved[k]
    if retyped:
        keep.pop("done")
        wanted["done"] = kind in CHECKABLE and entry.date < today
    if retyped and kind != ItemType.bill:
        keep.pop("category", None)
        if kind != ItemType.income:
            keep.pop("amount", None)
    wanted |= keep
    for k, value in wanted.items():
        if k not in keep and now[k] == saved[k] and now[k] != value:
            _put(item, k, value, known)
    if retyped and kind != ItemType.bill:  # a bill's fields can't stay behind, whoever filled them in
        item.category_id = None
        if kind != ItemType.income:
            item.amount_cents = None
    if retyped and kind != ItemType.chore:
        item.picture = None
    if wanted != saved:
        link.saved = wanted


def _before(links: list[tuple[GoogleImport, Item | None]], date: dt.date) -> list[tuple[GoogleImport, Item | None]]:
    """The last two dates of a repeat before this one. What was done to both was done to the repeat, not to one date."""
    earlier = sorted((x for x in links if x[0].on_date < date), key=lambda x: x[0].on_date)[-2:]
    return earlier if len(earlier) == 2 else []


def _carry_on(item: Item, earlier: list[tuple[GoogleImport, Item | None]], known: Known) -> None:
    """Give a new date of a repeat what people changed on the dates before it."""
    if not earlier or any(i is None for _, i in earlier):
        return
    (a, now_a), (b, now_b) = ((link.saved, _state(i)) for link, i in earlier)
    if now_a["type"] != item.type.value:
        return  # sorted differently since; its fields may not fit
    # An amount is learned by title instead.
    for k in ("title", "notes", "time", "where", "people", "color", "everyone", "picture"):
        if now_a[k] == now_b[k] and now_a[k] != a[k] and now_b[k] != b[k]:
            _put(item, k, now_a[k], known)


async def _drop(db: AsyncSession, link: GoogleImport, item: Item | None) -> None:
    """The entry is no longer wanted: delete its item, unless someone has made it their own."""
    if item is not None and (item.source != SOURCE or item.transaction_id is not None or _state(item) != link.saved):
        link.calendar_id = None
        return
    await db.delete(link)
    if item is not None:
        await db.delete(item)


async def import_calendar(
    db: AsyncSession, calendar: GoogleCalendar, owner: Member, found: list[dict[str, Any]],
    rules: dict[str, list[str]], zone: ZoneInfo,
) -> None:
    """Bring the household's items in step with one calendar. `rules` say how its entries repeat. The caller holds the household's lock and commits."""
    household_id = owner.household_id
    today = dt.datetime.now(zone).date()
    start, end = window(today)
    # The days at the edges depend on the time zone, so nothing there is taken as deleted.
    first, last = start + dt.timedelta(days=1), end - dt.timedelta(days=2)
    # By key, in case an entry moved between pages while they were being read.
    patterns = _patterns(found, rules, zone)
    entries = {e.key: e for raw in found for e in read_entry(raw, patterns, zone) if first <= e.date <= last}
    links = await repository.imports(db, household_id)
    known = Known(
        members=await repository.members(db, household_id), owner=owner if calendar.is_primary else None,
        calendar=calendar.name, categories=await repository.categories(db, household_id),
    )
    _learn(known, links)

    by_key = {link.key: (link, item) for link, item in links}
    new = {key: e for key, e in entries.items() if key not in by_key}
    gone = [(k, i) for k, i in links if k.calendar_id == calendar.id and k.key not in entries and first <= k.on_date <= last]

    # Changing a whole repeating entry in Google gives its dates new ids. Same title, same day: the same thing.
    same_day = {(e.title.lower(), e.date): e for e in new.values()}
    for link, item in gone:
        entry = same_day.pop((link.saved["title"].lower(), link.on_date), None)
        if entry is None:
            await _drop(db, link, item)
        else:
            link.key = entry.key
            by_key[entry.key] = (link, item)
            del new[entry.key]

    for key, entry in entries.items():
        if key in new:
            continue
        link, item = by_key[key]
        link.series_id = entry.series
        if link.calendar_id is None:
            link.calendar_id = calendar.id
        if link.calendar_id != calendar.id:
            continue  # another ticked calendar has it too, and looks after it
        link.on_date = entry.date
        if item is not None:
            _update(link, item, entry, known, today)

    # Something already written down here by hand is the same thing, not a second one.
    linked = {link.item_id for link, _ in links}
    by_hand: dict[tuple[str, dt.date], Item] = {}
    if new:
        for item in await repository.items_between(db, household_id, first, end):
            if item.id not in linked:
                by_hand[item.title.strip().lower(), item.date] = item
    series: dict[uuid.UUID, list[tuple[GoogleImport, Item | None]]] = {}
    for link, item in links:
        if link.series_id is not None and link.key in entries:
            series.setdefault(link.series_id, []).append((link, item))
    for key, entry in new.items():
        earlier = _before(series.get(entry.series, []), entry.date)
        item = by_hand.pop((entry.title.lower(), entry.date), None)
        if item is not None:
            saved = _wanted(entry, _kind(entry, known), known)
        elif earlier and all(i is None for _, i in earlier):
            saved = _wanted(entry, _kind(entry, known), known)  # the repeat was deleted here, so it ends here
        else:
            item, saved = _create(db, household_id, entry, known, today)
            _carry_on(item, earlier, known)
        db.add(GoogleImport(
            household_id=household_id, key=key, calendar_id=calendar.id, item_id=item.id if item else None,
            series_id=entry.series, on_date=entry.date, saved=saved,
        ))
    await db.flush()


async def remove_items(db: AsyncSession, calendar_id: uuid.UUID) -> None:
    """Take back what a calendar brought in, apart from what people changed or ticked off."""
    q = select(GoogleImport, Item).outerjoin(Item, Item.id == GoogleImport.item_id)
    for link, item in (await db.execute(q.where(GoogleImport.calendar_id == calendar_id))).all():
        await _drop(db, link, item)
