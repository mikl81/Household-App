import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.core.recurrence import RRule

from .models import AccountKind, TransactionSource


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: AccountKind = AccountKind.checking
    opening_balance_cents: int = 0


class AccountOut(_ORM, AccountIn):
    id: uuid.UUID


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str | None = None
    is_income: bool = False
    rollover: bool = False


class CategoryOut(_ORM, CategoryIn):
    id: uuid.UUID


class TransactionIn(BaseModel):
    account_id: uuid.UUID
    category_id: uuid.UUID | None = None
    posted_on: date
    amount_cents: int = Field(description="Positive for income, negative for spending")
    description: str = Field(max_length=255)


class TransactionOut(_ORM, TransactionIn):
    id: uuid.UUID
    source: TransactionSource


class AllocationIn(BaseModel):
    category_id: uuid.UUID
    month: date
    amount_cents: int = Field(ge=0)


class AllocationOut(_ORM, AllocationIn):
    id: uuid.UUID
    carried_over_cents: int


class RecurringBillIn(BaseModel):
    name: str
    amount_cents: int = Field(gt=0)
    account_id: uuid.UUID
    category_id: uuid.UUID | None = None
    dtstart: date
    rrule: RRule = Field(examples=["FREQ=MONTHLY;BYMONTHDAY=1"])
    remind_days_before: int = 3
    autopost: bool = False


class RecurringBillOut(_ORM, RecurringBillIn):
    id: uuid.UUID


class CategorySpend(BaseModel):
    """One slice of the pie chart."""

    category_id: uuid.UUID | None
    name: str
    spent_cents: int
    budgeted_cents: int


class DailyTotal(BaseModel):
    """One heat-map cell / one calendar day's income and expense."""

    day: date
    income_cents: int
    expense_cents: int


class MonthSummary(BaseModel):
    month: date
    income_cents: int
    expense_cents: int
    by_category: list[CategorySpend]
    by_day: list[DailyTotal]
