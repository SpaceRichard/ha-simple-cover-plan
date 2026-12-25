"""Home Assistant implementation of the controller host."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date, datetime

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .host import CoverInfo

UNAVAILABLE = ("unavailable", "unknown")


class HASun:
    """Sun events and position from the ``sun`` integration."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    def event(self, day: date, name: str) -> datetime | None:
        return get_astral_event_date(self._hass, name, day)

    def position(self, now: datetime) -> tuple[float, float]:
        state = self._hass.states.get("sun.sun")
        if state is None:
            return (0.0, -90.0)
        try:
            return (float(state.attributes["azimuth"]), float(state.attributes["elevation"]))
        except (KeyError, TypeError, ValueError):
            return (0.0, -90.0)


class HAHost:
    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._sun = HASun(hass)
        self.context = Context()

    def now(self) -> datetime:
        return dt_util.now()

    def sun(self) -> HASun:
        return self._sun

    def sensor_state(self, entity_id: str) -> str | None:
        state = self._hass.states.get(entity_id)
        if state is None or state.state in UNAVAILABLE:
            return None
        return state.state

    def cover_info(self, entity_id: str) -> CoverInfo | None:
        state = self._hass.states.get(entity_id)
        if state is None or state.state in UNAVAILABLE:
            return None
        position = state.attributes.get("current_position")
        if position is None and state.state == "closed":
            position = 0
        return CoverInfo(
            position=float(position) if position is not None else None,
            moving=state.state in ("opening", "closing"),
        )

    async def async_set_position(self, entity_id: str, position: int) -> None:
        await self._hass.services.async_call(
            "cover",
            "set_cover_position",
            {"entity_id": entity_id, "position": position},
            blocking=False,
            context=self.context,
        )

    async def async_command(self, entity_id: str, command: str) -> None:
        await self._hass.services.async_call(
            "cover", f"{command}_cover", {"entity_id": entity_id}, blocking=False, context=self.context
        )

    def call_later(self, delay_s: float, callback: Callable[[], Awaitable[None]]) -> Callable[[], None]:
        async def _run(_now: datetime) -> None:
            await callback()

        return async_call_later(self._hass, delay_s, _run)

    def fire_event(self, name: str, data: dict) -> None:
        self._hass.bus.async_fire(f"{DOMAIN}_{name}", data)
