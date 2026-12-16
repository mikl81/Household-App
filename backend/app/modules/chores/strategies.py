"""Rotation strategies: turn a week's chore slots into member assignments.

Pure functions over plain data, so they are easy to test and need no database.
The backtracking strategy is the place to port the existing dinner-duty scheduler.
"""
import math
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class Slot:
    chore_id: uuid.UUID
    due_on: date
    effort: int = 1
    slot: int = 0
    eligible: frozenset[uuid.UUID] | None = None  # None = every member
    rest_days: int = 0  # min days between the same member doing this chore


@dataclass
class RotationInput:
    slots: list[Slot]
    members: list[uuid.UUID]
    # (member, chore) -> last date they did it, from previous weeks
    last_done: dict[tuple[uuid.UUID, uuid.UUID], date] = field(default_factory=dict)
    # member -> dates they are busy (from calendar EventCreated events)
    busy: dict[uuid.UUID, set[date]] = field(default_factory=dict)


Plan = dict[Slot, uuid.UUID]


class NoValidRotation(Exception):
    pass


class RotationStrategy(Protocol):
    def assign(self, data: RotationInput) -> Plan: ...


def _eligible(slot: Slot, data: RotationInput) -> list[uuid.UUID]:
    pool = [m for m in data.members if slot.eligible is None or m in slot.eligible]
    return [m for m in pool if slot.due_on not in data.busy.get(m, set())] or pool


class RoundRobin:
    """Cycle through members in order, skipping ineligible ones."""

    def assign(self, data: RotationInput) -> Plan:
        plan: Plan = {}
        i = 0
        for slot in sorted(data.slots, key=lambda s: (s.due_on, str(s.chore_id), s.slot)):
            pool = set(_eligible(slot, data))
            for _ in range(len(data.members)):
                member = data.members[i % len(data.members)]
                i += 1
                if member in pool:
                    plan[slot] = member
                    break
            else:
                raise NoValidRotation(f"No eligible member for {slot}")
        return plan


class LeastRecentlyAssigned:
    """Give each slot to the eligible member who did that chore longest ago."""

    def assign(self, data: RotationInput) -> Plan:
        plan: Plan = {}
        last = dict(data.last_done)
        for slot in sorted(data.slots, key=lambda s: (s.due_on, str(s.chore_id), s.slot)):
            pool = _eligible(slot, data)
            if not pool:
                raise NoValidRotation(f"No eligible member for {slot}")
            member = min(pool, key=lambda m: (last.get((m, slot.chore_id), date.min), str(m)))
            plan[slot] = member
            last[(member, slot.chore_id)] = slot.due_on
        return plan


class Backtracking:
    """Constraint search that balances total effort per member.

    Hard constraints: eligibility, busy days (soft-fallback), rest days, and a
    per-member effort cap of ceil(total / members) + slack.
    """

    def __init__(self, slack: int | None = None):
        self.slack = slack

    def assign(self, data: RotationInput) -> Plan:
        if not data.members:
            raise NoValidRotation("No members to assign")
        total = sum(s.effort for s in data.slots)
        max_effort = max((s.effort for s in data.slots), default=0)
        slack = self.slack if self.slack is not None else max_effort
        cap = math.ceil(total / len(data.members)) + slack
        # Most-constrained slots first.
        slots = sorted(data.slots, key=lambda s: (len(_eligible(s, data)), s.due_on, str(s.chore_id)))
        load = {m: 0 for m in data.members}
        plan: Plan = {}

        def ok(slot: Slot, m: uuid.UUID) -> bool:
            if load[m] + slot.effort > cap:
                return False
            if slot.rest_days:
                prev = [data.last_done.get((m, slot.chore_id))] + [
                    s.due_on for s, who in plan.items() if who == m and s.chore_id == slot.chore_id
                ]
                if any(p and abs((slot.due_on - p).days) <= slot.rest_days for p in prev):
                    return False
            return True

        def search(i: int) -> bool:
            if i == len(slots):
                return True
            slot = slots[i]
            for m in sorted(_eligible(slot, data), key=lambda m: (load[m], str(m))):
                if ok(slot, m):
                    plan[slot], load[m] = m, load[m] + slot.effort
                    if search(i + 1):
                        return True
                    del plan[slot]
                    load[m] -= slot.effort
            return False

        if not search(0):
            raise NoValidRotation("Constraints can't all be met this week")
        return plan


STRATEGIES: dict[str, RotationStrategy] = {
    "backtracking": Backtracking(),
    "round_robin": RoundRobin(),
    "least_recent": LeastRecentlyAssigned(),
}
