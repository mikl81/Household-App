"""The few Plaid calls the app makes. Only transactions are asked for, and only read.

Tokens and Plaid's answers are never logged: only its error code and request id are.
"""
import asyncio
import logging
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

HISTORY_DAYS = 90
MAX_RESTARTS = 3
SECONDS = 10  # while someone waits: the app gives up on a call after 15, and has to hear what came of it
PAGE_SECONDS = 30  # for a page of transactions; whoever asked for them sets the limit on the whole

transport: httpx.AsyncBaseTransport | None = None  # tests put a stand-in for Plaid here


class PlaidError(Exception):
    """Plaid couldn't be reached or refused the call."""

    def __init__(self, code: str):
        super().__init__(f"Plaid answered {code}")
        self.code = code


class NeedsLogin(PlaidError):
    """The bank wants the person to sign in again."""


class SyncMoved(PlaidError):
    """The data changed between two pages, so reading has to start over."""


class Ended(PlaidError):
    """The connection no longer exists at Plaid, and signing in again can't bring it back."""


ERRORS = {
    "ITEM_LOGIN_REQUIRED": NeedsLogin, "ACCESS_NOT_GRANTED": NeedsLogin, "ITEM_LOCKED": NeedsLogin,
    "USER_SETUP_REQUIRED": NeedsLogin, "NO_ACCOUNTS": NeedsLogin,
    "ITEM_NOT_FOUND": Ended, "INVALID_ACCESS_TOKEN": Ended,
    "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION": SyncMoved,
}


@dataclass
class SyncResult:
    added: list[dict[str, Any]]
    modified: list[dict[str, Any]]
    removed: list[str]
    accounts: list[dict[str, Any]]
    cursor: str
    ready: bool  # False while Plaid is still fetching a new connection's first transactions


async def _call(path: str, seconds: float | None = None, **body: Any) -> dict[str, Any]:
    settings = get_settings()
    headers = {"PLAID-CLIENT-ID": settings.plaid_client_id, "PLAID-SECRET": settings.plaid_secret}
    try:
        async with asyncio.timeout(seconds or SECONDS), httpx.AsyncClient(transport=transport, timeout=None) as http:
            res = await http.post(f"https://{settings.plaid_env}.plaid.com{path}", json=body, headers=headers)
    except (httpx.HTTPError, TimeoutError) as exc:
        raise PlaidError(type(exc).__name__) from None
    try:
        data = res.json()
    except ValueError:
        data = {}
    if res.is_success:
        return data
    code = data.get("error_code") or f"HTTP_{res.status_code}"
    log.warning("Plaid refused %s: %s (request %s)", path, code, data.get("request_id"))
    raise ERRORS.get(code, PlaidError)(code)


async def create_link_token(member_id: uuid.UUID, access_token: str | None = None) -> str:
    """Opens Plaid's window for a new bank, or for one that needs signing in to again."""
    # An existing connection keeps its products, and naming them again is refused.
    what = {"access_token": access_token} if access_token else {
        "products": ["transactions"], "transactions": {"days_requested": HISTORY_DAYS},
    }
    data = await _call(
        "/link/token/create", client_name="Household app", language="en", country_codes=["US"],
        user={"client_user_id": str(member_id)}, redirect_uri=f"{get_settings().public_url.rstrip('/')}/", **what,
    )
    return data["link_token"]


async def exchange(public_token: str) -> tuple[str, str]:
    """The lasting access token, and Plaid's id for the connection."""
    data = await _call("/item/public_token/exchange", public_token=public_token)
    return data["access_token"], data["item_id"]


def out_of_reach(access_token: str) -> bool:
    """A real bank while the server is in test mode. Plaid says such a token is invalid, though it still works."""
    return access_token.startswith("access-production-") and get_settings().plaid_env != "production"


async def remove(access_token: str) -> None:
    await _call("/item/remove", access_token=access_token)


async def sync(access_token: str, cursor: str | None) -> SyncResult:
    """Every change since cursor, or everything there is without one."""
    for restart in range(MAX_RESTARTS + 1):
        try:
            return await _read(access_token, cursor)
        except SyncMoved:
            if restart == MAX_RESTARTS:
                raise
    raise AssertionError("unreachable")


async def _read(access_token: str, cursor: str | None) -> SyncResult:
    out = SyncResult([], [], [], [], cursor or "", True)
    more = True
    while more:
        at = {"cursor": out.cursor} if out.cursor else {}
        data = await _call(
            "/transactions/sync", PAGE_SECONDS, access_token=access_token, count=500,
            options={"personal_finance_category_version": "v2"}, **at,
        )
        out.added += data["added"]
        out.modified += data["modified"]
        out.removed += [t["transaction_id"] for t in data["removed"]]
        out.accounts = data.get("accounts") or out.accounts
        out.cursor = data["next_cursor"]
        out.ready = data.get("transactions_update_status") != "NOT_READY"
        more = data["has_more"]
    return out
