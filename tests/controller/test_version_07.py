"""Timed covers, roof windows and staged opening."""

from __future__ import annotations

from dataclasses import replace

import pytest

from custom_components.simple_cover_plan.engine import model_from_dict, model_to_dict
from custom_components.simple_cover_plan.engine.models import Cover, DayType, SchedulePlan, Stage, TimeRow, at
from custom_components.simple_cover_plan.engine.solar import shading_position, sun_in_view
from tests.conftest import build, dt, house, night_plan
from tests.controller.test_controller import make


def _cover(**kw):
    return Cover(id="c", entity="cover.c", orientation="S", window_bottom=80, window_top=200, **kw)


def test_vertical_roof_window_matches_the_vertical_formula():
    vertical = _cover()
    roof = _cover(skylight=True, pitch=90, window_length=120)
    for azimuth, elevation in ((180, 60), (240, 40), (180, 45)):
        assert shading_position(roof, azimuth, elevation) == shading_position(vertical, azimuth, elevation)


def test_flat_roof_window_is_hit_by_a_high_sun_from_the_north():
    north = replace(_cover(skylight=True, pitch=30), orientation="N")
    assert sun_in_view(north, 180, 60)
    assert not sun_in_view(replace(north, pitch=80), 180, 60)
    assert not sun_in_view(replace(north, skylight=False), 180, 60)


def test_skylight_position_is_bounded():
    roof = _cover(skylight=True, pitch=45, window_length=120)
    position = shading_position(roof, 180, 40)
    assert position is None or 0 <= position <= 100
    assert shading_position(roof, 180, 40, min_position=30) >= 30


def _timed(position=None, **plan):
    controller, host = make(plans=[night_plan(**plan)])
    controller.model.covers["c1"] = replace(controller.model.covers["c1"], drive="time", travel_up_s=20, travel_down_s=20)
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(None)
    controller.state.positions["c1"] = position
    return controller, host


async def test_timed_full_close_adds_a_margin_and_sets_zero():
    controller, host = _timed(position=100)
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    assert host.commands == [("cover.c1", "close")] and host.calls == []
    await host.advance(seconds=23)
    assert host.commands[-1] == ("cover.c1", "close")  # 20 s * 1.1 + 2 s not yet over
    await host.advance(seconds=2)
    assert host.commands[-1] == ("cover.c1", "stop")
    assert controller.state.positions["c1"] == 0


async def test_timed_partial_drive_uses_the_share_of_the_travel_time():
    controller, host = _timed(position=100)
    await controller._timed_drive("c1", 30)
    await host.advance(seconds=14)
    assert host.commands == [("cover.c1", "close"), ("cover.c1", "stop")]
    assert controller.state.positions["c1"] == 30


async def test_timed_unknown_position_goes_to_an_end_first():
    controller, host = _timed()
    await controller._timed_drive("c1", 30)
    assert host.commands == [("cover.c1", "close")]
    await host.advance(seconds=25)
    assert [c for _, c in host.commands] == ["close", "stop", "open"]
    await host.advance(seconds=7)
    assert host.commands[-1][1] == "stop" and controller.state.positions["c1"] == 30


async def test_timed_operation_by_hand_pauses_and_estimates():
    controller, host = _timed(position=0)
    await controller.async_evaluate()
    controller.on_timed_state("c1", "opening")
    assert "c1" in controller.state.pauses
    await host.advance(seconds=10)
    controller.on_timed_state("c1", "open")
    assert controller.state.positions["c1"] == 50


async def test_timed_own_movement_is_not_manual_and_stop_by_hand_is():
    controller, host = _timed(position=100)
    await controller._timed_drive("c1", 20)
    controller.on_timed_state("c1", "closing")
    await host.advance(seconds=17)
    controller.on_timed_state("c1", "closing")  # late report of our own movement
    controller.on_timed_state("c1", "open")
    assert controller.state.pauses == {}

    controller, host = _timed(position=100)
    await controller._timed_drive("c1", 20)
    controller.on_timed_state("c1", "closing")
    await host.advance(seconds=4)
    controller.on_timed_state("c1", "open")
    assert "c1" in controller.state.pauses and controller.state.positions["c1"] == 80


async def test_restart_during_a_timed_movement_stops_and_forgets_the_position():
    controller, host = _timed(position=50)
    controller.state.moving = {"c1"}
    controller.prime_positions()
    await host.advance(seconds=1)
    assert host.commands == [("cover.c1", "stop")] and controller.state.positions["c1"] is None


def _staged(stage):
    rows = {DayType.WORKDAY: TimeRow(at(19), at(7))}
    return SchedulePlan("night", "Night", rows, position=0, stage=stage)


async def test_staged_opening_by_minutes():
    controller, host = make(plans=[_staged(Stage(25, minutes=30))], now=dt(2026, 3, 11, 20, 0))
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(0)
    await controller.async_evaluate()
    assert controller.next_change("c1")["position"] == 25
    await host.advance(hours=11, minutes=1)  # 07:01
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 25)
    assert controller.next_change("c1")["at"].startswith("2026-03-12T07:30")
    await host.advance(minutes=30)
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 100)


async def test_staged_opening_dropped_after_a_manual_move():
    controller, host = make(plans=[_staged(Stage(25, minutes=30))], now=dt(2026, 3, 11, 20, 0))
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(0)
    await controller.async_evaluate()
    await host.advance(hours=11, minutes=1)
    await controller.async_evaluate()
    controller.on_cover_state("c1", 25, False)
    await host.advance(seconds=180)
    controller.on_cover_state("c1", 60, False)
    assert "c1" in controller.state.pauses
    await host.advance(hours=1)
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 25)]


def test_stage_clock_time_and_serialization():
    end = dt(2026, 3, 11, 9, 30)
    assert Stage(25, time=at(9).fixed).until(end) == end  # time already passed: open right away
    assert Stage(25, time=at(10).fixed).until(end) == dt(2026, 3, 11, 10, 0)
    with pytest.raises(ValueError):
        Stage(25)
    model = build([_cover(drive="time", skylight=True, pitch=35)], [_staged(Stage(25, time=at(9).fixed))], [house("night")])
    data = model_to_dict(model)
    assert data["plans"][0]["stage"] == {"position": 25, "time": "09:00"}
    assert model_to_dict(model_from_dict(data)) == data
