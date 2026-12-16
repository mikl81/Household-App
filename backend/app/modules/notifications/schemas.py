import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .models import NotificationKind


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str | None
    link: str | None
    created_at: datetime
    read_at: datetime | None


class PushSubscriptionIn(BaseModel):
    endpoint: str
    keys: dict
