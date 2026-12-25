"""Diagnostics: model, options, runtime state and status. Contains no personal data."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import SimpleCoverPlanConfigEntry
from .engine import model_to_dict


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry
) -> dict[str, Any]:
    controller = entry.runtime_data.controller
    return {
        "options": dict(entry.options),
        "model": model_to_dict(controller.model),
        "state": controller.state.to_dict(),
        "status": controller.status(),
    }
