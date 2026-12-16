import uuid
from datetime import date, timedelta

import pytest

from app.modules.chores.strategies import Backtracking, LeastRecentlyAssigned, NoValidRotation, RotationInput, RoundRobin, Slot

A, B = uuid.uuid4(), uuid.uuid4()
DISHES, TRASH = uuid.uuid4(), uuid.uuid4()
MON = date(2026, 12, 21)


def week(chore, effort=1, **kw):
    return [Slot(chore, MON + timedelta(days=i), effort, **kw) for i in range(7)]


def test_backtracking_balances_effort():
    slots = week(DISHES, effort=2) + [Slot(TRASH, MON, 3)]
    plan = Backtracking().assign(RotationInput(slots, [A, B]))
    load = {m: sum(s.effort for s, who in plan.items() if who == m) for m in (A, B)}
    assert abs(load[A] - load[B]) <= 3 and len(plan) == 8


def test_backtracking_respects_eligibility_and_rest_days():
    slots = week(DISHES, rest_days=1) + [Slot(TRASH, MON, eligible=frozenset({A}))]
    plan = Backtracking(slack=10).assign(RotationInput(slots, [A, B]))
    assert plan[slots[-1]] == A
    dishes = sorted((s.due_on, who) for s, who in plan.items() if s.chore_id == DISHES)
    assert all(a[1] != b[1] for a, b in zip(dishes, dishes[1:]))  # nobody two days running


def test_backtracking_reports_impossible():
    with pytest.raises(NoValidRotation):
        Backtracking().assign(RotationInput(week(DISHES, rest_days=1), [A]))


def test_round_robin_and_least_recent():
    rr = RoundRobin().assign(RotationInput(week(DISHES), [A, B]))
    assert [rr[s] for s in week(DISHES)][:4] == [A, B, A, B]
    lr = LeastRecentlyAssigned().assign(RotationInput(week(DISHES)[:2], [A, B], last_done={(A, DISHES): MON}))
    assert lr[week(DISHES)[0]] == B


async def test_rotation_assigns_completes_and_notifies(owner, drain):
    base = f"/api/h/{owner.hid}/chores"
    r = await owner.post(base, json={"name": "Dishes", "times_per_week": 3, "effort": 2})
    assert r.status_code == 201
    r = await owner.post(f"{base}/rotation", params={"week_start": MON.isoformat()})
    assert r.json() == {"assigned": 3, "period": "2026-W52"}
    again = await owner.post(f"{base}/rotation", params={"week_start": MON.isoformat()})
    assert again.json()["assigned"] == 0  # idempotent per week

    assignments = (await owner.get(f"{base}/assignments", params={"start": MON.isoformat()})).json()
    assert len(assignments) == 3
    done = await owner.post(f"{base}/assignments/{assignments[0]['id']}/complete", json={})
    assert done.status_code == 201

    redis = await drain()
    assert any(ch == f"household:{owner.hid}" for ch, _ in redis.published)
    notes = (await owner.get(f"/api/h/{owner.hid}/notifications")).json()
    assert len(notes) == 3 and notes[0]["kind"] == "chore_assigned"
    month = (await owner.get(f"/api/h/{owner.hid}/calendar/month", params={"month": "2026-12-01"})).json()
    assert sum(1 for d in month["days"] for i in d["items"] if i["kind"] == "chore") == 3
