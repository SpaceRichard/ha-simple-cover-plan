"""Switches: house automation and per-cover automation."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SimpleCoverPlanConfigEntry, SimpleCoverPlanCoordinator
from .entity import CoverEntity, HouseEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([HouseAutomationSwitch(coordinator)])
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [c for c in coordinator.controller.model.covers if c not in known]
        known.update(new)
        async_add_entities([CoverAutomationSwitch(coordinator, c) for c in new])

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class HouseAutomationSwitch(HouseEntity, SwitchEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator) -> None:
        super().__init__(coordinator, "automation")

    @property
    def is_on(self) -> bool:
        return self.coordinator.controller.state.house_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

    async def _set(self, value: bool) -> None:
        controller = self.coordinator.controller
        controller.state.house_enabled = value
        controller.save_state()
        await self.coordinator.async_refresh()


class CoverAutomationSwitch(CoverEntity, SwitchEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator, cover_id: str) -> None:
        super().__init__(coordinator, cover_id, "automation")

    @property
    def is_on(self) -> bool:
        return self.coordinator.controller.state.cover_enabled.get(self.cover_id, True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

    async def _set(self, value: bool) -> None:
        controller = self.coordinator.controller
        controller.state.cover_enabled[self.cover_id] = value
        controller.save_state()
        await self.coordinator.async_refresh()
