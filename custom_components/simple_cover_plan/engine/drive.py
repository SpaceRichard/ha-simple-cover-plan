"""Drive behaviour: when to move, in which order, and whether the target was reached."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from .models import TARGET_COVER, TARGET_GROUP, Model
from .resolve import Decision, DecisionKind

POSITION_TOLERANCE = 5


@dataclass(frozen=True)
class DriveCommand:
    cover_id: str
    position: int
    delay_s: float


def should_drive(current: float | None, target: int, last_target: int | None, min_delta: int) -> bool:
    """Drive only when the target changed and the deviation is at least the minimum delta.

    The end positions 0 and 100 are always reached, even if the deviation is below the minimum delta.
    """
    if target == last_target:
        return False
    if current is None:
        return True
    difference = abs(current - target)
    if difference < 1:
        return False
    if target in (0, 100):
        return True
    return difference >= min_delta


def check_position(target: int, actual: float | None, tolerance: int = POSITION_TOLERANCE) -> bool:
    """Position check, one minute after a drive command."""
    return actual is not None and abs(actual - target) <= tolerance


def schedule_drives(
    decisions: Mapping[str, Decision], model: Model, rng: random.Random | None = None
) -> list[DriveCommand]:
    """Order and delay drive commands.

    Order, drive gap and random offset come from the target of the assignment through which the
    plan acts. Protection plans drive immediately and are not staggered.
    """
    rng = rng or random.Random()
    buckets: dict[tuple[str, str], list[str]] = {}
    commands: list[DriveCommand] = []
    for cover_id, decision in decisions.items():
        if decision.kind is not DecisionKind.POSITION or decision.position is None:
            continue
        if decision.immediate:
            commands.append(DriveCommand(cover_id, decision.position, 0.0))
            continue
        target = decision.source_target
        buckets.setdefault((target.kind, target.id), []).append(cover_id)

    for (kind, target_id), cover_ids in buckets.items():
        if kind == TARGET_COVER:
            gap, jitter, order = 0, 0, cover_ids
        elif kind == TARGET_GROUP and target_id in model.groups:
            group = model.groups[target_id]
            gap, jitter, order = group.drive_gap_s, group.random_s, list(group.members)
        else:
            gap, jitter, order = model.house_drive_gap_s, model.house_random_s, list(model.covers)
        delay = 0.0
        for index, cover_id in enumerate([c for c in order if c in cover_ids]):
            if index:
                delay += max(0.0, gap + (rng.uniform(-jitter, jitter) if jitter else 0.0))
            commands.append(DriveCommand(cover_id, decisions[cover_id].position or 0, delay))
    return sorted(commands, key=lambda c: c.delay_s)
