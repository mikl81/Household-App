"""Google rules: connecting an account, choosing calendars, and keeping the copied events current."""
import asyncio
import datetime as dt
import html
import re
import secrets
import time
import uuid
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.deps import Caller
from app.core.models import Household, Member, Session
from app.core.security import decrypt, encrypt, sign

from . import client, repository
from .models import GoogleAccount, GoogleCalendar, GoogleEvent
from .schemas import AccountOut, CalendarOut, EventOut, StatusOut

STATE_SECONDS = 15 * 60  # to pick an account and agree on Google's page
QUICK_SECONDS = 10  # while someone waits; the app gives up on a call after 15
SLOW_SECONDS = 120  # in the worker

# --- connecting ---


def make_state(session: Session) -> str:
    """Ties Google's answer to the device that asked, so nobody can slip their account into someone else's app."""
    expires = str(int(time.time()) + STATE_SECONDS)
    return f"{expires}.{sign('google-state', f'{session.id}.{expires}')}"


def state_ok(session: Session, state: str) -> bool:
    expires, _, proof = state.partition(".")
    fresh = expires.isascii() and expires.isdigit() and int(expires) > time.time()
    return fresh and secrets.compare_digest(sign("google-state", f"{session.id}.{expires}").encode(), proof.encode())


async def connect(db: AsyncSession, member: Member, code: str) -> str:
    """Finish connecting with the code Google sent. Returns what happened, for the app to say."""
    token = await client.exchange_code(code)
    if not set(client.SCOPES) <= set(token.get("scope", "").split()) or "refresh_token" not in token:
        return "incomplete"  # they unticked one of the two permissions
    calendars = await client.list_calendars(token["access_token"])
    email = next((c["id"] for c in calendars if c.get("primary")), None)
    if email is None:
        return "failed"
    account = await db.scalar(
        select(GoogleAccount).where(GoogleAccount.member_id == member.id, GoogleAccount.email == email).with_for_update()
    )
    if account is None:
        account = GoogleAccount(household_id=member.household_id, member_id=member.id, email=email, calendars=[])
        db.add(account)
    account.refresh_token, account.needs_reconnect = encrypt(token["refresh_token"]), False
    _update_calendars(account, calendars)
    await db.commit()
    return "connected"


async def disconnect(db: AsyncSession, account: GoogleAccount) -> None:
    """Forget the account and its events, and give up the access at Google."""
    refresh_token, email = decrypt(account.refresh_token), account.email
    await db.delete(account)
    await db.commit()
    # Google drops every permission the person gave this app, so not while another member uses the same account.
    in_use = await db.scalar(select(GoogleAccount.id).where(GoogleAccount.email == email).limit(1))
    if refresh_token and in_use is None:
        try:
            await client.revoke(refresh_token)
        except client.GoogleError:
            pass  # nothing is kept here either way


async def disconnect_member(db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID) -> None:
    for account in await repository.member_accounts(db, household_id, member_id):
        await disconnect(db, account)


# --- what the app shows ---


def _name(calendar: GoogleCalendar, member_name: str) -> str:
    # Google names a person's main calendar after their email address.
    return f"{member_name}'s calendar" if calendar.is_primary else calendar.name


async def overview(db: AsyncSession, caller: Caller) -> StatusOut:
    settings = get_settings()
    accounts = []
    for account, member in await repository.list_accounts(db, caller.household_id):
        mine = member.id == caller.member_id
        accounts.append(AccountOut(
            id=account.id, member_id=member.id, member_name=member.name, mine=mine,
            email=account.email if mine else None,
            needs_reconnect=account.needs_reconnect, synced_at=account.synced_at,
            calendars=[
                CalendarOut(id=c.id, name=_name(c, member.name), color=c.color, shown=c.shown)
                for c in sorted(account.calendars, key=lambda c: (not c.is_primary, c.name.lower()))
                if mine or c.shown
            ],
        ))
    return StatusOut(ready=settings.google_ready, app_url=settings.public_url, accounts=accounts)


