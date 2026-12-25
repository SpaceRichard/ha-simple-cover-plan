"""Conditions, sun plan modes, random times, default action, next windows and migration."""

from __future__ import annotations

from datetime import date, time, timedelta

import pytest

from custom_components.simple_cover_plan.engine import DecisionKind, model_from_dict, resolve
from custom_components.simple_cover_plan.engine.models import (
    Condition,
    Cover,
    DayType,
    SchedulePlan,
    SpecialPlan,
    SunPlan,
    TimeRow,
    TimeSpec,
    at,
)
from custom_components.simple_cover_plan.engine.plans import compare, conditions_met, protection_active
from custom_components.simple_cover_plan.engine.preview import next_window
from custom_components.simple_cover_plan.engine.solar import shading_position
from tests.conftest import FakeSun, TZ, build, dt, house, make_ctx, night_plan, storm


@pytest.mark.parametrize(
    ("value", "op", "target", "expected"),
    [
        ("20", ">=", 20, True), ("19.9", ">=", 20, False), ("5", "<", 6, True), ("5", "<=", 5, True),
        ("5", ">", 5, False), ("5", "=", 5.0, True), ("5", "!=", 5, False),
        ("on", "=", "on", True), ("on", "!=", "off", True), ("home", "<", "z", False),
    ],
)  # fmt: skip
def test_compare(value, op, target, expected):
    assert compare(value, op, target) is expected


def test_conditions_all_any_and_fail_safe():
    conditions = (Condition("a", ">", 1), Condition("b", "=", "on"))
    ctx = make_ctx(dt(2026, 3, 11, 12), sensors={"a": "5", "b": "off"})
    assert not conditions_met(conditions, "all", ctx, fail_safe=False)
    assert conditions_met(conditions, "any", ctx, fail_safe=False)
    assert not conditions_met((), "all", ctx, fail_safe=False)
    gone = make_ctx(dt(2026, 3, 11, 12), sensors={"a": None}, unavailable_since={"a": dt(2026, 3, 11, 11, 0)})
    assert conditions_met((Condition("a", ">", 1),), "all", gone, fail_safe=True)
    assert not conditions_met((Condition("a", ">", 1),), "all", gone, fail_safe=False)


def test_protection_with_two_sensors_any(south):
    plan = storm()
    plan = type(plan)(plan.id, plan.name, (Condition("w", ">", 60), Condition("r", "=", "on")), plan.effect, combine="any")
    ctx = make_ctx(dt(2026, 3, 11, 12), sensors={"w": 5, "r": "on"})
    assert protection_active(plan, ctx)


def _sun_cover(**kw) -> Cover:
    return Cover(id="c", entity="cover.c", orientation="S", **kw)


def test_fixed_sun_plan_uses_the_fixed_position_when_the_sun_is_in_view(south):
    plan = SunPlan("sun", "Sun", mode="fixed", fixed_position=30)
    model = build([south], [plan], [house("sun")])
    inside = resolve(south, model, make_ctx(dt(2026, 7, 7, 12), sun=FakeSun(180, 60)))
    assert (inside.position, inside.plan_id) == (30, "sun")
    outside = resolve(south, model, make_ctx(dt(2026, 7, 7, 12), sun=FakeSun(90, 60)))
    assert outside.plan_id is None and outside.position == 100


def test_fixed_sun_plan_respects_plan_and_cover_minimum():
    plan = SunPlan("sun", "Sun", mode="fixed", fixed_position=30, min_position=40)
    cover = _sun_cover(min_position=60)
    model = build([cover], [plan], [house("sun")])
    ctx = make_ctx(dt(2026, 7, 7, 12), sun=FakeSun(180, 60))
    assert resolve(cover, model, ctx).position == 60  # the highest minimum wins
    cover = _sun_cover()
    assert resolve(cover, build([cover], [plan], [house("sun")]), ctx).position == 40


def test_computed_sun_plan_never_goes_below_the_plan_minimum():
    cover = _sun_cover()
    assert shading_position(cover, 180, 40) == 3
    assert shading_position(cover, 180, 40, min_position=25) == 25
    plan = SunPlan("sun", "Sun", min_position=25)
    decision = resolve(cover, build([cover], [plan], [house("sun")]), make_ctx(dt(2026, 7, 7, 12), sun=FakeSun(180, 40)))
    assert decision.position == 25


def test_default_action_keep_gives_a_keep_decision(south):
    model = build([south], [night_plan()], [house("night")])
    day = resolve(south, model, make_ctx(dt(2026, 3, 11, 12), default_action="keep"))
    assert day.kind is DecisionKind.KEEP and day.reason == "default_keep" and day.position is None
    night = resolve(south, model, make_ctx(dt(2026, 3, 11, 22), default_action="keep"))
    assert night.kind is DecisionKind.POSITION and night.position == 0
    assert resolve(south, model, make_ctx(dt(2026, 3, 11, 12))).position == 100  # default "open"


