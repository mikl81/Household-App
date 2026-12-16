"""Chores routes. Adults manage chores; everyone completes their assigned ones."""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import ADULTS, Member, require_member

from . import repository, service
from .models import Chore
from .schemas import AssignmentOut, ChoreIn, ChoreOut, CompleteIn

router = APIRouter(prefix="/api/h/{household_id}/chores", tags=["chores"])
adult = require_member(*ADULTS)
anyone = require_member()


@router.get("", response_model=list[ChoreOut])
async def list_chores(member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    return await repository.list_chores(db, member.household_id)


@router.post("", response_model=ChoreOut, status_code=201)
async def create_chore(body: ChoreIn, member: Member = Depends(adult), db: AsyncSession = Depends(get_db)):
    chore = Chore(household_id=member.household_id, **body.model_dump())
    db.add(chore)
    await db.commit()
    return chore


@router.get("/assignments", response_model=list[AssignmentOut])
async def list_assignments(
    start: date = Query(), days: int = Query(7, le=62),
    member: Member = Depends(anyone), db: AsyncSession = Depends(get_db),
):
    rows = await repository.assignments_between(db, member.household_id, start, start + timedelta(days=days))
    return [AssignmentOut.model_validate(a).model_copy(update={"completed_at": done}) for a, done in rows]


@router.post("/assignments/{assignment_id}/complete", status_code=201)
async def complete(
    assignment_id: uuid.UUID, body: CompleteIn,
    member: Member = Depends(anyone), db: AsyncSession = Depends(get_db),
):
    done = await service.complete(db, member, assignment_id, body.note)
    return {"completed_at": done.completed_at}


@router.post("/rotation", status_code=201)
async def run_rotation_now(
    week_start: date = Query(description="Monday of the week"),
    member: Member = Depends(adult), db: AsyncSession = Depends(get_db),
):
    """Build a week's rotation on demand (the worker does this every Sunday evening)."""
    count = await service.build_rotation(db, member.household_id, week_start)
    await db.commit()
    return {"assigned": count, "period": service.iso_period(week_start)}