async def events(db: AsyncSession, household_id: uuid.UUID, start: dt.date, end: dt.date) -> list[EventOut]:
    """One row per event per day. An event in several shown calendars comes once, naming each of them."""
    found: dict[tuple, tuple[GoogleEvent, str | None, list[str]]] = {}
    for event, calendar, member_name in await repository.list_events(db, household_id, start, end):
        # The title is part of the match so that a private copy ("Busy") never hides a shared one.
        key = (event.ical_uid, event.starts_on, event.start_time, event.title)
        _, _, names = found.setdefault(key, (event, calendar.color, []))
        name = _name(calendar, member_name)
        if name not in names:
            names.append(name)
    out = []
    for event, color, names in found.values():
        day = max(event.starts_on, start)
        while day <= min(event.ends_on, end):
            out.append(EventOut(
                id=f"google:{event.id}:{day}", date=day, time=event.start_time if day == event.starts_on else None,
                title=event.title, where=event.where, notes=event.notes, color=color, url=event.url, calendars=names,
            ))
            day += dt.timedelta(days=1)
    return out


async def show(db: AsyncSession, caller: Caller, calendar_id: uuid.UUID, shown: bool) -> None:
    calendar = await repository.member_calendar(db, caller.household_id, caller.member_id, calendar_id)
    if calendar is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar not found")
    calendar.shown = shown
    if not shown:
        await db.execute(delete(GoogleEvent).where(GoogleEvent.calendar_id == calendar.id))
    account_id = calendar.account_id
    await db.commit()
    if shown:
        await sync_account(db, account_id, QUICK_SECONDS)


# --- copying ---


def window(today: dt.date) -> tuple[dt.date, dt.date]:
    """The days copied: last year, this year and next year (end not included)."""
    # A day more on each side covers every time zone, since Google is asked in UTC.
    return dt.date(today.year - 1, 1, 1) - dt.timedelta(days=1), dt.date(today.year + 2, 1, 1) + dt.timedelta(days=1)


def _text(value: str) -> str:
    """Google keeps descriptions as HTML once they have a link or a list in them."""
    if re.search(r"<\w+[^>]*>", value):
        value = re.sub(r"(?i)<br\s*/?>|</(p|div|li|ul|ol)>", "\n", value)
        value = re.sub(r"</?\w[^>]*>", "", value)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(value)).strip()


def read_event(raw: dict[str, Any], zone: ZoneInfo) -> dict[str, Any] | None:
    """The columns for one Google event, or None for one that doesn't belong on the household's calendar."""
    if raw.get("status") == "cancelled" or raw.get("eventType") in ("workingLocation", "focusTime"):
        return None
    if any(a.get("self") and a.get("responseStatus") == "declined" for a in raw.get("attendees", [])):
        return None
    start, end = raw["start"], raw["end"]
    if "date" in start:
        first, last = dt.date.fromisoformat(start["date"]), dt.date.fromisoformat(end["date"]) - dt.timedelta(days=1)
        start_time = end_time = None
    else:
        begins = dt.datetime.fromisoformat(start["dateTime"]).astimezone(zone)
        ends = dt.datetime.fromisoformat(end["dateTime"]).astimezone(zone)
        # Ending at midnight means it doesn't reach into that day.
        first, last = begins.date(), (ends - dt.timedelta(microseconds=1)).date()
        start_time, end_time = begins.time(), ends.time()
    private = raw.get("visibility") in ("private", "confidential")
    link = raw.get("htmlLink", "")
    return {
        "google_id": raw["id"], "ical_uid": raw.get("iCalUID", raw["id"]),
        "starts_on": first, "ends_on": max(first, last), "start_time": start_time, "end_time": end_time,
        # Private in Google stays private here: the household sees that the time is taken, not why.
        "title": "Busy" if private else (raw.get("summary", "").strip() or "(No title)")[:200],
        "where": "" if private else raw.get("location", "").strip()[:255],
        "notes": "" if private else _text(raw.get("description", "")),
        "url": link if not private and urlsplit(link).scheme == "https" else "",
    }


