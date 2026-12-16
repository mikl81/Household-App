"""Pydantic schemas for the shared core API."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.models import Role


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: str = Field(max_length=320)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    display_name: str


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


class HouseholdIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = "America/Los_Angeles"
    currency: str = Field(default="USD", min_length=3, max_length=3)


class HouseholdOut(ORMModel):
    id: uuid.UUID
    name: str
    timezone: str
    currency: str


class MemberOut(ORMModel):
    user_id: uuid.UUID
    role: Role
    joined_at: datetime


class InviteIn(BaseModel):
    email: str
    role: Role = Role.adult


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    expires_at: datetime
    token: str | None = Field(default=None, description="Returned once, at creation")
