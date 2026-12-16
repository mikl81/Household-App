import enum
import uuid
from datetime import date

from sqlalchemy import BigInteger, Boolean, Date, Enum, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin


class AccountKind(str, enum.Enum):
    checking = "checking"
    savings = "savings"
    credit = "credit"
    cash = "cash"


class TransactionSource(str, enum.Enum):
    manual = "manual"
    csv = "csv"
    statement_image = "statement_image"  # from the uploads module
    recurring = "recurring"
    allowance = "allowance"


class Account(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "accounts"
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[AccountKind] = mapped_column(Enum(AccountKind, name="account_kind"))
    opening_balance_cents: Mapped[int] = mapped_column(BigInteger, default=0)


class Category(IdMixin, HouseholdScoped, Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("household_id", "name"),)
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str | None] = mapped_column(String(9), nullable=True)
    is_income: Mapped[bool] = mapped_column(Boolean, default=False)
    rollover: Mapped[bool] = mapped_column(Boolean, default=False)  # carry unspent forward


class Transaction(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """Positive amount = money in, negative = money out."""

    __tablename__ = "transactions"
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    posted_on: Mapped[date] = mapped_column(Date, index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str] = mapped_column(String(255))
    source: Mapped[TransactionSource] = mapped_column(
        Enum(TransactionSource, name="transaction_source"), default=TransactionSource.manual
    )
    # Dedupe key for imports (hash of date+amount+description, or bank's own ID).
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)


class BudgetAllocation(IdMixin, HouseholdScoped, Base):
    """One row per category per month: the spreadsheet-style budget grid."""

    __tablename__ = "budget_allocations"
    __table_args__ = (UniqueConstraint("household_id", "category_id", "month"),)
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("categories.id", ondelete="CASCADE"))
    month: Mapped[date] = mapped_column(Date)  # first day of the month
    amount_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    carried_over_cents: Mapped[int] = mapped_column(BigInteger, default=0)


class RecurringBill(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """Recurrence uses an RFC 5545 RRULE, expanded with the same engine as the calendar."""

    __tablename__ = "recurring_bills"
    name: Mapped[str] = mapped_column(String(120))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("accounts.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    dtstart: Mapped[date] = mapped_column(Date)
    rrule: Mapped[str] = mapped_column(String(255))  # e.g. "FREQ=MONTHLY;BYMONTHDAY=1"
    remind_days_before: Mapped[int] = mapped_column(default=3)
    autopost: Mapped[bool] = mapped_column(Boolean, default=False)
