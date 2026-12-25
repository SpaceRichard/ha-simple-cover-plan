from datetime import date, time, timedelta

import pytest

from custom_components.simple_cover_plan.engine import DayTypeResolver, Debouncer, parse_school_holidays
from custom_components.simple_cover_plan.engine.compass import DIRECTIONS, bearing
from custom_components.simple_cover_plan.engine.models import Cover, DayType, TimeSpec
from custom_components.simple_cover_plan.engine.resolve import Limits, merge_limits
from custom_components.simple_cover_plan.engine.plans import Outcome
from custom_components.simple_cover_plan.engine.solar import angle_diff, shading_position
from tests.conftest import FakeSun, TZ


@pytest.mark.parametrize(
    ("name", "degrees"),
    [("N", 0), ("NNO", 22.5), ("NO", 45), ("O", 90), ("SO", 135), ("S", 180), ("SW", 225), ("W", 270), ("NNW", 337.5)],
)
def test_compass(name, degrees):
    assert bearing(name) == degrees


def test_compass_has_16_directions_and_rejects_unknown():
    assert len(DIRECTIONS) == 16
    with pytest.raises(ValueError):
        bearing("X")


def test_angle_diff_wraps_around_north():
    assert angle_diff(350, 0) == -10
    assert angle_diff(10, 350) == 20


def _cover(**kw) -> Cover:
    return Cover(id="c", entity="cover.c", orientation=kw.pop("orientation", "S"), **kw)


@pytest.mark.parametrize(
    ("azimuth", "elevation", "expected"),
    [
        (180, 60, 78),   # concept section 4: sun straight ahead
        (240, 40, 73),   # concept section 4: oblique (60 degrees apart)
        (180, 40, 3),    # low sun: blind almost fully down (edge just above the window edge)
        (90, 30, None),  # outside the view range
        (180, 2, None),  # sun below 3 degrees
        (180, 75, None), # high sun: no shading needed
    ],
)
def test_shading_position(azimuth, elevation, expected):
    assert shading_position(_cover(), azimuth, elevation) == expected


def test_shading_respects_min_position_and_missing_orientation():
    assert shading_position(_cover(min_position=15), 180, 40) == 15
    assert shading_position(_cover(orientation=None), 180, 60) is None


def test_timespec_sun_offset_and_validation():
    spec = TimeSpec(sun_event="sunset", offset_min=-30)
    assert spec.resolve(date(2026, 12, 18), FakeSun(events={"sunset": time(16, 40)}), TZ).strftime("%H:%M") == "16:10"
    with pytest.raises(ValueError):
        TimeSpec(sun_event="sunset", offset_min=90)
    with pytest.raises(ValueError):
        TimeSpec()


def test_timespec_earliest_latest():
    spec = TimeSpec(sun_event="sunrise", earliest=time(6, 30))
    sun = FakeSun(events={"sunrise": time(4, 30)})
    assert spec.resolve(date(2026, 6, 21), sun, TZ).strftime("%H:%M") == "06:30"


def test_day_type_rank_and_weekend():
    resolver = DayTypeResolver(
        holidays=[(date(2026, 8, 3), date(2026, 9, 14))],
        public_holiday=lambda d: d == date(2026, 12, 25),
        special_days={date(2026, 8, 5)},
    )
    assert resolver.day_type(date(2026, 3, 11)) is DayType.WORKDAY
    assert resolver.day_type(date(2026, 3, 14)) is DayType.WEEKEND
    assert resolver.day_type(date(2026, 12, 25)) is DayType.PUBLIC_HOLIDAY
    assert resolver.day_type(date(2026, 8, 4)) is DayType.SCHOOL_HOLIDAYS
    assert resolver.day_type(date(2026, 8, 5)) is DayType.SPECIAL_DAY


def test_parse_school_holidays_uses_date_part_only():
    items = [
        {"start": "2026-02-16T00:00Z", "end": "2026-02-20T23:59Z", "stateCode": "BY", "name": "winterferien", "name_cp": "Winterferien", "slug": "winterferien-2026-BY"},
        {"start": "2026-11-18T00:00Z", "end": "2026-11-18T23:59Z", "stateCode": "BY", "name": "herbstferien", "slug": "x"},
        {"start": "kaputt"},
    ]
    holidays = parse_school_holidays(items)
    assert len(holidays) == 2
    assert holidays[0].start == date(2026, 2, 16) and holidays[0].end == date(2026, 2, 20)
    assert holidays[1].start == holidays[1].end == date(2026, 11, 18)


def test_debouncer_on_delay_and_hold():
    from tests.conftest import dt

    d = Debouncer(on_delay=timedelta(minutes=5), hold=timedelta(minutes=10))
    t = dt(2026, 7, 7, 12, 0)
    assert d.update(t, True) is False
    assert d.update(t + timedelta(minutes=4), True) is False
    assert d.update(t + timedelta(minutes=5), True) is True
    assert d.update(t + timedelta(minutes=6), False) is True      # hold time running
    assert d.update(t + timedelta(minutes=10), True) is True      # on again briefly: timer reset
    assert d.update(t + timedelta(minutes=11), False) is True
    assert d.update(t + timedelta(minutes=21), False) is False


def test_merge_limits_higher_priority_wins_on_conflict():
    storm = Outcome("limit", max_position=0)
    frost = Outcome("limit", min_position=10)
    assert merge_limits([storm, frost]) == Limits(None, 0)
    assert merge_limits([frost, storm]) == Limits(10, None)
    assert merge_limits([Outcome("limit", min_position=10), Outcome("limit", min_position=30)]) == Limits(30, None)