def test_random_time_is_stable_per_day_and_stays_in_bounds():
    spec = TimeSpec(sun_event="sunset", random_min=30, earliest=time(18, 50), latest=time(19, 20))
    sun = FakeSun(events={"sunset": time(19, 0)})
    day = date(2026, 3, 11)
    first = spec.resolve(day, sun, TZ, "plan:start")
    assert first == spec.resolve(day, sun, TZ, "plan:start")  # stable
    results = {spec.resolve(day + timedelta(days=i), sun, TZ, "plan:start").strftime("%H:%M") for i in range(40)}
    assert len(results) > 3  # varies from day to day
    assert all("18:50" <= r <= "19:20" for r in results)
    assert spec.resolve(day, sun, TZ, "other:start") is not None
    with pytest.raises(ValueError):
        TimeSpec(fixed=time(19, 0), random_min=500)


def test_random_start_in_a_schedule_is_used_consistently(south):
    rows = {DayType.WORKDAY: TimeRow(TimeSpec(fixed=time(19, 0), random_min=20), at(7))}
    plan = SchedulePlan("p", "P", rows)
    model = build([south], [plan], [house("p")])
    start = next_window(plan, make_ctx(dt(2026, 3, 11, 12)))[0]
    assert abs((start - dt(2026, 3, 11, 19, 0)).total_seconds()) <= 20 * 60
    before = resolve(south, model, make_ctx(start - timedelta(minutes=1)))
    at_start = resolve(south, model, make_ctx(start))
    assert (before.position, at_start.position) == (100, 0)


def test_next_window_active_next_and_special_plan():
    ctx = make_ctx(dt(2026, 3, 11, 12))
    start, end = next_window(night_plan(), ctx)
    assert (start.strftime("%d %H:%M"), end.strftime("%d %H:%M")) == ("11 19:00", "12 07:00")
    active = make_ctx(dt(2026, 3, 11, 22))
    assert next_window(night_plan(), active)[0].strftime("%d %H:%M") == "11 19:00"  # active window
    plan = SpecialPlan("f", "F", (12, 1), (1, 6), TimeRow(at(17), at(21)))
    assert next_window(plan, ctx)[0].strftime("%Y-%m-%d") == "2026-12-01"
    assert next_window(SunPlan("s", "S"), ctx) is None


def test_old_models_are_migrated_to_conditions():
    data = {
        "plans": [
            {"id": "s", "type": "sun", "temp_sensor": "sensor.t", "temp_min": 20, "lux_sensor": "sensor.l", "lux_min": 30000},
            {"id": "p", "type": "protection", "trigger": {"sensor": "sensor.w", "above": 60, "below": None, "state_equals": None},
             "effect": {"kind": "hold"}},
            {"id": "q", "type": "protection", "trigger": {"sensor": "sensor.x", "state_equals": "on"}, "effect": {"kind": "hold"}},
        ]
    }  # fmt: skip
    model = model_from_dict(data)
    sun = model.plans["s"]
    assert [(c.sensor, c.op, c.value) for c in sun.conditions] == [("sensor.t", ">=", 20), ("sensor.l", ">=", 30000)]
    assert [(c.sensor, c.op, c.value) for c in model.plans["p"].conditions] == [("sensor.w", ">", 60)]
    assert [(c.sensor, c.op, c.value) for c in model.plans["q"].conditions] == [("sensor.x", "=", "on")]


def test_missing_row_falls_back_to_the_next_applicable_day_type():
    from custom_components.simple_cover_plan.engine import DayTypeResolver

    holidays = [(date(2026, 12, 23), date(2027, 1, 8))]
    rows = {DayType.WORKDAY: TimeRow(at(19), at(7)), DayType.WEEKEND: TimeRow(at(20), at(9))}
    plan = SchedulePlan("p", "P", rows)
    model = build([_sun_cover()], [plan], [house("p")])
    cover = _sun_cover()
    resolver = DayTypeResolver(holidays=holidays)
    # Saturday in the school holidays, no holiday row: the weekend row applies (until 09:00)
    assert resolve(cover, model, make_ctx(dt(2026, 12, 26, 8, 0), day_types=resolver)).position == 0
    # Friday in the school holidays: workday row, open after 07:00
    assert resolve(cover, model, make_ctx(dt(2026, 12, 25, 8, 0), day_types=resolver)).position == 100
    assert resolver.applicable(date(2026, 12, 26), absent=True) == [DayType.SCHOOL_HOLIDAYS, DayType.AWAY, DayType.WEEKEND, DayType.WORKDAY]


def test_fixed_times_ignore_bounds():
    spec = TimeSpec(fixed=time(19, 0), earliest=time(20, 0))
    assert spec.resolve(date(2026, 3, 11), FakeSun(), TZ).hour == 19
