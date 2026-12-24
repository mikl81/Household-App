import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict

from app.modules.budget.schemas import TransactionIn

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


class AddIn(BaseModel):
    """The rows the person kept, each with the category they settled on (or income)."""

    rows: list[TransactionIn]
