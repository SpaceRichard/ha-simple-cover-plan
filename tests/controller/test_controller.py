"""Controller tests with a fake host (no Home Assistant needed)."""

from __future__ import annotations

import random
from datetime import timedelta


from custom_components.simple_cover_plan.controller import Controller
from custom_components.simple_cover_plan.host import CoverInfo
from custom_components.simple_cover_plan.state import PAUSE_DURATION, RuntimeState, Settings
from custom_components.simple_cover_plan.engine.models import (
    TARGET_GROUP,
    Assignment,
    Condition,
    Cover,
    DayType,
    Group,
    SchedulePlan,
    SunPlan,
    Target,
    TimeRow,
    at,
)
from tests.conftest import FakeSun, build, dt, frost_hold, house, night_plan

WED = (2026, 3, 11)


class FakeHost:
    def __init__(self, now, sun=None):
        self._now = now
        self._sun = sun or FakeSun()
        self.states: dict[str, str | None] = {}
        self.covers: dict[str, CoverInfo] = {}
        self.calls: list[tuple[str, int]] = []
        self.events: list[tuple[str, dict]] = []
        self.scheduled: list[dict] = []

    def now(self):
        return self._now

    def sun(self):
        return self._sun

    def sensor_state(self, entity_id):
        return self.states.get(entity_id)

    def cover_info(self, entity_id):
        return self.covers.get(entity_id)

    async def async_set_position(self, entity_id, position):
        self.calls.append((entity_id, position))
        self.covers[entity_id] = CoverInfo(position, False)

    def call_later(self, delay_s, callback):
        entry = {"at": self._now + timedelta(seconds=delay_s), "cb": callback, "cancelled": False, "delay": delay_s}
        self.scheduled.append(entry)

        def cancel():
            entry["cancelled"] = True

        return cancel

    def fire_event(self, name, data):
        self.events.append((name, data))

    async def advance(self, **kwargs):
        self._now += timedelta(**kwargs)
        for entry in sorted(self.scheduled, key=lambda e: e["at"]):
            if not entry["cancelled"] and entry["at"] <= self._now:
                entry["cancelled"] = True
                await entry["cb"]()


def make(cover_ids=("c1",), plans=None, assignments=None, groups=None, settings=None, now=None, orientation="S"):
    covers = [Cover(id=c, entity=f"cover.{c}", orientation=orientation) for c in cover_ids]
    plans = plans or [night_plan()]
    assignments = assignments if assignments is not None else [house(p.id) for p in plans]
    model = build(covers, plans, assignments, groups)
    host = FakeHost(now or dt(*WED, 12, 0))
    for c in covers:
        host.covers[c.entity] = CoverInfo(100)
    controller = Controller(host, model, settings or Settings(), RuntimeState(), random.Random(1))
    controller.prime_positions()
    return controller, host


async def test_first_evaluation_adopts_without_moving():
    controller, host = make(now=dt(*WED, 22, 0))  # night, cover open
    await controller.async_evaluate()
    assert host.calls == []
    assert controller.state.last_targets == {"c1": 0}


async def test_schedule_start_drives_cover():
    controller, host = make()
    await controller.async_evaluate()  # adopts 100 at noon
    await host.advance(hours=7, minutes=1)  # 19:01
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]
    assert host.events[0][0] == "moved" and host.events[0][1]["to"] == 0


async def test_group_drive_gap_uses_delayed_commands():
    group = Group("g", members=("c1", "c2", "c3"), drive_gap_s=15)
    controller, host = make(
        cover_ids=("c1", "c2", "c3"),
        assignments=[Assignment("a", Target(TARGET_GROUP, "g"), "night")],
        groups=[group],
    )
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]
    assert [e["delay"] for e in host.scheduled if e["delay"] in (15.0, 30.0)] == [15.0, 30.0]
    await host.advance(seconds=31)
    assert [c for c, _ in host.calls] == ["cover.c1", "cover.c2", "cover.c3"]


async def test_frost_hold_then_catch_up():
    controller, host = make(plans=[night_plan(), frost_hold()], now=dt(*WED, 18, 59))
    host.states["sensor.aussen"] = "5"
    await controller.async_evaluate()
    host.states["sensor.aussen"] = "-2"
    await host.advance(minutes=2)  # 19:01, frozen
    await controller.async_evaluate()
    assert host.calls == []
    host.states["sensor.aussen"] = "4"
    await host.advance(minutes=30)
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]


