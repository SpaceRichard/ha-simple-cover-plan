"""Covers that overshoot and settle back must not count as moved by hand (seen on real Shelly devices)."""

from __future__ import annotations

from custom_components.simple_cover_plan.host import CoverInfo
from custom_components.simple_cover_plan.engine.models import DayType, SchedulePlan, TimeRow, at
from tests.conftest import dt
from tests.controller.test_controller import make


async def _closing():
    plan = SchedulePlan("night", "Night", {DayType.WORKDAY: TimeRow(at(19), at(7))}, position=5)
    controller, host = make(plans=[plan], now=dt(2026, 3, 11, 12, 0))
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    return controller, host


def _report(controller, host, position, moving):
    host.covers["cover.c1"] = CoverInfo(position, moving)
    controller.on_cover_state("c1", position, moving)


async def test_recorded_sequence_from_a_real_cover_is_not_manual():
    controller, host = await _closing()
    for position in (98, 91, 25, 18, 11, 4):
        _report(controller, host, position, True)
    _report(controller, host, 5, False)
    assert controller.state.pauses == {}


async def test_late_correction_after_arrival_is_not_manual():
    controller, host = await _closing()
    _report(controller, host, 3, False)
    _report(controller, host, 5, False)
    assert controller.state.pauses == {}


async def test_real_manual_moves_are_still_detected():
    controller, host = await _closing()
    _report(controller, host, 40, True)
    _report(controller, host, 60, True)  # turned around on the way
    assert "c1" in controller.state.pauses

    controller, host = await _closing()
    _report(controller, host, 5, False)
    _report(controller, host, 60, False)  # opened by hand after arrival
    assert "c1" in controller.state.pauses
    events = [e["event"] for e in controller.state.history["c1"]]
    await controller.async_evaluate()
    assert [e["event"] for e in controller.state.history["c1"]] == events  # no second "paused" entry
