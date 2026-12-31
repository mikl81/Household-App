import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.budget.schemas import TransactionIn, TransactionOut


class AccountOut(BaseModel):
    id: str
    name: str
    mask: str | None = Field(description="The last digits of its number")
    type: str
    shared: bool = Field(description="Another connection already brings it in, so this one doesn't")
    same_as: str | None = Field(default=None, description="Which of the other connections' accounts it is, when shared")


class ConnectionOut(BaseModel):
    id: uuid.UUID
    member_name: str
    mine: bool = Field(description="Only the person who connected it can reconnect or disconnect it")
    institution_id: str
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


class AccountIn(BaseModel):
    account_id: str = Field(max_length=255)
    same_as: str | None = Field(description="The account it is, from another connection at this bank; empty = none of them")


class FilingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    category_id: uuid.UUID | None
    is_income: bool


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    date: dt.date
    description: str
    amount_cents: int


class BankRowOut(BaseModel):
    id: uuid.UUID
    date: dt.date
    description: str
    account: str
    amount_cents: int
    currency: str | None
    match: MatchOut | None = Field(default=None, description="A budget row it could be")
    suggestion: FilingOut | None = Field(default=None, description="What it is probably for")


class ReviewOut(BaseModel):
    connected: bool = Field(description="Whether anyone in the household has a bank connected")
    waiting: list[BankRowOut]
    pending: list[BankRowOut] = Field(description="Not final at the bank yet")
    aside: list[BankRowOut] = Field(description="Kept out of the budget, over the last 60 days")


class FileIn(BaseModel):
    action: Literal["add", "link", "aside", "restore"] = Field(
        description="add = give it a budget row; link = it is the row transaction_id; aside = keep it out; "
        "restore = back to waiting, undoing any of the others"
    )
    category_id: uuid.UUID | None = None
    is_income: bool = False
    transaction_id: uuid.UUID | None = None


class FiledOut(BaseModel):
    review: ReviewOut
    transaction: TransactionOut | None = Field(default=None, description="The budget row it added or changed")
    removed: uuid.UUID | None = Field(default=None, description="The budget row that undoing removed")


class RestoredIn(BaseModel):
    was: uuid.UUID = Field(description="The id the row had")
    transaction: TransactionIn
