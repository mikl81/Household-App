import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin


class ItemKind(str, enum.Enum):
    event = "event"
    task = "task"
    errand = "errand"
    chore = "chore"  # derived from ChoreAssigned, read-only here
    bill = "bill"  # derived from BillScheduled, read-only here


class Event(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("household_id", "source_module", "source_id"),)
    kind: Mapped[ItemKind] = mapped_column(Enum(ItemKind, name="calendar_item_kind"), default=ItemKind.event)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dtstart: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)  # UTC
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    rrule: Mapped[str | None] = mapped_column(String(255), nullable=True)
    remind_minutes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Derived items point back at their origin, e.g. ("budget", bill_id).
    source_module: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)  # bills only

    @property
    def read_only(self) -> bool:
        return self.source_module is not None


class EventException(IdMixin, HouseholdScoped, Base):
    """A single occurrence that was moved or cancelled."""

    __tablename__ = "event_exceptions"
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), index=True)
    original_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    new_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EventAttendee(HouseholdScoped, Base):
    __tablename__ = "event_attendees"
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class CalendarFeed(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """Long-lived read-only token for the /calendar.ics subscription URL."""

    __tablename__ = "calendar_feeds"
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
