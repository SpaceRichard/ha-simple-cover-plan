"""Door contacts, sensor failures and the day preview."""

from __future__ import annotations

from dataclasses import replace

from custom_components.simple_cover_plan.engine.models import Condition, Effect, Group, ProtectionPlan
from custom_components.simple_cover_plan.engine.solar import view_windows
from tests.conftest import night_plan
from tests.controller.test_controller import make

DOOR = "binary_sensor.door"


def _with_door(controller, cover_id="c1", position=100):
    controller.model.covers[cover_id] = replace(
        controller.model.covers[cover_id], contact=DOOR, contact_position=position
    )


async def test_open_door_keeps_the_cover_up_and_catches_up_after_closing():
    controller, host = make()
    _with_door(controller)
    host.states[DOOR] = "off"
    await controller.async_evaluate()
    host.states[DOOR] = "on"
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    assert host.calls == []
    host.states[DOOR] = "off"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]
    host.states[DOOR] = "on"  # opened at night: the cover goes up
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 100)
    host.states[DOOR] = None  # unavailable keeps the last known state
    assert controller.contact_open("c1")


async def test_door_beats_protection_and_blocks_manual_closing():
    storm = ProtectionPlan("storm", "Storm", (Condition("sensor.wind", ">", 60),), Effect("position", position=0))
    controller, host = make(plans=[storm])
    _with_door(controller, position=40)
    host.states.update({DOOR: "on", "sensor.wind": "10"})
    await controller.async_evaluate()
    host.states["sensor.wind"] = "90"
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 40)]
    host.states["sensor.wind"] = "10"
    await controller.async_evaluate()
    result = await controller.async_manual_drive(["c1"], 20)
    assert result["contact"] == {"c1": 40} and result["driven"] == []


async def test_opening_the_door_cancels_a_delayed_close():
    group = Group("g", members=("c1", "c2"), drive_gap_s=30)
    controller, host = make(cover_ids=("c1", "c2"), groups=[group])
    controller.model.assignments[0] = replace(
        controller.model.assignments[0], target=controller.model.assignments[0].target.__class__("group", "g")
    )
    _with_door(controller, "c2")
    host.states[DOOR] = "off"
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    host.states[DOOR] = "on"
    await controller.async_evaluate()
    await host.advance(minutes=2)
    assert host.calls == [("cover.c1", 0)]


async def test_door_stops_a_timed_cover_that_is_closing():
    controller, host = make()
    controller.model.covers["c1"] = replace(controller.model.covers["c1"], drive="time", travel_up_s=20, travel_down_s=20)
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(None)
    controller.state.positions["c1"] = 100
    _with_door(controller)
    host.states[DOOR] = "off"
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    await host.advance(seconds=5)
    host.states[DOOR] = "on"
    await controller.async_evaluate()
    assert [c for _, c in host.commands] == ["close", "stop", "open"]


async def _failing(mode):
    plan = ProtectionPlan(
        "storm", "Storm", (Condition("sensor.wind", ">", 60),), Effect("position", position=0), on_sensor_failure=mode
    )
    controller, host = make(plans=[plan])
    host.states["sensor.wind"] = None
    await controller.async_evaluate()
    await host.advance(minutes=31)
    await controller.async_evaluate()
    return controller, host


async def test_sensor_failure_modes():
    triggered, host = await _failing("triggered")
    assert host.calls == [("cover.c1", 0)] and triggered.failed_sensors() == {"sensor.wind": ["Storm"]}
    ignored, host = await _failing("ignore")
    assert host.calls == [] and ignored.decisions["c1"].kind.value == "position"
    held, host = await _failing("hold")
    assert host.calls == [] and held.decisions["c1"].kind.value == "hold"
    assert held.locking_plan("c1") is None and held.failed_sensors()


async def test_day_plan_covers_today_and_tomorrow():
    controller, _ = make(plans=[night_plan()])
    await controller.async_evaluate()
    today, tomorrow = controller.day_plan()["covers"]["c1"]
    assert [part[:3] for part in today] == [[0, 420, 0], [1140, 1440, 0]]
    assert [part[:3] for part in tomorrow] == [[0, 420, 0], [1140, 1440, 0]]


def test_view_windows_are_contiguous_ranges():
    controller, _ = make()
    samples = [(0, 90, 20), (10, 180, 20), (20, 185, 20), (30, 300, 20), (40, 180, 20)]
    assert view_windows(controller.model.covers["c1"], samples) == [(10, 20), (40, 40)]
