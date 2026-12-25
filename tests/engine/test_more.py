from custom_components.simple_cover_plan.engine import resolve, should_drive
from custom_components.simple_cover_plan.engine.models import (
    Condition,
    DayType,
    SchedulePlan,
    SunPlan,
    TimeRow,
    at,
)
from custom_components.simple_cover_plan.engine.resolve import DecisionKind
from custom_components.simple_cover_plan.engine.plans import sun_conditions_met
from custom_components.simple_cover_plan.engine import DayTypeResolver
from tests.conftest import build, dt, house, make_ctx, night_plan, storm
from datetime import timedelta
import pytest


def test_house_and_cover_switch_off(south):
    model = build([south], [night_plan()], [house("night")])
    assert resolve(south, model, make_ctx(dt(2026, 3, 11, 6, 30), house_enabled=False)).kind is DecisionKind.OFF
    from dataclasses import replace

    off = replace(south, enabled=False)
    model = build([off], [night_plan()], [house("night")])
    assert resolve(off, model, make_ctx(dt(2026, 3, 11, 6, 30))).kind is DecisionKind.OFF


def test_public_holiday_falls_back_to_weekend_row(south):
    plan = SchedulePlan(
        "p", "P",
        {DayType.WORKDAY: TimeRow(at(19), at(7)), DayType.WEEKEND: TimeRow(at(20), at(9))},
        position=0,
    )  # fmt: skip
    model = build([south], [plan], [house("p")])
    day_types = DayTypeResolver(public_holiday=lambda d: d == dt(2026, 5, 14).date())  # public holiday on a Thursday
    ctx = make_ctx(dt(2026, 5, 14, 8, 0), day_types=day_types)
    assert resolve(south, model, ctx).position == 0  # weekend row: window until 09:00


def test_sun_release_season_temperature_light():
    plan = SunPlan(
        "s", "S", season=((4, 1), (9, 30)),
        conditions=(Condition("t", ">=", 20.0), Condition("l", ">=", 30000)),
    )  # fmt: skip
    ok = make_ctx(dt(2026, 7, 7, 12), sensors={"t": 24.0, "l": 50000})
    assert sun_conditions_met(plan, ok)
    assert not sun_conditions_met(plan, make_ctx(dt(2026, 12, 7, 12), sensors={"t": 24.0, "l": 50000}))  # season
    assert not sun_conditions_met(plan, make_ctx(dt(2026, 7, 7, 12), sensors={"t": 15.0, "l": 50000}))  # too cool
    assert not sun_conditions_met(plan, make_ctx(dt(2026, 7, 7, 12), sensors={"t": 24.0}))  # sensor missing
    assert sun_conditions_met(SunPlan("x", "X"), make_ctx(dt(2026, 7, 7, 12)))  # no condition


def test_protection_sensor_failure_counts_as_active_after_30_min(south):
    model = build([south], [storm()], [house("storm")])
    now = dt(2026, 3, 11, 12, 0)
    since = {"sensor.wind": now - timedelta(minutes=10)}
    assert resolve(south, model, make_ctx(now, sensors={"sensor.wind": None}, unavailable_since=since)).position == 100
    since = {"sensor.wind": now - timedelta(minutes=31)}
    assert resolve(south, model, make_ctx(now, sensors={"sensor.wind": None}, unavailable_since=since)).position == 0


def test_debounced_results_take_precedence_over_raw_values(south):
    model = build([south], [storm()], [house("storm")])
    ctx = make_ctx(dt(2026, 3, 11, 12), sensors={"sensor.wind": 10.0}, triggered={"storm": True})
    assert resolve(south, model, ctx).position == 0


@pytest.mark.parametrize(
    ("current", "target", "last", "delta", "expected"),
    [
        (100, 0, 100, 10, True),    # target changed, far away
        (100, 0, 0, 10, False),     # target unchanged
        (5, 0, 100, 10, True),      # end position is always reached
        (50, 55, 50, 10, False),    # below minimum delta
        (50, 60, 50, 10, True),     # exactly the minimum delta
        (None, 40, None, 10, True), # position unknown
        (40, 40, 100, 10, False),   # already there
    ],
)
def test_should_drive(current, target, last, delta, expected):
    assert should_drive(current, target, last, delta) is expected
