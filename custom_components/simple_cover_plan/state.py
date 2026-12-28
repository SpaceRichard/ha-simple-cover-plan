"""Runtime state and settings of the controller."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .const import PANEL_ICONS, PANEL_TITLE
from .engine.pause import Pause

PAUSE_PLAN_CHANGE = "plan_change"
PAUSE_DURATION = "duration"

PRESENT_STATES = frozenset({"home", "on"})
ABSENT_STATES = frozenset({"not_home", "away", "off"})

POSITION_STEPS = (1, 5, 10)


@dataclass
class Settings:
    pause_mode: str = PAUSE_PLAN_CHANGE
    pause_minutes: int = 60
    check_enabled: bool = True
    check_delay_s: int = 60
    presence_entity: str | None = None
    away_delay_min: int = 30
    holiday_source: str = "none"  # none or api
    holiday_state: str | None = None  # state code for the API, for example BY
    weekend_days: list[int] = field(default_factory=lambda: [5, 6])  # Monday = 0
    day_entries: list[dict] = field(default_factory=list)  # public holidays and special days by date
    position_step: int = 10  # panel only: steps of the position choices
    panel_title: str = PANEL_TITLE
    panel_icon: str = PANEL_ICONS[0]
    panel_show: bool = True  # show the panel in the sidebar

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Settings:
        known = {name for name in cls.__dataclass_fields__}
        settings = cls(**{key: value for key, value in options.items() if key in known})
        if settings.holiday_source not in ("none", "api"):
            settings.holiday_source = "none"  # the calendar source was removed
        return settings


@dataclass
class RuntimeState:
    house_enabled: bool = True
    cover_enabled: dict[str, bool] = field(default_factory=dict)
    pauses: dict[str, Pause] = field(default_factory=dict)
    # Last target we drove to. None: no known target (for example after the default "keep").
    last_targets: dict[str, int | None] = field(default_factory=dict)
    special_days: set[date] = field(default_factory=set)
    holidays: list[tuple[date, date, str]] = field(default_factory=list)  # start, end, name
    holidays_fetched: datetime | None = None
    history: dict[str, list[dict]] = field(default_factory=dict)  # per cover, newest last
    signatures: dict[str, str] = field(default_factory=dict)  # last logged decision per cover
    debug_log: list[str] = field(default_factory=list)  # newest last, in the diagnostics download
    positions: dict[str, float | None] = field(default_factory=dict)  # estimates of timed covers
    moving: set[str] = field(default_factory=set)  # timed covers that are currently running
    contacts: dict[str, bool] = field(default_factory=dict)  # last known state of door/window contacts
    test_until: datetime | None = None  # test mode: no pause after manual operation until then
    triggered: dict[str, bool] = field(default_factory=dict)  # debounced plan results, survive restarts
    absent: bool = False
    pending: set[str] = field(default_factory=set)  # covers with a delayed drive not yet sent

    def to_dict(self) -> dict[str, Any]:
        return {
            "house_enabled": self.house_enabled,
            "history": self.history,
            "signatures": self.signatures,
            "debug_log": self.debug_log,
            "positions": self.positions,
            "moving": sorted(self.moving),
            "contacts": self.contacts,
            "test_until": self.test_until.isoformat() if self.test_until else None,
            "triggered": self.triggered,
            "absent": self.absent,
            "pending": sorted(self.pending),
            "cover_enabled": self.cover_enabled,
            "pauses": {key: pause.to_dict() for key, pause in self.pauses.items()},
            "last_targets": self.last_targets,
            "special_days": sorted(day.isoformat() for day in self.special_days),
            "holidays": [[start.isoformat(), end.isoformat(), name] for start, end, name in self.holidays],
            "holidays_fetched": self.holidays_fetched.isoformat() if self.holidays_fetched else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> RuntimeState:
        if not data:
            return cls()
        fetched = data.get("holidays_fetched")
        return cls(
            house_enabled=bool(data.get("house_enabled", True)),
            history={key: list(value) for key, value in data.get("history", {}).items()},
            signatures=dict(data.get("signatures", {})),
            debug_log=list(data.get("debug_log", [])),
            positions=dict(data.get("positions", {})),
            moving=set(data.get("moving", [])),
            contacts=dict(data.get("contacts", {})),
            test_until=datetime.fromisoformat(data["test_until"]) if data.get("test_until") else None,
            triggered=dict(data.get("triggered", {})),
            absent=bool(data.get("absent", False)),
            pending=set(data.get("pending", [])),
            cover_enabled=dict(data.get("cover_enabled", {})),
            pauses={key: Pause.from_dict(value) for key, value in data.get("pauses", {}).items()},
            last_targets={key: (None if value is None else int(value)) for key, value in data.get("last_targets", {}).items()},
            special_days={date.fromisoformat(day) for day in data.get("special_days", [])},
            holidays=[
                (date.fromisoformat(item[0]), date.fromisoformat(item[1]), item[2] if len(item) > 2 else "")
                for item in data.get("holidays", [])
            ],
            holidays_fetched=datetime.fromisoformat(fetched) if fetched else None,
        )
