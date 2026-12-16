import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin


class UploadStatus(str, enum.Enum):
    pending = "pending"  # stored, waiting for the worker
    parsed = "parsed"  # rows extracted, waiting for the user to review
    confirmed = "confirmed"  # StatementParsed published
    failed = "failed"


class StatementUpload(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "statement_uploads"
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Plain UUID, no FK: accounts belong to the budget module.
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(80))
    storage_path: Mapped[str] = mapped_column(String(500))
    status: Mapped[UploadStatus] = mapped_column(Enum(UploadStatus, name="upload_status"), default=UploadStatus.pending)
    rows: Mapped[list] = mapped_column(JSONType, default=list)  # [{posted_on, amount_cents, description}]
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
