"""Evaluation of the four plan types. Every plan returns an Outcome."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .context import Context
from .models import (
    AnyPlan,
    Condition,
    Cover,
    DayType,
    ProtectionPlan,
    SchedulePlan,
    SpecialPlan,
    SunPlan,
)
from .preview import plan_window
from .solar import shading_position, sun_in_view
from .windows import month_day_in_range, window_state

SENSOR_FAILURE_GRACE = timedelta(minutes=30)
UNAVAILABLE = ("unavailable", "unknown")


@dataclass(frozen=True)
class Outcome:
    kind: Literal["position", "nothing", "hold", "limit", "keep"]
    position: int | None = None
    min_position: int | None = None
    max_position: int | None = None
    detail: str = ""  # machine-readable code, translated in the UI


def _number(value: float | str | None) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def compare(value: float | str, op: str, target: float | str) -> bool:
    """Compare a sensor state with the target. Numbers compare numerically, other values as text
    (only ``=`` and ``!=``)."""
    left, right = _number(value), _number(target)
    if left is not None and right is not None:
        return {
            "=": left == right, "!=": left != right, "<": left < right,
            "<=": left <= right, ">": left > right, ">=": left >= right,
        }[op]  # fmt: skip
    if op == "=":
        return str(value) == str(target)
    if op == "!=":
        return str(value) != str(target)
    return False


def condition_met(condition: Condition, ctx: Context, fail_safe: bool) -> bool:
    """One condition. A sensor that is unavailable counts as met after 30 minutes when ``fail_safe``
    is set (protection plans), otherwise as not met."""
    value = ctx.sensors.get(condition.sensor)
    if value is None or str(value) in UNAVAILABLE:
        since = ctx.unavailable_since.get(condition.sensor)
        return bool(fail_safe and since is not None and ctx.now - since >= SENSOR_FAILURE_GRACE)
    return compare(value, condition.op, condition.value)


def sensor_failed(entity_id: str, ctx: Context) -> bool:
    """Unavailable for longer than the grace period."""
    value = ctx.sensors.get(entity_id)
    since = ctx.unavailable_since.get(entity_id)
    return (value is None or str(value) in UNAVAILABLE) and since is not None and ctx.now - since >= SENSOR_FAILURE_GRACE


def conditions_met(conditions: tuple[Condition, ...], combine: str, ctx: Context, fail_safe: bool) -> bool:
    results = [condition_met(c, ctx, fail_safe) for c in conditions if c.sensor]  # skip unfinished ones
    if not results:
        return False
    return all(results) if combine == "all" else any(results)


def protection_active(plan: ProtectionPlan, ctx: Context) -> bool:
    """Raw trigger of a protection plan (before the hold time)."""
    return conditions_met(plan.conditions, plan.combine, ctx, fail_safe=plan.on_sensor_failure == "triggered")


def sun_conditions_met(plan: SunPlan, ctx: Context) -> bool:
    """Raw release of sun protection: the season is a gate, then the conditions (if any)."""
    if plan.season is not None and not month_day_in_range(ctx.now.date(), plan.season[0], plan.season[1]):
        return False
    if not plan.conditions:
        return True
    return conditions_met(plan.conditions, plan.combine, ctx, fail_safe=False)


def evaluate_plan(plan: AnyPlan, cover: Cover, ctx: Context) -> Outcome:
    match plan:
        case SchedulePlan():
            state = window_state(plan.rows, ctx, key=plan.id, stage=plan.stage)
            if state == "stage":
                return Outcome("position", position=plan.stage.position, detail="staged")
            if state == "in":
                return Outcome("position", position=plan.position, detail="in_window")
            if state == "keep":
                return Outcome("keep", detail="no_end_action")
            return Outcome("nothing", detail="outside_window")
        case SpecialPlan():
            rows = {DayType.WORKDAY: plan.row}
            state = window_state(
                rows, ctx, lambda d: month_day_in_range(d, plan.date_start, plan.date_end), plan.id, plan.stage
            )
            if state == "in":
                return Outcome("position", position=plan.position, detail="in_window")
            if state == "stage":
                return Outcome("position", position=plan.stage.position, detail="staged")
            return Outcome("nothing", detail="outside_window")
        case SunPlan():
            enabled = ctx.triggered.get(plan.id)
            if enabled is None:
                enabled = sun_conditions_met(plan, ctx)
            if not enabled:
                return Outcome("nothing", detail="not_enabled")
            if cover.orientation is None:
                return Outcome("nothing", detail="no_orientation")
            azimuth, elevation = ctx.sun.position(ctx.now)
            if not sun_in_view(cover, azimuth, elevation, plan.min_elevation):
                return Outcome("nothing", detail="sun_not_in_view")
            if plan.mode == "fixed":
                position = max(plan.fixed_position, plan.min_position, cover.min_position)
                return Outcome("position", position=position, detail="fixed")
            position = shading_position(cover, azimuth, elevation, plan.min_elevation, plan.min_position)
            if position is None:
                return Outcome("nothing", detail="no_shading_needed")
            return Outcome("position", position=position, detail="computed")
        case ProtectionPlan():
            active = ctx.triggered.get(plan.id)
            if active is None:
                active = protection_active(plan, ctx)
            if not active:
                if plan.on_sensor_failure == "hold" and any(sensor_failed(c.sensor, ctx) for c in plan.conditions):
                    return Outcome("hold", detail="sensor_failed")
                return Outcome("nothing", detail="not_triggered")
            effect = plan.effect
            if effect.kind == "position":
                return Outcome("position", position=effect.position, detail="triggered")
            if effect.kind == "hold":
                return Outcome("hold", detail="triggered")
            return Outcome(
                "limit", min_position=effect.min_position, max_position=effect.max_position, detail="triggered"
            )
    raise TypeError(f"Unknown plan type: {type(plan)!r}")


def started_since(plans, ctx: Context, since: datetime) -> bool:
    """Whether a time window of one of these effective plans has started after ``since`` (up to now).

    This is what ends a pause: a plan that starts. A window that ends does not."""
    today = ctx.now.date()
    day = max(since.astimezone(ctx.now.tzinfo).date(), today - timedelta(days=31)) - timedelta(days=1)
    while day <= today:
        for effective in plans:
            window = plan_window(effective.plan, ctx, day)
            if window is not None and since < window[0] <= ctx.now:
                return True
        day += timedelta(days=1)
    return False
