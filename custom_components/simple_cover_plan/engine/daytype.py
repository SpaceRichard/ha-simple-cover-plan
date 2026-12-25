"""Day type: special day > school holidays > public holiday > weekend > workday."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from datetime import date

from .models import DayType


@dataclass(frozen=True)
class DateRule:
    """A date, once (with a year) or every year (without a year)."""

    month: int
    day: int
    year: int | None = None
    name: str = ""

    def matches(self, day: date) -> bool:
        return day.month == self.month and day.day == self.day and (self.year is None or day.year == self.year)


@dataclass
class DayTypeResolver:
    holidays: Sequence[tuple[date, date]] = ()  # school holidays, both days inclusive
    public_holiday: Callable[[date], bool] | None = None  # e.g. from a workday sensor
    special_days: Collection[date] = field(default_factory=set)  # set by the service
    special_rules: Sequence[DateRule] = ()
    holiday_rules: Sequence[DateRule] = ()
    weekend_days: Collection[int] = (5, 6)  # Monday = 0

    def day_type(self, day: date) -> DayType:
        """Base day type of a date. ``AWAY`` is live state and handled by the context."""
        if day in self.special_days or any(rule.matches(day) for rule in self.special_rules):
            return DayType.SPECIAL_DAY
        if any(start <= day <= end for start, end in self.holidays):
            return DayType.SCHOOL_HOLIDAYS
        if (self.public_holiday is not None and self.public_holiday(day)) or any(
            rule.matches(day) for rule in self.holiday_rules
        ):
            return DayType.PUBLIC_HOLIDAY
        if day.weekday() in self.weekend_days:
            return DayType.WEEKEND
        return DayType.WORKDAY
