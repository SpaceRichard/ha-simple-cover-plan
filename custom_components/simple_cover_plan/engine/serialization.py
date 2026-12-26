"""Model <-> plain dict (JSON-compatible). Used by storage and the WebSocket API.

Parsing validates through the dataclass constructors and raises ``ValueError`` on bad input.
"""

from __future__ import annotations

from datetime import time
from typing import Any

from .models import (
    TARGET_COVER,
    TARGET_GROUP,
    TARGET_HOUSE,
    Assignment,
    Condition,
    Cover,
    DayType,
    Effect,
    Group,
    Model,
    ProtectionPlan,
    SchedulePlan,
    SpecialPlan,
    Stage,
    SunPlan,
    Target,
    TimeRow,
    TimeSpec,
)

SCHEMA_VERSION = 1


def _time_to_str(value: time) -> str:
    return value.strftime("%H:%M")


def _str_to_time(value: str) -> time:
    try:
        hour, minute = value.split(":")
        return time(int(hour), int(minute))
    except (AttributeError, ValueError) as err:
        raise ValueError(f"Invalid time: {value!r}") from err


def timespec_to_dict(spec: TimeSpec) -> dict[str, Any]:
    data: dict[str, Any] = {"time": _time_to_str(spec.fixed)} if spec.fixed is not None else {"sun": spec.sun_event, "offset": spec.offset_min}
    if spec.random_min:
        data["random"] = spec.random_min
    if spec.earliest:
        data["earliest"] = _time_to_str(spec.earliest)
    if spec.latest:
        data["latest"] = _time_to_str(spec.latest)
    return data


def timespec_from_dict(data: dict[str, Any]) -> TimeSpec:
    common = {
        "random_min": int(data.get("random") or 0),
        "earliest": _str_to_time(data["earliest"]) if data.get("earliest") else None,
        "latest": _str_to_time(data["latest"]) if data.get("latest") else None,
    }
    if "time" in data:
        return TimeSpec(fixed=_str_to_time(data["time"]), **common)
    return TimeSpec(sun_event=data.get("sun"), offset_min=int(data.get("offset") or 0), **common)


def condition_to_dict(condition: Condition) -> dict[str, Any]:
    return {"sensor": condition.sensor, "op": condition.op, "value": condition.value}


def condition_from_dict(data: dict[str, Any]) -> Condition:
    if not data.get("sensor"):
        raise ValueError("A condition needs a sensor")
    value = data.get("value", 0)
    if isinstance(value, str):
        try:
            value = float(value) if "." in value else int(value)
        except ValueError:
            pass
    return Condition(sensor=str(data["sensor"]), op=data.get("op", ">="), value=value)


def _row_to_dict(row: TimeRow) -> dict[str, Any]:
    return {"start": timespec_to_dict(row.start), "end": timespec_to_dict(row.end) if row.end else None}


def _row_from_dict(data: dict[str, Any]) -> TimeRow:
    end = data["end"]
    return TimeRow(timespec_from_dict(data["start"]), timespec_from_dict(end) if end else None)


def _md(value: tuple[int, int]) -> list[int]:
    return [value[0], value[1]]


def _conditions_with_migration(data: dict[str, Any], kind: str) -> tuple[tuple[Condition, ...], str]:
    """Read the condition list. Models saved before conditions existed are converted:
    temperature and brightness fields (sun plans) and the old trigger (protection plans)."""
    if "conditions" in data:
        return tuple(condition_from_dict(c) for c in data["conditions"]), data.get("combine", "all")
    items: list[Condition] = []
    combine = data.get("combine", "all")
    if kind == "sun":
        if data.get("temp_sensor") and data.get("temp_min") is not None:
            items.append(Condition(data["temp_sensor"], ">=", data["temp_min"]))
        if data.get("lux_sensor") and data.get("lux_min") is not None:
            items.append(Condition(data["lux_sensor"], ">=", data["lux_min"]))
    else:
        trigger = data.get("trigger") or {}
        sensor = trigger.get("sensor")
        if sensor:
            if trigger.get("state_equals") not in (None, ""):
                items.append(Condition(sensor, "=", trigger["state_equals"]))
            if trigger.get("above") is not None:
                items.append(Condition(sensor, ">", trigger["above"]))
            if trigger.get("below") is not None:
                items.append(Condition(sensor, "<", trigger["below"]))
            combine = "any"
    return tuple(items), combine


