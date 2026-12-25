"""Pause after a manual movement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Pause:
    started: datetime
    until: datetime | None = None  # fixed duration
    until_plan_change: bool = False  # ends when a different plan wins
    source_plan_id: str | None = None  # plan that was in effect when the pause started

    def expired(self, now: datetime) -> bool:
        return self.until is not None and now >= self.until

    def to_dict(self) -> dict:
        return {
            "started": self.started.isoformat(),
            "until": self.until.isoformat() if self.until else None,
            "until_plan_change": self.until_plan_change,
            "source_plan_id": self.source_plan_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Pause:
        return cls(
            started=datetime.fromisoformat(data["started"]),
            until=datetime.fromisoformat(data["until"]) if data.get("until") else None,
            until_plan_change=bool(data.get("until_plan_change")),
            source_plan_id=data.get("source_plan_id"),
        )