async def test_manual_move_pauses_and_plan_change_resumes():
    controller, host = make()
    await controller.async_evaluate()
    host.covers["cover.c1"] = CoverInfo(40)
    controller.on_cover_state("c1", 40, moving=False)
    assert "c1" in controller.state.pauses
    await host.advance(hours=3)
    decisions = await controller.async_evaluate()
    assert decisions["c1"].kind.value == "paused"
    assert host.calls == []
    await host.advance(hours=5)  # 20:00, schedule window active
    decisions = await controller.async_evaluate()
    assert decisions["c1"].position == 0
    assert "c1" not in controller.state.pauses
    assert host.calls == [("cover.c1", 0)]


async def test_own_movement_is_not_manual():
    controller, host = make()
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()  # drives to 0
    host.covers["cover.c1"] = CoverInfo(60, True)
    controller.on_cover_state("c1", 60, moving=True)
    host.covers["cover.c1"] = CoverInfo(0, False)
    controller.on_cover_state("c1", 0, moving=False)
    assert controller.state.pauses == {}


async def test_moving_away_from_own_target_is_manual():
    controller, host = make()
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    controller.on_cover_state("c1", 70, moving=True)
    controller.on_cover_state("c1", 80, moving=True)  # reversed while we drive towards 0
    assert "c1" in controller.state.pauses


async def test_duration_pause_mode():
    controller, host = make(settings=Settings(pause_mode=PAUSE_DURATION, pause_minutes=30))
    await controller.async_evaluate()
    controller.on_cover_state("c1", 50, moving=False)
    assert controller.state.pauses["c1"].until == host.now() + timedelta(minutes=30)


async def test_position_check_failure_fires_event():
    controller, host = make()
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    host.covers["cover.c1"] = CoverInfo(40, False)  # cover did not reach the target
    await host.advance(seconds=61)
    assert [e[0] for e in host.events] == ["moved", "move_failed"]
    assert controller.last_move["c1"] == "failed" and controller.failures["c1"] == 1


async def test_position_check_success():
    controller, host = make()
    await controller.async_evaluate()
    await host.advance(hours=7, minutes=1)
    await controller.async_evaluate()
    await host.advance(seconds=61)
    assert controller.last_move["c1"] == "ok"


async def test_sun_release_is_debounced():
    plan = SunPlan("sun", "Sun", conditions=(Condition("sensor.temp", ">=", 20.0),), on_delay_min=5)
    controller, host = make(plans=[plan], now=dt(2026, 7, 7, 12, 0))
    host._sun = FakeSun(180, 60)
    host.states["sensor.temp"] = "15"
    await controller.async_evaluate()  # adopts 100
    host.states["sensor.temp"] = "25"
    decisions = await controller.async_evaluate()
    assert decisions["c1"].position == 100 and not controller.sun_released
    await host.advance(minutes=6)
    decisions = await controller.async_evaluate()
    assert controller.sun_released and decisions["c1"].position == 78
    assert host.calls == [("cover.c1", 78)]


async def test_away_row_after_grace_period():
    rows = {DayType.WORKDAY: TimeRow(at(19), at(7)), DayType.AWAY: TimeRow(at(8), at(18))}
    plan = SchedulePlan("night", "Night", rows, position=0)
    controller, host = make(plans=[plan], settings=Settings(presence_entity="person.a", away_delay_min=30))
    host.states["person.a"] = "home"
    await controller.async_evaluate()
    host.states["person.a"] = "not_home"
    decisions = await controller.async_evaluate()
    assert not controller.absent and decisions["c1"].position == 100
    await host.advance(minutes=31)
    decisions = await controller.async_evaluate()
    assert controller.absent and decisions["c1"].position == 0


async def test_state_roundtrip_keeps_pauses_and_targets():
    controller, host = make()
    await controller.async_evaluate()
    controller.on_cover_state("c1", 30, moving=False)
    restored = RuntimeState.from_dict(controller.state.to_dict())
    assert restored.pauses == controller.state.pauses
    assert restored.last_targets == controller.state.last_targets