def _stage_to_dict(stage: Stage | None) -> dict[str, Any] | None:
    if stage is None:
        return None
    if stage.minutes is not None:
        return {"position": stage.position, "minutes": stage.minutes}
    return {"position": stage.position, "time": _time_to_str(stage.time)}


def _stage_from_dict(data: dict[str, Any] | None) -> Stage | None:
    if not data:
        return None
    return Stage(
        position=int(data["position"]),
        minutes=int(data["minutes"]) if data.get("minutes") is not None else None,
        time=_str_to_time(data["time"]) if data.get("time") else None,
    )


def plan_to_dict(plan: Any) -> dict[str, Any]:
    base = {"id": plan.id, "name": plan.name, "default_priority": plan.default_priority}
    if isinstance(plan, SchedulePlan):
        return base | {
            "type": "schedule",
            "stage": _stage_to_dict(plan.stage),
            "position": plan.position,
            "rows": {day_type.value: _row_to_dict(row) for day_type, row in plan.rows.items()},
        }
    if isinstance(plan, SpecialPlan):
        return base | {
            "type": "special",
            "stage": _stage_to_dict(plan.stage),
            "position": plan.position,
            "date_start": _md(plan.date_start),
            "date_end": _md(plan.date_end),
            "row": _row_to_dict(plan.row),
        }
    if isinstance(plan, SunPlan):
        return base | {
            "type": "sun",
            "season": [_md(plan.season[0]), _md(plan.season[1])] if plan.season else None,
            "conditions": [condition_to_dict(c) for c in plan.conditions],
            "combine": plan.combine,
            "mode": plan.mode,
            "fixed_position": plan.fixed_position,
            "min_position": plan.min_position,
            "on_delay_min": plan.on_delay_min,
            "hold_min": plan.hold_min,
            "min_elevation": plan.min_elevation,
        }
    if isinstance(plan, ProtectionPlan):
        return base | {
            "type": "protection",
            "conditions": [condition_to_dict(c) for c in plan.conditions],
            "combine": plan.combine,
            "effect": {
                "kind": plan.effect.kind,
                "position": plan.effect.position,
                "min_position": plan.effect.min_position,
                "max_position": plan.effect.max_position,
            },
            "hold_min": plan.hold_min,
            "breaks_pause": plan.breaks_pause,
            "on_sensor_failure": plan.on_sensor_failure,
        }
    raise TypeError(f"Unknown plan type: {type(plan)!r}")


def plan_from_dict(data: dict[str, Any]):
    kind = data.get("type")
    common = {"id": str(data["id"]), "name": str(data.get("name", data["id"]))}
    if "default_priority" in data:
        common["default_priority"] = int(data["default_priority"])
    if kind == "schedule":
        rows = {DayType(key): _row_from_dict(value) for key, value in data["rows"].items()}
        return SchedulePlan(
            rows=rows, position=int(data.get("position", 0)), stage=_stage_from_dict(data.get("stage")), **common
        )
    if kind == "special":
        return SpecialPlan(
            date_start=tuple(data["date_start"]),
            date_end=tuple(data["date_end"]),
            row=_row_from_dict(data["row"]),
            stage=_stage_from_dict(data.get("stage")),
            position=int(data.get("position", 100)),
            **common,
        )
    if kind == "sun":
        season = data.get("season")
        conditions, combine = _conditions_with_migration(data, "sun")
        return SunPlan(
            season=(tuple(season[0]), tuple(season[1])) if season else None,
            conditions=conditions,
            combine=combine,
            mode=data.get("mode", "computed"),
            fixed_position=int(data.get("fixed_position", 50)),
            min_position=int(data.get("min_position", 0)),
            on_delay_min=int(data.get("on_delay_min", 5)),
            hold_min=int(data.get("hold_min", 10)),
            min_elevation=float(data.get("min_elevation", 3.0)),
            **common,
        )
    if kind == "protection":
        conditions, combine = _conditions_with_migration(data, "protection")
        effect = data["effect"]
        return ProtectionPlan(
            conditions=conditions,
            combine=combine,
            effect=Effect(
                kind=effect["kind"],
                position=effect.get("position"),
                min_position=effect.get("min_position"),
                max_position=effect.get("max_position"),
            ),
            hold_min=int(data.get("hold_min", 0)),
            breaks_pause=bool(data.get("breaks_pause", True)),
            on_sensor_failure=data.get("on_sensor_failure", "triggered"),
            **common,
        )
    raise ValueError(f"Unknown plan type: {kind!r}")


