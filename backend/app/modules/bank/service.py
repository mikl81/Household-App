"""Bank rules: connecting and disconnecting, and reading new transactions."""
import asyncio
import datetime as dt
import logging
import uuid
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.deps import Caller
from app.core.models import Household
from app.core.security import decrypt, encrypt

from . import client, repository
from .models import BankConnection, BankState, BankTransaction
from .schemas import AccountOut, ConnectionOut, ConnectIn, StatusOut

log = logging.getLogger(__name__)

QUICK_SECONDS = 10  # while someone waits; the app gives up on a call after 15
SLOW_SECONDS = 120  # in the worker


def _bad(code: int, msg: str) -> HTTPException:
    return HTTPException(code, msg)


UNREACHABLE = "Plaid didn't answer as expected. Try again in a minute."


# --- connecting ---


def require_ready() -> None:
    if not get_settings().plaid_ready:
        raise _bad(status.HTTP_503_SERVICE_UNAVAILABLE, "Bank accounts aren't set up on this server yet")


async def mine(db: AsyncSession, caller: Caller, connection_id: uuid.UUID) -> BankConnection:
    for connection in await repository.member_connections(db, caller.household_id, caller.member_id):
        if connection.id == connection_id:
            return connection
    raise _bad(status.HTTP_404_NOT_FOUND, "Bank not found")


async def link_token(db: AsyncSession, caller: Caller, connection_id: uuid.UUID | None) -> str:
    require_ready()
    access = None
    if connection_id is not None:
        access = decrypt((await mine(db, caller, connection_id)).access_token)
        if access is None:
            raise _bad(
                status.HTTP_409_CONFLICT,
                "HH_SECRET_KEY changed on the server, so this bank's access can't be read. Disconnect it, then connect it again.",
            )
    try:
        return await client.create_link_token(caller.member_id, access)
    except client.PlaidError:
        raise _bad(status.HTTP_502_BAD_GATEWAY, UNREACHABLE) from None


async def _today(db: AsyncSession, household_id: uuid.UUID) -> dt.date:
    zone = await db.scalar(select(Household.timezone).where(Household.id == household_id))
    return dt.datetime.now(ZoneInfo(zone)).date()


async def connect(db: AsyncSession, caller: Caller, body: ConnectIn) -> None:
    """Keep the access Plaid's window ended with. The first transactions arrive with a later check."""
    require_ready()
    have = await repository.member_connections(db, caller.household_id, caller.member_id)
    if any(c.institution_id == body.institution_id for c in have):
        raise _bad(status.HTTP_409_CONFLICT, f"{body.institution_name} is already connected")
    today = await _today(db, caller.household_id)
    start = {
        "today": today, "month": today.replace(day=1), "90days": today - dt.timedelta(days=client.HISTORY_DAYS - 1),
    }[body.start]
    try:
        access, item_id = await client.exchange(body.public_token)
    except client.PlaidError:
        raise _bad(status.HTTP_502_BAD_GATEWAY, UNREACHABLE) from None
    db.add(BankConnection(
        household_id=caller.household_id, member_id=caller.member_id, institution_id=body.institution_id,
        institution_name=body.institution_name, item_id=item_id, access_token=encrypt(access), start_date=start,
        accounts=[],
    ))
    try:
        await db.commit()
    except Exception:
        # Without a row nobody could ever end this access.
        await db.rollback()
        await client.remove(access)
        raise


async def reconnected(db: AsyncSession, caller: Caller, connection_id: uuid.UUID) -> None:
    """After signing in to the bank again. The access and the place reached stay the same."""
    connection = await mine(db, caller, connection_id)
    connection.needs_reconnect = False
    await db.commit()
    await sync_connection(db, connection.id, QUICK_SECONDS)


async def disconnect(db: AsyncSession, connection: BankConnection) -> None:
    """End the access at Plaid, then forget the bank. Transactions already in the budget stay."""
    access = decrypt(connection.access_token)
    if access:
        try:
            await client.remove(access)
        except client.PlaidError as exc:
            if exc.code not in client.GONE:
                raise
    await db.delete(connection)
    await db.commit()


async def disconnect_mine(db: AsyncSession, caller: Caller, connection_id: uuid.UUID) -> None:
    try:
        await disconnect(db, await mine(db, caller, connection_id))
    except client.PlaidError:
        # Forgetting the bank now would leave Plaid's access running with no way to end it from here.
        raise _bad(
            status.HTTP_502_BAD_GATEWAY, "Plaid couldn't be told to stop, so the bank is still connected. Try again in a minute."
        ) from None


async def overview(db: AsyncSession, caller: Caller) -> StatusOut:
    settings = get_settings()
    return StatusOut(
        ready=settings.plaid_ready, app_url=settings.public_url, sandbox=settings.plaid_env == "sandbox",
        connections=[
            ConnectionOut(
                id=c.id, member_name=m.name, mine=m.id == caller.member_id, institution=c.institution_name,
                accounts=[AccountOut(**{k: a[k] for k in AccountOut.model_fields}) for a in c.accounts],
                needs_reconnect=c.needs_reconnect, synced_at=c.synced_at,
            )
            for c, m in await repository.list_connections(db, caller.household_id)
        ],
    )


