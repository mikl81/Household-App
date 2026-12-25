"""Google rules: connecting an account, choosing calendars, and running the import (importing.py)."""
import asyncio
import datetime as dt
import secrets
import time
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.deps import Caller
from app.core.models import Household, Member, Session
from app.core.security import decrypt, encrypt, sign

from . import client, importing, repository
from .models import GoogleAccount, GoogleCalendar, GoogleImport
from .schemas import AccountOut, CalendarOut, StatusOut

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


async def disconnect(db: AsyncSession, account: GoogleAccount, remove: bool = False) -> None:
    """Forget the account and give up the access at Google. Imported items stay unless remove is set."""
    if remove:
        for calendar in account.calendars:
            await importing.remove_items(db, calendar.id)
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
    counts = await repository.import_counts(db, caller.household_id)
    for account, member in await repository.list_accounts(db, caller.household_id):
        mine = member.id == caller.member_id
        accounts.append(AccountOut(
            id=account.id, member_id=member.id, member_name=member.name, mine=mine,
            email=account.email if mine else None,
            needs_reconnect=account.needs_reconnect, synced_at=account.synced_at,
            calendars=[
                CalendarOut(id=c.id, name=_name(c, member.name), color=c.color, shown=c.shown, imported=counts.get(c.id, {}))
                for c in sorted(account.calendars, key=lambda c: (not c.is_primary, c.name.lower()))
                if mine or c.shown
            ],
        ))
    return StatusOut(ready=settings.google_ready, app_url=settings.public_url, accounts=accounts)


async def show(db: AsyncSession, caller: Caller, calendar_id: uuid.UUID, shown: bool, remove: bool = False) -> None:
    """Start or stop importing a calendar. What it already brought in stays unless remove is set."""
    calendar = await repository.member_calendar(db, caller.household_id, caller.member_id, calendar_id)
    if calendar is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Calendar not found")
    calendar.shown = shown
    if not shown:
        if remove:
            await importing.remove_items(db, calendar.id)
        # The rest is the household's own from here on.
        await db.execute(update(GoogleImport).where(GoogleImport.calendar_id == calendar.id).values(calendar_id=None))
    account_id = calendar.account_id
    await db.commit()
    if shown:
        await sync_account(db, account_id, QUICK_SECONDS)


# --- importing ---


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


async def sync_account(db: AsyncSession, account_id: uuid.UUID, seconds: float = SLOW_SECONDS) -> bool:
    """Import the ticked calendars. If Google can't be reached, nothing changes."""
    account = await db.get(GoogleAccount, account_id, populate_existing=True)
    if account is None:
        return False
    household = await db.get(Household, account.household_id)
    zone = ZoneInfo(household.timezone)
    start, end = importing.window(dt.datetime.now(zone).date())
    stored = account.refresh_token
    shown = {c.google_id for c in account.calendars if c.shown}
    await db.commit()  # don't hold a database connection while Google answers

    calendars: list[dict[str, Any]] = []
    copies: dict[str, list[dict[str, Any]]] = {}
    rules: dict[str, dict[str, list[str]]] = {}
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
                    repeating = {e["recurringEventId"] for e in copies[raw["id"]] if "recurringEventId" in e}
                    rules[raw["id"]] = await client.list_repeats(access, raw["id"], repeating, start, end)
    except client.NotConnected:
        refused = True
    except (client.GoogleError, TimeoutError):
        return False

    # Locked, because the worker and someone in Settings may be importing at once, and two members'
    # calendars can hold the same entry.
    await db.scalar(select(Household.id).where(Household.id == household.id).with_for_update(key_share=True))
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
    owner = await db.get(Member, account.member_id)
    try:
        for calendar in account.calendars:
            if calendar.shown and calendar.google_id in copies:
                found = copies[calendar.google_id]
                await importing.import_calendar(db, calendar, owner, found, rules.get(calendar.google_id, {}), zone)
        account.synced_at = utcnow()
        await db.commit()
    except StaleDataError:  # someone deleted an item halfway through
        await db.rollback()
        return False
    return True


async def sync_member(db: AsyncSession, caller: Caller) -> None:
    accounts = await repository.member_accounts(db, caller.household_id, caller.member_id)
    for account_id in [a.id for a in accounts if not a.needs_reconnect]:
        await sync_account(db, account_id, QUICK_SECONDS / len(accounts))
