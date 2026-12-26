"""Driving by hand from the panel: pause, resume, protection lock and stop."""

from __future__ import annotations

from dataclasses import replace

from custom_components.simple_cover_plan.engine.models import Condition, Effect, Group, ProtectionPlan
from tests.conftest import night_plan
from tests.controller.test_controller import make


def _storm():
    return ProtectionPlan("storm", "Storm", (Condition("sensor.wind", ">", 60),), Effect("position", position=0))


async def test_manual_drive_pauses_and_resume_returns_at_once():
    controller, host = make(plans=[night_plan()])
    await controller.async_evaluate()  # adopts "open" during the day
    result = await controller.async_manual_drive(["c1"], 30)
    assert result["driven"] == ["c1"] and host.calls[-1] == ("cover.c1", 30)
    assert controller.state.pauses["c1"].until_plan_change
    count = len(host.calls)
    await controller.async_evaluate()
    assert len(host.calls) == count and "c1" in controller.state.pauses
    assert controller.state.history["c1"][-1]["event"] == "manual_drive"
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(30.0)
    controller.resume(["c1"])
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 100)


async def test_manual_pause_ends_with_the_next_plan_change():
    controller, host = make(plans=[night_plan()])
    await controller.async_evaluate()
    await controller.async_manual_drive(["c1"], 40)
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(40.0)
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    assert "c1" not in controller.state.pauses and host.calls[-1] == ("cover.c1", 0)


async def test_protection_plan_locks_manual_drive_but_not_stop():
    controller, host = make(plans=[_storm()])
    host.states["sensor.wind"] = "80"
    await controller.async_evaluate()
    count = len(host.calls)
    result = await controller.async_manual_drive(["c1"], 100)
    assert result["locked"] == {"c1": "Storm"} and len(host.calls) == count
    assert controller.status()["covers"]["c1"]["locked"] == "Storm"
    await controller.async_manual_stop(["c1"])
    assert host.commands[-1] == ("cover.c1", "stop")


async def test_stop_at_rest_does_not_pause_and_off_stays_off():
    controller, host = make(plans=[night_plan()])
    await controller.async_evaluate()
    await controller.async_manual_stop(["c1"])
    assert "c1" not in controller.state.pauses
    controller.pause(["c1"], until_plan_change=False)
    await controller.async_manual_drive(["c1"], 50)
    pause = controller.state.pauses["c1"]
    assert pause.until is None and not pause.until_plan_change


async def test_group_uses_the_drive_gap_and_stop_cancels_the_rest():
    group = Group("g", members=("c1", "c2"), drive_gap_s=15)
    controller, host = make(cover_ids=("c1", "c2"), groups=[group])
    await controller.async_evaluate()
    await controller.async_manual_drive(["c1", "c2"], 50, "g")
    assert host.calls == [("cover.c1", 50)]
    await host.advance(seconds=16)
    assert host.calls[-1] == ("cover.c2", 50)
    await controller.async_manual_drive(["c1", "c2"], 20, "g")
    await controller.async_manual_stop(["c1", "c2"])
    await host.advance(minutes=10)
    assert host.calls[-1] == ("cover.c1", 20)


async def test_timed_cover_can_be_driven_and_stopped_by_hand():
    controller, host = make(plans=[night_plan()])
    controller.model.covers["c1"] = replace(controller.model.covers["c1"], drive="time", travel_up_s=20, travel_down_s=20)
    host.covers["cover.c1"] = host.covers["cover.c1"].__class__(None)
    controller.state.positions["c1"] = 100
    await controller.async_evaluate()
    await controller.async_manual_drive(["c1"], 50)
    assert host.commands[-1] == ("cover.c1", "close")
    await host.advance(seconds=5)
    await controller.async_manual_stop(["c1"])
    assert host.commands[-1] == ("cover.c1", "stop") and controller.state.positions["c1"] == 75


def test_panel_errors_are_one_line_in_the_debug_log():
    controller, _ = make()
    controller.panel_error(at="now", where="load", tab="status", message="a\nb" + "x" * 900, version="1", browser="test")
    line = controller.state.debug_log[-1]
    assert "panel_error" in line and "message=a b" in line and "\n" not in line and len(line) < 600
