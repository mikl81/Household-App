import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import StrategyName


class ChoreIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    times_per_week: int = Field(default=1, ge=1, le=14)
    effort: int = Field(default=1, ge=1, le=10)
    constraints: dict = Field(default_factory=dict, examples=[{"weekdays": [0, 3], "rest_days": 1}])
    strategy: StrategyName = StrategyName.backtracking


class ChoreOut(ChoreIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    chore_id: uuid.UUID
    user_id: uuid.UUID
    due_on: date
    period: str
    completed_at: datetime | None = None


class CompleteIn(BaseModel):
    note: str | None = None
