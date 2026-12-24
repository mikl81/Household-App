"""Shared core endpoints: creating a household, signing in, and the people in it.

People sign in with their name and password, as the app's sign-in page asks.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import schemas
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.deps import Caller, current_member, current_session, require_member
from app.core.events import EventEnvelope, EventTypes, publish, run_inprocess
from app.core.models import Household, Member, Session
from app.core.security import hash_password, hash_token, new_token, verify_password

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
households_router = APIRouter(prefix="/api/households", tags=["households"])
household_router = APIRouter(prefix="/api/h/{household_id}", tags=["households"])


def _set_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        raw,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
    )


async def _start_session(
    db: AsyncSession, response: Response, member: Member, household: Household
) -> schemas.SessionOut:
    settings = get_settings()
    raw, csrf = new_token(), new_token(16)
    db.add(
        Session(
            id=hash_token(raw),
            member_id=member.id,
            csrf_token=csrf,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.session_ttl_days),
        )
    )
    await db.commit()
    _set_cookie(response, raw)
    return schemas.SessionOut(
        member=schemas.MemberOut.model_validate(member),
        household=schemas.HouseholdOut.model_validate(household),
        csrf_token=csrf,
    )


def _same_name(name: str):
    return func.lower(Member.name) == name.strip().lower()


async def _name_taken(db: AsyncSession, household_id: uuid.UUID, name: str, but: uuid.UUID | None = None) -> bool:
    q = select(Member.id).where(Member.household_id == household_id, _same_name(name))
    if but is not None:
        q = q.where(Member.id != but)
    return await db.scalar(q) is not None


@households_router.post("", response_model=schemas.SessionOut, status_code=201)
async def create_household(
    body: schemas.HouseholdCreateIn, response: Response, db: AsyncSession = Depends(get_db)
):
    household = Household(name=body.name.strip(), timezone=body.timezone)
    db.add(household)
    await db.flush()
    member = Member(
        household_id=household.id, name=body.member_name.strip(), password_hash=hash_password(body.password)
    )
    db.add(member)
    await db.flush()
    created = EventEnvelope(
        type=EventTypes.HOUSEHOLD_CREATED,
        household_id=household.id,
        actor_member_id=member.id,
        payload={"starter_categories": body.starter_categories},
    )
    await publish(db, created)
    out = await _start_session(db, response, member, household)
    await run_inprocess(db, [created])
    return out


@auth_router.post("/sign-in", response_model=schemas.SessionOut)
async def sign_in(body: schemas.SignInIn, response: Response, db: AsyncSession = Depends(get_db)):
    q = select(Member).where(_same_name(body.name), Member.removed_at.is_(None), Member.password_hash.is_not(None))
    if body.household_id is not None:
        q = q.where(Member.household_id == body.household_id)
    for member in await db.scalars(q):
        if verify_password(member.password_hash, body.password):
            household = await db.get(Household, member.household_id)
            return await _start_session(db, response, member, household)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong name or password")


@auth_router.post("/sign-out", status_code=204)
async def sign_out(
    response: Response,
    session: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
):
    await db.delete(session)
    await db.commit()
    response.delete_cookie(get_settings().session_cookie_name)


@auth_router.get("/me", response_model=schemas.SessionOut)
async def me(
    request: Request,
    response: Response,
    session: Session = Depends(current_session),
    member: Member = Depends(current_member),
    db: AsyncSession = Depends(get_db),
):
    """Who is signed in on this device. The app calls this when it opens and on every refresh, which
    gives it the CSRF token back after a reload and renews the cookie along with the session."""
    household = await db.get(Household, member.household_id)
    _set_cookie(response, request.cookies[get_settings().session_cookie_name])
    return schemas.SessionOut(
        member=schemas.MemberOut.model_validate(member),
        household=schemas.HouseholdOut.model_validate(household),
        csrf_token=session.csrf_token,
    )


@household_router.get("/members", response_model=list[schemas.MemberOut])
async def list_members(caller: Caller = Depends(require_member()), db: AsyncSession = Depends(get_db)):
    """The people in the household, in the order they were added. Removed members are left out."""
    rows = await db.scalars(
        select(Member)
        .where(Member.household_id == caller.household_id, Member.removed_at.is_(None))
        .order_by(Member.sort_order, Member.created_at)
    )
    return list(rows)


@household_router.post("/members", response_model=schemas.MemberOut, status_code=201)
async def add_member(
    body: schemas.MemberIn, caller: Caller = Depends(require_member()), db: AsyncSession = Depends(get_db)
):
    """Adds a person. Someone who was removed comes back as the same member, still able to sign in."""
    name = body.name.strip()
    removed = await db.scalar(
        select(Member).where(
            Member.household_id == caller.household_id, _same_name(name), Member.removed_at.is_not(None)
        )
    )
    if removed is not None:
        removed.removed_at = None
        removed.name = name
        if body.password:
            removed.password_hash = hash_password(body.password)
        await db.commit()
        return removed
    if await _name_taken(db, caller.household_id, name):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{name} is already in the household")
    last = await db.scalar(select(func.max(Member.sort_order)).where(Member.household_id == caller.household_id))
    member = Member(
        household_id=caller.household_id,
        name=name,
        password_hash=hash_password(body.password) if body.password else None,
        sort_order=(last or 0) + 1,
    )
    db.add(member)
    await db.commit()
    return member


async def _get_member(db: AsyncSession, household_id: uuid.UUID, member_id: uuid.UUID) -> Member:
    member = await db.scalar(
        select(Member).where(
            Member.household_id == household_id, Member.id == member_id, Member.removed_at.is_(None)
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    return member


@household_router.patch("/members/{member_id}", response_model=schemas.MemberOut)
async def update_member(
    member_id: uuid.UUID,
    body: schemas.MemberPatch,
    caller: Caller = Depends(require_member()),
    db: AsyncSession = Depends(get_db),
):
    member = await _get_member(db, caller.household_id, member_id)
    if body.name is not None:
        name = body.name.strip()
        if await _name_taken(db, caller.household_id, name, but=member.id):
            raise HTTPException(status.HTTP_409_CONFLICT, f"{name} is already in the household")
        member.name = name
    if body.password is not None:
        member.password_hash = hash_password(body.password)
    if body.sort_order is not None:
        member.sort_order = body.sort_order
    await db.commit()
    return member


@household_router.delete("/members/{member_id}", status_code=204)
async def remove_member(
    member_id: uuid.UUID,
    caller: Caller = Depends(require_member()),
    db: AsyncSession = Depends(get_db),
):
    """Removes someone but keeps the row, so their name stays on past items. Signs them out everywhere."""
    member = await _get_member(db, caller.household_id, member_id)
    if member.id == caller.member_id:
        # Also means a household always keeps someone who can sign in.
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't remove yourself")
    member.removed_at = utcnow()
    for session in await db.scalars(select(Session).where(Session.member_id == member.id)):
        await db.delete(session)
    await publish(
        db,
        EventEnvelope(
            type=EventTypes.MEMBER_REMOVED,
            household_id=caller.household_id,
            actor_member_id=caller.member_id,
            payload={"member_id": str(member.id)},
        ),
    )
    await db.commit()
