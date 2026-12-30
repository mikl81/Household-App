"""Google tables: a member's connected account, its calendars, and what was imported from them."""
import datetime as dt
import uuid

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin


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
    """One calendar in a connected account. Only shown (ticked) ones are imported."""

    __tablename__ = "google_calendars"
    __table_args__ = (Index("uq_google_calendars_account_id_google_id", "account_id", "google_id", unique=True),)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("google_accounts.id", ondelete="CASCADE"))
    google_id: Mapped[str] = mapped_column(String(1024))
    name: Mapped[str] = mapped_column(String(255))
    color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    shown: Mapped[bool] = mapped_column(Boolean, default=False)


class GoogleImport(IdMixin, HouseholdScoped, Base):
    """Remembers which item a Google entry became, so importing again updates it and never adds it twice.

    A row outlives what it points at. Without an item, someone deleted it here and it must not come back.
    Without a calendar, nothing updates the item any more, until the same entry turns up in a calendar again.
    """

    __tablename__ = "google_imports"
    __table_args__ = (Index("uq_google_imports_household_id_key", "household_id", "key", unique=True),)
    # A hash of what identifies the entry in every guest's calendar, and the day of it this row is for.
    key: Mapped[str] = mapped_column(String(64))
    calendar_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("google_calendars.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Items belong to the calendar module; the FK is by table name only.
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # The repeating (or several days long) entry it is part of. Kept here too, for dates whose item was deleted.
    series_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    on_date: Mapped[dt.date] = mapped_column(Date)  # its day in Google
    # What the import last put in the item. Anything that differs now was changed by someone in the app.
    saved: Mapped[dict] = mapped_column(JSONType)
