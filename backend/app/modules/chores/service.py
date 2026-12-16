"""Chores rules: building a week's rotation, completing chores."""
import uuid
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Member
from app.core.events import EventEnvelope, EventTypes, publish
from app.core.models import Membership, Role, User

from . import repository
from .models import Assignment, Chore, Completion
from .strategies import STRATEGIES, RotationInput, Slot


def iso_period(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_slots(chore: Chore, week_start: date) -> list[Slot]:
    """Spread a chore's times_per_week over its allowed weekdays (Mon=0)."""
    c = chore.constraints or {}
    weekdays = c.get("weekdays") or list(range(7))
    eligible = frozenset(uuid.UUID(u) for u in c["eligible"]) if c.get("eligible") else None
    step = len(weekdays) / chore.times_per_week
    return [
        Slot(
            chore_id=chore.id,
            due_on=week_start + timedelta(days=weekdays[int(i * step) % len(weekdays)]),
            effort=chore.effort,
            slot=i,
            eligible=eligible,
            rest_days=int(c.get("rest_days", 0)),
        )
        for i in range(chore.times_per_week)
    ]


async def build_rotation(db: AsyncSession, household_id: uuid.UUID, week_start: date) -> int:
    """Write a week's assignments and publish ChoreAssigned for each. Caller commits.

    Idempotent per household and ISO week: a retried run changes nothing.
    """
    period = iso_period(week_start)
    if await repository.period_exists(db, household_id, period):
        return 0
    rows = (await db.execute(
        select(User.id, User.display_name)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.household_id == household_id)
    )).all()
    names = dict(rows)
    members = sorted(names, key=str)
    chores = await repository.list_chores(db, household_id)
    # TODO: fill last_done from previous assignments and busy from calendar events.
    count = 0
    for strategy_name in {c.strategy.value for c in chores}:
        group = [c for c in chores if c.strategy.value == strategy_name]
        slots = [s for c in group for s in week_slots(c, week_start)]
        plan = STRATEGIES[strategy_name].assign(RotationInput(slots=slots, members=members))
        chore_names = {c.id: c.name for c in group}
        for slot, user_id in plan.items():
            a = Assignment(
                household_id=household_id, chore_id=slot.chore_id, user_id=user_id,
                due_on=slot.due_on, slot=slot.slot, period=period,
            )
            db.add(a)
            await db.flush()
            await publish(db, EventEnvelope(
                type=EventTypes.CHORE_ASSIGNED,
                household_id=household_id,
                payload={
                    "assignment_id": str(a.id), "chore_id": str(slot.chore_id),
                    "chore_name": chore_names[slot.chore_id], "user_id": str(user_id),
                    "assignee_name": names[user_id], "due_on": slot.due_on.isoformat(),
                },
            ))
            count += 1
    return count


async def complete(db: AsyncSession, member: Member, assignment_id: uuid.UUID, note: str | None) -> Completion:
    a = await repository.get_assignment(db, member.household_id, assignment_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")
    if member.role == Role.child and a.user_id != member.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only complete your own chores")
    done = Completion(household_id=member.household_id, assignment_id=a.id, completed_by=member.user_id, note=note)
    db.add(done)
    await publish(db, EventEnvelope(
        type=EventTypes.CHORE_COMPLETED,
        household_id=member.household_id,
        actor_user_id=member.user_id,
        payload={"assignment_id": str(a.id), "chore_id": str(a.chore_id), "user_id": str(a.user_id)},
    ))
    await db.commit()
    return done
