"""Shared core endpoints: auth, households, members and invites.

Google OAuth (OIDC) is the primary sign-in; the routes below are the email and
password fallback plus the session plumbing both paths share.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import schemas
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import OWNER, Member, current_session, current_user, require_member
from app.core.events import EventEnvelope, EventTypes, publish
from app.core.models import Household, Invite, Membership, Role, Session, User
from app.core.security import hash_password, hash_token, new_token, verify_password

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
households_router = APIRouter(prefix="/api/households", tags=["households"])
household_router = APIRouter(prefix="/api/h/{household_id}", tags=["households"])


async def _start_session(db: AsyncSession, response: Response, user: User) -> schemas.SessionOut:
    settings = get_settings()
    raw, csrf = new_token(), new_token(16)
    db.add(
        Session(
            id=hash_token(raw),
            user_id=user.id,
            csrf_token=csrf,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.session_ttl_days),
        )
    )
    await db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        raw,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
    )
    return schemas.SessionOut(user=schemas.UserOut.model_validate(user), csrf_token=csrf)


@auth_router.post("/register", response_model=schemas.SessionOut, status_code=201)
async def register(body: schemas.RegisterIn, response: Response, db: AsyncSession = Depends(get_db)):
    if await db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(
        email=body.email.lower(),
        display_name=body.display_name,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    await db.flush()
    return await _start_session(db, response, user)


@auth_router.post("/login", response_model=schemas.SessionOut)
async def login(body: schemas.LoginIn, response: Response, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.password_hash or not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return await _start_session(db, response, user)


@auth_router.post("/logout", status_code=204)
async def logout(
    response: Response,
    session: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
):
    await db.delete(session)
    await db.commit()
    response.delete_cookie(get_settings().session_cookie_name)


@auth_router.get("/me", response_model=schemas.UserOut)
async def me(user: User = Depends(current_user)):
    return user


@auth_router.get("/google/start")
async def google_start():
    # TODO: redirect to Google's authorization endpoint with state + PKCE.
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Google sign-in not wired yet")


@auth_router.get("/google/callback")
async def google_callback():
    # TODO: exchange code, verify ID token, upsert User + OAuthIdentity, then _start_session.
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Google sign-in not wired yet")


@households_router.get("", response_model=list[schemas.HouseholdOut])
async def my_households(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(Household)
        .join(Membership, Membership.household_id == Household.id)
        .where(Membership.user_id == user.id)
        .order_by(Household.name)
    )
    return list(rows)


@households_router.post("", response_model=schemas.HouseholdOut, status_code=201)
async def create_household(
    body: schemas.HouseholdIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    household = Household(**body.model_dump())
    db.add(household)
    await db.flush()
    db.add(Membership(household_id=household.id, user_id=user.id, role=Role.owner))
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.MEMBER_JOINED,
            household_id=household.id,
            actor_user_id=user.id,
            payload={"user_id": str(user.id), "role": Role.owner.value},
        ),
    )
    await db.commit()
    return household


@household_router.get("/members", response_model=list[schemas.MemberOut])
async def list_members(member: Member = Depends(require_member()), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(select(Membership).where(Membership.household_id == member.household_id))
    return list(rows)


@household_router.post("/invites", response_model=schemas.InviteOut, status_code=201)
async def create_invite(
    body: schemas.InviteIn,
    member: Member = Depends(require_member(*OWNER)),
    db: AsyncSession = Depends(get_db),
):
    token = new_token()
    invite = Invite(
        household_id=member.household_id,
        email=body.email.lower(),
        role=body.role,
        token_hash=hash_token(token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().invite_ttl_days),
    )
    db.add(invite)
    await db.commit()
    # TODO: email the invite link; the token is shown once and only its hash is stored.
    return schemas.InviteOut(
        id=invite.id, email=invite.email, role=invite.role, expires_at=invite.expires_at, token=token
    )


@household_router.delete("/members/{user_id}", status_code=204)
async def remove_member(
    user_id: uuid.UUID,
    member: Member = Depends(require_member(*OWNER)),
    db: AsyncSession = Depends(get_db),
):
    membership = await db.get(Membership, (member.household_id, user_id))
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    await db.delete(membership)
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.MEMBER_REMOVED,
            household_id=member.household_id,
            actor_user_id=member.user_id,
            payload={"user_id": str(user_id)},
        ),
    )
    await db.commit()

# TODO: POST /api/invites/{token}/accept -> create Membership, publish MemberJoined.
