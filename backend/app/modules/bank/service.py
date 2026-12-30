"""Bank rules: connecting and disconnecting, reading new transactions, and filing them on request."""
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
from app.core.models import Household, Member
from app.core.security import decrypt, encrypt
from app.modules.budget import service as budget
from app.modules.budget.models import Transaction
from app.modules.budget.schemas import TransactionOut

from . import client, filing, repository
from .models import BankConnection, BankState, BankTransaction
from .schemas import (
    AccountIn, AccountOut, BankRowOut, ConnectionOut, ConnectIn, FiledOut, FileIn, FilingOut, MatchOut, RestoredIn, ReviewOut,
    StatusOut,
)

log = logging.getLogger(__name__)

QUICK_SECONDS = 10  # while someone waits; the app gives up on a call after 15
SLOW_SECONDS = 120  # in the worker
ASIDE_DAYS = 60  # how far back the ones set aside are shown
UNDO_TIME = dt.timedelta(minutes=5)  # how long someone who was removed keeps their banks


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
    """Keep the access Plaid's window ended with. The first transactions arrive with a later check.

    The same bank twice is allowed: Plaid has already made the connection, and only its token can end it again.
    """
    require_ready()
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
    connection.problem = None
    await db.commit()
    await sync_connection(db, connection.id, QUICK_SECONDS)


async def disconnect(db: AsyncSession, connection: BankConnection) -> None:
    """End the access at Plaid, then forget the bank. Transactions already in the budget stay."""
    access = decrypt(connection.access_token)
    if access is None:
        log.warning("HH_SECRET_KEY changed, so Plaid wasn't told to end item %s. End it at my.plaid.com", connection.item_id)
    else:
        try:
            await client.remove(access)
        except client.Ended:
            if client.out_of_reach(access):
                raise
    await db.delete(connection)
    await db.commit()


async def disconnect_mine(db: AsyncSession, caller: Caller, connection_id: uuid.UUID) -> None:
    try:
        await disconnect(db, await mine(db, caller, connection_id))
    except client.Ended:
        raise _bad(
            status.HTTP_409_CONFLICT,
            "This is a real bank, and the server is in test mode. Set HH_PLAID_ENV back to production to disconnect it.",
        ) from None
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
                id=c.id, member_name=m.name, mine=m.id == caller.member_id, institution_id=c.institution_id, institution=c.institution_name,
                accounts=[AccountOut(**{k: a.get(k) for k in AccountOut.model_fields}) for a in c.accounts],
                problem=c.problem, synced_at=c.synced_at,
            )
            for c, m in await repository.list_connections(db, caller.household_id)
        ],
    )


# --- reading transactions ---


def merchant_key(raw: dict[str, Any]) -> str:
    name = raw.get("merchant_name") or raw["name"] or ""
    return (raw.get("merchant_entity_id") or " ".join(name.split()).lower())[:255]


def _fields(raw: dict[str, Any]) -> dict[str, Any]:
    """Plaid's transaction in the app's terms."""
    return {
        "account_id": raw["account_id"],
        # The day it happened, when the bank says; otherwise the day it reached the account.
        "date": dt.date.fromisoformat(raw.get("authorized_date") or raw["date"]),
        "description": (raw.get("merchant_name") or raw["name"] or "Bank transaction")[:255],
        "merchant_key": merchant_key(raw),
        # Plaid counts money out as positive. Through text, so 0.29 doesn't become 0.28999….
        "amount_cents": -round(Decimal(str(raw["amount"])) * 100),
        "currency": raw.get("iso_currency_code") or raw.get("unofficial_currency_code"),
        "category": (raw.get("personal_finance_category") or {}).get("detailed") or "",
    }


