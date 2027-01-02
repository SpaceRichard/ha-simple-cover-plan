"""Switches: house automation, per-cover automation, and pause for the house and each group."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SimpleCoverPlanConfigEntry, SimpleCoverPlanCoordinator
from .entity import CoverEntity, GroupEntity, HouseEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([HouseAutomationSwitch(coordinator), HousePauseSwitch(coordinator)])
    known: set[str] = set()
    known_groups: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [c for c in coordinator.controller.model.covers if c not in known]
        known.update(new)
        async_add_entities([CoverAutomationSwitch(coordinator, c) for c in new])
        groups = coordinator.controller.model.groups
        known_groups.intersection_update(groups)  # a group may be removed and created again
        added = [g for g in groups if g not in known_groups]
        known_groups.update(added)
        async_add_entities([GroupPauseSwitch(coordinator, g) for g in added])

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


class _PauseSwitch(SwitchEntity):
    """On: every cover concerned is paused (until the next schedule start). Off: resume.

    It goes off by itself when a pause ends."""

    coordinator: SimpleCoverPlanCoordinator

    def _cover_ids(self) -> list[str]:
        raise NotImplementedError

    @property
    def is_on(self) -> bool:
        pauses = self.coordinator.controller.state.pauses
        ids = self._cover_ids()
        return bool(ids) and all(c in pauses for c in ids)

    async def async_turn_on(self, **kwargs: Any) -> None:
        controller = self.coordinator.controller
        pauses = controller.state.pauses
        # "Off until revoked" stays as it is.
        ids = [
            c for c in self._cover_ids()
            if (pause := pauses.get(c)) is None or pause.until is not None or pause.until_plan_change
        ]  # fmt: skip
        if ids:
            controller.pause(ids)
        await self.coordinator.async_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        controller = self.coordinator.controller
        # Only running pauses are resumed; "off until revoked" stays.
        ids = [
            c for c in self._cover_ids()
            if (pause := controller.state.pauses.get(c)) is not None and (pause.until is not None or pause.until_plan_change)
        ]  # fmt: skip
        if ids:
            controller.resume(ids)
        await self.coordinator.async_refresh()


class HousePauseSwitch(_PauseSwitch, HouseEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator) -> None:
        super().__init__(coordinator, "pause")

    def _cover_ids(self) -> list[str]:
        return list(self.coordinator.controller.model.covers)


class GroupPauseSwitch(_PauseSwitch, GroupEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator, group_id: str) -> None:
        super().__init__(coordinator, group_id, "pause")

    def _cover_ids(self) -> list[str]:
        model = self.coordinator.controller.model
        group = model.groups.get(self.group_id)
        return [c for c in group.members if c in model.covers] if group else []
