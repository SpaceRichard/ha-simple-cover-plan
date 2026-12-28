"""Resolution: which decision applies to a cover right now?"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from .context import Context
from .inheritance import EffectivePlan, effective_plans
from .models import TARGET_HOUSE, Cover, Model, ProtectionPlan, Target
from .plans import Outcome, evaluate_plan

DEFAULT_POSITION = 100  # default: open


class DecisionKind(StrEnum):
    POSITION = "position"
    HOLD = "hold"  # the cover stays where it is
    PAUSED = "paused"
    OFF = "off"  # automation disabled
    KEEP = "keep"  # a schedule without an end action: leave the cover where it is


@dataclass(frozen=True)
class ChainEntry:
    plan_id: str
    plan_name: str
    priority: int
    outcome: str  # position, nothing, hold, limit, overruled, skipped_pause
    detail: str = ""  # machine-readable code


@dataclass(frozen=True)
class Limits:
    min_position: int | None = None
    max_position: int | None = None


@dataclass(frozen=True)
class Decision:
    kind: DecisionKind
    position: int | None = None
    plan_id: str | None = None  # None = default
    plan_name: str = ""
    priority: int = 0
    source_target: Target = Target(TARGET_HOUSE)
    immediate: bool = False  # protection plans drive without the drive gap
    limits: Limits = Limits()
    chain: tuple[ChainEntry, ...] = ()
    pause_expired: bool = False
    # plan, default, plan_keep, hold, paused, house_disabled or cover_disabled
    reason: str = "default"


def merge_limits(limits: list[Outcome]) -> Limits:
    """Merge limits. ``limits`` is sorted by priority, highest first; on a contradiction the limit
    with the higher priority wins."""
    low: int | None = None
    high: int | None = None
    for item in limits:
        if item.min_position is not None:
            candidate = item.min_position if low is None else max(low, item.min_position)
            if high is None or candidate <= high:
                low = candidate
        if item.max_position is not None:
            candidate = item.max_position if high is None else min(high, item.max_position)
            if low is None or candidate >= low:
                high = candidate
    return Limits(low, high)


def apply_limits(position: int, limits: Limits) -> int:
    if limits.min_position is not None:
        position = max(position, limits.min_position)
    if limits.max_position is not None:
        position = min(position, limits.max_position)
    return position


def _core(cover: Cover, plans: list[EffectivePlan], ctx: Context, paused: bool) -> Decision:
    chain: list[ChainEntry] = []
    limit_outcomes: list[Outcome] = []
    for index, effective in enumerate(plans):
        plan = effective.plan
        if paused and not (isinstance(plan, ProtectionPlan) and plan.breaks_pause):
            chain.append(ChainEntry(plan.id, plan.name, effective.priority, "skipped_pause", "pause_active"))
            continue
        outcome = evaluate_plan(plan, cover, ctx)
        chain.append(ChainEntry(plan.id, plan.name, effective.priority, outcome.kind, outcome.detail))
        if outcome.kind == "nothing":
            continue
        if outcome.kind == "limit":
            limit_outcomes.append(outcome)
            continue
        rest = tuple(
            ChainEntry(e.plan.id, e.plan.name, e.priority, "overruled", plan.name) for e in plans[index + 1 :]
        )
        immediate = isinstance(plan, ProtectionPlan)
        if outcome.kind == "keep":
            return Decision(
                DecisionKind.KEEP, None, plan.id, plan.name, effective.priority,
                effective.target, limits=merge_limits(limit_outcomes), chain=tuple(chain) + rest, reason="plan_keep",
            )  # fmt: skip
        if outcome.kind == "hold":
            return Decision(
                DecisionKind.HOLD, None, plan.id, plan.name, effective.priority,
                effective.target, immediate, Limits(), tuple(chain) + rest, reason="hold",
            )  # fmt: skip
        limits = merge_limits(limit_outcomes)
        assert outcome.position is not None
        return Decision(
            DecisionKind.POSITION, apply_limits(outcome.position, limits), plan.id, plan.name,
            effective.priority, effective.target, immediate, limits, tuple(chain) + rest, reason="plan",
        )  # fmt: skip
    if paused:
        return Decision(
            DecisionKind.PAUSED, limits=merge_limits(limit_outcomes), chain=tuple(chain), reason="paused"
        )
    limits = merge_limits(limit_outcomes)
    return Decision(
        DecisionKind.POSITION, apply_limits(DEFAULT_POSITION, limits), limits=limits,
        chain=tuple(chain), reason="default",
    )  # fmt: skip


def resolve(cover: Cover, model: Model, ctx: Context) -> Decision:
    if not ctx.house_enabled:
        return Decision(DecisionKind.OFF, reason="house_disabled")
    if not cover.enabled:
        return Decision(DecisionKind.OFF, reason="cover_disabled")

    plans, _ = effective_plans(cover, model)
    paused = False
    expired = False
    pause = ctx.pauses.get(cover.id)
    if pause is not None:
        if pause.expired(ctx.now):
            expired = True
        elif pause.until_plan_change:
            unpaused = _core(cover, plans, ctx, paused=False)
            if unpaused.plan_id != pause.source_plan_id:
                expired = True
            else:
                paused = True
        else:
            paused = True
    decision = _core(cover, plans, ctx, paused=paused)
    return replace(decision, pause_expired=expired) if expired else decision
