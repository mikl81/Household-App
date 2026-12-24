"""Pydantic schemas for the shared core API."""
import uuid

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HouseholdOut(ORMModel):
    id: uuid.UUID
    name: str
    timezone: str


class MemberOut(ORMModel):
    id: uuid.UUID
    name: str
    sort_order: int
    has_password: bool


class HouseholdCreateIn(BaseModel):
    """A new household and the first person in it, who is signed in straight away."""

    name: str = Field(min_length=1, max_length=120)
    timezone: str = "America/Los_Angeles"
    member_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8)


class SignInIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    password: str
    # Only needed if two households on this server have someone with the same name and password.
    household_id: uuid.UUID | None = None


class SessionOut(BaseModel):
    member: MemberOut
    household: HouseholdOut
    csrf_token: str


class MeOut(BaseModel):
    member: MemberOut
    household: HouseholdOut


class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8)


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8)
    sort_order: int | None = None
