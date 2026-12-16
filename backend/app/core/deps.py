"""FastAPI dependencies shared by every router.

`require_member(...)` is the one gate: it resolves the session cookie, loads the
membership for the household in the path (/api/h/{household_id}/...), checks the
role, enforces CSRF on state-changing requests, and scopes the DB transaction
for row-level security. No endpoint reads a household-scoped row without it.
"""
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db, set_household
from app.core.models import Membership, Role, Session, User
from app.core.security import hash_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class Member:
    user: User
    household_id: uuid.UUID
    role: Role

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id


async def current_session(request: Request, db: AsyncSession = Depends(get_db)) -> Session:
    settings = get_settings()
    raw = request.cookies.get(settings.session_cookie_name)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    session = await db.get(Session, hash_token(raw))
    now = datetime.now(timezone.utc)
    if session is None or session.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    # Sliding expiry: every use pushes the 30-day window forward.
    session.last_seen_at = now
    session.expires_at = now + timedelta(days=settings.session_ttl_days)
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(settings.csrf_header_name, "")
        if not secrets.compare_digest(sent, session.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")
    return session


async def current_user(
    session: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> User:
    user = await db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


def require_member(*roles: Role):
    """Dependency factory. `require_member()` allows any member; pass roles to restrict.

    Non-members get 404, not 403, so household IDs can't be probed.
    """

    async def dependency(
        household_id: uuid.UUID,
        user: User = Depends(current_user),
        db: AsyncSession = Depends(get_db),
    ) -> Member:
        membership = await db.scalar(
            select(Membership).where(
                Membership.household_id == household_id, Membership.user_id == user.id
            )
        )
        if membership is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Household not found")
        if roles and membership.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role can't do this")
        await set_household(db, household_id)
        return Member(user=user, household_id=household_id, role=membership.role)

    return dependency


# Shorthands matching the authorization table in the architecture doc.
OWNER = (Role.owner,)
ADULTS = (Role.owner, Role.adult)
ANYONE = ()