async def test_house_switch_off_stops_everything():
    controller, host = make()
    await controller.async_evaluate()
    controller.state.house_enabled = False
    await host.advance(hours=8)
    decisions = await controller.async_evaluate()
    assert decisions["c1"].kind.value == "off" and host.calls == []


async def test_pause_service_and_resume():
    controller, host = make()
    await controller.async_evaluate()
    controller.pause(["c1"], minutes=45)
    assert controller.state.pauses["c1"].until == host.now() + timedelta(minutes=45)
    controller.resume(["c1"])
    assert controller.state.pauses == {}


async def test_preview_lists_windows_and_sun_events():
    from datetime import date

    controller, host = make()
    result = controller.preview(date(2026, 3, 11))
    assert result["day_type"] == "workday"
    assert result["plans"]["night"]["start"].startswith("2026-03-11T19:00")
    assert result["plans"]["night"]["end"].startswith("2026-03-12T07:00")
    assert result["sun"]["sunset"].startswith("2026-03-11T20:00")


async def test_settings_day_entries_and_weekend_days_change_the_day_type():
    from datetime import date

    controller, host = make()
    controller.settings.day_entries = [
        {"id": "a", "name": "Holiday", "type": "public_holiday", "month": 3, "day": 11},
        {"id": "b", "name": "Special", "type": "special_day", "month": 3, "day": 12, "year": 2026},
    ]
    controller.settings.weekend_days = [4]
    assert controller.preview(date(2026, 3, 11))["day_type"] == "public_holiday"
    assert controller.preview(date(2026, 3, 12))["day_type"] == "special_day"
    assert controller.preview(date(2027, 3, 12))["day_type"] == "weekend"  # a Friday, special entry was once only
    assert controller.preview(date(2026, 3, 14))["day_type"] == "workday"  # Saturday is no weekend any more


async def test_default_keep_does_not_open_and_next_evening_drives_again():
    controller, host = make(settings=Settings(default_action="keep"), now=dt(*WED, 12, 0))
    await controller.async_evaluate()  # adopts "keep", the cover stays open
    await host.advance(hours=7, minutes=1)  # 19:01, night window
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]
    await host.advance(hours=12)  # 07:01 next day: window over, default keeps the position
    await controller.async_evaluate()
    assert host.calls == [("cover.c1", 0)]  # nothing opened
    assert controller.state.last_targets["c1"] is None
    host.covers["cover.c1"] = CoverInfo(100)  # the user opened the cover by hand
    await host.advance(hours=12)  # 19:01 again
    await controller.async_evaluate()
    assert host.calls[-1] == ("cover.c1", 0)  # driven again although the target is the same


async def test_status_reports_pause_kind_and_next_start():
    controller, host = make()
    await controller.async_evaluate()
    controller.pause(["c1"], until_plan_change=False)
    status = controller.status()
    assert status["covers"]["c1"]["pause"] == {"kind": "manual", "until": None}
    controller.resume(["c1"])
    controller.pause(["c1"], minutes=30)
    assert controller.status()["covers"]["c1"]["pause"]["kind"] == "duration"
    controller.resume(["c1"])
    await controller.async_evaluate()
    entry = controller.status()["covers"]["c1"]["chain"][0]
    assert entry["detail"] == "outside_window" and entry["next_start"].startswith("2026-03-11T19:00")


async def test_state_roundtrip_with_names_and_unknown_targets():
    from datetime import date

    state = RuntimeState(holidays=[(date(2026, 8, 3), date(2026, 8, 7), "Summer")], last_targets={"a": 0, "b": None})
    restored = RuntimeState.from_dict(state.to_dict())
    assert restored.holidays == state.holidays and restored.last_targets == {"a": 0, "b": None}
    old = RuntimeState.from_dict({"holidays": [["2026-08-03", "2026-08-07"]]})
    assert old.holidays == [(date(2026, 8, 3), date(2026, 8, 7), "")]


def test_settings_from_old_options_ignore_removed_keys():
    settings = Settings.from_options({"holiday_source": "calendar", "holiday_calendar": "calendar.x", "public_holiday_entity": "binary_sensor.w", "default_action": "nonsense"})
    assert settings.holiday_source == "none" and settings.default_action == "open"
