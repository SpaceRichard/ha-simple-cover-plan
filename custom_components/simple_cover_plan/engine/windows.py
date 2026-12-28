"""Time windows of schedules and special plans (including windows across midnight)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, time, timedelta

from .context import Context
from .models import DayType, Stage, TimeRow


def row_for(rows: Mapping[DayType, TimeRow], day: date, ctx: Context) -> TimeRow | None:
    """The row of the highest day type that applies and has a row. Away is live state."""
    for day_type in ctx.day_types.applicable(day, ctx.absent):
        if day_type in rows:
            return rows[day_type]
    return None


def _inverted(row: TimeRow, start: datetime, end: datetime) -> bool:
    """A sun time moved the end before the start within the same half of the day (06:00 until a
    sunrise at 04:50). That is an empty window for this day, not an overnight one."""
    uses_sun = row.start.sun_event is not None or (row.end is not None and row.end.sun_event is not None)
    return uses_sun and (start.hour < 12) == (end.hour < 12)


def window_starting(
    rows: Mapping[DayType, TimeRow], ctx: Context, start_date: date, key: str = ""
) -> tuple[datetime, datetime | None] | None:
    """The window that starts on ``start_date`` (it may end on the next day), or None.

    The start time follows the day type of the day it occurs on; the end time follows the day type
    of the day its own end falls on (so a Friday evening window ends by the Saturday row). An end of
    None means "no action": the window has no opening.
    """
    tz = ctx.now.tzinfo
    assert tz is not None
    row = row_for(rows, start_date, ctx)
    if row is None:
        return None
    start = row.start.resolve(start_date, ctx.sun, tz, f"{key}:start")
    if start is None:
        return None
    end = row.end.resolve(start_date, ctx.sun, tz, f"{key}:end") if row.end else None
    if end is not None and end <= start and _inverted(row, start, end):
        return None
    if end is None or end <= start:
        end_date = start_date + timedelta(days=1)
        end_row = row_for(rows, end_date, ctx)
        if end_row is None:
            return None
        if end_row.end is None:
            return start, None
        end = end_row.end.resolve(end_date, ctx.sun, tz, f"{key}:end")
        if end is None or end <= start:
            return None
    return start, end


def open_until(start: datetime) -> datetime:
    """A window without an end holds the position until midnight; after that the plan only keeps
    the cover where it is until its next start."""
    return datetime.combine(start.date() + timedelta(days=1), time(0), tzinfo=start.tzinfo)


def window_state(
    rows: Mapping[DayType, TimeRow],
    ctx: Context,
    start_filter: Callable[[date], bool] | None = None,
    key: str = "",
    stage: Stage | None = None,
) -> str:
    """``in`` a window, ``stage`` (first step of a staged opening), ``keep`` after a window without
    an end, or ``out``."""
    now = ctx.now
    state = "out"
    for start_date in (now.date() - timedelta(days=1), now.date()):
        if start_filter is not None and not start_filter(start_date):
            continue
        window = window_starting(rows, ctx, start_date, key)
        if window is None or now < window[0]:
            continue
        start, end = window
        if now < (end or open_until(start)):
            return "in"
        if end is None:
            state = "keep"
        else:
            state = "stage" if stage is not None and now < stage.until(end) else "out"
    return state


def month_day_in_range(day: date, start: tuple[int, int], end: tuple[int, int]) -> bool:
    """Recurring date range, also across New Year (for example 1 Dec to 6 Jan)."""
    md = (day.month, day.day)
    if start <= end:
        return start <= md <= end
    return md >= start or md <= end
