"""Inheritance: house -> group -> cover. Computes the effective plans of a cover."""

from __future__ import annotations

from dataclasses import dataclass

from .models import (
    SLOT_SCHEDULE,
    SLOT_SUN,
    TARGET_COVER,
    TARGET_GROUP,
    TARGET_HOUSE,
    AnyPlan,
    Assignment,
    Cover,
    Model,
    SchedulePlan,
    SunPlan,
    Target,
)

LEVEL = {TARGET_HOUSE: 0, TARGET_GROUP: 1, TARGET_COVER: 2}


@dataclass(frozen=True)
class EffectivePlan:
    plan: AnyPlan
    priority: int
    target: Target
    assignment_id: str
    order: int = 0


@dataclass(frozen=True)
class Conflict:
    slot: str
    cover_id: str
    assignment_ids: tuple[str, ...]


def slot_of(plan: AnyPlan) -> str | None:
    """Schedules and sun protection occupy one fixed slot per cover; other plans are extras."""
    if isinstance(plan, SchedulePlan):
        return SLOT_SCHEDULE
    if isinstance(plan, SunPlan):
        return SLOT_SUN
    return None


def _applies(assignment: Assignment, cover: Cover, model: Model) -> bool:
    target = assignment.target
    if target.kind == TARGET_HOUSE:
        return True
    if target.kind == TARGET_GROUP:
        group = model.groups.get(target.id)
        return group is not None and cover.id in group.members
    return target.kind == TARGET_COVER and target.id == cover.id


def _priority(assignment: Assignment, plan: AnyPlan | None) -> int:
    if assignment.priority is not None:
        return assignment.priority
    return plan.default_priority if plan is not None else 0


def _extra_key(assignment: Assignment, plan: AnyPlan, order: int) -> tuple[int, int, int]:
    return (-LEVEL[assignment.target.kind], -_priority(assignment, plan), order)


def effective_plans(cover: Cover, model: Model) -> tuple[list[EffectivePlan], list[Conflict]]:
    """Return the plans in effect for a cover (sorted by priority) and detected conflicts.

    Slot plans: the most specific assignment wins (cover > group > house); among equally specific
    ones the higher priority wins, then the one created first. Extras are collected; the same plan
    counts once, via its most specific assignment.
    """
    slots: dict[str, list[tuple[int, Assignment, AnyPlan | None]]] = {}
    extras: dict[str, tuple[int, Assignment, AnyPlan]] = {}

    for order, assignment in enumerate(model.assignments):
        if not _applies(assignment, cover, model):
            continue
        if assignment.plan_id is None:
            if assignment.slot:
                slots.setdefault(assignment.slot, []).append((order, assignment, None))
            continue
        plan = model.plans.get(assignment.plan_id)
        if plan is None:
            continue  # dangling reference
        slot = slot_of(plan)
        if slot is not None:
            slots.setdefault(slot, []).append((order, assignment, plan))
            continue
        known = extras.get(plan.id)
        if known is None or _extra_key(assignment, plan, order) < _extra_key(known[1], known[2], known[0]):
            extras[plan.id] = (order, assignment, plan)

    result: list[EffectivePlan] = []
    conflicts: list[Conflict] = []

    for slot, candidates in slots.items():
        candidates.sort(key=lambda c: (-LEVEL[c[1].target.kind], -_priority(c[1], c[2]), c[0]))
        top_level = LEVEL[candidates[0][1].target.kind]
        same_level = [c for c in candidates if LEVEL[c[1].target.kind] == top_level]
        if len({c[1].plan_id for c in same_level}) > 1:
            conflicts.append(Conflict(slot, cover.id, tuple(c[1].id for c in same_level)))
        order, winner, plan = candidates[0]
        if plan is not None:
            result.append(EffectivePlan(plan, _priority(winner, plan), winner.target, winner.id, order))

    for order, assignment, plan in extras.values():
        result.append(EffectivePlan(plan, _priority(assignment, plan), assignment.target, assignment.id, order))

    result.sort(key=lambda e: (-e.priority, -LEVEL[e.target.kind], e.order))
    return result, conflicts
