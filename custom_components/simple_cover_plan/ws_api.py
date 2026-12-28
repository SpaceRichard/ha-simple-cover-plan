"""WebSocket API for the configuration panel (admin only)."""

from __future__ import annotations

from typing import Any

from datetime import date, timedelta

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.sun import get_astral_location
from homeassistant.util import dt as dt_util

from .engine import effective_plans, model_from_dict, model_to_dict
from .engine.compass import bearing
from .engine.solar import view_windows
from .engine.serialization import plan_to_dict
from .const import STATE_CODES
from .services import get_coordinator
from .settings_schema import DEFAULT_OPTIONS, clean_options, normalize_options


def controller_today(coordinator) -> date:
    return coordinator.controller.host.now().date()


@callback
def async_setup_ws_api(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_get_model)
    websocket_api.async_register_command(hass, ws_save_model)
    websocket_api.async_register_command(hass, ws_get_status)
    websocket_api.async_register_command(hass, ws_effective)
    websocket_api.async_register_command(hass, ws_get_settings)
    websocket_api.async_register_command(hass, ws_save_settings)
    websocket_api.async_register_command(hass, ws_preview)
    websocket_api.async_register_command(hass, ws_set_house)
    websocket_api.async_register_command(hass, ws_manual)
    websocket_api.async_register_command(hass, ws_panel_error)
    websocket_api.async_register_command(hass, ws_day_plan)
    websocket_api.async_register_command(hass, ws_set_test)
    websocket_api.async_register_command(hass, ws_sun)


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/model/get"})
@websocket_api.require_admin
@callback
def ws_get_model(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    connection.send_result(msg["id"], model_to_dict(coordinator.controller.model))


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/model/save", vol.Required("model"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_model(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    try:
        model = model_from_dict(msg["model"])
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_model", str(err))
        return
    await coordinator.async_set_model(model)
    connection.send_result(msg["id"], None)


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/status"})
@websocket_api.require_admin
@callback
def ws_get_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    connection.send_result(msg["id"], coordinator.controller.status())


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/effective", vol.Required("cover_id"): str})
@websocket_api.require_admin
@callback
def ws_effective(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Effective plans of one cover with their origin (house, group or cover) and conflicts."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    model = coordinator.controller.model
    cover = model.covers.get(msg["cover_id"])
    if cover is None:
        connection.send_error(msg["id"], "unknown_cover", "Unknown cover")
        return
    plans, conflicts = effective_plans(cover, model)
    connection.send_result(
        msg["id"],
        {
            "plans": [
                {
                    "plan_id": e.plan.id,
                    "plan_name": e.plan.name,
                    "plan_type": plan_to_dict(e.plan)["type"],
                    "priority": e.priority,
                    "target": {"kind": e.target.kind, "id": e.target.id},
                    "assignment_id": e.assignment_id,
                }
                for e in plans
            ],
            "conflicts": [{"slot": c.slot, "assignment_ids": list(c.assignment_ids)} for c in conflicts],
        },
    )


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/settings/get"})
@websocket_api.require_admin
@callback
def ws_get_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    state = coordinator.controller.state
    connection.send_result(
        msg["id"],
        {
            "options": DEFAULT_OPTIONS | normalize_options(dict(coordinator.config_entry.options)),
            "state_codes": STATE_CODES,
            "holidays": {
                "count": len(state.holidays),
                "fetched": state.holidays_fetched.isoformat() if state.holidays_fetched else None,
            },
            "holiday_list": [
                {"name": name, "start": start.isoformat(), "end": end.isoformat()}
                for start, end, name in sorted(state.holidays)
                if end >= controller_today(coordinator)
            ],
        },
    )


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/settings/save", vol.Required("options"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    try:
        options = clean_options(msg["options"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_settings", str(err))
        return
    hass.config_entries.async_update_entry(coordinator.config_entry, options=options)
    await hass.async_block_till_done()
    connection.send_result(msg["id"], None)


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/preview", vol.Optional("date"): str})
@websocket_api.require_admin
@callback
def ws_preview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """When would each schedule or special plan act on a day (default: today)?"""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    controller = coordinator.controller
    try:
        day = date.fromisoformat(msg["date"]) if msg.get("date") else controller.host.now().date()
    except ValueError:
        connection.send_error(msg["id"], "invalid_date", "Invalid date")
        return
    connection.send_result(msg["id"], controller.preview(day))


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/house/set", vol.Required("enabled"): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_house(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Turn the automation of the whole house on or off (same as the house switch entity)."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    controller = coordinator.controller
    controller.state.house_enabled = msg["enabled"]
    controller.save_state()
    await coordinator.async_refresh()
    connection.send_result(msg["id"], None)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "simple_cover_plan/manual",
        vol.Required("action"): vol.In(["drive", "stop"]),
        vol.Exclusive("cover_id", "target"): str,
        vol.Exclusive("group_id", "target"): str,
        vol.Optional("position"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_manual(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Drive or stop one cover or a group by hand."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    controller = coordinator.controller
    group_id = msg.get("group_id")
    if group_id:
        group = controller.model.groups.get(group_id)
        cover_ids = list(group.members) if group else []
    else:
        cover_ids = [msg["cover_id"]] if msg.get("cover_id") in controller.model.covers else []
    if not cover_ids:
        connection.send_error(msg["id"], "unknown_target", "Unknown cover or group")
        return
    result: dict[str, Any] = {}
    if msg["action"] == "stop":
        await controller.async_manual_stop(cover_ids)
    elif "position" in msg:
        result = await controller.async_manual_drive(cover_ids, msg["position"], group_id)
    else:
        connection.send_error(msg["id"], "invalid_position", "A position is required")
        return
    await coordinator.async_refresh()
    connection.send_result(msg["id"], result)


_ERROR_TEXT = vol.All(str, vol.Length(max=2000))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "simple_cover_plan/panel_error",
        vol.Required("errors"): vol.All(
            [
                {
                    vol.Required("at"): _ERROR_TEXT,
                    vol.Required("where"): _ERROR_TEXT,
                    vol.Required("tab"): _ERROR_TEXT,
                    vol.Required("message"): _ERROR_TEXT,
                    vol.Required("version"): _ERROR_TEXT,
                    vol.Required("browser"): _ERROR_TEXT,
                }
            ],
            vol.Length(max=20),
        ),
    }
)
@websocket_api.require_admin
@callback
def ws_panel_error(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Errors of the panel, kept in the debug log of the integration."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    for error in msg["errors"]:
        coordinator.controller.panel_error(**error)
    connection.send_result(msg["id"], None)


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/day_plan"})
@websocket_api.require_admin
@callback
def ws_day_plan(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Day bars: what the time windows do today and tomorrow."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    connection.send_result(msg["id"], coordinator.controller.day_plan())


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/sun"})
@websocket_api.require_admin
@callback
def ws_sun(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Sun path of today and, per cover, when the sun shines onto its window."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    location, height = get_astral_location(hass)
    start = dt_util.start_of_local_day()
    samples = []
    for minute in range(0, 24 * 60 + 1, 10):
        moment = start + timedelta(minutes=minute)
        samples.append(
            (minute, location.solar_azimuth(moment, height), location.solar_elevation(moment, height))
        )
    covers = {
        cover.id: {
            "bearing": bearing(cover.orientation),
            "range": 89 if cover.skylight else min(cover.view_range, 89),
            "windows": view_windows(cover, samples),
        }
        for cover in coordinator.controller.model.covers.values()
        if cover.orientation
    }
    path = [[minute, round(azimuth, 1), round(elevation, 1)] for minute, azimuth, elevation in samples]
    connection.send_result(msg["id"], {"path": path, "covers": covers})


@websocket_api.websocket_command({vol.Required("type"): "simple_cover_plan/test/set", vol.Required("enabled"): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_test(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Test mode for the whole house: manual operation does not pause, for one hour."""
    coordinator = get_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "SimpleCoverPlan is not loaded")
        return
    coordinator.controller.set_test_mode(msg["enabled"])
    await coordinator.async_refresh()
    connection.send_result(msg["id"], None)
