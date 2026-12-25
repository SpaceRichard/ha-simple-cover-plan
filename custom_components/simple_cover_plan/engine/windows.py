"""Time windows of schedules and special plans (including windows across midnight)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta

from .context import Context
from .models import FALLBACK, DayType, TimeRow


def row_for(rows: Mapping[DayType, TimeRow], day: date, ctx: Context) -> TimeRow | None:
    """Pick the row for a day, with fallbacks. AWAY is live state and applies to all days."""
    if ctx.absent and DayType.AWAY in rows:
        return rows[DayType.AWAY]
    for day_type in FALLBACK[ctx.day_types.day_type(day)]:
        if day_type in rows:
            return rows[day_type]
    return None


def window_starting(
    rows: Mapping[DayType, TimeRow], ctx: Context, start_date: date, key: str = ""
) -> tuple[datetime, datetime] | None:
    """The window that starts on ``start_date`` (it may end on the next day), or None.

    The start time follows the day type of the day it occurs on; the end time follows the day type
    of the day its own end falls on (so a Friday evening window ends by the Saturday row).
    """
    tz = ctx.now.tzinfo
    assert tz is not None
    row = row_for(rows, start_date, ctx)
    if row is None:
        return None
    start = row.start.resolve(start_date, ctx.sun, tz, f"{key}:start")
    if start is None:
        return None
    end = row.end.resolve(start_date, ctx.sun, tz, f"{key}:end")
    if end is None or end <= start:
        end_date = start_date + timedelta(days=1)
        end_row = row_for(rows, end_date, ctx)
        end = end_row.end.resolve(end_date, ctx.sun, tz, f"{key}:end") if end_row else None
        if end is None or end <= start:
            return None
    return start, end


def in_window(
    rows: Mapping[DayType, TimeRow],
    ctx: Context,
    start_filter: Callable[[date], bool] | None = None,
    key: str = "",
) -> bool:
    """Return whether ``ctx.now`` lies inside a window that started yesterday or today."""
    now = ctx.now
    for start_date in (now.date() - timedelta(days=1), now.date()):
        if start_filter is not None and not start_filter(start_date):
            continue
        window = window_starting(rows, ctx, start_date, key)
        if window is not None and window[0] <= now < window[1]:
            return True
    return False


def month_day_in_range(day: date, start: tuple[int, int], end: tuple[int, int]) -> bool:
    """Recurring date range, also across New Year (for example 1 Dec to 6 Jan)."""
    md = (day.month, day.day)
    if start <= end:
        return start <= md <= end
    return md >= start or md <= end
