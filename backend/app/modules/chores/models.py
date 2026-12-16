import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin, utcnow


class StrategyName(str, enum.Enum):
    backtracking = "backtracking"
    round_robin = "round_robin"
    least_recent = "least_recent"


class Chore(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "chores"
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    times_per_week: Mapped[int] = mapped_column(Integer, default=1)
    effort: Mapped[int] = mapped_column(Integer, default=1)  # weight for fairness
    # Constraints: {"eligible": [user_id...], "weekdays": [0..6], "rest_days": 1, "pair_with": chore_id}
    constraints: Mapped[dict] = mapped_column(JSONType, default=dict)
    strategy: Mapped[StrategyName] = mapped_column(
        Enum(StrategyName, name="rotation_strategy"), default=StrategyName.backtracking
    )


class Assignment(IdMixin, HouseholdScoped, Base):
    __tablename__ = "assignments"
    __table_args__ = (UniqueConstraint("chore_id", "due_on", "slot"),)
    chore_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("chores.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    due_on: Mapped[date] = mapped_column(Date, index=True)
    slot: Mapped[int] = mapped_column(Integer, default=0)  # nth time this chore that day
    period: Mapped[str] = mapped_column(String(16), index=True)  # e.g. "2026-W51"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Completion(IdMixin, HouseholdScoped, Base):
    __tablename__ = "completions"
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("assignments.id", ondelete="CASCADE"), unique=True
    )
    completed_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
