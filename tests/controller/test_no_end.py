"""Schedule rows with the end "no action" (for example: let the children sleep in) and the debug log."""

from __future__ import annotations

from custom_components.simple_cover_plan.engine import model_from_dict, model_to_dict
from custom_components.simple_cover_plan.engine.models import DayType, SchedulePlan, SunPlan, TimeRow, at
from custom_components.simple_cover_plan.host import CoverInfo
from tests.conftest import FakeSun, build, dt, house
from tests.controller.test_controller import make


def weekend_plan() -> SchedulePlan:
    rows = {DayType.WORKDAY: TimeRow(at(19), at(7)), DayType.WEEKEND: TimeRow(at(20), None)}
    return SchedulePlan("night", "Night", rows)


async def test_weekend_morning_does_not_open_and_the_evening_closes_again():
    controller, host = make(plans=[weekend_plan(), SunPlan("sun", "Sun")], now=dt(2026, 3, 13, 12, 0))  # Friday
    host._sun = FakeSun(90, 30)  # sun not on the south window
    await controller.async_evaluate()

    async def go(day, hour, minute=0):
        host._now = dt(2026, 3, day, hour, minute)
        return (await controller.async_evaluate())["c1"]

    await go(13, 19, 1)
    assert host.calls == [("cover.c1", 0)]
    host._sun = FakeSun(180, 60)  # sun protection would open the cover on Saturday
    saturday = await go(14, 9)
    assert (saturday.kind.value, saturday.plan_id, saturday.reason) == ("keep", "night", "plan_keep")
    assert len(host.calls) == 1
    host.covers["cover.c1"] = CoverInfo(100)  # opened by hand
    await go(14, 20, 1)
    assert host.calls[-1] == ("cover.c1", 0)
    host._sun = FakeSun(90, 30)
    await go(15, 10)  # Sunday: still no opening
    assert len(host.calls) == 2
    await go(15, 20, 1)
    await go(16, 7, 1)  # Monday: the workday row ends at 07:00 and opens
    assert host.calls[-1] == ("cover.c1", 100)


async def test_no_end_row_roundtrip_next_change_and_debug_log():
    plan = weekend_plan()
    model = build([], [plan], [house("night")])
    assert model_to_dict(model)["plans"][0]["rows"]["weekend"]["end"] is None
    assert model_from_dict(model_to_dict(model)).plans["night"].rows[DayType.WEEKEND].end is None

    controller, host = make(plans=[plan], now=dt(2026, 3, 14, 9, 0))  # Saturday morning
    await controller.async_evaluate()
    upcoming = controller.next_change("c1")
    assert upcoming["at"].startswith("2026-03-14T20:00") and upcoming["position"] == 0
    assert controller.preview(host.now().date())["plans"]["night"]["end"] is None
    log = controller.state.debug_log
    assert any(" decision cover=cover.c1 kind=keep" in line and "no_end_action" in line for line in log)
    controller.on_cover_state("c1", 40, moving=False)
    assert any(" cover_state " in line for line in log) and any(" manual " in line for line in log)
