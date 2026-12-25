import datetime as dt
import uuid

from pydantic import BaseModel


class CalendarOut(BaseModel):
    id: uuid.UUID
    name: str
    color: str | None
    shown: bool


class AccountOut(BaseModel):
    id: uuid.UUID
    member_id: uuid.UUID
    member_name: str
    # Whether it belongs to the person asking. Someone else's leaves out the address and the calendars they don't share.
    mine: bool
    email: str | None
    needs_reconnect: bool
    synced_at: dt.datetime | None
    calendars: list[CalendarOut]


class StatusOut(BaseModel):
    ready: bool
    """Whether the Google settings are filled in on the server."""
    app_url: str
    """The address the app has to be open at to connect, since Google sends people back there."""
    accounts: list[AccountOut]


class ConnectOut(BaseModel):
    url: str


class CalendarPatch(BaseModel):
    shown: bool


class EventOut(BaseModel):
    """One day of an event, so an event over three days comes as three. Only the first has its time."""

    id: str
    date: dt.date
    time: dt.time | None
    title: str
    where: str
    notes: str
    color: str | None
    url: str
    calendars: list[str]
