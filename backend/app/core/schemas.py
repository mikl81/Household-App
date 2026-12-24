"""Pydantic schemas for the shared core API."""
import uuid
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

# Checked for shape and kept in lower case, so one address can't make two accounts.
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HouseholdOut(ORMModel):
    id: uuid.UUID
    name: str
    timezone: str


class MemberOut(ORMModel):
    id: uuid.UUID
    name: str
    email: str | None
    sort_order: int
    has_password: bool


class HouseholdCreateIn(BaseModel):
    """A new household and the first person in it, who is signed in straight away."""

    name: str = Field(min_length=1, max_length=120)
    timezone: str = "America/Los_Angeles"
    member_name: str = Field(min_length=1, max_length=120)
    email: Email
    password: str = Field(min_length=8)
    # Budget categories to begin with, in order. The budget module adds them.
    starter_categories: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(default=[], max_length=30)


class SignInIn(BaseModel):
    # Someone whose account has no email yet types their name here instead.
    email: str = Field(min_length=1, max_length=254)
    password: str


class SessionOut(BaseModel):
    member: MemberOut
    household: HouseholdOut
    csrf_token: str


class MemberIn(BaseModel):
    """A password needs an email to sign in with; without either, they are only a name in the household."""

    name: str = Field(min_length=1, max_length=120)
    email: Email | None = None
    password: str | None = Field(default=None, min_length=8)


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: Email | None = None
    password: str | None = Field(default=None, min_length=8)
    sort_order: int | None = None
