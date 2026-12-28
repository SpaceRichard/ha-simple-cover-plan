"""Behaviour added in 0.9.0."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import time

from custom_components.simple_cover_plan.controller import Controller
from custom_components.simple_cover_plan.engine.models import (
    Assignment,
    Condition,
    DayType,
    Effect,
    Group,
    ProtectionPlan,
    SchedulePlan,
    SunPlan,
    Target,
    TimeRow,
    TimeSpec,
)
from custom_components.simple_cover_plan.engine.windows import window_starting
from custom_components.simple_cover_plan.host import CoverInfo
from custom_components.simple_cover_plan.state import RuntimeState, Settings

from tests.conftest import FakeSun, at, dt, make_ctx, night_plan
from tests.controller.test_controller import make


async def wall(controller, host, position, cover="c1"):
    host.covers[f"cover.{cover}"] = CoverInfo(position)
    controller.on_cover_state(cover, position, False)
    await controller.async_evaluate()


async def run(controller, host, hours):
    for _ in range(int(hours * 4)):
        await host.advance(minutes=15)
        await controller.async_evaluate()


def protection(target=0, **kwargs):
    return ProtectionPlan(
        "p", "Protect", (Condition("binary_sensor.x", "=", "on"),), Effect("position", position=target), **kwargs
    )


def keep_plan():
    return SchedulePlan("k", "Evening", {DayType.WORKDAY: TimeRow(at(20), None)})


async def restart(controller, host):
    state = RuntimeState.from_dict(controller.state.to_dict())
    controller.shutdown()
    again = Controller(host, controller.model, controller.settings, state, random.Random(1))
    again.prime_positions()
    return again


async def test_protection_drives_after_operation_by_hand():
    controller, host = make(plans=[night_plan(), protection(0)], now=dt(2026, 3, 11, 22, 0))
    host.states["binary_sensor.x"] = "off"
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    await host.advance(minutes=10)
    await wall(controller, host, 100)
    assert host.calls == []
    host.states["binary_sensor.x"] = "on"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]


async def test_contact_drives_up_after_operation_by_hand():
    controller, host = make()
    controller.model.covers["c1"] = replace(controller.model.covers["c1"], contact="binary_sensor.door")
    host.states["binary_sensor.door"] = "off"
    await controller.async_evaluate()
    await host.advance(minutes=10)
    await wall(controller, host, 0)
    host.states["binary_sensor.door"] = "on"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 100)]


async def test_keep_pause_ends_at_next_window():
    controller, host = make(plans=[keep_plan()], now=dt(2026, 3, 11, 19, 0))
    await controller.async_evaluate()
    await run(controller, host, 2)
    await wall(controller, host, 60)
    assert "c1" in controller.state.pauses
    await run(controller, host, 24)
    assert "c1" not in controller.state.pauses
    assert host.calls == [("cover.c1", 0)] * 2


async def test_pause_without_time_windows_ends_after_duration():
    controller, host = make(plans=[SunPlan("s", "Sun", mode="fixed", fixed_position=30)])
    await run(controller, host, 0.5)
    host.covers["cover.c1"] = CoverInfo(30)
    controller.on_cover_state("c1", 30, False)
    await run(controller, host, 0.5)
    await wall(controller, host, 60)
    assert "c1" in controller.state.pauses
    await run(controller, host, 1.25)
    assert "c1" not in controller.state.pauses


async def test_fixed_pause_returns_to_plan():
    controller, host = make(settings=Settings(pause_mode="duration", pause_minutes=30), now=dt(2026, 3, 11, 21, 0))
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    await wall(controller, host, 80)
    await run(controller, host, 1)
    assert host.calls == [("cover.c1", 0)]


async def test_limit_applies_while_paused():
    plan = ProtectionPlan("p", "Air", (Condition("binary_sensor.x", "=", "on"),), Effect("limit", min_position=30))
    controller, host = make(plans=[night_plan(), plan], now=dt(2026, 3, 11, 22, 0))
    host.states["binary_sensor.x"] = "off"
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    controller.pause("c1")
    host.states["binary_sensor.x"] = "on"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 30)]


async def test_house_off_cancels_staggered_drive():
    group = Group("g", members=("c1", "c2"), drive_gap_s=30)
    controller, host = make(
        cover_ids=("c1", "c2"), assignments=[Assignment("a", Target("group", "g"), "night")], groups=[group]
    )
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    controller.state.house_enabled = False
    await controller.async_evaluate()
    await host.advance(minutes=2)
    assert host.calls == [("cover.c1", 0)]


async def test_restart_sends_swallowed_staggered_drive():
    group = Group("g", members=("c1", "c2"), drive_gap_s=30)
    controller, host = make(
        cover_ids=("c1", "c2"), assignments=[Assignment("a", Target("group", "g"), "night")], groups=[group]
    )
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    host.covers["cover.c1"] = CoverInfo(0)
    again = await restart(controller, host)
    await again.async_evaluate()
    await host.advance(minutes=2)
    assert ("cover.c2", 0) in host.calls


async def test_restart_waits_for_protection_sensor():
    controller, host = make(plans=[night_plan(), protection(100)], now=dt(2026, 3, 11, 22, 0))
    host.states["binary_sensor.x"] = "on"
    await controller.async_evaluate()
    host.covers["cover.c1"] = CoverInfo(100)
    del host.states["binary_sensor.x"]
    host.calls.clear()
    again = await restart(controller, host)
    await again.async_evaluate()
    assert host.calls == []


async def test_person_in_a_zone_is_away():
    controller, host = make(settings=Settings(presence_entity="person.example", away_delay_min=0))
    host.states["person.example"] = "Work"
    await controller.async_evaluate()
    assert controller.absent


def test_window_shifted_empty_by_the_sun_is_skipped():
    ctx = make_ctx(dt(2026, 6, 10, 3, 0), sun=FakeSun(events={"sunrise": time(4, 50)}))
    rows = {DayType.WORKDAY: TimeRow(at(6), TimeSpec(sun_event="sunrise"))}
    assert window_starting(rows, ctx, ctx.now.date()) is None


async def test_test_mode_does_not_pause_and_returns_to_plan():
    controller, host = make(now=dt(2026, 3, 11, 22, 0))
    controller.model.covers["c1"] = replace(controller.model.covers["c1"], contact="binary_sensor.door")
    host.states["binary_sensor.door"] = "off"
    host.covers["cover.c1"] = CoverInfo(0)
    controller.prime_positions()
    await controller.async_evaluate()
    controller.set_test_mode(True)
    await controller.async_evaluate()
    await wall(controller, host, 60)
    assert not controller.state.pauses and host.calls == []
    host.states["binary_sensor.door"] = "on"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 100)]
    host.covers["cover.c1"] = CoverInfo(100)
    controller.on_cover_state("c1", 100, False)
    host.states["binary_sensor.door"] = "off"
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 0)
    host.covers["cover.c1"] = CoverInfo(0)
    controller.on_cover_state("c1", 0, False)
    await host.advance(minutes=5)
    await wall(controller, host, 60)
    await run(controller, host, 1)
    assert not controller.testing and host.calls[-1] == ("cover.c1", 0)


async def test_test_mode_lifts_pauses():
    controller, host = make()
    await controller.async_evaluate()
    controller.pause("c1")
    controller.set_test_mode(True)
    await controller.async_evaluate()
    assert not controller.state.pauses and host.calls == []


async def test_small_changes_are_collapsed():
    controller, _ = make()
    for _ in range(3):
        controller._log("c1", "small_change", to=50)
    assert [e.get("count") for e in controller.state.history["c1"]] == [3]


async def test_restart_keeps_sun_shading_and_absence():
    plan = SunPlan("s", "Sun", mode="fixed", fixed_position=30)
    controller, host = make(plans=[plan], settings=Settings(presence_entity="person.example", away_delay_min=10))
    host.states["person.example"] = "not_home"
    await run(controller, host, 1)
    host.covers["cover.c1"] = CoverInfo(30)
    host.calls.clear()
    again = await restart(controller, host)
    await again.async_evaluate()
    assert host.calls == [] and again.absent
