"""The 20 test cases from section 10 of the concept (test case N = number in the table of the concept)."""

from __future__ import annotations

import random
from datetime import timedelta

from custom_components.simple_cover_plan.engine import (
    DayTypeResolver,
    Debouncer,
    Pause,
    check_position,
    effective_plans,
    resolve,
    schedule_drives,
    should_drive,
)
from custom_components.simple_cover_plan.engine.models import (
    TARGET_GROUP,
    Assignment,
    Cover,
    DayType,
    Group,
    SchedulePlan,
    SpecialPlan,
    SunPlan,
    Target,
    TimeRow,
    TimeSpec,
    at,
)
from custom_components.simple_cover_plan.engine.resolve import DecisionKind
from tests.conftest import (
    FakeSun,
    alarm,
    build,
    dt,
    frost_hold,
    frost_limit,
    house,
    make_ctx,
    night_plan,
    storm,
)

WED = (2026, 3, 11)       # Wednesday, workday
TUE_SUMMER = (2026, 7, 7)  # Tuesday
FERIEN = [(dt(2026, 8, 3).date(), dt(2026, 9, 14).date())]


def _model(cover, *plans, assignments=None, **kw):
    return build([cover], list(plans), assignments if assignments is not None else [house(p.id) for p in plans], **kw)


def test_01_workday_night(south):
    model = _model(south, night_plan())
    d = resolve(south, model, make_ctx(dt(*WED, 6, 30)))
    assert (d.kind, d.position, d.plan_id) == (DecisionKind.POSITION, 0, "night")


def test_02_school_holiday_window_ends_at_0830(south):
    model = _model(south, night_plan())
    ctx = make_ctx(dt(2026, 8, 4, 8, 0), day_types=DayTypeResolver(holidays=FERIEN))
    assert resolve(south, model, ctx).position == 0
    ctx = make_ctx(dt(2026, 8, 4, 8, 31), day_types=DayTypeResolver(holidays=FERIEN))
    assert resolve(south, model, ctx).position == 100


def test_03_sun_protection_south_78_percent(south):
    model = _model(south, SunPlan("sun", "Sun"))
    ctx = make_ctx(dt(*TUE_SUMMER, 12, 0), sun=FakeSun(180, 60))
    d = resolve(south, model, ctx)
    assert (d.position, d.plan_id) == (78, "sun")


def test_04_sun_outside_view_range_falls_back_to_open(south):
    model = _model(south, SunPlan("sun", "Sun"))
    d = resolve(south, model, make_ctx(dt(*TUE_SUMMER, 12, 0), sun=FakeSun(90, 30)))
    assert (d.position, d.plan_id, d.reason) == (100, None, "default")


def test_05_schedule_beats_sun_protection(east):
    model = _model(east, night_plan(), SunPlan("sun", "Sun"))
    d = resolve(east, model, make_ctx(dt(*TUE_SUMMER, 6, 50), sun=FakeSun(100, 25)))
    assert (d.position, d.plan_id) == (0, "night")
    assert [c.outcome for c in d.chain] == ["position", "overruled"]


def test_06_frost_hold_and_catch_up(south):
    model = _model(south, night_plan(), frost_hold())
    frozen = make_ctx(dt(*WED, 19, 30), sensors={"sensor.aussen": -2.0})
    d = resolve(south, model, frozen)
    assert d.kind is DecisionKind.HOLD and d.plan_id == "frost"
    thawed = make_ctx(dt(*WED, 19, 40), sensors={"sensor.aussen": 3.0})
    d = resolve(south, model, thawed)
    assert d.position == 0
    assert should_drive(current=100, target=0, last_target=100, min_delta=10)  # target is caught up


def test_07_alarm_breaks_pause(south):
    model = _model(south, night_plan(), alarm())
    now = dt(*WED, 12, 0)
    pauses = {south.id: Pause(started=now)}
    calm = resolve(south, model, make_ctx(now, pauses=pauses, sensors={"binary_sensor.alarm": "off"}))
    assert calm.kind is DecisionKind.PAUSED
    ring = resolve(south, model, make_ctx(now, pauses=pauses, sensors={"binary_sensor.alarm": "on"}))
    assert (ring.kind, ring.position, ring.plan_id) == (DecisionKind.POSITION, 100, "alarm")


