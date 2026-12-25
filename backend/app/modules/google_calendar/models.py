"""Google tables: a member's connected account, its calendars, and a copy of the shown events."""
import datetime as dt
import uuid

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, String, Text, Time, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin


class GoogleAccount(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """A Google account one member connected. Their app sign-in is separate and may use another address."""

    __tablename__ = "google_accounts"
    __table_args__ = (Index("uq_google_accounts_member_id_email", "member_id", "email", unique=True),)
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    # Encrypted with HH_SECRET_KEY. Short-lived access tokens are never stored.
    refresh_token: Mapped[str] = mapped_column(Text)
    # Google no longer accepts the token: the member has to connect again.
    needs_reconnect: Mapped[bool] = mapped_column(Boolean, default=False)
    synced_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    calendars: Mapped[list["GoogleCalendar"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin", order_by="GoogleCalendar.name"
    )


class GoogleCalendar(IdMixin, Base):
    """One calendar in a connected account. Only shown ones have their events copied."""

    __tablename__ = "google_calendars"
    __table_args__ = (Index("uq_google_calendars_account_id_google_id", "account_id", "google_id", unique=True),)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("google_accounts.id", ondelete="CASCADE"))
    google_id: Mapped[str] = mapped_column(String(1024))
    name: Mapped[str] = mapped_column(String(255))
    color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    shown: Mapped[bool] = mapped_column(Boolean, default=False)


class GoogleEvent(IdMixin, HouseholdScoped, Base):
    """A copy of one event, or of one date of a repeating event. Days and times are in the household's time zone."""

    __tablename__ = "google_events"
    __table_args__ = (
        Index("uq_google_events_calendar_id_google_id", "calendar_id", "google_id", unique=True),
        Index("ix_google_events_household_id_starts_on", "household_id", "starts_on"),
    )
    calendar_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("google_calendars.id", ondelete="CASCADE"))
    google_id: Mapped[str] = mapped_column(String(1024))
    # The same for every guest's copy of an event, so one event in two people's calendars shows once.
    ical_uid: Mapped[str] = mapped_column(String(1024))
    starts_on: Mapped[dt.date] = mapped_column(Date)
    ends_on: Mapped[dt.date] = mapped_column(Date)  # last day it covers, inclusive
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)  # empty = all day
    end_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    where: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
