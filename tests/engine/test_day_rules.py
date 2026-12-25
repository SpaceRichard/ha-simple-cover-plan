from datetime import date, time

from custom_components.simple_cover_plan.engine import DateRule, DayTypeResolver
from custom_components.simple_cover_plan.engine.models import Condition, DayType, SchedulePlan, SpecialPlan, SunPlan, TimeRow, TimeSpec, at
from custom_components.simple_cover_plan.engine.plans import sun_conditions_met
from custom_components.simple_cover_plan.engine.preview import plan_window
from tests.conftest import FakeSun, dt, make_ctx, night_plan


def test_date_rules_once_and_yearly() -> None:
    yearly = DateRule(12, 24)
    once = DateRule(5, 1, 2026)
    assert yearly.matches(date(2026, 12, 24)) and yearly.matches(date(2031, 12, 24))
    assert once.matches(date(2026, 5, 1)) and not once.matches(date(2027, 5, 1))


def test_rank_with_rules_and_custom_weekend() -> None:
    resolver = DayTypeResolver(
        holidays=[(date(2026, 8, 3), date(2026, 9, 14))],
        special_rules=[DateRule(8, 5, name="special")],
        holiday_rules=[DateRule(8, 6), DateRule(12, 25)],
        weekend_days=(4, 5),  # Friday and Saturday
    )
    assert resolver.day_type(date(2026, 8, 5)) is DayType.SPECIAL_DAY  # beats school holidays
    assert resolver.day_type(date(2026, 8, 6)) is DayType.SCHOOL_HOLIDAYS  # school holidays beat public holidays
    assert resolver.day_type(date(2026, 12, 25)) is DayType.PUBLIC_HOLIDAY
    assert resolver.day_type(date(2026, 3, 13)) is DayType.WEEKEND  # a Friday
    assert resolver.day_type(date(2026, 3, 15)) is DayType.WORKDAY  # a Sunday


def test_sun_conditions_combine_any_or_all() -> None:
    sensors = {"t": 25.0, "l": 100.0}
    conditions = (Condition("t", ">=", 20.0), Condition("l", ">=", 30000.0))
    ctx = make_ctx(dt(2026, 7, 7, 12), sensors=sensors)
    assert not sun_conditions_met(SunPlan("s", "S", conditions=conditions), ctx)
    assert sun_conditions_met(SunPlan("s", "S", conditions=conditions, combine="any"), ctx)
    cold = make_ctx(dt(2026, 7, 7, 12), sensors={"t": 5.0, "l": 1.0})
    assert not sun_conditions_met(SunPlan("s", "S", conditions=conditions, combine="any"), cold)
    assert sun_conditions_met(SunPlan("s", "S", conditions=conditions[:1], combine="any"), ctx)  # only one set


def test_invalid_combine_is_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        SunPlan("s", "S", combine="both")


def test_plan_window_for_schedule_with_sun_event() -> None:
    plan = SchedulePlan("p", "P", {DayType.WORKDAY: TimeRow(TimeSpec(sun_event="sunset", offset_min=-30), at(7))})
    ctx = make_ctx(dt(2026, 3, 11, 9), sun=FakeSun(events={"sunset": time(17, 40), "sunrise": time(6, 0)}))
    start, end = plan_window(plan, ctx, date(2026, 3, 11))
    assert (start.strftime("%H:%M"), end.strftime("%Y-%m-%d %H:%M")) == ("17:10", "2026-03-12 07:00")


def test_plan_window_for_special_plan_respects_date_range() -> None:
    plan = SpecialPlan("f", "F", (12, 1), (1, 6), TimeRow(at(17), at(21)))
    ctx = make_ctx(dt(2026, 12, 15, 9))
    assert plan_window(plan, ctx, date(2026, 12, 15)) is not None
    assert plan_window(plan, ctx, date(2026, 7, 15)) is None
    assert plan_window(SunPlan("s", "S"), ctx, date(2026, 12, 15)) is None


def test_plan_window_uses_the_day_types_row() -> None:
    ctx = make_ctx(dt(2026, 3, 11, 9))
    start, end = plan_window(night_plan(), ctx, date(2026, 3, 14))  # Saturday: weekend row, 20:00 to 08:30
    assert (start.strftime("%H:%M"), end.strftime("%H:%M")) == ("20:00", "08:30")
