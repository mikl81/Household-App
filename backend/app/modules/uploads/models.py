"""Statement pictures being read. The picture is deleted as soon as it has been read."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin


class UploadStatus(str, enum.Enum):
    reading = "reading"  # picture stored, waiting for the worker
    ready = "ready"  # rows found and picture deleted; waiting for someone to pick the rows to keep
    added = "added"  # kept rows sent to the budget
    failed = "failed"  # couldn't be read; picture deleted


class Upload(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "uploads"
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(80))
    # Where the picture is on disk while it is being read; empty once it is deleted.
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[UploadStatus] = mapped_column(Enum(UploadStatus, name="upload_status"), default=UploadStatus.reading)
    # The rows read from the picture, for review: [{date, description, amount_cents, category}]
    found: Mapped[list] = mapped_column(JSONType, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    picture_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
