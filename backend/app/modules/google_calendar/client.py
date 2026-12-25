"""The few Google calls the app makes: signing in, listing calendars, listing events."""
import datetime as dt
import logging
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"

# Read-only. Writing back will need calendar.events in place of the first, and each member's agreement again.
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
]
MAX_PAGES = 20

transport: httpx.AsyncBaseTransport | None = None  # tests put a stand-in for Google here


class GoogleError(Exception):
    """Google couldn't be reached or refused the call. Worth trying again later."""


class NotConnected(GoogleError):
    """The member took the app's access away, or it ran out."""


def redirect_uri() -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/google/callback"


def consent_url(state: str) -> str:
    return f"{AUTH_URL}?" + urlencode({
        "client_id": get_settings().google_client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",  # asks for a refresh token, so the worker can keep reading
        "prompt": "consent select_account",  # without consent, Google leaves the refresh token out the second time
        "state": state,
    })


async def _call(method: str, url: str, **kw) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(transport=transport, timeout=10) as http:
            res = await http.request(method, url, **kw)
    except httpx.HTTPError as exc:
        raise GoogleError(f"No answer from Google: {type(exc).__name__}") from exc
    try:
        data = res.json() if res.content else {}
    except ValueError:  # a web page, as some of its outages answer
        log.warning("Google answered %s with something other than JSON", res.status_code)
        raise GoogleError(f"Google answered {res.status_code}, not in JSON") from None
    if res.is_success:
        return data
    error = data.get("error") if isinstance(data, dict) else None
    if error == "invalid_grant":
        raise NotConnected("Google no longer accepts this connection")
    message = error.get("message") if isinstance(error, dict) else error
    log.warning("Google answered %s: %s", res.status_code, message)
    raise GoogleError(f"Google answered {res.status_code}")


async def _token(**form: str) -> dict[str, Any]:
    settings = get_settings()
    client = {"client_id": settings.google_client_id, "client_secret": settings.google_client_secret}
    return await _call("POST", TOKEN_URL, data={**client, **form})


async def exchange_code(code: str) -> dict[str, Any]:
    return await _token(grant_type="authorization_code", code=code, redirect_uri=redirect_uri())


async def access_token(refresh_token: str) -> str:
    return (await _token(grant_type="refresh_token", refresh_token=refresh_token))["access_token"]


async def revoke(refresh_token: str) -> None:
    await _call("POST", REVOKE_URL, data={"token": refresh_token})


async def _list(access: str, url: str, params: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page: dict[str, str] = {}
    for _ in range(MAX_PAGES):
        data = await _call("GET", url, params={**params, **page}, headers={"Authorization": f"Bearer {access}"})
        items += data.get("items", [])
        if "nextPageToken" not in data:
            return items
        page = {"pageToken": data["nextPageToken"]}
    # Part of a calendar would look like the rest had been deleted.
    raise GoogleError("Too many results")


async def list_calendars(access: str) -> list[dict[str, Any]]:
    """The calendars whose event details this account can read."""
    return await _list(access, f"{API}/users/me/calendarList", {"minAccessRole": "reader", "maxResults": "250"})


async def list_events(access: str, calendar_id: str, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    """Every event between two days (end not included), with repeating ones given date by date."""
    return await _list(access, f"{API}/calendars/{quote(calendar_id, safe='')}/events", {
        "singleEvents": "true",
        "timeMin": f"{start}T00:00:00Z",
        "timeMax": f"{end}T00:00:00Z",
        "maxResults": "2500",
    })


async def list_repeats(access: str, calendar_id: str, ids: set[str], start: dt.date, end: dt.date) -> dict[str, list[str]]:
    """The rules of these repeating events, by event id. The dates in list_events don't carry them."""
    rules: dict[str, list[str]] = {}
    # Google doesn't say whether the window covers a repeat that began before it, so look further back for any missing.
    for since in ({"timeMin": f"{start}T00:00:00Z"}, {}):
        if ids <= rules.keys():
            break
        found = await _list(access, f"{API}/calendars/{quote(calendar_id, safe='')}/events", {
            "singleEvents": "false",
            **since,
            "timeMax": f"{end}T00:00:00Z",
            "maxResults": "2500",
            "fields": "items(id,recurrence),nextPageToken",
        })
        rules |= {raw["id"]: raw["recurrence"] for raw in found if "recurrence" in raw}
    return rules
