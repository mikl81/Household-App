import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field


class AccountOut(BaseModel):
    name: str
    mask: str | None = Field(description="The last digits of its number")
    type: str
    shared: bool = Field(description="Another connection already brings it in, so this one doesn't")


class ConnectionOut(BaseModel):
    id: uuid.UUID
    member_name: str
    mine: bool = Field(description="Only the person who connected it can reconnect or disconnect it")
    institution: str
    accounts: list[AccountOut]
    problem: Literal["sign_in", "ended", "key"] | None = Field(
        description="What stops it being read: sign_in = the bank wants the person again; ended = Plaid no longer has "
        "it; key = HH_SECRET_KEY changed"
    )
    synced_at: dt.datetime | None = Field(description="Empty until its first transactions have arrived")


class StatusOut(BaseModel):
    ready: bool = Field(description="Whether the Plaid settings are filled in on the server")
    app_url: str = Field(description="The address the app has to be open at to connect")
    sandbox: bool = Field(description="Plaid's fake banks only")
    connections: list[ConnectionOut]


class LinkIn(BaseModel):
    connection_id: uuid.UUID | None = Field(default=None, description="The bank to sign in to again; empty = a new one")


class LinkOut(BaseModel):
    link_token: str


class ConnectIn(BaseModel):
    public_token: str = Field(min_length=1, max_length=255)
    institution_id: str = Field(min_length=1, max_length=80)
    institution_name: str = Field(min_length=1, max_length=255)
    start: Literal["today", "month", "90days"] = "month"