def model_to_dict(model: Model) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "house": {"drive_gap_s": model.house_drive_gap_s, "random_s": model.house_random_s},
        "covers": [
            {
                "id": c.id, "entity": c.entity, "name": c.name, "orientation": c.orientation,
                "view_range": c.view_range, "window_bottom": c.window_bottom, "window_top": c.window_top,
                "depth": c.depth, "min_position": c.min_position, "min_delta": c.min_delta,
                "drive": c.drive, "enabled": c.enabled, "travel_up_s": c.travel_up_s, "travel_down_s": c.travel_down_s,
                "skylight": c.skylight, "pitch": c.pitch, "window_length": c.window_length,
                "contact": c.contact, "contact_position": c.contact_position,
            }
            for c in model.covers.values()
        ],  # fmt: skip
        "groups": [
            {"id": g.id, "name": g.name, "members": list(g.members), "drive_gap_s": g.drive_gap_s, "random_s": g.random_s}
            for g in model.groups.values()
        ],  # fmt: skip
        "plans": [plan_to_dict(p) for p in model.plans.values()],
        "assignments": [
            {
                "id": a.id,
                "target": {"kind": a.target.kind, "id": a.target.id},
                "plan_id": a.plan_id,
                "slot": a.slot,
                "priority": a.priority,
            }
            for a in model.assignments
        ],
    }


def model_from_dict(data: dict[str, Any]) -> Model:
    if data.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise ValueError("Unsupported schema version")
    try:
        house = data.get("house", {})
        model = Model(
            house_drive_gap_s=int(house.get("drive_gap_s", 0)),
            house_random_s=int(house.get("random_s", 0)),
        )
        for item in data.get("covers", []):
            cover = Cover(
                id=str(item["id"]), entity=item["entity"], name=item.get("name", ""),
                orientation=item.get("orientation"), view_range=float(item.get("view_range", 75.0)),
                window_bottom=float(item.get("window_bottom", 80.0)), window_top=float(item.get("window_top", 200.0)),
                depth=float(item.get("depth", 100.0)), min_position=int(item.get("min_position", 0)),
                min_delta=int(item.get("min_delta", 10)), drive=item.get("drive", "position"),
                enabled=bool(item.get("enabled", True)),
                travel_up_s=float(item.get("travel_up_s", 30)), travel_down_s=float(item.get("travel_down_s", 30)),
                skylight=bool(item.get("skylight", False)), pitch=float(item.get("pitch", 45)),
                window_length=float(item.get("window_length", 120)),
                contact=item.get("contact") or None, contact_position=int(item.get("contact_position", 100)),
            )  # fmt: skip
            if cover.id in model.covers:
                raise ValueError(f"Duplicate cover id: {cover.id}")
            model.covers[cover.id] = cover
        for item in data.get("groups", []):
            group = Group(
                id=str(item["id"]), name=item.get("name", ""), members=tuple(item.get("members", [])),
                drive_gap_s=int(item.get("drive_gap_s", 0)), random_s=int(item.get("random_s", 0)),
            )  # fmt: skip
            unknown = [m for m in group.members if m not in model.covers]
            if unknown:
                raise ValueError(f"Group {group.id} has unknown members: {unknown}")
            model.groups[group.id] = group
        for item in data.get("plans", []):
            plan = plan_from_dict(item)
            if plan.id in model.plans:
                raise ValueError(f"Duplicate plan id: {plan.id}")
            model.plans[plan.id] = plan
        for item in data.get("assignments", []):
            target = item["target"]
            if target["kind"] not in (TARGET_HOUSE, TARGET_GROUP, TARGET_COVER):
                raise ValueError(f"Unknown target kind: {target['kind']}")
            model.assignments.append(
                Assignment(
                    id=str(item["id"]),
                    target=Target(target["kind"], str(target.get("id", ""))),
                    plan_id=item.get("plan_id"),
                    slot=item.get("slot"),
                    priority=item.get("priority"),
                )
            )
    except (KeyError, TypeError) as err:
        raise ValueError(f"Invalid model data: {err!r}") from err
    return model
