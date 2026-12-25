"""History, next change and the "already there" case."""

from __future__ import annotations

from custom_components.simple_cover_plan.host import CoverInfo
from custom_components.simple_cover_plan.state import RuntimeState
from tests.conftest import dt
from tests.controller.test_controller import make


async def test_cover_already_closed_in_the_evening_still_opens_in_the_morning():
    controller, host = make(now=dt(2026, 3, 11, 12, 0))
    await controller.async_evaluate()
    host.covers["cover.c1"] = CoverInfo(0)  # closed by something else before the plan starts
    await host.advance(hours=8)
    await controller.async_evaluate()
    assert host.calls == []
    await host.advance(hours=12)
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 100)]
    assert [e["event"] for e in controller.state.history["c1"]] == ["adopted", "already_there", "moved"]


async def test_history_is_logged_once_per_change_limited_and_persisted():
    controller, host = make()
    for _ in range(3):
        await controller.async_evaluate()
    assert [e["event"] for e in controller.state.history["c1"]] == ["adopted"]
    for _ in range(12):
        controller.pause(["c1"], minutes=5)
        controller.resume(["c1"])
    assert len(controller.state.history["c1"]) == 10
    restored = RuntimeState.from_dict(controller.state.to_dict())
    assert restored.history == controller.state.history and restored.signatures == controller.state.signatures
    assert controller.status()["covers"]["c1"]["history"][0]["event"] == "resumed"


async def test_next_change_is_the_next_window_boundary():
    controller, host = make(now=dt(2026, 3, 11, 12, 0))
    await controller.async_evaluate()
    upcoming = controller.next_change("c1")
    assert upcoming["at"].startswith("2026-03-11T19:00") and upcoming["position"] == 0
    await host.advance(hours=8)
    await controller.async_evaluate()
    upcoming = controller.next_change("c1")
    assert upcoming["at"].startswith("2026-03-12T07:00") and upcoming["position"] == 100
