"""Validation of the integration options (used by the panel's WebSocket API)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from .const import PANEL_ICONS, PANEL_TITLE, STATE_CODES
from .state import PAUSE_DURATION, PAUSE_PLAN_CHANGE, POSITION_STEPS

DAY_ENTRY_TYPES = ["public_holiday", "special_day"]

DEFAULT_OPTIONS: dict[str, Any] = {
    "pause_mode": PAUSE_PLAN_CHANGE,
    "pause_minutes": 60,
    "check_enabled": True,
    "check_delay_s": 60,
    "away_delay_min": 30,
    "holiday_source": "none",
    "weekend_days": [5, 6],
    "day_entries": [],
    "position_step": 10,
    "panel_title": PANEL_TITLE,
    "panel_icon": PANEL_ICONS[0],
    "panel_show": True,
}

_optional_entity = vol.Any(None, "", vol.All(str, vol.Length(max=255)))

DAY_ENTRY_SCHEMA = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("name", default=""): vol.All(str, vol.Length(max=100)),
        vol.Required("type"): vol.In(DAY_ENTRY_TYPES),
        vol.Required("month"): vol.All(int, vol.Range(min=1, max=12)),
        vol.Required("day"): vol.All(int, vol.Range(min=1, max=31)),
        vol.Optional("year"): vol.Any(None, vol.All(int, vol.Range(min=2000, max=2100))),
    }
)

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Optional("pause_mode"): vol.In([PAUSE_PLAN_CHANGE, PAUSE_DURATION]),
        vol.Optional("pause_minutes"): vol.All(int, vol.Range(min=1, max=1440)),
        vol.Optional("check_enabled"): bool,
        vol.Optional("check_delay_s"): vol.All(int, vol.Range(min=10, max=300)),
        vol.Optional("presence_entity"): _optional_entity,
        vol.Optional("away_delay_min"): vol.All(int, vol.Range(min=0, max=240)),
        vol.Optional("holiday_source"): vol.In(["none", "api"]),
        vol.Optional("holiday_state"): vol.Any(None, "", vol.In(STATE_CODES)),
        vol.Optional("weekend_days"): vol.All([vol.All(int, vol.Range(min=0, max=6))], vol.Length(max=7)),
        vol.Optional("day_entries"): [DAY_ENTRY_SCHEMA],
        vol.Optional("position_step"): vol.In(list(POSITION_STEPS)),
        vol.Optional("panel_title"): vol.All(str, vol.Strip, vol.Length(max=40)),
        vol.Optional("panel_icon"): vol.In(PANEL_ICONS),
        vol.Optional("panel_show"): bool,
    }
)

KNOWN_KEYS = {str(key) for key in OPTIONS_SCHEMA.schema}


def normalize_options(options: dict[str, Any]) -> dict[str, Any]:
    """Drop keys of removed settings and map removed values, so old entries can be read and saved."""
    data = {key: value for key, value in options.items() if key in KNOWN_KEYS}
    if data.get("holiday_source") not in (None, "none", "api"):
        data["holiday_source"] = "none"
    return data


def clean_options(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate options and drop empty optional values. Raises ``vol.Invalid`` on bad input."""
    data = OPTIONS_SCHEMA(raw)
    if "weekend_days" in data:
        data["weekend_days"] = sorted(set(data["weekend_days"]))
    return {key: value for key, value in data.items() if value not in (None, "")}
