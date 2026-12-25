"""Shared helpers for the engine tests (generic names, example house)."""

from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from custom_components.simple_cover_plan.engine import Context
from custom_components.simple_cover_plan.engine.models import (
    TARGET_HOUSE,
    Assignment,
    Condition,
    Cover,
    DayType,
    Effect,
    Group,
    Model,
    ProtectionPlan,
    SchedulePlan,
    Target,
    TimeRow,
    at,
)

TZ = ZoneInfo("Europe/Berlin")


class FakeSun:
    def __init__(self, azimuth: float = 180.0, elevation: float = 30.0, events: dict[str, time] | None = None):
        self.azimuth = azimuth
        self.elevation = elevation
        self.events = events or {"sunrise": time(6, 0), "sunset": time(20, 0), "dawn": time(5, 30), "dusk": time(20, 30)}

    def event(self, day: date, name: str) -> datetime | None:
        value = self.events.get(name)
        return datetime.combine(day, value, tzinfo=TZ) if value else None

    def position(self, now: datetime) -> tuple[float, float]:
        return (self.azimuth, self.elevation)


def dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


def make_ctx(now: datetime, **kwargs) -> Context:
    kwargs.setdefault("sun", FakeSun())
    return Context(now=now, **kwargs)


def night_plan(**kwargs) -> SchedulePlan:
    """Night window: workday 19:00 to 07:00, weekend and school holidays 20:00 to 08:30, position 0 %."""
    rows = {
        DayType.WORKDAY: TimeRow(at(19), at(7)),
        DayType.WEEKEND: TimeRow(at(20), at(8, 30)),
        DayType.SCHOOL_HOLIDAYS: TimeRow(at(20), at(8, 30)),
    }
    return SchedulePlan(id="night", name="Night", rows=rows, position=0, **kwargs)


def frost_limit() -> ProtectionPlan:
    return ProtectionPlan("frost", "Frost", (Condition("sensor.aussen", "<", 1.0),), Effect("limit", min_position=10), default_priority=80, breaks_pause=False)


def frost_hold() -> ProtectionPlan:
    return ProtectionPlan("frost", "Frost", (Condition("sensor.aussen", "<", 1.0),), Effect("hold"), default_priority=80, breaks_pause=False)


def storm() -> ProtectionPlan:
    return ProtectionPlan("storm", "Storm", (Condition("sensor.wind", ">", 60.0),), Effect("position", position=0), default_priority=90)


def alarm() -> ProtectionPlan:
    return ProtectionPlan("alarm", "Alarm", (Condition("binary_sensor.alarm", "=", "on"),), Effect("position", position=100), default_priority=100)


def house(plan_id: str, **kwargs) -> Assignment:
    return Assignment(f"a_{plan_id}", Target(TARGET_HOUSE), plan_id, **kwargs)


def build(covers: list[Cover], plans: list, assignments: list[Assignment], groups: list[Group] | None = None, **kwargs) -> Model:
    return Model(
        covers={c.id: c for c in covers},
        groups={g.id: g for g in groups or []},
        plans={p.id: p for p in plans},
        assignments=assignments,
        **kwargs,
    )


@pytest.fixture
def south() -> Cover:
    return Cover(id="south_1", entity="cover.example_south_1", name="South 1", orientation="S")


@pytest.fixture
def east() -> Cover:
    return Cover(id="east_1", entity="cover.example_east_1", name="East 1", orientation="O")
