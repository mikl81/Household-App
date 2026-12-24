import datetime as dt
import uuid
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def _first_of_month(v: dt.date | None) -> dt.date | None:
    return v.replace(day=1) if v else v


Month = Annotated[dt.date | None, AfterValidator(_first_of_month)]


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    # The new category's monthly amount, from this month on (empty = from the start).
    amount_cents: int = Field(default=0, ge=0)
    from_month: Month = None


class CategoryPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    sort_order: int | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    sort_order: int


class CategoryUsage(BaseModel):
    """How much is filed under a category, across every month."""

    transactions: int
    bills: int


class AmountIn(BaseModel):
    from_month: Month = Field(description="Any day in the month; empty = from the start")
    amount_cents: int = Field(ge=0)


class AmountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    category_id: uuid.UUID
    from_month: dt.date | None
    amount_cents: int


class TransactionIn(BaseModel):
    date: dt.date
    description: str = Field(min_length=1, max_length=255)
    category_id: uuid.UUID | None = None
    is_income: bool = False
    amount_cents: int

    @model_validator(mode="after")
    def income_or_category(self):
        if self.is_income:
            self.category_id = None
            self.amount_cents = abs(self.amount_cents)  # income is always positive, as in the app
        elif self.category_id is None:
            raise ValueError("Pick a category, or mark it as income")
        return self


class TransactionPatch(BaseModel):
    date: dt.date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=255)
    category_id: uuid.UUID | None = None
    is_income: bool | None = None
    amount_cents: int | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    date: dt.date
    description: str
    category_id: uuid.UUID | None
    is_income: bool
    amount_cents: int
    upload_id: uuid.UUID | None