def test_08_special_plan_keeps_open_until_2100(south):
    festive = SpecialPlan("festive", "Festive", (12, 1), (1, 6), TimeRow(at(17), at(21)), position=100)
    model = _model(south, night_plan(), festive)
    d = resolve(south, model, make_ctx(dt(2026, 12, 15, 20, 0)))
    assert (d.position, d.plan_id) == (100, "festive")
    d = resolve(south, model, make_ctx(dt(2026, 12, 15, 21, 0)))
    assert (d.position, d.plan_id) == (0, "night")
    d = resolve(south, model, make_ctx(dt(2026, 7, 15, 20, 0)))  # outside the date range
    assert (d.position, d.plan_id) == (0, "night")


def test_09_manual_move_pauses_until_plan_change(south):
    model = _model(south, night_plan())
    pause = Pause(started=dt(*WED, 10, 0), until_plan_change=True, source_plan_id=None)
    for hour, minute in ((10, 5), (12, 0), (18, 59)):
        d = resolve(south, model, make_ctx(dt(*WED, hour, minute), pauses={south.id: pause}))
        assert d.kind is DecisionKind.PAUSED and not d.pause_expired
    d = resolve(south, model, make_ctx(dt(*WED, 19, 0), pauses={south.id: pause}))
    assert (d.kind, d.position, d.pause_expired) == (DecisionKind.POSITION, 0, True)


def test_10_group_drive_gap_15_seconds():
    covers = [Cover(id=f"c{i}", entity=f"cover.example_{i}", orientation="S") for i in (1, 2, 3)]
    group = Group("og", "Upper floor", members=("c1", "c2", "c3"), drive_gap_s=15)
    model = build(covers, [night_plan()], [Assignment("a1", Target(TARGET_GROUP, "og"), "night")], [group])
    ctx = make_ctx(dt(*WED, 19, 0))
    decisions = {c.id: resolve(c, model, ctx) for c in covers}
    commands = schedule_drives(decisions, model)
    assert [(c.cover_id, c.delay_s) for c in commands] == [("c1", 0), ("c2", 15), ("c3", 30)]


def test_10b_random_offset_stays_in_range():
    covers = [Cover(id=f"c{i}", entity=f"cover.example_{i}") for i in (1, 2, 3, 4)]
    group = Group("og", members=("c1", "c2", "c3", "c4"), drive_gap_s=15, random_s=5)
    model = build(covers, [night_plan()], [Assignment("a1", Target(TARGET_GROUP, "og"), "night")], [group])
    ctx = make_ctx(dt(*WED, 19, 0))
    decisions = {c.id: resolve(c, model, ctx) for c in covers}
    delays = [c.delay_s for c in schedule_drives(decisions, model, random.Random(1))]
    assert delays == sorted(delays) and delays[0] == 0
    gaps = [b - a for a, b in zip(delays, delays[1:])]
    assert all(10 <= g <= 20 for g in gaps)


def test_11_group_sets_sun_slot_to_none():
    og = Cover(id="og1", entity="cover.example_og1", orientation="S")
    eg = Cover(id="eg1", entity="cover.example_eg1", orientation="S")
    group = Group("og", members=("og1",))
    assignments = [house("sun"), Assignment("keiner_og", Target(TARGET_GROUP, "og"), None, slot="sun")]
    model = build([og, eg], [SunPlan("sun", "Sun")], assignments, [group])
    assert effective_plans(og, model)[0] == []
    assert [e.plan.id for e in effective_plans(eg, model)[0]] == ["sun"]


def test_12_without_holiday_data_workday_or_weekend():
    resolver = DayTypeResolver(holidays=[])
    assert resolver.day_type(dt(2026, 8, 4).date()) is DayType.WORKDAY
    assert resolver.day_type(dt(2026, 8, 8).date()) is DayType.WEEKEND


