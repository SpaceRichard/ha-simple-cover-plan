"""On-delay and hold time (against flapping from clouds or noisy sensors)."""

from __future__ import annotations

from datetime import datetime, timedelta


class Debouncer:
    def __init__(
        self, on_delay: timedelta = timedelta(0), hold: timedelta = timedelta(0), initial: bool = False
    ) -> None:
        self.on_delay = on_delay
        self.hold = hold
        self.state = initial
        self._since: datetime | None = None

    def update(self, now: datetime, raw: bool) -> bool:
        if raw == self.state:
            self._since = None
            return self.state
        if self._since is None:
            self._since = now
        wait = self.on_delay if raw else self.hold
        if now - self._since >= wait:
            self.state = raw
            self._since = None
        return self.state
