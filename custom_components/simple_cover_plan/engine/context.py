"""Inputs of one evaluation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from .daytype import DayTypeResolver
from .models import SunProvider
from .pause import Pause


@dataclass
class Context:
    now: datetime  # timezone-aware
    sun: SunProvider
    day_types: DayTypeResolver = field(default_factory=DayTypeResolver)
    absent: bool = False
    house_enabled: bool = True
    default_action: str = "open"  # when no plan wants anything: "open" or "keep" the position
    sensors: Mapping[str, float | str | None] = field(default_factory=dict)
    unavailable_since: Mapping[str, datetime] = field(default_factory=dict)
    # Debounced results (sun release, protection triggers) per plan id. If an entry is missing,
    # the plan is evaluated from the raw sensor values.
    triggered: Mapping[str, bool] = field(default_factory=dict)
    pauses: Mapping[str, Pause] = field(default_factory=dict)