async def _accounts(db: AsyncSession, connection: BankConnection, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The connection's accounts, marking those another connection already brings in.

    Two people can each connect the account they share, and Plaid gives it a different id each time. Whichever
    was read first keeps it. The name counts too, because some banks' last digits only say which kind it is.
    """

    def same(a: dict[str, Any]) -> tuple:
        return a["type"], a["subtype"], a["mask"], a["name"].strip().lower()

    others = [a for other in await repository.same_bank(db, connection) for a in other.accounts if not a["shared"]]
    # One that a person called an account of its own isn't this one under the same name.
    alike = {same(a): a["id"] for a in others if a["mask"] and not a.get("chosen")}
    before = {a["id"]: a for a in connection.accounts}
    accounts = []
    for raw in found:
        a = {
            "id": raw["account_id"], "name": raw["name"], "mask": raw.get("mask"),
            "type": str(raw.get("type") or ""), "subtype": str(raw.get("subtype") or ""),
        }
        old = before.get(a["id"], {})
        # What a person said holds, unless the account they pointed at is gone. Then nobody else brings it in.
        chosen = bool(old.get("chosen")) and (not old["shared"] or old["same_as"] in {o["id"] for o in others})
        same_as = old["same_as"] if chosen else alike.get(same(a))
        accounts.append({**a, "shared": same_as is not None, "same_as": same_as, "chosen": chosen})
    return accounts


async def _lock(db: AsyncSession, household_id: uuid.UUID) -> None:
    """One at a time in a household, until the commit. Ticking a paycheck and importing a file take the same lock."""
    await db.scalar(select(Household.id).where(Household.id == household_id).with_for_update(key_share=True))


async def set_account(db: AsyncSession, caller: Caller, connection_id: uuid.UUID, body: AccountIn) -> None:
    """Correct whether an account is one that another connection brings in already."""
    await _lock(db, caller.household_id)
    connection = await mine(db, caller, connection_id)
    await db.refresh(connection, with_for_update=True)
    if body.account_id not in {a["id"] for a in connection.accounts}:
        raise _bad(status.HTTP_404_NOT_FOUND, "Account not found")
    if body.same_as is not None:
        starts = {a["id"]: o.start_date for o in await repository.same_bank(db, connection) for a in o.accounts if not a["shared"]}
        if body.same_as not in starts:
            raise _bad(422, "That account isn't brought in by another connection. Look at the list again")
    was = next(a for a in connection.accounts if a["id"] == body.account_id)
    said = {"shared": body.same_as is not None, "same_as": body.same_as, "chosen": True}
    connection.accounts = [{**a, **said} if a is was else a for a in connection.accounts]
    if body.same_as is not None:
        for row in await repository.account_transactions(db, connection, body.account_id):
            if row.date >= starts[body.same_as]:  # the other one never reads what came before it started
                await filing.withdraw(db, row)
    elif was["shared"]:
        connection.cursor = None  # it was left out so far, so the next check reads everything again
    await db.commit()


async def apply(db: AsyncSession, connection: BankConnection, result: client.SyncResult) -> None:
    """Bring the stored transactions in step with what Plaid reported. The caller holds the lock and commits."""
    was_shared = {a["id"] for a in connection.accounts if a["shared"]}
    connection.accounts = await _accounts(db, connection, result.accounts) if result.accounts else connection.accounts
    # Shared accounts, and from which day the other connection brings them in.
    starts = {a["id"]: o.start_date for o in await repository.same_bank(db, connection) for a in o.accounts}
    shared = {a["id"]: starts.get(a["same_as"], dt.date.min) for a in connection.accounts if a["shared"]}
    everything = connection.cursor is None
    # An account this one now brings in was left out so far, so the next check reads everything again.
    connection.cursor = None if was_shared - shared.keys() else result.cursor
    changed = {t["transaction_id"]: t for t in [*result.added, *result.modified]}
    have = await repository.transactions_by_plaid_id(
        db, connection.household_id, connection.id, [*changed, *result.removed]
    )
    # Before the new ones: a pending transaction that posts is removed and added under another id.
    for plaid_id in result.removed:
        if (row := have.pop(plaid_id, None)) is not None:
            await filing.withdraw(db, row)
    if everything and changed:
        # Read from the start, Plaid lists only what is there now. What it withdrew before that isn't mentioned.
        oldest = min(_fields(t)["date"] for t in changed.values())
        for row in await repository.connection_transactions(db, connection):
            if row.plaid_id not in changed and row.date >= oldest:
                await filing.withdraw(db, row)
    posted = []
    for plaid_id, raw in changed.items():
        fields, pending = _fields(raw), bool(raw.get("pending"))
        row = have.get(plaid_id)
        if row is None:
            if plaid_id in result.removed or fields["date"] < connection.start_date or (
                fields["account_id"] in shared and fields["date"] >= shared[fields["account_id"]]
            ):
                continue
            row = BankTransaction(
                household_id=connection.household_id, connection_id=connection.id, plaid_id=plaid_id, state=BankState.pending
            )
            db.add(row)
        for k, v in fields.items():
            setattr(row, k, v)
        if row.state is BankState.pending and not pending:
            row.state = BankState.review
            posted.append(row)
        elif row.state is BankState.added:
            await filing.correct(db, row)
    await db.flush()
    await filing.file_new(db, connection.household_id, posted)


async def sync_connection(db: AsyncSession, connection_id: uuid.UUID, seconds: float = SLOW_SECONDS) -> bool:
    """Read what is new at one bank. If Plaid can't be reached, nothing changes."""
    connection = await db.get(BankConnection, connection_id, populate_existing=True)
    if connection is None:
        return False
    household_id, stored, cursor = connection.household_id, connection.access_token, connection.cursor
    await db.commit()  # don't hold a database connection while Plaid answers

    result, problem = None, None
    try:
        async with asyncio.timeout(seconds):
            access = decrypt(stored)
            if access is None:
                problem = "key"
            else:
                result = await client.sync(access, cursor)
    except client.NeedsLogin:
        problem = "sign_in"
    except client.Ended:
        problem = "ended"
    except (client.PlaidError, TimeoutError):
        return False
    if result is not None and not result.ready:
        return False  # too early: the cursor would be empty too

    # Locked, because the worker and someone in Settings may be checking at once.
    await _lock(db, household_id)
    connection = await db.get(BankConnection, connection_id, populate_existing=True, with_for_update=True)
    if connection is None or (connection.access_token, connection.cursor) != (stored, cursor):
        await db.commit()
        return False  # disconnected, or another check got here first
    connection.problem = problem
    if problem:
        await db.commit()
        return False
    await apply(db, connection, result)
    connection.synced_at = utcnow()
    await db.commit()
    return True


async def sync_household(db: AsyncSession, household_id: uuid.UUID) -> None:
    ids = [c.id for c, _ in await repository.list_connections(db, household_id)]
    for connection_id in ids:
        await sync_connection(db, connection_id, QUICK_SECONDS / len(ids))


async def disconnect_removed(db: AsyncSession) -> None:
    """End the banks of people who left their household. What is in the budget stays.

    Not at once, because removing someone can be undone. If Plaid can't be told, the next round tries again.
    """
    q = select(BankConnection).join(Member, Member.id == BankConnection.member_id)
    for connection in list(await db.scalars(q.where(Member.removed_at < utcnow() - UNDO_TIME))):
        try:
            await disconnect(db, connection)
        except client.PlaidError as exc:
            log.warning("Plaid couldn't be told to end item %s: %s", connection.item_id, exc.code)


# --- filing ---


async def review(db: AsyncSession, household_id: uuid.UUID) -> ReviewOut:
    """What isn't in the budget. Matches are worked out each time, because the budget changes under them."""
    connections = [c for c, _ in await repository.list_connections(db, household_id)]
    names = {a["id"]: a["name"] + (f" ··{a['mask']}" if a["mask"] else "") for c in connections for a in c.accounts}
    shown = {c.id for c in connections}
    rows = [r for r in await repository.transactions_in(
        db, household_id, BankState.review, BankState.pending, BankState.aside
    ) if r.connection_id in shown]
    waiting = [r for r in rows if r.state is BankState.review]
    could_be = await filing.matches(db, household_id, waiting)
    probably = await filing.suggestions(db, household_id, waiting)
    since = await _today(db, household_id) - dt.timedelta(days=ASIDE_DAYS)

    def out(r: BankTransaction) -> BankRowOut:
        match, suggestion = could_be.get(r.id), probably.get(r.id)
        return BankRowOut(
            id=r.id, date=r.date, description=r.description, account=names.get(r.account_id, ""),
            amount_cents=r.amount_cents, currency=r.currency,
            match=MatchOut.model_validate(match) if match else None,
            suggestion=FilingOut.model_validate(suggestion) if suggestion else None,
        )

    return ReviewOut(
        connected=bool(connections),
        waiting=[out(r) for r in waiting],
        pending=[out(r) for r in rows if r.state is BankState.pending],
        aside=[out(r) for r in rows if r.state is BankState.aside and r.date >= since],
    )


async def restore_row(db: AsyncSession, caller: Caller, body: RestoredIn) -> Transaction:
    """Put back a budget row that was deleted, still tied to its bank transaction."""
    await _lock(db, caller.household_id)
    [tx] = await budget.add_transactions(db, caller.household_id, [body.transaction], caller.member_id)
    tx.source = "bank"
    for row in await repository.deleted_rows(db, caller.household_id):
        if row.saved and row.saved.get("row") == str(body.was):
            row.transaction_id, row.saved = tx.id, {**row.saved, "row": str(tx.id)}
    await db.commit()
    return tx


async def file(db: AsyncSession, caller: Caller, row_id: uuid.UUID, body: FileIn) -> FiledOut:
    """What someone decided about one bank transaction."""
    # Locked, because the worker or another person may be filing it too.
    await _lock(db, caller.household_id)
    row = await db.scalar(select(BankTransaction).where(
        BankTransaction.household_id == caller.household_id, BankTransaction.id == row_id
    ))
    if row is None:
        raise _bad(status.HTTP_404_NOT_FOUND, "Bank transaction not found")
    expected = {BankState.added, BankState.aside} if body.action == "restore" else {BankState.review}
    if row.state not in expected:
        raise _bad(status.HTTP_409_CONFLICT, f"{row.description} was already dealt with. The list is up to date now.")

    tx, removed = None, None
    if body.action == "aside":
        row.state = BankState.aside
    elif body.action == "restore":
        tx, removed = await filing.undo(db, row)
    elif body.action == "link":
        tx = await filing.match(db, row, body.transaction_id) if body.transaction_id else None
        if tx is None:
            raise _bad(status.HTTP_409_CONFLICT, "The transaction in the Budget changed, so it may not be the same one. Look at it again.")
        await filing.link(db, row, tx)
    else:
        if row.currency != filing.CURRENCY:
            raise _bad(422, "The Budget only counts US dollars. Set this one aside, and add it by hand in dollars")
        if body.is_income and row.amount_cents <= 0:
            raise _bad(422, "Money that went out can't be income. Pick a category")
        if not body.is_income and body.category_id is None:
            raise _bad(422, "Pick a category first")
        tx = await filing.add(db, row, filing.Filing(None if body.is_income else body.category_id, body.is_income), caller.member_id)
    await db.commit()
    return FiledOut(
        review=await review(db, caller.household_id), transaction=TransactionOut.model_validate(tx) if tx else None, removed=removed,
    )
