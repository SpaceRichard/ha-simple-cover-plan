"""Controller: orchestrates evaluation, driving, manual detection and the position check.

It is independent of Home Assistant. Everything it needs from the outside goes through ``Host``.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any

from .engine import Context, DateRule, DayTypeResolver, Debouncer, Decision, DecisionKind, check_position, resolve
from .engine import schedule_drives, should_drive
from .engine.resolve import apply_limits
from .engine.models import TARGET_COVER, TARGET_GROUP, DayType, Model, ProtectionPlan, SpecialPlan, SunPlan, Target
from .engine.pause import Pause
from .engine.plans import SENSOR_FAILURE_GRACE, evaluate_plan, protection_active, sun_conditions_met
from .engine.preview import next_window, plan_window
from .engine.windows import open_until, row_for
from .engine.inheritance import effective_plans
from .host import CoverInfo, Host
from .state import ABSENT_STATES, PAUSE_DURATION, PRESENT_STATES, RuntimeState, Settings

_LOGGER = logging.getLogger(__name__)

MOVE_TOLERANCE = 2  # percent; smaller position changes are ignored
EXPECTATION_TIMEOUT = timedelta(minutes=5)
SETTLE_TIME = timedelta(minutes=2)
CHECK_RETRY_S = 30
CHECK_MAX_WAIT_S = 180
REPEATED_FAILURES = 3
TEST_MODE_DURATION = timedelta(minutes=60)
STARTUP_GRACE = timedelta(minutes=5)  # sensors may not be there yet: keep what applied before
HISTORY_SIZE = 10
DEBUG_LOG_SIZE = 1000
# Timed covers: above / below these targets drive fully (with a margin), which resets the estimate.
CONTACT_OPEN_STATES = frozenset({"on", "open", "tilted"})
TIMED_FULL_OPEN = 90
TIMED_FULL_CLOSE = 10
TIMED_MARGIN_S = 2.0
TIMED_LATE_REPORT = timedelta(seconds=3)


@dataclass
class _Motion:
    direction: int  # +1 opening, -1 closing
    started: datetime
    origin: float | None
    target: int
    full: bool
    then: int | None = None  # second leg when the position was unknown
    seen_moving: bool = False
    cancel: Callable[[], None] | None = None
    manual: bool = False


@dataclass
class _Expected:
    target: int
    start: float | None
    issued: datetime
    seen_movement: bool = False


class Controller:
    def __init__(
        self,
        host: Host,
        model: Model,
        settings: Settings,
        state: RuntimeState,
        rng: random.Random | None = None,
    ) -> None:
        self.host = host
        self.model = model
        self.settings = settings
        self.state = state
        self.decisions: dict[str, Decision] = {}
        self.absent = False
        self.last_move: dict[str, str] = {}
        self.failures: dict[str, int] = {}
        self.sun_released = False
        self.day_type = DayType.WORKDAY
        self._ctx: Context | None = None  # context of the last evaluation
        # Hooks set by the integration layer.
        self.request_refresh: Callable[[], None] = lambda: None
        self.save_state: Callable[[], None] = lambda: None
        self._rng = rng or random.Random()
        self._debouncers: dict[str, tuple[tuple, Debouncer]] = {}
        self._away_debouncer: Debouncer | None = None
        self._unavailable_since: dict[str, datetime] = {}
        self._positions: dict[str, float | None] = {}
        self._expected: dict[str, _Expected] = {}
        self._pending: dict[str, Callable[[], None]] = {}
        self._checks: dict[str, Callable[[], None]] = {}
        self._awaiting_check: dict[str, int] = {}
        self._settling: dict[str, tuple[int, datetime]] = {}  # own target just reached, until when
        self._motion: dict[str, _Motion] = {}  # running timed covers
        self._ended: dict[str, tuple[int, datetime]] = {}  # direction and time a timed move ended
        self._started: datetime | None = None  # first evaluation
        self._contact_seen: dict[str, bool] = dict(state.contacts)
        self._limits_seen: dict[str, object] = {}
        # Delayed drives that a restart swallowed have to be sent again.
        for cover_id in state.pending:
            state.last_targets[cover_id] = None
        state.pending.clear()

    # ------------------------------------------------------------------ evaluation

    def _sensor_ids(self) -> set[str]:
        ids: set[str] = set()
        for plan in self.model.plans.values():
            if isinstance(plan, (ProtectionPlan, SunPlan)):
                ids.update(condition.sensor for condition in plan.conditions if condition.sensor)
        return ids

    def _contact_ids(self) -> set[str]:
        return {cover.contact for cover in self.model.covers.values() if cover.contact}

    def failed_sensors(self) -> dict[str, list[str]]:
        """Sensors and contacts that have been unavailable for too long, with where they are used."""
        now = self.host.now()
        used: dict[str, list[str]] = {}
        for plan in self.model.plans.values():
            if isinstance(plan, (ProtectionPlan, SunPlan)):
                for condition in plan.conditions:
                    if condition.sensor:
                        used.setdefault(condition.sensor, []).append(plan.name)
        for cover in self.model.covers.values():
            if cover.contact:
                used.setdefault(cover.contact, []).append(cover.name or cover.entity)
        return {
            entity_id: list(dict.fromkeys(names))
            for entity_id, names in used.items()
            if entity_id in self._unavailable_since and now - self._unavailable_since[entity_id] >= SENSOR_FAILURE_GRACE
        }

    def contact_open(self, cover_id: str) -> bool:
        """Is the door or window open? An unavailable contact keeps its last known state."""
        cover = self.model.covers.get(cover_id)
        if cover is None or not cover.contact:
            return False
        value = self.host.sensor_state(cover.contact)
        if value is not None:
            self.state.contacts[cover_id] = value in CONTACT_OPEN_STATES
        return self.state.contacts.get(cover_id, False)

    def _contact_opened(self, cover_id: str) -> bool:
        """True once when the door or window has just been opened."""
        is_open = self.contact_open(cover_id)
        before = self._contact_seen.get(cover_id, False)
        self._contact_seen[cover_id] = is_open
        return is_open and not before

    def _apply_limits(self, cover_id: str, decision: Decision) -> Decision:
        """Limits of protection plans also count while paused or while "no action" leaves the cover."""
        if decision.kind not in (DecisionKind.PAUSED, DecisionKind.KEEP):
            self._limits_seen.pop(cover_id, None)
            return decision
        limits = decision.limits
        if limits.min_position is None and limits.max_position is None:
            self._limits_seen.pop(cover_id, None)
            return decision
        fresh = self._limits_seen.get(cover_id) != limits
        self._limits_seen[cover_id] = limits
        info = self.cover_info(cover_id)
        if info is None or info.position is None:
            return decision
        target = round(apply_limits(info.position, limits))
        if target == round(info.position):
            return decision
        if fresh:
            self.state.last_targets[cover_id] = None
        return replace(decision, kind=DecisionKind.POSITION, position=target, immediate=True)

    def _apply_contact(self, cover_id: str, decision: Decision, opened: bool = False) -> Decision:
        """Lockout protection: stronger than every plan. While paused it acts when the door opens."""
        if not self.contact_open(cover_id):
            return decision
        lowest = self.model.covers[cover_id].contact_position
        if decision.kind is DecisionKind.POSITION and decision.position is not None and decision.position < lowest:
            return replace(decision, position=lowest, immediate=True)
        if decision.kind is DecisionKind.KEEP or (opened and decision.kind is DecisionKind.PAUSED):
            info = self.cover_info(cover_id)
            if info is not None and info.position is not None and info.position < lowest:
                return replace(decision, kind=DecisionKind.POSITION, position=lowest, immediate=True)
        return decision

    def watched_entities(self) -> set[str]:
        """Entities whose changes should trigger a new evaluation."""
        ids = self._sensor_ids() | self._contact_ids()
        if self.settings.presence_entity:
            ids.add(self.settings.presence_entity)
        return ids

    def _read_sensors(self, now: datetime) -> dict[str, str | None]:
        values: dict[str, str | None] = {}
        for entity_id in self._sensor_ids() | self._contact_ids():
            value = self.host.sensor_state(entity_id)
            values[entity_id] = value
            if value is None:
                self._unavailable_since.setdefault(entity_id, now)
            else:
                self._unavailable_since.pop(entity_id, None)
        return values

    def _update_absent(self, now: datetime) -> bool:
        entity = self.settings.presence_entity
        if not entity:
            self._away_debouncer = None
            return False
        state = self.host.sensor_state(entity)
        previous = self._away_debouncer
        raw = previous.state if previous else self.state.absent
        if state in ABSENT_STATES:
            raw = True
        elif state in PRESENT_STATES:
            raw = False
        elif state is not None and entity.startswith(("person.", "device_tracker.")):
            raw = True  # any other state is the name of a zone
        delay = timedelta(minutes=self.settings.away_delay_min)
        if previous is None or previous.on_delay != delay:
            self._away_debouncer = Debouncer(on_delay=delay, initial=previous.state if previous else self.state.absent)
        assert self._away_debouncer is not None
        return self._away_debouncer.update(now, raw)

    def _build_context(self, now: datetime) -> Context:
        sensors = self._read_sensors(now)
        day_types = self._day_type_resolver(now)
        raw_ctx = Context(
            now=now,
            sun=self.host.sun(),
            day_types=day_types,
            sensors=sensors,
            unavailable_since=dict(self._unavailable_since),
        )
        triggered: dict[str, bool] = {}
        for plan in self.model.plans.values():
            if isinstance(plan, SunPlan):
                raw = self._after_restart(plan, now, sun_conditions_met(plan, raw_ctx), sensors)
                params = (plan.on_delay_min, plan.hold_min)
                triggered[plan.id] = self._debounce(plan.id, params, now, raw)
            elif isinstance(plan, ProtectionPlan):
                raw = self._after_restart(plan, now, protection_active(plan, raw_ctx), sensors)
                triggered[plan.id] = self._debounce(plan.id, (0, plan.hold_min), now, raw)
        self.sun_released = any(triggered.get(p.id) for p in self.model.plans.values() if isinstance(p, SunPlan))
        self.absent = self._update_absent(now)
        if triggered != self.state.triggered or self.absent != self.state.absent:
            self.state.triggered, self.state.absent = dict(triggered), self.absent
            self.save_state()
        self.day_type = day_types.day_type(now.date(), self.absent)
        return replace(
            raw_ctx,
            absent=self.absent,
            house_enabled=self.state.house_enabled,
            triggered=triggered,
            pauses=self.state.pauses,
        )

    def _after_restart(self, plan, now: datetime, raw: bool, sensors: dict) -> bool:
        """Shortly after a start, a missing sensor keeps the result from before the restart."""
        if raw or self._started is None or now - self._started >= STARTUP_GRACE:
            return raw
        missing = any(c.sensor and sensors.get(c.sensor) is None for c in plan.conditions)
        return missing and self.state.triggered.get(plan.id, False)

    def _debounce(self, plan_id: str, params: tuple[int, int], now: datetime, raw: bool) -> bool:
        known = self._debouncers.get(plan_id)
        if known is None or known[0] != params:
            initial = known[1].state if known else self.state.triggered.get(plan_id, False)
            debouncer = Debouncer(timedelta(minutes=params[0]), timedelta(minutes=params[1]), initial)
            self._debouncers[plan_id] = (params, debouncer)
        return self._debouncers[plan_id][1].update(now, raw)

    def _day_type_resolver(self, now: datetime) -> DayTypeResolver:
        rules: dict[str, list[DateRule]] = {"public_holiday": [], "special_day": []}
        for entry in self.settings.day_entries:
            try:
                rule = DateRule(int(entry["month"]), int(entry["day"]), entry.get("year"), entry.get("name", ""))
            except (KeyError, TypeError, ValueError):
                continue
            rules.setdefault(entry.get("type", ""), []).append(rule)
        return DayTypeResolver(
            holidays=[(start, end) for start, end, _ in self.state.holidays],
            special_days=self.state.special_days,
            special_rules=rules["special_day"],
            holiday_rules=rules["public_holiday"],
            weekend_days=self.settings.weekend_days,
        )

    async def async_evaluate(self) -> dict[str, Decision]:
        now = self.host.now()
        if self._started is None:
            self._started = now
        if self.state.test_until is not None and now >= self.state.test_until:
            self._end_test_mode()
        self._bound_pauses(now)
        ctx = self._build_context(now)
        self._ctx = ctx
        decisions: dict[str, Decision] = {}
        changed = False
        for cover in self.model.covers.values():
            effective = cover if self.state.cover_enabled.get(cover.id, True) else replace(cover, enabled=False)
            decision = resolve(effective, self.model, ctx)
            if decision.pause_expired:
                self.state.pauses.pop(cover.id, None)
                self.state.last_targets[cover.id] = None  # back to the plan position
                changed = True
            decision = self._apply_limits(cover.id, decision)
            opened = self._contact_opened(cover.id)
            decision = self._apply_contact(cover.id, decision, opened)
            if opened and decision.kind is DecisionKind.POSITION and cover.id in self.state.last_targets:
                self.state.last_targets[cover.id] = None  # drive up even if the target did not change
            decisions[cover.id] = decision
        self.decisions = decisions
        await self._drive(decisions)
        if changed:
            self.save_state()
        return decisions

    # ----------------------------------------------------------------------- debug

    def trace(self, what: str, cover_id: str | None = None, **data: Any) -> None:
        """One line for the debug log: in the HA log (debug level) and in the diagnostics download."""
        cover = self.model.covers.get(cover_id) if cover_id else None
        parts = [what]
        if cover_id:
            parts.append(f"cover={cover.entity if cover else cover_id}")
        parts.extend(f"{key}={value}" for key, value in data.items())
        line = " ".join(parts)
        _LOGGER.debug(line)
        self.state.debug_log.append(f"{self.host.now().isoformat(timespec='seconds')} {line}")
        del self.state.debug_log[:-DEBUG_LOG_SIZE]

    def _trace_decision(self, cover_id: str, decision: Decision) -> None:
        cover = self.model.covers[cover_id]
        info = self.host.cover_info(cover.entity)
        chain = ",".join(f"{e.plan_name}[{e.priority}]:{e.outcome}/{e.detail}" for e in decision.chain)
        self.trace(
            "decision", cover_id, kind=decision.kind.value, target=decision.position,
            plan=decision.plan_name or "default", current=info.position if info else "unavailable",
            last_target=self.state.last_targets.get(cover_id, "none"), day_type=self.day_type.value,
            chain=f"[{chain}]",
        )  # fmt: skip

    # --------------------------------------------------------------------- history

    def _log(self, cover_id: str, event: str, **data: Any) -> None:
        self.trace(event, cover_id, **data)
        entries = self.state.history.setdefault(cover_id, [])
        entry = {"at": self.host.now().isoformat(), "event": event, **data}
        if event == "small_change" and entries and entries[-1]["event"] == event:
            entry["count"] = entries.pop().get("count", 1) + 1
        entries.append(entry)
        del entries[:-HISTORY_SIZE]

    def _new_decision(self, cover_id: str, decision: Decision) -> bool:
        """True once for every change of the decision (kind, position or plan)."""
        signature = f"{decision.kind.value}|{decision.position}|{decision.plan_id}"
        if self.state.signatures.get(cover_id) == signature:
            return False
        self.state.signatures[cover_id] = signature
        self._trace_decision(cover_id, decision)
        return True

    def next_change(self, cover_id: str) -> dict[str, Any] | None:
        """The next change that follows from the time windows. Plans that depend on sensors or on the
        sun position cannot be predicted and are left out."""
        cover = self.model.covers[cover_id]
        if not self.state.house_enabled or not self.state.cover_enabled.get(cover_id, True) or not cover.enabled:
            return None
        base = self._preview_context()
        unpredictable = {p.id: False for p in self.model.plans.values() if isinstance(p, (SunPlan, ProtectionPlan))}
        base = replace(base, triggered=unpredictable)
        plans, _ = effective_plans(cover, self.model)
        moments: set[datetime] = set()
        for effective in plans:
            window = next_window(effective.plan, base)
            if window is None:
                continue
            closes = window[1] or open_until(window[0])
            stage = getattr(effective.plan, "stage", None)
            if stage is not None:
                for offset in (-1, 0):
                    earlier = plan_window(effective.plan, base, base.now.date() + timedelta(days=offset))
                    if earlier is not None and earlier[1] is not None:
                        moments.update((earlier[1], stage.until(earlier[1])))
                if window[1] is not None:
                    moments.add(stage.until(window[1]))
            moments.update((window[0], closes))
            later = next_window(effective.plan, replace(base, now=closes))
            if later is not None:
                moments.update((later[0], later[1] or open_until(later[0])))

        def key(decision: Decision) -> tuple:
            return (decision.kind, decision.position, decision.plan_id)

        current = key(resolve(cover, self.model, base))
        for moment in sorted(m for m in moments if m > base.now):
            decision = resolve(cover, self.model, replace(base, now=moment))
            if decision.kind is DecisionKind.KEEP:
                current = key(decision)  # nothing happens here, but what follows is a change again
                continue
            if key(decision) != current:
                return {
                    "at": moment.isoformat(),
                    "kind": decision.kind.value,
                    "position": decision.position,
                    "plan_name": decision.plan_name,
                }
        return None

    def day_plan(self) -> dict[str, Any]:
        """The day bars: what the time windows do with every cover today and tomorrow.

        Per cover and day a list of ``[from, to, position, start_varies, end_varies]`` in minutes of
        the day. Open stretches are left out. ``position`` None: "no action", closed until by hand.
        "Varies" marks times that follow the sun or chance.
        """
        base = self._preview_context()
        unpredictable = {p.id: False for p in self.model.plans.values() if isinstance(p, (SunPlan, ProtectionPlan))}
        base = replace(base, triggered=unpredictable)
        now = base.now
        today = now.date()

        def midnight(offset: int) -> datetime:
            return datetime.combine(today + timedelta(days=offset), time(0), tzinfo=now.tzinfo)

        def minute(moment: datetime, day_start: datetime) -> int:
            if moment.date() > day_start.date():
                return 24 * 60
            return moment.hour * 60 + moment.minute

        covers: dict[str, list] = {}
        for cover in self.model.covers.values():
            if not self.state.house_enabled or not cover.enabled or not self.state.cover_enabled.get(cover.id, True):
                continue
            plans, _ = effective_plans(cover, self.model)
            moments = {midnight(offset) for offset in range(-2, 3)}
            varies: set[datetime] = set()
            for effective in plans:
                plan = effective.plan
                stage = getattr(plan, "stage", None)
                for offset in range(-3, 2):
                    window = plan_window(plan, base, today + timedelta(days=offset))
                    if window is None:
                        continue
                    start, end = window
                    moments.update((start, end or open_until(start)))
                    if _varies(plan, base, start.date(), "start"):
                        varies.add(start)
                    if end is not None:
                        if _varies(plan, base, end.date(), "end"):
                            varies.add(end)
                        if stage is not None:
                            moments.add(stage.until(end))
            ordered = sorted(m for m in moments if midnight(-2) <= m <= midnight(2))
            days: list[list] = [[], []]
            held = 100  # the position a "no action" stretch keeps
            for start, end in zip(ordered, ordered[1:], strict=False):
                decision = resolve(cover, self.model, replace(base, now=start))
                if decision.kind is DecisionKind.KEEP:
                    position = None if held < 100 else 100
                else:
                    position = held = decision.position if decision.position is not None else held
                if position == 100:
                    continue
                for offset in (0, 1):
                    day_start = midnight(offset)
                    if not day_start <= start < midnight(offset + 1):
                        continue
                    part = [minute(start, day_start), minute(end, day_start), position, start in varies, end in varies]
                    last = days[offset][-1] if days[offset] else None
                    if last and last[1] == part[0] and last[2] == position:
                        last[1], last[4] = part[1], part[4]
                    else:
                        days[offset].append(part)
            covers[cover.id] = days
        return {"now": now.hour * 60 + now.minute, "covers": covers}

    # --------------------------------------------------------------------- pauses

    def _boundaries(self, cover, ctx: Context) -> tuple[list[datetime], bool]:
        """Starts and ends of the cover's time windows, and whether one of them has no end action."""
        plans, _ = effective_plans(cover, self.model)
        moments: list[datetime] = []
        open_end = False
        for effective in plans:
            for offset in range(-1, 15):
                window = plan_window(effective.plan, ctx, ctx.now.date() + timedelta(days=offset))
                if window is None:
                    continue
                open_end = open_end or window[1] is None
                moments.extend(m for m in window if m is not None and m > ctx.now)
        return sorted(moments), open_end

    def _bound_pauses(self, now: datetime) -> None:
        """A pause "until plan change" can last forever when the plan never changes. Then it ends at
        the next window start or end ("no action"), or after the pause duration (no time windows)."""
        for cover_id, pause in list(self.state.pauses.items()):
            cover = self.model.covers.get(cover_id)
            if cover is None or not pause.until_plan_change or pause.until is not None:
                continue
            ctx = replace(self._preview_context(), now=pause.started.astimezone(now.tzinfo))
            moments, open_end = self._boundaries(cover, ctx)
            if not moments:
                until = pause.started + timedelta(minutes=self.settings.pause_minutes)
            elif open_end:
                until = moments[0]
            else:
                continue
            self.state.pauses[cover_id] = replace(pause, until=until)
            self.save_state()

    # ------------------------------------------------------------------ test mode

    @property
    def testing(self) -> bool:
        return self.state.test_until is not None and self.host.now() < self.state.test_until

    def set_test_mode(self, enabled: bool) -> None:
        """Test mode: manual operation does not pause. It ends by itself after an hour."""
        if not enabled:
            if self.state.test_until is not None:
                self._end_test_mode()
        else:
            if not self.testing:
                # Lift pauses without moving anything. "Off until revoked" stays.
                ctx = self._build_context(self.host.now())
                for cover_id, pause in list(self.state.pauses.items()):
                    cover = self.model.covers.get(cover_id)
                    if cover is None or (pause.until is None and not pause.until_plan_change):
                        continue
                    del self.state.pauses[cover_id]
                    plain = resolve(cover, self.model, replace(ctx, pauses={}))
                    self.state.last_targets[cover_id] = plain.position
            self.state.test_until = self.host.now() + TEST_MODE_DURATION
            self.trace("test_mode_on", until=self.state.test_until.isoformat())
        self.save_state()
        self.request_refresh()

    def _end_test_mode(self) -> None:
        """Afterwards every cover returns to its plan position."""
        self.state.test_until = None
        for cover_id in self.state.last_targets:
            self.state.last_targets[cover_id] = None
        self.trace("test_mode_off")
        self.save_state()

    # ---------------------------------------------------------------- timed covers

    def cover_info(self, cover_id: str) -> CoverInfo | None:
        """Position and movement of a cover; for timed covers the position is our estimate."""
        cover = self.model.covers[cover_id]
        info = self.host.cover_info(cover.entity)
        if info is None or cover.drive != "time":
            return info
        return CoverInfo(self.state.positions.get(cover_id), cover_id in self._motion)

    def _estimate(self, cover_id: str, motion: _Motion) -> float | None:
        cover = self.model.covers[cover_id]
        travel = cover.travel_up_s if motion.direction > 0 else cover.travel_down_s
        moved = (self.host.now() - motion.started).total_seconds() / travel * 100.0
        if motion.origin is None:
            if moved < 100:
                return None
            return 100.0 if motion.direction > 0 else 0.0
        return round(min(100.0, max(0.0, motion.origin + motion.direction * moved)), 1)

    async def _timed_drive(self, cover_id: str, target: int, then: int | None = None) -> None:
        cover = self.model.covers[cover_id]
        if cover_id in self._motion:
            await self.async_stop(cover_id)
        current = self.state.positions.get(cover_id)
        full = target > TIMED_FULL_OPEN or target < TIMED_FULL_CLOSE
        if not full and current is None:
            # Unknown position: go to the nearer end first, then on to the target.
            then, target, full = target, 100 if target >= 50 else 0, True
        if full:
            direction = 1 if target > 50 else -1
            travel = cover.travel_up_s if direction > 0 else cover.travel_down_s
            duration = travel * 1.1 + TIMED_MARGIN_S
        else:
            assert current is not None
            if abs(target - current) < 1:
                return
            direction = 1 if target > current else -1
            travel = cover.travel_up_s if direction > 0 else cover.travel_down_s
            duration = abs(target - current) / 100.0 * travel
        motion = _Motion(direction, self.host.now(), current, target, full, then)
        self._motion[cover_id] = motion
        self.state.moving.add(cover_id)
        self.trace("timed_start", cover_id, target=target, origin=current, seconds=round(duration, 1))
        await self.host.async_command(cover.entity, "open" if direction > 0 else "close")

        async def finish() -> None:
            if self._motion.get(cover_id) is not motion:
                return
            self._end_motion(cover_id, (100.0 if motion.direction > 0 else 0.0) if motion.full else float(motion.target))
            await self.host.async_command(cover.entity, "stop")
            if motion.then is not None:
                await self._timed_drive(cover_id, motion.then)
            self.save_state()
            self.request_refresh()

        motion.cancel = self.host.call_later(duration, finish)
        self.save_state()

    def _end_motion(self, cover_id: str, position: float | None) -> None:
        motion = self._motion.pop(cover_id, None)
        if motion is None:
            return
        if motion.cancel:
            motion.cancel()
        self.state.moving.discard(cover_id)
        self.state.positions[cover_id] = position
        self._ended[cover_id] = (motion.direction, self.host.now())
        self.trace("timed_end", cover_id, position=position)

    async def async_stop(self, cover_id: str) -> None:
        """Stop a running timed cover and keep the estimate."""
        motion = self._motion.get(cover_id)
        cover = self.model.covers.get(cover_id)
        if motion is None or cover is None:
            return
        self._end_motion(cover_id, self._estimate(cover_id, motion))
        await self.host.async_command(cover.entity, "stop")

    async def async_stop_all(self) -> None:
        for cover_id in list(self._motion):
            await self.async_stop(cover_id)

    def on_timed_state(self, cover_id: str, state: str | None) -> None:
        """State changes of a timed cover: detect operation by hand and track the estimate."""
        direction = {"opening": 1, "closing": -1}.get(state or "", 0)
        motion = self._motion.get(cover_id)
        self.trace("cover_state", cover_id, state=state, running=motion.direction if motion else 0)
        now = self.host.now()
        if motion is None:
            ended = self._ended.get(cover_id)
            if not direction or (ended and ended[0] == direction and now - ended[1] <= TIMED_LATE_REPORT):
                return
            motion = _Motion(direction, now, self.state.positions.get(cover_id), 0, False, seen_moving=True, manual=True)
            self._motion[cover_id] = motion
            self.state.moving.add(cover_id)
            self._start_pause(cover_id)
            return
        if direction == motion.direction:
            motion.seen_moving = True
        elif direction:
            # Reversed by hand.
            position = self._estimate(cover_id, motion)
            self._end_motion(cover_id, position)
            self._ended.pop(cover_id, None)
            self.on_timed_state(cover_id, state)
        elif motion.seen_moving and state is not None:
            end = 100.0 if motion.direction > 0 else 0.0
            travel = self.model.covers[cover_id]
            seconds = travel.travel_up_s if motion.direction > 0 else travel.travel_down_s
            done = motion.full and (now - motion.started).total_seconds() >= seconds * 0.9
            position = end if done else self._estimate(cover_id, motion)
            manual, then = motion.manual, motion.then
            self._end_motion(cover_id, position)
            if not manual and not done:
                self._start_pause(cover_id)  # stopped by hand
            elif done and then is not None:
                self._pending[cover_id] = self.host.call_later(0, self._resume_leg(cover_id, then))
            self.save_state()
            self.request_refresh()

    def _resume_leg(self, cover_id: str, target: int):
        async def run() -> None:
            self._pending.pop(cover_id, None)
            await self._timed_drive(cover_id, target)

        return run

    # --------------------------------------------------------------------- driving

    async def _drive(self, decisions: dict[str, Decision]) -> None:
        to_drive: dict[str, Decision] = {}
        logged = False
        for cover_id, decision in decisions.items():
            before = self.state.signatures.get(cover_id, "").split("|")[-1]
            new = self._new_decision(cover_id, decision)
            starting = (
                new and before != str(decision.plan_id)
                and isinstance(self.model.plans.get(decision.plan_id or ""), ProtectionPlan)
            )  # fmt: skip
            logged = logged or new
            plan = decision.plan_name
            if decision.kind is not DecisionKind.POSITION or decision.position is None:
                if decision.kind is DecisionKind.HOLD:
                    self._cancel_pending(cover_id)
                if decision.kind is DecisionKind.OFF and new and cover_id in self._pending:
                    self._cancel_pending(cover_id)  # switched off: a staggered drive must not follow
                    self.state.last_targets[cover_id] = None
                if decision.kind is DecisionKind.KEEP:
                    # No known target: the next plan drives again, even to the same position. Marking
                    # the cover as seen also keeps the first real decision from being silently adopted.
                    self.state.last_targets[cover_id] = None
                entries = self.state.history.get(cover_id)
                # "moved by hand" already says that the cover is paused.
                if new and not (decision.kind is DecisionKind.PAUSED and entries and entries[-1]["event"].startswith("manual")):
                    self._log(cover_id, decision.kind.value, plan=plan)
                continue
            target = decision.position
            if cover_id not in self.state.last_targets:
                # Never move on first sight: adopt the decision as the known target.
                self.state.last_targets[cover_id] = target
                self._log(cover_id, "adopted", plan=plan, position=target)
                continue
            cover = self.model.covers[cover_id]
            info = self.cover_info(cover_id)
            if info is None:
                if new:
                    self._log(cover_id, "unavailable", plan=plan, position=target)
                continue  # cover unavailable: try again on the next evaluation
            if starting:
                self.state.last_targets[cover_id] = None  # a protection plan that starts always drives
            last = self.state.last_targets[cover_id]
            # Timed covers drive fully to the ends even if the estimate says "already there".
            reset = cover.drive == "time" and (target > TIMED_FULL_OPEN or target < TIMED_FULL_CLOSE)
            # A running drive of our own towards another target has to be redirected.
            running = cover_id in self._motion or (info.moving and cover_id in self._expected)
            if ((reset or running) and last != target) or should_drive(info.position, target, last, cover.min_delta):
                to_drive[cover_id] = decision
                continue
            if last != target:
                # Remember the target even without a movement, otherwise the way back is ignored.
                self._cancel_pending(cover_id)  # a delayed drive to the old target is obsolete
                self.state.last_targets[cover_id] = target
                logged = True
                there = info.position is not None and abs(info.position - target) < 1
                self._log(cover_id, "already_there" if there else "small_change", plan=plan, position=target)
            elif new:
                self._log(cover_id, "unchanged", plan=plan, position=target)
        if not to_drive:
            if logged:
                self.save_state()
            return
        for command in schedule_drives(to_drive, self.model, self._rng):
            cover_id = command.cover_id
            self._cancel_pending(cover_id)
            self.state.last_targets[cover_id] = command.position
            reason = to_drive[cover_id].plan_id or "default"
            if command.delay_s <= 0:
                await self._issue(cover_id, command.position, reason)
            else:
                self.trace("drive_scheduled", cover_id, target=command.position, delay_s=round(command.delay_s, 1))
                self.state.pending.add(cover_id)
                self._pending[cover_id] = self.host.call_later(
                    command.delay_s, self._delayed(cover_id, command.position, reason)
                )
        self.save_state()

    def _delayed(self, cover_id: str, position: int, reason: str):
        async def run() -> None:
            self._pending.pop(cover_id, None)
            self.state.pending.discard(cover_id)
            await self._issue(cover_id, position, reason)
            self.save_state()

        return run

    async def _issue(self, cover_id: str, position: int, reason: str) -> None:
        cover = self.model.covers.get(cover_id)
        if cover is None:
            return
        info = self.cover_info(cover_id)
        start = info.position if info else None
        if cover.drive == "time":
            await self._timed_drive(cover_id, position)
        else:
            self._expected[cover_id] = _Expected(position, start, self.host.now())
            await self.host.async_set_position(cover.entity, position)
        decision = self.decisions.get(cover_id)
        self._log(cover_id, "moved", plan=decision.plan_name if decision else "", position=position)
        self.host.fire_event("moved", {"cover": cover.entity, "from": start, "to": position, "reason": reason})
        if self.settings.check_enabled and cover.drive != "time":
            self._schedule_check(cover_id, position, float(self.settings.check_delay_s), 0.0)

    def _cancel_pending(self, cover_id: str) -> None:
        cancel = self._pending.pop(cover_id, None)
        self.state.pending.discard(cover_id)
        if cancel:
            cancel()

    # ---------------------------------------------------------------- position check

    def _schedule_check(self, cover_id: str, target: int, delay_s: float, waited: float) -> None:
        previous = self._checks.pop(cover_id, None)
        if previous:
            previous()
        self._awaiting_check[cover_id] = target

        async def run() -> None:
            self._checks.pop(cover_id, None)
            await self._run_check(cover_id, target, waited + delay_s)

        self._checks[cover_id] = self.host.call_later(delay_s, run)

    async def _run_check(self, cover_id: str, target: int, waited: float) -> None:
        if self._awaiting_check.get(cover_id) != target or cover_id in self.state.pauses:
            return
        cover = self.model.covers.get(cover_id)
        if cover is None:
            return
        info = self.host.cover_info(cover.entity)
        if info and info.moving and waited < CHECK_MAX_WAIT_S:
            self._schedule_check(cover_id, target, CHECK_RETRY_S, waited)
            return
        self._awaiting_check.pop(cover_id, None)
        actual = info.position if info else None
        self.trace("position_check", cover_id, target=target, actual=actual, ok=check_position(target, actual))
        if check_position(target, actual):
            self.failures[cover_id] = 0
            self.last_move[cover_id] = "ok"
        else:
            self.failures[cover_id] = self.failures.get(cover_id, 0) + 1
            self.last_move[cover_id] = "failed"
            self._log(cover_id, "move_failed", position=target)
            self.host.fire_event("move_failed", {"cover": cover.entity, "target": target, "actual": actual})
        self.request_refresh()

    # ------------------------------------------------------------ manual detection

    def prime_positions(self) -> None:
        """Record current positions so the first state change is not mistaken for a manual move."""
        for cover in self.model.covers.values():
            info = self.host.cover_info(cover.entity)
            if cover.drive == "time":
                if cover.id in self.state.moving and cover.id not in self._motion:
                    # Restarted during a movement: the stop is missing and the position unknown.
                    self.state.positions[cover.id] = None
                    self.state.moving.discard(cover.id)
                    self._pending[cover.id] = self.host.call_later(0, self._stop_leftover(cover.entity))
                continue
            self._positions[cover.id] = info.position if info else None

    def _stop_leftover(self, entity: str):
        async def run() -> None:
            await self.host.async_command(entity, "stop")

        return run

    def on_cover_state(self, cover_id: str, position: float | None, moving: bool) -> None:
        """Called on every state change of a controlled cover."""
        if position is None or cover_id not in self.model.covers:
            return
        previous = self._positions.get(cover_id)
        self._positions[cover_id] = position
        if position != previous:
            expected_now = self._expected.get(cover_id)
            self.trace(
                "cover_state", cover_id, previous=previous, position=position, moving=moving,
                expected=expected_now.target if expected_now else None,
            )  # fmt: skip
        if cover_id in self.state.pauses:
            return
        now = self.host.now()
        expected = self._expected.get(cover_id)
        if expected and now - expected.issued > EXPECTATION_TIMEOUT:
            self._expected.pop(cover_id, None)
            expected = None
        if expected is not None:
            if moving:
                expected.seen_movement = True
            if previous is not None and position != previous:
                origin = expected.start if expected.start is not None else previous
                direction = (expected.target > origin) - (expected.target < origin)
                step = position - previous
                # Covers often overshoot and settle back by a few percent: only a reversal that
                # ends up away from the target counts.
                if direction and step * direction < 0 and abs(position - expected.target) > check_tolerance():
                    self._start_pause(cover_id)  # moving away from our target
                    return
            reached = abs(position - expected.target) <= check_tolerance()
            if reached and not moving:
                self._expected.pop(cover_id, None)
                self._settling[cover_id] = (expected.target, now + SETTLE_TIME)
            elif not moving and expected.seen_movement and not reached:
                self._start_pause(cover_id)  # stopped somewhere else
            return
        settling = self._settling.get(cover_id)
        if settling and now <= settling[1] and abs(position - settling[0]) <= check_tolerance():
            return  # late correction around our own target
        if previous is not None and abs(position - previous) >= MOVE_TOLERANCE:
            self._start_pause(cover_id)

    def _start_pause(self, cover_id: str) -> None:
        now = self.host.now()
        if self.testing:
            self._log(cover_id, "manual")
            self._drop_drive(cover_id)
            self.request_refresh()
            return
        decision = self.decisions.get(cover_id)
        winner = self.model.plans.get(decision.plan_id) if decision and decision.plan_id else None
        # During a protection plan the operation by hand stands; otherwise the next plan, protection
        # or contact has to drive again even if its target is the same as before.
        if not isinstance(winner, ProtectionPlan):
            self.state.last_targets[cover_id] = None
        staged = self._staged_plan(decision)
        if staged is not None:
            # By hand during a staged opening: drop the second step until the next window starts.
            upcoming = next_window(staged, self._preview_context())
            if upcoming is not None:
                self._set_pause(cover_id, Pause(started=now, until=upcoming[0]), manual=True)
                return
        if self.settings.pause_mode == PAUSE_DURATION:
            pause = Pause(started=now, until=now + timedelta(minutes=self.settings.pause_minutes))
        else:
            pause = Pause(started=now, until_plan_change=True, source_plan_id=decision.plan_id if decision else None)
        self._set_pause(cover_id, pause, manual=True)

    def _staged_plan(self, decision: Decision | None):
        if decision and any(e.detail == "staged" and e.plan_id == decision.plan_id for e in decision.chain):
            return self.model.plans.get(decision.plan_id)
        return None

    def _set_pause(self, cover_id: str, pause: Pause, manual: bool = False) -> None:
        self._log(cover_id, "manual" if manual else "paused")
        self.state.pauses[cover_id] = pause
        self._drop_drive(cover_id)
        self.save_state()
        self.request_refresh()

    def _drop_drive(self, cover_id: str) -> None:
        """Forget a running or delayed drive and its position check."""
        self._cancel_pending(cover_id)
        self._expected.pop(cover_id, None)
        self._settling.pop(cover_id, None)
        self._awaiting_check.pop(cover_id, None)
        cancel = self._checks.pop(cover_id, None)
        if cancel:
            cancel()

    # --------------------------------------------------------------- public actions

    def pause(self, cover_ids: list[str], minutes: int | None = None, until_plan_change: bool = True) -> None:
        now = self.host.now()
        for cover_id in cover_ids:
            if cover_id not in self.model.covers:
                continue
            decision = self.decisions.get(cover_id)
            if minutes is not None:
                pause = Pause(started=now, until=now + timedelta(minutes=minutes))
            elif until_plan_change:
                pause = Pause(started=now, until_plan_change=True, source_plan_id=decision.plan_id if decision else None)
            else:
                pause = Pause(started=now)  # until resumed
            self._set_pause(cover_id, pause)

    def resume(self, cover_ids: list[str]) -> None:
        for cover_id in cover_ids:
            if self.state.pauses.pop(cover_id, None) is not None:
                self._log(cover_id, "resumed")
                # Forget the last target so that the cover returns to the plan position now.
                self.state.last_targets[cover_id] = None
        self.save_state()
        self.request_refresh()

    # -------------------------------------------------------------- manual control

    def locking_plan(self, cover_id: str, ctx: Context | None = None) -> str | None:
        """Name of an active protection plan that forbids driving this cover by hand."""
        ctx = ctx or self._ctx
        cover = self.model.covers.get(cover_id)
        if ctx is None or cover is None:
            return None
        if not ctx.house_enabled or not self.state.cover_enabled.get(cover_id, True) or not cover.enabled:
            return None  # without automation the protection plans do not act either
        plans, _ = effective_plans(cover, self.model)
        for effective in plans:
            plan = effective.plan
            if isinstance(plan, ProtectionPlan):
                outcome = evaluate_plan(plan, cover, ctx)
                # A failed sensor that only holds the automation does not lock the panel.
                if outcome.kind != "nothing" and outcome.detail != "sensor_failed":
                    return plan.name
        return None

    async def async_manual_drive(self, cover_ids: list[str], position: int, group_id: str | None = None) -> dict:
        """Drive covers by hand (panel). The automation pauses until the next plan change."""
        ctx = self._build_context(self.host.now())
        locked: dict[str, str] = {}
        unavailable: list[str] = []
        contact: dict[str, int] = {}
        commands: dict[str, Decision] = {}
        source = Target(TARGET_GROUP, group_id) if group_id else None
        for cover_id in cover_ids:
            cover = self.model.covers.get(cover_id)
            if cover is None:
                continue
            plan_name = self.locking_plan(cover_id, ctx)
            if plan_name is not None:
                locked[cover_id] = plan_name
                self.trace("manual_locked", cover_id, plan=plan_name)
                continue
            if self.contact_open(cover_id) and position < cover.contact_position:
                contact[cover_id] = cover.contact_position
                self.trace("manual_contact_open", cover_id, target=position)
                continue
            if self.cover_info(cover_id) is None:
                unavailable.append(cover_id)
                self.trace("manual_unavailable", cover_id)
                continue
            self._pause_for_manual(cover_id, ctx)
            self._log(cover_id, "manual_drive", position=position)
            commands[cover_id] = Decision(
                DecisionKind.POSITION, position, source_target=source or Target(TARGET_COVER, cover_id)
            )
        for command in schedule_drives(commands, self.model, self._rng):
            if command.delay_s <= 0:
                await self._issue_manual(command.cover_id, position)
            else:
                self._pending[command.cover_id] = self.host.call_later(
                    command.delay_s, self._delayed_manual(command.cover_id, position)
                )
        self.save_state()
        return {"driven": list(commands), "locked": locked, "unavailable": unavailable, "contact": contact}

    async def async_manual_stop(self, cover_ids: list[str]) -> None:
        """Stop covers. Always possible, also while a protection plan is active."""
        ctx = self._build_context(self.host.now())
        for cover_id in cover_ids:
            cover = self.model.covers.get(cover_id)
            if cover is None:
                continue
            info = self.cover_info(cover_id)
            busy = (
                cover_id in self._pending
                or cover_id in self._motion
                or cover_id in self._expected
                or bool(info and info.moving)
            )
            self._cancel_pending(cover_id)
            # Stopping a cover that is at rest changes nothing; neither does stopping a protection drive.
            if busy and self.locking_plan(cover_id, ctx) is None:
                self._pause_for_manual(cover_id, ctx)
            self._log(cover_id, "manual_stop")
            if cover_id in self._motion:
                await self.async_stop(cover_id)
            else:
                await self.host.async_command(cover.entity, "stop")
        self.save_state()

    def _pause_for_manual(self, cover_id: str, ctx: Context) -> None:
        self._drop_drive(cover_id)
        if self.testing:
            # No pause: the cover stays until something changes.
            if self.state.last_targets.get(cover_id) is None:
                decision = self.decisions.get(cover_id)
                if decision is not None and decision.position is not None:
                    self.state.last_targets[cover_id] = decision.position
            return
        # No known target any more: resuming or the next plan drives again.
        self.state.last_targets[cover_id] = None
        current = self.state.pauses.get(cover_id)
        if current is not None and current.until is None and not current.until_plan_change:
            return  # "off until revoked" stays
        now = self.host.now()
        plain = resolve(self.model.covers[cover_id], self.model, replace(ctx, pauses={}))
        staged = self._staged_plan(plain)
        if staged is not None:
            # During a staged opening the second step is dropped until the next window starts.
            upcoming = next_window(staged, self._preview_context())
            if upcoming is not None:
                self.state.pauses[cover_id] = Pause(started=now, until=upcoming[0])
                return
        self.state.pauses[cover_id] = Pause(started=now, until_plan_change=True, source_plan_id=plain.plan_id)

    async def _issue_manual(self, cover_id: str, position: int) -> None:
        cover = self.model.covers.get(cover_id)
        if cover is None:
            return
        info = self.cover_info(cover_id)
        start = info.position if info else None
        if cover.drive == "time":
            await self._timed_drive(cover_id, position)
        else:
            await self.host.async_set_position(cover.entity, position)
        self.host.fire_event("moved", {"cover": cover.entity, "from": start, "to": position, "reason": "manual"})

    def _delayed_manual(self, cover_id: str, position: int):
        async def run() -> None:
            self._pending.pop(cover_id, None)
            # A protection plan may have become active while waiting for the drive gap.
            cover = self.model.covers.get(cover_id)
            blocked = cover is not None and self.contact_open(cover_id) and position < cover.contact_position
            if not blocked and self.locking_plan(cover_id, self._build_context(self.host.now())) is None:
                await self._issue_manual(cover_id, position)

        return run

    def panel_error(self, **data: str) -> None:
        """An error reported by the panel, for the debug log."""
        self.trace("panel_error", **{key: " ".join(value.split())[:300] for key, value in data.items()})
        self.save_state()

    def set_special_day(self, day: date, enabled: bool = True) -> None:
        if enabled:
            self.state.special_days.add(day)
        else:
            self.state.special_days.discard(day)
        self.save_state()
        self.request_refresh()

    def set_holidays(self, holidays: list[tuple[date, date, str]], fetched: datetime) -> None:
        self.trace("holidays_loaded", periods=len(holidays))
        self.state.holidays = holidays
        self.state.holidays_fetched = fetched
        self.save_state()
        self.request_refresh()

    def replace_model(self, model: Model) -> None:
        self.model = model
        self.trace("model_saved", covers=len(model.covers), plans=len(model.plans), assignments=len(model.assignments))
        for store in (
            self.state.last_targets, self.state.pauses, self.state.cover_enabled,
            self.state.history, self.state.signatures, self.state.positions, self.state.contacts,
        ):
            for cover_id in [c for c in store if c not in model.covers]:
                del store[cover_id]
        for cover_id in [c for c in self._pending if c not in model.covers]:
            self._cancel_pending(cover_id)
        self.prime_positions()
        self.save_state()
        self.request_refresh()

    def shutdown(self) -> None:
        for cancel in list(self._pending.values()) + list(self._checks.values()):
            cancel()
        self._pending.clear()
        self._checks.clear()

    def _preview_context(self) -> Context:
        now = self.host.now()
        return Context(now=now, sun=self.host.sun(), day_types=self._day_type_resolver(now), absent=self.absent)

    def next_windows(self) -> dict[str, tuple[datetime, datetime]]:
        """For every schedule or special plan: the window active now, or else the next one."""
        ctx = self._preview_context()
        result = {}
        for plan in self.model.plans.values():
            window = next_window(plan, ctx)
            if window is not None:
                result[plan.id] = window
        return result

    def preview(self, day: date) -> dict[str, Any]:
        """Sun events of ``day`` and, per schedule or special plan, the window active now or next."""
        ctx = self._preview_context()
        tz = ctx.now.tzinfo
        events = {}
        for name in ("sunrise", "sunset", "dawn", "dusk"):
            moment = ctx.sun.event(day, name)
            events[name] = moment.astimezone(tz).isoformat() if moment else None
        plans: dict[str, Any] = {}
        for plan_id, (start, end) in self.next_windows().items():
            plans[plan_id] = {
                "start": start.isoformat(),
                "end": end.isoformat() if end else None,
                "active": start <= ctx.now < (end or open_until(start)),
                "start_day_type": ctx.day_types.day_type(start.date()).value,
            }
        return {"date": day.isoformat(), "day_type": ctx.day_types.day_type(day).value, "sun": events, "plans": plans}

    def status(self) -> dict[str, Any]:
        windows = self.next_windows()

        def chain_entry(entry) -> dict[str, Any]:
            data = dict(vars(entry))
            window = windows.get(entry.plan_id)
            if window is not None and entry.detail == "outside_window":
                data["next_start"] = window[0].isoformat()
            return data

        def pause_info(cover_id: str) -> dict[str, Any] | None:
            pause = self.state.pauses.get(cover_id)
            if pause is None:
                return None
            kind = "duration" if pause.until else "plan_change" if pause.until_plan_change else "manual"
            return {"kind": kind, "until": pause.until.isoformat() if pause.until else None}

        return {
            "house_enabled": self.state.house_enabled,
            "test_until": self.state.test_until.isoformat() if self.testing else None,
            "absent": self.absent,
            "day_type": self.day_type.value,
            "sun_released": self.sun_released,
            "covers": {
                cover_id: {
                    "kind": decision.kind.value,
                    "position": decision.position,
                    "plan_id": decision.plan_id,
                    "plan_name": decision.plan_name,
                    "reason": decision.reason,
                    "priority": decision.priority,
                    "paused": cover_id in self.state.pauses,
                    "timed": self.model.covers[cover_id].drive == "time",
                    "current": self.state.positions.get(cover_id),
                    "next": self.next_change(cover_id) if cover_id in self.model.covers else None,
                    "history": list(reversed(self.state.history.get(cover_id, []))),
                    "pause": pause_info(cover_id),
                    "locked": self.locking_plan(cover_id),
                    "contact_open": self.contact_open(cover_id),
                    "contact_min": self.model.covers[cover_id].contact_position,
                    "last_move": self.last_move.get(cover_id),
                    "chain": [chain_entry(entry) for entry in decision.chain],
                }
                for cover_id, decision in self.decisions.items()
            },
        }


def _varies(plan, ctx: Context, day: date, side: str) -> bool:
    """Does this start or end of a window follow the sun or chance?"""
    if isinstance(plan, SpecialPlan):
        row = plan.row
    else:
        row = row_for(plan.rows, day, ctx)
    spec = None if row is None else getattr(row, side)
    return spec is not None and (spec.sun_event is not None or spec.random_min > 0)


def check_tolerance() -> int:
    from .engine.drive import POSITION_TOLERANCE

    return POSITION_TOLERANCE
