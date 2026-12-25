"""Interface between the controller and its environment (Home Assistant or a test double)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .engine.models import SunProvider


@dataclass(frozen=True)
class CoverInfo:
    position: float | None
    moving: bool = False


class Host(Protocol):
    def now(self) -> datetime: ...

    def sun(self) -> SunProvider: ...

    def sensor_state(self, entity_id: str) -> str | None:
        """State of an entity, or None if it is missing, unavailable or unknown."""
        ...

    def cover_info(self, entity_id: str) -> CoverInfo | None: ...

    async def async_set_position(self, entity_id: str, position: int) -> None: ...

    async def async_command(self, entity_id: str, command: str) -> None:
        """"open", "close" or "stop" (timed covers)."""
        ...

    def call_later(self, delay_s: float, callback: Callable[[], Awaitable[None]]) -> Callable[[], None]:
        """Schedule an async callback. Returns a function that cancels it."""
        ...

    def fire_event(self, name: str, data: dict) -> None: ...
