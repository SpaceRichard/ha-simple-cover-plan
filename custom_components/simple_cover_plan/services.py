"""Services: pause, resume, refresh_holidays, set_special_day."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, SERVICE_PAUSE, SERVICE_REFRESH_HOLIDAYS, SERVICE_RESUME, SERVICE_SET_SPECIAL_DAY
from .coordinator import SimpleCoverPlanCoordinator

TARGET_FIELDS = {
    vol.Optional("entity_id"): cv.entity_ids,
    vol.Optional("group"): cv.string,
    vol.Optional("all"): cv.boolean,
}

PAUSE_SCHEMA = vol.Schema(
    {
        **TARGET_FIELDS,
        vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1440)),
        vol.Optional("until_plan_change", default=True): cv.boolean,
    }
)
RESUME_SCHEMA = vol.Schema(TARGET_FIELDS)
SPECIAL_DAY_SCHEMA = vol.Schema({vol.Required("date"): cv.date, vol.Optional("enabled", default=True): cv.boolean})


def get_coordinator(hass: HomeAssistant) -> SimpleCoverPlanCoordinator | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    return None


def _require_coordinator(hass: HomeAssistant) -> SimpleCoverPlanCoordinator:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return coordinator


def _cover_ids(coordinator: SimpleCoverPlanCoordinator, call: ServiceCall) -> list[str]:
    model = coordinator.controller.model
    ids: list[str] = []
    if call.data.get("all"):
        ids.extend(model.covers)
    by_entity = {cover.entity: cover.id for cover in model.covers.values()}
    for entity_id in call.data.get("entity_id", []):
        if entity_id not in by_entity:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_cover", translation_placeholders={"entity": entity_id}
            )
        ids.append(by_entity[entity_id])
    group_id = call.data.get("group")
    if group_id:
        group = model.groups.get(group_id)
        if group is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_group", translation_placeholders={"group": group_id}
            )
        ids.extend(group.members)
    unique = list(dict.fromkeys(ids))
    if not unique:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_target")
    return unique


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    async def pause(call: ServiceCall) -> None:
        coordinator = _require_coordinator(hass)
        coordinator.controller.pause(
            _cover_ids(coordinator, call), call.data.get("minutes"), call.data["until_plan_change"]
        )
        await coordinator.async_refresh()

    async def resume(call: ServiceCall) -> None:
        coordinator = _require_coordinator(hass)
        coordinator.controller.resume(_cover_ids(coordinator, call))
        await coordinator.async_refresh()

    async def refresh_holidays(call: ServiceCall) -> None:
        await _require_coordinator(hass).async_refresh_holidays()

    async def set_special_day(call: ServiceCall) -> None:
        coordinator = _require_coordinator(hass)
        coordinator.controller.set_special_day(call.data["date"], call.data["enabled"])
        await coordinator.async_refresh()

    hass.services.async_register(DOMAIN, SERVICE_PAUSE, pause, schema=PAUSE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_RESUME, resume, schema=RESUME_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_REFRESH_HOLIDAYS, refresh_holidays)
    hass.services.async_register(DOMAIN, SERVICE_SET_SPECIAL_DAY, set_special_day, schema=SPECIAL_DAY_SCHEMA)
