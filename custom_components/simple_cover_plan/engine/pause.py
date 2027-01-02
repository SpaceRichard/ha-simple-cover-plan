"""Pause after a manual movement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Pause:
    started: datetime
    until: datetime | None = None  # fixed duration
    until_plan_change: bool = False  # ends when the next time window of a schedule starts

    def expired(self, now: datetime) -> bool:
        return self.until is not None and now >= self.until

    def to_dict(self) -> dict:
        return {
            "started": self.started.isoformat(),
            "until": self.until.isoformat() if self.until else None,
            "until_plan_change": self.until_plan_change,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Pause:
        return cls(
            started=datetime.fromisoformat(data["started"]),
            until=datetime.fromisoformat(data["until"]) if data.get("until") else None,
            until_plan_change=bool(data.get("until_plan_change")),
        )
