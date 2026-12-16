import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict

from .models import UploadStatus


class ParsedRow(BaseModel):
    posted_on: date
    amount_cents: int
    description: str


class UploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    filename: str
    status: UploadStatus
    rows: list[ParsedRow]
    error: str | None


class ConfirmIn(BaseModel):
    """The user's reviewed rows; they may have fixed or removed some."""

    rows: list[ParsedRow]
