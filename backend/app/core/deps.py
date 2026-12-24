"""FastAPI dependencies shared by every router.

`require_member()` is the one gate: it resolves the session cookie to a member,
checks that the member belongs to the household in the path
(/api/h/{household_id}/...) and hasn't been removed, enforces CSRF on
state-changing requests, and scopes the DB transaction for row-level security.
No endpoint reads a household-scoped row without it.
"""
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db, set_household
from app.core.models import Member, Session
from app.core.security import hash_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
RENEW_AFTER = timedelta(hours=1)


@dataclass
class Caller:
    """The signed-in member making this request."""

    member: Member

    @property
    def member_id(self) -> uuid.UUID:
        return self.member.id

    @property
    def household_id(self) -> uuid.UUID:
        return self.member.household_id


async def current_session(request: Request, db: AsyncSession = Depends(get_db)) -> Session:
    settings = get_settings()
    raw = request.cookies.get(settings.session_cookie_name)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    session = await db.get(Session, hash_token(raw))
    now = datetime.now(timezone.utc)
    if session is None or session.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(settings.csrf_header_name, "")
        if not secrets.compare_digest(sent, session.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")
    # Sliding expiry: use pushes the 30-day window forward. Saved at most once an hour, so the
    # app's parallel reads don't queue up behind each other to update the same row.
    if now - session.last_seen_at.replace(tzinfo=timezone.utc) > RENEW_AFTER:
        session.last_seen_at = now
        session.expires_at = now + timedelta(days=settings.session_ttl_days)
        await db.commit()
    return session


async def current_member(
    session: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Member:
    member = await db.get(Member, session.member_id)
    if member is None or member.removed_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not a member any more")
    return member


def require_member():
    """Dependency factory for household routes. Anyone in the household may call them.

    Members of other households get 404, not 403, so household IDs can't be probed.
    """

    async def dependency(
        household_id: uuid.UUID,
        member: Member = Depends(current_member),
        db: AsyncSession = Depends(get_db),
    ) -> Caller:
        if member.household_id != household_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Household not found")
        await set_household(db, household_id)
        return Caller(member=member)

    return dependency
