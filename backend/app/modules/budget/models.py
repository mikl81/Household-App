"""Budget tables: categories, their monthly amounts, and transactions."""
import datetime as dt
import uuid

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin

INCOME = "Income"  # a fixed choice in the app, not a category row


class Category(IdMixin, HouseholdScoped, Base):
    """A budget category. Its colour in the app comes from its place in the list (sort_order)."""

    __tablename__ = "categories"
    name: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


Index("uq_categories_household_id_name", Category.household_id, func.lower(Category.name), unique=True)


class BudgetAmount(Base):
    """A category's monthly amount from from_month on, until a later row sets a new one.

    from_month is the first of a month; empty means "from the start".
    """

    __tablename__ = "budget_amounts"
    __table_args__ = (
        Index(
            "uq_budget_amounts_category_id_from_month", "category_id", "from_month",
            unique=True, postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("amount_cents >= 0", name="not_negative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("categories.id", ondelete="CASCADE"))
    from_month: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)


class Transaction(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """Money in (positive) or out (negative) on a day.

    Income has no category and is always positive. In a budget category a positive amount is a refund.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("is_income = (category_id IS NULL)", name="income_or_category"),
        CheckConstraint("NOT is_income OR amount_cents > 0", name="income_positive"),
        Index("ix_transactions_household_id_date", "household_id", "date"),
    )
    date: Mapped[dt.date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(255))
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    is_income: Mapped[bool] = mapped_column(Boolean, default=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    # Set when the row came from a statement picture (the uploads module's table).
    upload_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("uploads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "bank" once a bank reported it
