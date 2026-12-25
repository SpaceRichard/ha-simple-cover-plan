"""Sensors: the decision per cover and the current day type."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SimpleCoverPlanConfigEntry, SimpleCoverPlanCoordinator
from .engine.models import DayType
from .entity import CoverEntity, HouseEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([DayTypeSensor(coordinator)])
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [c for c in coordinator.controller.model.covers if c not in known]
        known.update(new)
        async_add_entities([DecisionSensor(coordinator, c) for c in new])

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class DayTypeSensor(HouseEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [day_type.value for day_type in DayType]

    def __init__(self, coordinator: SimpleCoverPlanCoordinator) -> None:
        super().__init__(coordinator, "day_type")

    @property
    def native_value(self) -> str:
        return self.coordinator.controller.day_type.value


class DecisionSensor(CoverEntity, SensorEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator, cover_id: str) -> None:
        super().__init__(coordinator, cover_id, "decision")

    @property
    def icon(self) -> str:
        """Window shutter icon that reflects the state of the cover."""
        controller = self.coordinator.controller
        decision = (self.coordinator.data or {}).get(self.cover_id)
        if controller.last_move.get(self.cover_id) == "failed":
            return "mdi:window-shutter-alert"
        if self.cover_id in controller.state.pauses or (decision and decision.kind.value == "off"):
            return "mdi:window-shutter-cog"
        cover = controller.model.covers.get(self.cover_id)
        info = controller.host.cover_info(cover.entity) if cover else None
        if info is None or info.position is None:
            return "mdi:window-shutter-auto"
        return "mdi:window-shutter-open" if info.position > 0 else "mdi:window-shutter"

    @property
    def native_value(self) -> str | None:
        decision = (self.coordinator.data or {}).get(self.cover_id)
        if decision is None:
            return None
        return decision.plan_name or decision.reason

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        decision = (self.coordinator.data or {}).get(self.cover_id)
        if decision is None:
            return None
        controller = self.coordinator.controller
        pause = controller.state.pauses.get(self.cover_id)
        return {
            "kind": decision.kind.value,
            "reason": decision.reason,
            "target_position": decision.position,
            "plan_id": decision.plan_id,
            "priority": decision.priority,
            "limits": {"min": decision.limits.min_position, "max": decision.limits.max_position},
            "paused": pause is not None,
            "paused_until": pause.until.isoformat() if pause and pause.until else None,
            "last_move": controller.last_move.get(self.cover_id),
            "chain": [vars(entry) for entry in decision.chain],
        }