def _update_calendars(account: GoogleAccount, found: list[dict[str, Any]]) -> None:
    """Match the account's calendars to Google's list. New ones start hidden, until the member shows them."""
    have = {c.google_id: c for c in account.calendars}
    keep = []
    for raw in found:
        calendar = have.get(raw["id"]) or GoogleCalendar(google_id=raw["id"], shown=False)
        calendar.name = (raw.get("summaryOverride") or raw.get("summary") or raw["id"])[:255]
        calendar.color, calendar.is_primary = raw.get("backgroundColor"), bool(raw.get("primary"))
        keep.append(calendar)
    account.calendars = keep


async def _update_events(
    db: AsyncSession, household_id: uuid.UUID, calendar: GoogleCalendar, found: list[dict[str, Any]], zone: ZoneInfo
) -> None:
    """Match the copied events to Google's, keeping rows (and so ids) that are still there."""
    gone = {e.google_id: e for e in await db.scalars(select(GoogleEvent).where(GoogleEvent.calendar_id == calendar.id))}
    # By id, in case an event moved between pages while they were being read.
    rows = {row["google_id"]: row for raw in found if (row := read_event(raw, zone))}
    for google_id, row in rows.items():
        event = gone.pop(google_id, None)
        if event is None:
            db.add(GoogleEvent(household_id=household_id, calendar_id=calendar.id, **row))
        else:
            for k, v in row.items():
                setattr(event, k, v)
    for event in gone.values():
        await db.delete(event)


async def sync_account(db: AsyncSession, account_id: uuid.UUID, seconds: float = SLOW_SECONDS) -> bool:
    """Copy the shown calendars from Google. If Google can't be reached, the last copy stays."""
    account = await db.get(GoogleAccount, account_id, populate_existing=True)
    if account is None:
        return False
    household = await db.get(Household, account.household_id)
    zone = ZoneInfo(household.timezone)
    start, end = window(dt.datetime.now(zone).date())
    stored = account.refresh_token
    shown = {c.google_id for c in account.calendars if c.shown}
    await db.commit()  # don't hold a database connection while Google answers

    calendars: list[dict[str, Any]] = []
    copies: dict[str, list[dict[str, Any]]] = {}
    refused = False
    try:
        async with asyncio.timeout(seconds):
            refresh_token = decrypt(stored)
            if refresh_token is None:
                raise client.NotConnected("HH_SECRET_KEY has changed")
            access = await client.access_token(refresh_token)
            calendars = await client.list_calendars(access)
            for raw in calendars:
                if raw["id"] in shown:
                    copies[raw["id"]] = await client.list_events(access, raw["id"], start, end)
    except client.NotConnected:
        refused = True
    except (client.GoogleError, TimeoutError):
        return False

    # Locked, because the worker and someone in Settings may be copying the same account.
    account = await db.get(GoogleAccount, account_id, populate_existing=True, with_for_update=True)
    if account is None or account.refresh_token != stored:
        await db.commit()
        return False  # disconnected or connected again meanwhile
    if refused:
        account.needs_reconnect = True
        await db.commit()
        return False
    _update_calendars(account, calendars)
    await db.flush()
    for calendar in account.calendars:
        if calendar.shown and calendar.google_id in copies:
            await _update_events(db, account.household_id, calendar, copies[calendar.google_id], zone)
    account.synced_at = utcnow()
    await db.commit()
    return True


async def sync_member(db: AsyncSession, caller: Caller) -> None:
    accounts = await repository.member_accounts(db, caller.household_id, caller.member_id)
    for account_id in [a.id for a in accounts if not a.needs_reconnect]:
        await sync_account(db, account_id, QUICK_SECONDS / len(accounts))
