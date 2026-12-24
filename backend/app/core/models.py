"""Shared core tables: the household, its members, sign-in sessions and the outbox."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin, utcnow


class Household(IdMixin, TimestampMixin, Base):
    """One family. Its time zone decides what "today" is for overdue chores and bills."""

    __tablename__ = "households"
    name: Mapped[str] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), default="America/Los_Angeles")


class Member(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """A person in the household. They sign in with their email and password.

    Removing someone sets removed_at, so their name stays on past items.
    """

    __tablename__ = "members"
    name: Mapped[str] = mapped_column(String(120))
    # Lower case. Empty for someone who doesn't sign in, such as a young child. Accounts made before
    # emails were added are also empty: they sign in by name until the app has asked them for one.
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    # Empty until a password is set; such a member can't sign in yet.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None


# Names are unique per household, ignoring case, as the app checks.
Index("uq_members_household_id_name", Member.household_id, func.lower(Member.name), unique=True)
# An email belongs to one person on the whole server, whichever household they are in. Someone who
# was removed keeps theirs in case they come back, but it is free for others to use.
_current = text("removed_at IS NULL")
Index("uq_members_email", Member.email, unique=True, postgresql_where=_current, sqlite_where=_current)


class Session(Base):
    """Who is signed in on a device. The id is a hash of the cookie, never the cookie itself."""

    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True
    )
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboxEvent(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "outbox_events"
    type: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[dict] = mapped_column(JSONType)
    dispatched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class ProcessedEvent(Base):
    """Idempotency ledger: (event_id, handler) pairs that already ran."""

    __tablename__ = "processed_events"
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    handler: Mapped[str] = mapped_column(String(160), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
