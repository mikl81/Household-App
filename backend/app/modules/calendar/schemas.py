import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import ChorePicture, ItemType


class PersonIn(BaseModel):
    """Someone in an item's Who: a member by id, or any name (a member's name is matched to them)."""

    member_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def one_of(self):
        if self.member_id is None and not (self.name and self.name.strip()):
            raise ValueError("Give a member_id or a name")
        return self


class PersonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    member_id: uuid.UUID | None
    name: str


class Repeat(BaseModel):
    every: Literal["weekly", "biweekly", "monthly"]
    until: dt.date


class Received(BaseModel):
    """How ticking income should reach the budget. Without it, the amount expected is what arrived."""

    amount_cents: int | None = Field(default=None, gt=0)
    # The day it arrived. Empty means the day it was expected, or today if it came early or more than a few days late.
    date: dt.date | None = None
    # The income in the budget that is this pay, when someone picked it out.
    transaction_id: uuid.UUID | None = None
    # It isn't the one with nearly the same amount, so add it.
    separate: bool = False


class ItemFields(BaseModel):
    time: dt.time | None = None
    title: str = Field(min_length=1, max_length=200)
    where: str = Field(default="", max_length=255)
    notes: str = ""
    color: str | None = Field(default=None, max_length=40)
    done: bool = False
    everyone: bool = False
    picture: ChorePicture | None = None
    amount_cents: int | None = None
    category_id: uuid.UUID | None = None
    people: list[PersonIn] = []


class ItemIn(ItemFields):
    type: ItemType
    date: dt.date
    repeat: Repeat | None = None
    # Sent when an item is put back after deleting it.
    source: Literal["google"] | None = None
    series_id: uuid.UUID | None = None
    repeats: str | None = Field(default=None, max_length=120)
    transaction_id: uuid.UUID | None = None
    made_transaction: bool = False


class ItemPatch(BaseModel):
    """Only the fields sent change. `people` replaces the whole list."""

    type: ItemType | None = None
    date: dt.date | None = None
    time: dt.time | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    where: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    color: str | None = Field(default=None, max_length=40)
    done: bool | None = None
    everyone: bool | None = None
    picture: ChorePicture | None = None
    amount_cents: int | None = None
    category_id: uuid.UUID | None = None
    people: list[PersonIn] | None = None
    received: Received | None = Field(default=None, description="Sent with done, for income")


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    type: ItemType
    date: dt.date
    time: dt.time | None
    title: str
    where: str
    notes: str
    color: str | None
    done: bool
    everyone: bool
    series_id: uuid.UUID | None
    repeats: str | None
    picture: ChorePicture | None
    amount_cents: int | None
    category_id: uuid.UUID | None
    source: str | None
    transaction_id: uuid.UUID | None
    made_transaction: bool
    people: list[PersonOut]
