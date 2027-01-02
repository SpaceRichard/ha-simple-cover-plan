"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import SimpleCoverPlanCoordinator


class HouseEntity(CoordinatorEntity[SimpleCoverPlanCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SimpleCoverPlanCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_house_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=NAME, manufacturer=NAME)


class CoverEntity(CoordinatorEntity[SimpleCoverPlanCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SimpleCoverPlanCoordinator, cover_id: str, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self.cover_id = cover_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{cover_id}_{key}"
        cover = coordinator.controller.model.covers[cover_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{cover_id}")},
            name=cover.name or cover.entity,
            manufacturer=NAME,
            via_device=(DOMAIN, entry_id),
        )

    @property
    def available(self) -> bool:
        return super().available and self.cover_id in self.coordinator.controller.model.covers


class GroupEntity(CoordinatorEntity[SimpleCoverPlanCoordinator]):
    """One device per group, named like the group, so that voice commands stay short."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SimpleCoverPlanCoordinator, group_id: str, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self.group_id = group_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_group_{group_id}_{key}"
        group = coordinator.controller.model.groups[group_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_group_{group_id}")},
            name=group.name or group_id,
            manufacturer=NAME,
            via_device=(DOMAIN, entry_id),
        )

    @property
    def available(self) -> bool:
        return super().available and self.group_id in self.coordinator.controller.model.groups