def test_13_two_groups_two_schedules_conflict(south):
    early = SchedulePlan("early", "Early", {DayType.WORKDAY: TimeRow(at(18), at(6))})
    late = SchedulePlan("late", "Late", {DayType.WORKDAY: TimeRow(at(21), at(7))})
    groups = [Group("g1", members=(south.id,)), Group("g2", members=(south.id,))]

    def model_with(p1, p2):
        return build(
            [south], [early, late],
            [Assignment("a1", Target(TARGET_GROUP, "g1"), "early", priority=p1),
             Assignment("a2", Target(TARGET_GROUP, "g2"), "late", priority=p2)],
            groups,
        )  # fmt: skip

    plans, conflicts = effective_plans(south, model_with(40, 50))
    assert [e.plan.id for e in plans] == ["late"] and len(conflicts) == 1
    plans, _ = effective_plans(south, model_with(40, 40))
    assert [e.plan.id for e in plans] == ["early"]  # tie: the one created first


def test_14_restart_keeps_pause(south):
    model = _model(south, night_plan())
    pause = Pause(started=dt(*WED, 10, 0), until=dt(*WED, 14, 0))
    restored = Pause.from_dict(pause.to_dict())
    assert restored == pause
    d = resolve(south, model, make_ctx(dt(*WED, 11, 0), pauses={south.id: restored}))
    assert d.kind is DecisionKind.PAUSED
    d = resolve(south, model, make_ctx(dt(*WED, 14, 0), pauses={south.id: restored}))
    assert d.pause_expired


def test_15_frost_min_position_limits_schedule(south):
    model = _model(south, night_plan(), frost_limit())
    d = resolve(south, model, make_ctx(dt(*WED, 19, 30), sensors={"sensor.aussen": -2.0}))
    assert (d.position, d.plan_id, d.limits.min_position) == (10, "night", 10)
    d = resolve(south, model, make_ctx(dt(*WED, 19, 30), sensors={"sensor.aussen": 5.0}))
    assert d.position == 0


def test_16_storm_beats_frost_limit(south):
    model = _model(south, frost_limit(), storm())
    sensors = {"sensor.aussen": -2.0, "sensor.wind": 80.0}
    d = resolve(south, model, make_ctx(dt(*WED, 12, 0), sensors=sensors))
    assert (d.position, d.plan_id, d.limits.min_position) == (0, "storm", None)


def test_17_away_row_after_grace_period(south):
    rows = {
        DayType.WORKDAY: TimeRow(at(19), at(7)),
        DayType.AWAY: TimeRow(at(8), at(18)),
    }
    model = _model(south, SchedulePlan("night", "Night", rows, position=0))
    tracker = Debouncer(on_delay=timedelta(minutes=30))
    start = dt(*WED, 11, 0)
    assert tracker.update(start, True) is False
    assert tracker.update(start + timedelta(minutes=29), True) is False
    absent = tracker.update(start + timedelta(minutes=30), True)
    assert absent is True
    assert resolve(south, model, make_ctx(dt(*WED, 12, 0), absent=absent)).position == 0
    assert resolve(south, model, make_ctx(dt(*WED, 12, 0), absent=False)).position == 100


def test_18_schedule_at_sunset_minus_30(south):
    plan = SchedulePlan("evening", "Evening", {DayType.WORKDAY: TimeRow(TimeSpec(sun_event="sunset", offset_min=-30), at(7))})
    model = _model(south, plan)
    sun = FakeSun(events={"sunset": at(16, 40).fixed, "sunrise": at(8, 0).fixed})
    day = (2026, 12, 16)
    assert resolve(south, model, make_ctx(dt(*day, 16, 9), sun=sun)).position == 100
    assert resolve(south, model, make_ctx(dt(*day, 16, 10), sun=sun)).position == 0


def test_19_position_check():
    assert not check_position(target=0, actual=40)
    assert check_position(target=0, actual=3)
    assert not check_position(target=0, actual=None)


def test_20_without_holiday_source_no_holidays(south):
    model = _model(south, night_plan())
    ctx = make_ctx(dt(2026, 8, 4, 8, 0), day_types=DayTypeResolver())
    assert resolve(south, model, ctx).position == 100  # workday, window ended at 07:00
