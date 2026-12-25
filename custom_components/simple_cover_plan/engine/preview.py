"""Preview: when does a plan act? Used by the panel and the status explanation."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .context import Context
from .models import AnyPlan, DayType, SchedulePlan, SpecialPlan
from .windows import month_day_in_range, open_until, window_starting

SCHEDULE_HORIZON_DAYS = 14
SPECIAL_HORIZON_DAYS = 400


def plan_window(plan: AnyPlan, ctx: Context, day: date) -> tuple[datetime, datetime] | None:
    """The window of a schedule or special plan that starts on ``day``. Other plans have none."""
    if isinstance(plan, SchedulePlan):
        return window_starting(plan.rows, ctx, day, plan.id)
    if isinstance(plan, SpecialPlan):
        if not month_day_in_range(day, plan.date_start, plan.date_end):
            return None
        return window_starting({DayType.WORKDAY: plan.row}, ctx, day, plan.id)
    return None


def next_window(plan: AnyPlan, ctx: Context) -> tuple[datetime, datetime] | None:
    """The window that is active now, or else the next one that starts."""
    if not isinstance(plan, (SchedulePlan, SpecialPlan)):
        return None
    horizon = SPECIAL_HORIZON_DAYS if isinstance(plan, SpecialPlan) else SCHEDULE_HORIZON_DAYS
    today = ctx.now.date()
    for offset in range(-1, horizon):
        window = plan_window(plan, ctx, today + timedelta(days=offset))
        if window is not None and (window[1] or open_until(window[0])) > ctx.now:
            return window
    return None
