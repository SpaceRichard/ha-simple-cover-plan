"""Data model of the engine. Pure Python, no Home Assistant imports."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, tzinfo
from enum import StrEnum
from typing import Literal, Protocol

HOUSE_ID = "house"
SUN_EVENTS = ("sunrise", "sunset", "dawn", "dusk")

TARGET_HOUSE = "house"
TARGET_GROUP = "group"
TARGET_COVER = "cover"

SLOT_SCHEDULE = "schedule"
SLOT_SUN = "sun"


class DayType(StrEnum):
    AWAY = "away"
    SPECIAL_DAY = "special_day"
    SCHOOL_HOLIDAYS = "school_holidays"
    PUBLIC_HOLIDAY = "public_holiday"
    WEEKEND = "weekend"
    WORKDAY = "workday"


class SunProvider(Protocol):
    """Provides sun events and the sun position (in HA: the ``sun`` integration)."""

    def event(self, day: date, name: str) -> datetime | None: ...

    def position(self, now: datetime) -> tuple[float, float]:
        """Return (azimuth, elevation) in degrees."""
        ...


@dataclass(frozen=True)
class TimeSpec:
    """A fixed time of day or a sun event, optionally shifted, randomized and limited.

    - ``offset_min`` (sun events only): -60 to +60 minutes, plus is later.
    - ``random_min``: every day the time moves by a random amount between -x and +x minutes. The
      amount is chosen once per day and per plan, so it does not jump between evaluations.
    - ``earliest`` / ``latest``: the result is kept inside these bounds.
    """

    fixed: time | None = None
    sun_event: str | None = None
    offset_min: int = 0
    random_min: int = 0
    earliest: time | None = None
    latest: time | None = None

    def __post_init__(self) -> None:
        if (self.fixed is None) == (self.sun_event is None):
            raise ValueError("Exactly one of fixed or sun_event is required")
        if self.sun_event is not None and self.sun_event not in SUN_EVENTS:
            raise ValueError(f"Unknown sun event: {self.sun_event}")
        if not -60 <= self.offset_min <= 60:
            raise ValueError("Offset must be between -60 and +60 minutes")
        if self.fixed is not None and self.offset_min:
            raise ValueError("An offset only applies to sun events")
        if not 0 <= self.random_min <= 120:
            raise ValueError("Random must be between 0 and 120 minutes")

    def resolve(self, day: date, sun: SunProvider, tz: tzinfo, seed: str = "") -> datetime | None:
        if self.fixed is not None:
            result = datetime.combine(day, self.fixed, tzinfo=tz)
        else:
            base = sun.event(day, self.sun_event or "")
            if base is None:
                return None
            result = base.astimezone(tz) + timedelta(minutes=self.offset_min)
        if self.random_min:
            rng = random.Random(f"{seed}|{day.isoformat()}")
            result += timedelta(minutes=rng.randint(-self.random_min, self.random_min))
        if self.sun_event is not None and self.earliest is not None:
            result = max(result, datetime.combine(result.date(), self.earliest, tzinfo=tz))
        if self.sun_event is not None and self.latest is not None:
            result = min(result, datetime.combine(result.date(), self.latest, tzinfo=tz))
        return result


def at(hour: int, minute: int = 0) -> TimeSpec:
    return TimeSpec(fixed=time(hour, minute))


@dataclass(frozen=True)
class TimeRow:
    start: TimeSpec
    end: TimeSpec | None  # None: no action at the end, the cover is opened by hand


def _check_pos(value: int | None, name: str) -> None:
    if value is not None and not 0 <= value <= 100:
        raise ValueError(f"{name} must be between 0 and 100")


@dataclass(frozen=True)
class Cover:
    id: str
    entity: str
    name: str = ""
    orientation: str | None = None  # compass direction, see compass.py
    view_range: float = 75.0  # +/- degrees around the orientation in which the sun hits the window
    window_bottom: float = 80.0  # cm above floor
    window_top: float = 200.0  # cm above floor
    depth: float = 100.0  # cm the sun may reach into the room
    min_position: int = 0
    min_delta: int = 10
    drive: str = "position"  # "position", or "time" (open/close/stop only, position estimated)
    enabled: bool = True
    travel_up_s: float = 30.0  # only for drive "time"
    travel_down_s: float = 30.0
    skylight: bool = False  # roof window: window_bottom is the sill height above the floor
    pitch: float = 45.0  # roof pitch in degrees against the horizontal
    window_length: float = 120.0  # cm along the slope
    contact: str | None = None  # door or window contact: while open, never below contact_position
    contact_position: int = 100

    def __post_init__(self) -> None:
        _check_pos(self.min_position, "min_position")
        _check_pos(self.min_delta, "min_delta")
        _check_pos(self.contact_position, "contact_position")
        if self.drive not in ("position", "time"):
            raise ValueError(f"Unknown drive: {self.drive}")
        if self.drive == "time" and (self.travel_up_s <= 0 or self.travel_down_s <= 0):
            raise ValueError("Travel times must be greater than 0")
        if self.skylight and (not 0 < self.pitch <= 90 or self.window_length <= 0):
            raise ValueError("A roof window needs a pitch (1-90) and a length")


@dataclass(frozen=True)
class Stage:
    """Staged opening: at the end of the window drive to ``position`` first, open fully later."""

    position: int
    minutes: int | None = None
    time: time | None = None

    def __post_init__(self) -> None:
        _check_pos(self.position, "stage position")
        if (self.minutes is None) == (self.time is None):
            raise ValueError("Staged opening needs either minutes or a time")
        if self.minutes is not None and not 1 <= self.minutes <= 720:
            raise ValueError("Staged opening: 1 to 720 minutes")

    def until(self, end: datetime) -> datetime:
        """When to open fully. A clock time that is not after ``end`` means: open right away."""
        if self.minutes is not None:
            return end + timedelta(minutes=self.minutes)
        assert self.time is not None
        return max(end, datetime.combine(end.date(), self.time, tzinfo=end.tzinfo))


@dataclass(frozen=True)
class Group:
    id: str
    name: str = ""
    members: tuple[str, ...] = ()
    drive_gap_s: int = 0
    random_s: int = 0


@dataclass(frozen=True)
class SchedulePlan:
    id: str
    name: str
    rows: Mapping[DayType, TimeRow]
    position: int = 0
    default_priority: int = 40
    stage: Stage | None = None

    def __post_init__(self) -> None:
        _check_pos(self.position, "position")
        if DayType.WORKDAY not in self.rows and DayType.AWAY not in self.rows:
            raise ValueError("The workday row is mandatory")


@dataclass(frozen=True)
class SpecialPlan:
    id: str
    name: str
    date_start: tuple[int, int]  # (month, day), recurring every year
    date_end: tuple[int, int]
    row: TimeRow
    position: int = 100
    default_priority: int = 60
    stage: Stage | None = None

    def __post_init__(self) -> None:
        _check_pos(self.position, "position")
        if self.row.end is None:
            raise ValueError("A special plan needs an end")


OPERATORS = ("=", "!=", "<", "<=", ">", ">=")
SENSOR_FAILURE_MODES = ("triggered", "ignore", "hold")


@dataclass(frozen=True)
class Condition:
    """One comparison on a sensor state, for example ``sensor.outdoor >= 20``."""

    sensor: str
    op: str = ">="
    value: float | str = 0

    def __post_init__(self) -> None:
        if self.op not in OPERATORS:
            raise ValueError(f"Unknown operator: {self.op}")


@dataclass(frozen=True)
class SunPlan:
    id: str
    name: str
    season: tuple[tuple[int, int], tuple[int, int]] | None = None  # gate, always required
    conditions: tuple[Condition, ...] = ()
    combine: str = "all"  # "all": every condition must hold, "any": one is enough
    mode: str = "computed"  # "computed" from the sun and the window, or "fixed"
    fixed_position: int = 50
    min_position: int = 0
    on_delay_min: int = 5
    hold_min: int = 10
    min_elevation: float = 3.0
    default_priority: int = 20

    def __post_init__(self) -> None:
        if self.combine not in ("all", "any"):
            raise ValueError("combine must be 'all' or 'any'")
        if self.mode not in ("computed", "fixed"):
            raise ValueError("mode must be 'computed' or 'fixed'")
        _check_pos(self.fixed_position, "fixed_position")
        _check_pos(self.min_position, "min_position")


@dataclass(frozen=True)
class Effect:
    kind: Literal["position", "hold", "limit"]
    position: int | None = None
    min_position: int | None = None
    max_position: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("position", "hold", "limit"):
            raise ValueError(f"Unknown effect: {self.kind}")
        if self.kind == "position" and self.position is None:
            raise ValueError("Effect 'position' needs a position")
        if self.kind == "limit" and self.min_position is None and self.max_position is None:
            raise ValueError("Effect 'limit' needs a minimum or maximum")
        for value, name in ((self.position, "position"), (self.min_position, "min"), (self.max_position, "max")):
            _check_pos(value, name)


@dataclass(frozen=True)
class ProtectionPlan:
    id: str
    name: str
    conditions: tuple[Condition, ...]
    effect: Effect
    combine: str = "all"
    hold_min: int = 0  # the protection ends only after the conditions were gone this long
    breaks_pause: bool = True
    default_priority: int = 90
    # A sensor that is unavailable for 30 minutes: "triggered" (counts as met), "ignore" (counts as
    # not met) or "hold" (the cover stays where it is).
    on_sensor_failure: str = "triggered"

    def __post_init__(self) -> None:
        if self.on_sensor_failure not in SENSOR_FAILURE_MODES:
            raise ValueError(f"Unknown sensor failure mode: {self.on_sensor_failure}")
        if self.combine not in ("all", "any"):
            raise ValueError("combine must be 'all' or 'any'")
        if not self.conditions:
            raise ValueError("A protection plan needs at least one condition")


AnyPlan = SchedulePlan | SunPlan | SpecialPlan | ProtectionPlan


@dataclass(frozen=True)
class Target:
    kind: str  # TARGET_HOUSE, TARGET_GROUP or TARGET_COVER
    id: str = ""


@dataclass(frozen=True)
class Assignment:
    id: str
    target: Target
    plan_id: str | None = None  # None together with a slot: set that slot to "none"
    slot: str | None = None  # SLOT_SCHEDULE or SLOT_SUN
    priority: int | None = None


@dataclass
class Model:
    covers: dict[str, Cover] = field(default_factory=dict)
    groups: dict[str, Group] = field(default_factory=dict)
    plans: dict[str, AnyPlan] = field(default_factory=dict)
    assignments: list[Assignment] = field(default_factory=list)
    house_drive_gap_s: int = 0
    house_random_s: int = 0
