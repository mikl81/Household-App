import datetime as dt
import uuid
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .spreadsheets import MAX_CENTS, MAX_ROWS


def _first_of_month(v: dt.date | None) -> dt.date | None:
    return v.replace(day=1) if v else v


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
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
    # Sent when income is put back after deleting it: the paycheck it was for, and whether ticking that had added it.
    pay_for: uuid.UUID | None = None
    made_for_pay: bool = False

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
    source: str | None


class ImportBudgetRow(BaseModel):
    """A monthly amount a spreadsheet would change."""

    category: str
    is_new: bool
    from_month: dt.date
    amount_cents: int
    before_cents: int | None = Field(description="What the category gets that month now; empty = nothing yet")


class ImportTransactionRow(BaseModel):
    date: dt.date
    description: str
    amount_cents: int
    is_income: bool
    category: str | None = Field(description="One the household has or the file adds; empty = not known")
    written_category: str = Field(description="The category as it is in the file")
    already: bool = Field(description="A saved transaction looks the same")
    ticked_pay: str | None = Field(default=None, description="A ticked paycheck this could be, as its amount is close")
    saved_matches: int = Field(description="How many saved transactions look the same. Sent back when saving")


class ImportPreview(BaseModel):
    """What a spreadsheet would change. With any problems the file has to be fixed first."""

    budget: list[ImportBudgetRow]
    transactions: list[ImportTransactionRow]
    unchanged: int = Field(description="Budget rows that match what is saved")
    problems: list[str]
    ignored: list[str] = Field(description="Sheets without the template's headings")


class ImportBudgetIn(BaseModel):
    category: Name
    from_month: Annotated[dt.date, AfterValidator(_first_of_month)]
    amount_cents: int = Field(ge=0, le=MAX_CENTS)


class ImportTransactionIn(BaseModel):
    date: dt.date
    description: str = Field(min_length=1, max_length=255)
    amount_cents: int = Field(ge=-MAX_CENTS, le=MAX_CENTS)
    is_income: bool = False
    category: str | None = None
    # The amount and match count from the preview, to notice if the rows were saved in the meantime.
    read_cents: int
    saved_matches: int


class ImportIn(BaseModel):
    """The rows the person kept."""

    budget: list[ImportBudgetIn] = Field(default=[], max_length=MAX_ROWS)
    transactions: list[ImportTransactionIn] = Field(default=[], max_length=MAX_ROWS)
