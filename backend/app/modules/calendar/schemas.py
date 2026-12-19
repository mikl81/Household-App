import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.recurrence import RRule

from .models import ItemKind


class EventIn(BaseModel):
    kind: ItemKind = ItemKind.event
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    location: str | None = None
    dtstart: datetime = Field(description="Timezone-aware; stored as UTC")
    duration_minutes: int = Field(default=60, ge=0)
    all_day: bool = False
    rrule: RRule | None = Field(default=None, examples=["FREQ=WEEKLY;BYDAY=TU"])
    remind_minutes_before: int | None = None
    attendee_ids: list[uuid.UUID] = []


class EventOut(BaseModel):
    """Full detail, for the pop-up when an item is clicked."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: ItemKind
    title: str
    description: str | None
    location: str | None
    dtstart: datetime
    duration_minutes: int
    all_day: bool
    rrule: str | None
    remind_minutes_before: int | None
    read_only: bool
    source_module: str | None
    source_id: str | None
    amount_cents: int | None


class Occurrence(BaseModel):
    """One item on one day of the month grid."""

    event_id: uuid.UUID
    kind: ItemKind
    title: str
    start: datetime  # household-local
    end: datetime
    all_day: bool
    read_only: bool
    amount_cents: int | None = None


class Day(BaseModel):
    day: date
    items: list[Occurrence]


class MonthView(BaseModel):
    month: date
    timezone: str
    days: list[Day]
