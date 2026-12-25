"""Binary sensor: is sun protection currently released?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SimpleCoverPlanConfigEntry, SimpleCoverPlanCoordinator
from .entity import HouseEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SimpleCoverPlanConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SunReleasedBinarySensor(entry.runtime_data)])


class SunReleasedBinarySensor(HouseEntity, BinarySensorEntity):
    def __init__(self, coordinator: SimpleCoverPlanCoordinator) -> None:
        super().__init__(coordinator, "sun_released")

    @property
    def is_on(self) -> bool:
        return self.coordinator.controller.sun_released
