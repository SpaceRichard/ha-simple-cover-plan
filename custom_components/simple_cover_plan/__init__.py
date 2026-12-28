"""SimpleCoverPlan: control covers with plans. Simple by design."""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, MODEL_STORAGE_KEY, PLATFORMS, STATE_STORAGE_KEY, STORAGE_VERSION, VERSION
from .controller import Controller
from .coordinator import SimpleCoverPlanConfigEntry, SimpleCoverPlanCoordinator
from .engine import model_from_dict
from .engine.models import Model
from .host_ha import HAHost
from .panel import async_register_panel, async_remove_panel
from .services import async_setup_services
from .state import RuntimeState, Settings
from .ws_api import async_setup_ws_api

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_setup_services(hass)
    async_setup_ws_api(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry) -> bool:
    model_store: Store = Store(hass, STORAGE_VERSION, MODEL_STORAGE_KEY)
    state_store: Store = Store(hass, STORAGE_VERSION, STATE_STORAGE_KEY)

    model = Model()
    stored_model = await model_store.async_load()
    if stored_model:
        try:
            model = model_from_dict(stored_model)
        except ValueError:
            _LOGGER.exception("Stored model is invalid, starting with an empty model")
    state = RuntimeState.from_dict(await state_store.async_load())

    controller = Controller(HAHost(hass), model, Settings.from_options(entry.options), state)
    coordinator = SimpleCoverPlanCoordinator(hass, entry, controller, model_store, state_store)
    entry.runtime_data = coordinator

    controller.prime_positions()
    controller.trace("started", version=VERSION, covers=len(model.covers), last_targets=state.last_targets)
    coordinator.async_setup_listeners()
    await coordinator.async_config_entry_first_refresh()

    await async_register_panel(hass, coordinator.controller.settings)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start_holiday_schedule()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry) -> None:
    await entry.runtime_data.async_apply_settings()


async def async_unload_entry(hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        async_remove_panel(hass)
        coordinator = entry.runtime_data
        coordinator.async_remove_listeners()
        await coordinator.controller.async_stop_all()
        coordinator.controller.shutdown()
        await coordinator.state_store.async_save(coordinator.controller.state.to_dict())
    return unloaded
