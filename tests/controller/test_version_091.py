"""Behaviour added in 0.9.1: a pause ends when a schedule starts, not when a window ends."""

from __future__ import annotations

from custom_components.simple_cover_plan.engine.models import SunPlan
from custom_components.simple_cover_plan.host import CoverInfo

from tests.conftest import dt, night_plan
from tests.controller.test_controller import make
from tests.controller.test_version_09 import run


async def test_pause_survives_the_end_of_the_window():
    controller, host = make(plans=[night_plan()], now=dt(2026, 3, 11, 5, 0))
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    controller.pause(["c1"])
    await run(controller, host, 4)  # the window ends at 07:00
    assert "c1" in controller.state.pauses and host.calls == []
    await run(controller, host, 10.5)  # the next window starts at 19:00
    assert "c1" not in controller.state.pauses


async def test_sun_protection_waits_until_the_next_schedule_start():
    plans = [night_plan(), SunPlan("s", "Sun", mode="fixed", fixed_position=30)]
    controller, host = make(plans=plans, now=dt(2026, 3, 11, 6, 0))
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    controller.pause(["c1"])
    await run(controller, host, 8)
    assert "c1" in controller.state.pauses and host.calls == []