# --- reading transactions ---


def merchant_key(raw: dict[str, Any]) -> str:
    name = raw.get("merchant_name") or raw["name"]
    return (raw.get("merchant_entity_id") or " ".join(name.split()).lower())[:255]


def _fields(raw: dict[str, Any]) -> dict[str, Any]:
    """Plaid's transaction in the app's terms."""
    return {
        "account_id": raw["account_id"],
        # The day it happened, when the bank says; otherwise the day it reached the account.
        "date": dt.date.fromisoformat(raw.get("authorized_date") or raw["date"]),
        "description": (raw.get("merchant_name") or raw["name"])[:255],
        "merchant_key": merchant_key(raw),
        # Plaid counts money out as positive. Through text, so 0.29 doesn't become 0.28999….
        "amount_cents": -round(Decimal(str(raw["amount"])) * 100),
        "currency": raw.get("iso_currency_code") or raw.get("unofficial_currency_code"),
        "category": (raw.get("personal_finance_category") or {}).get("detailed") or "",
    }


async def _accounts(db: AsyncSession, connection: BankConnection, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The connection's accounts, marking those an earlier connection already brings in.

    Two people can each connect the account they share, and Plaid gives it a different id each time.
    """

    def same(a: dict[str, Any]) -> tuple:
        return a["type"], a["mask"]

    taken = set()
    for other, _ in await repository.list_connections(db, connection.household_id):
        if other.id == connection.id:
            break
        if other.institution_id == connection.institution_id:
            taken |= {same(a) for a in other.accounts if a["mask"] and not a["shared"]}
    accounts = [
        {"id": a["account_id"], "name": a["name"], "mask": a.get("mask"), "type": str(a.get("type") or "")} for a in found
    ]
    return [{**a, "shared": same(a) in taken} for a in accounts]


async def apply(db: AsyncSession, connection: BankConnection, result: client.SyncResult) -> None:
    """Bring the stored transactions in step with what Plaid reported. The caller holds the lock and commits."""
    connection.accounts = await _accounts(db, connection, result.accounts) if result.accounts else connection.accounts
    shared = {a["id"] for a in connection.accounts if a["shared"]}
    changed = {t["transaction_id"]: t for t in [*result.added, *result.modified]}
    have = await repository.transactions_by_plaid_id(
        db, connection.household_id, connection.id, [*changed, *result.removed]
    )
    # Before the new ones: a pending transaction that posts is removed and added under another id.
    for plaid_id in result.removed:
        if (row := have.pop(plaid_id, None)) is not None:
            await db.delete(row)
    for plaid_id, raw in changed.items():
        fields, pending = _fields(raw), bool(raw.get("pending"))
        row = have.get(plaid_id)
        if row is None:
            if plaid_id in result.removed or fields["account_id"] in shared or fields["date"] < connection.start_date:
                continue
            row = BankTransaction(
                household_id=connection.household_id, connection_id=connection.id, plaid_id=plaid_id, state=BankState.pending
            )
            db.add(row)
        for k, v in fields.items():
            setattr(row, k, v)
        if row.state is BankState.pending and not pending:
            row.state = BankState.review


async def sync_connection(db: AsyncSession, connection_id: uuid.UUID, seconds: float = SLOW_SECONDS) -> bool:
    """Read what is new at one bank. If Plaid can't be reached, nothing changes."""
    connection = await db.get(BankConnection, connection_id, populate_existing=True)
    if connection is None:
        return False
    household_id, stored, cursor = connection.household_id, connection.access_token, connection.cursor
    await db.commit()  # don't hold a database connection while Plaid answers

    result, refused = None, False
    try:
        async with asyncio.timeout(seconds):
            access = decrypt(stored)
            if access is None:
                raise client.NeedsLogin("SECRET_KEY_CHANGED")
            result = await client.sync(access, cursor)
    except client.NeedsLogin:
        refused = True
    except (client.PlaidError, TimeoutError):
        return False
    if result is not None and not result.ready:
        return False  # too early: the cursor would be empty too

    # Locked, because the worker and someone in Settings may be checking at once.
    await db.scalar(select(Household.id).where(Household.id == household_id).with_for_update(key_share=True))
    connection = await db.get(BankConnection, connection_id, populate_existing=True, with_for_update=True)
    if connection is None or (connection.access_token, connection.cursor) != (stored, cursor):
        await db.commit()
        return False  # disconnected, or another check got here first
    if refused:
        connection.needs_reconnect = True
        await db.commit()
        return False
    await apply(db, connection, result)
    connection.cursor, connection.synced_at = result.cursor, utcnow()
    await db.commit()
    return True


async def sync_household(db: AsyncSession, household_id: uuid.UUID) -> None:
    ids = [c.id for c, _ in await repository.list_connections(db, household_id) if not c.needs_reconnect]
    for connection_id in ids:
        await sync_connection(db, connection_id, QUICK_SECONDS / len(ids))
