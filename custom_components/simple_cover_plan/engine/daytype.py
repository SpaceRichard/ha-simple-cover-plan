"""Day types of a date and their order of precedence."""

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

    def applicable(self, day: date, absent: bool = False) -> list[DayType]:
        """Every day type that applies, highest first. A schedule uses the first one it has a row for:
        special day > public holiday > school holidays > away > weekend > workday.
        A public holiday also counts as weekend; workday is always the last resort."""
        public = (self.public_holiday is not None and self.public_holiday(day)) or any(
            rule.matches(day) for rule in self.holiday_rules
        )
        checks = (
            (DayType.SPECIAL_DAY, day in self.special_days or any(r.matches(day) for r in self.special_rules)),
            (DayType.PUBLIC_HOLIDAY, public),
            (DayType.SCHOOL_HOLIDAYS, any(start <= day <= end for start, end in self.holidays)),
            (DayType.AWAY, absent),
            (DayType.WEEKEND, public or day.weekday() in self.weekend_days),
        )
        return [day_type for day_type, applies in checks if applies] + [DayType.WORKDAY]

    def day_type(self, day: date, absent: bool = False) -> DayType:
        """The highest day type of a date."""
        return self.applicable(day, absent)[0]
