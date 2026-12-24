import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import UploadStatus


class FoundRow(BaseModel):
    """A line read from a statement picture. category is the reader's guess at a category name."""

    date: dt.date
    description: str
    amount_cents: int
    category: str | None = None


class UploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    filename: str
    status: UploadStatus
    found: list[FoundRow]
    error: str | None
    created_at: dt.datetime
    picture_deleted_at: dt.datetime | None


class KeptRow(BaseModel):
    """A row the person kept, with the category they settled on (or income)."""

    date: dt.date
    description: str = Field(min_length=1, max_length=255)
    category_id: uuid.UUID | None = None
    is_income: bool = False
    amount_cents: int

    @model_validator(mode="after")
    def income_or_category(self):
        if self.is_income:
            self.category_id = None
            self.amount_cents = abs(self.amount_cents)
        elif self.category_id is None:
            raise ValueError("Pick a category, or mark it as income")
        return self


class AddIn(BaseModel):
    rows: list[KeptRow]
