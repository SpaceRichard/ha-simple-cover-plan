"""Integration tests: setup, entities, drive, services, WebSocket API, holidays, flows."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.simple_cover_plan.const import DOMAIN
from tests.ha.conftest import set_cover

BERLIN = ZoneInfo("Europe/Berlin")


async def _setup(hass: HomeAssistant, entry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _tick(hass: HomeAssistant, freezer, **delta) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.fixture
async def noon(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(datetime(2026, 3, 11, 12, 0, tzinfo=BERLIN))


async def test_config_flow_creates_single_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    assert result["options"]["pause_mode"] == "plan_change"
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert again["type"] == "abort"


async def test_options_flow_saves_only_its_keys(hass: HomeAssistant, mock_entry) -> None:
    await _setup(hass, mock_entry)
    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    assert result["type"] == "menu"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "presence"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"presence_entity": "person.someone", "away_delay_min": 15}
    )
    assert result["type"] == "create_entry"
    assert mock_entry.options["presence_entity"] == "person.someone"
    assert mock_entry.options["holiday_source"] == "none"  # untouched


async def test_setup_creates_entities_and_adopts_without_moving(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    registry = er.async_get(hass)
    ids = {e.entity_id for e in er.async_entries_for_config_entry(registry, mock_entry.entry_id)}
    assert {
        "sensor.example_1_decision", "switch.example_1_automation", "sensor.example_2_decision",
        "sensor.simplecoverplan_day_type", "switch.simplecoverplan_automation",
        "binary_sensor.simplecoverplan_sun_protection_released",
    } <= ids  # fmt: skip
    assert cover_calls == []
    state = hass.states.get("sensor.example_1_decision")
    assert state.attributes["kind"] == "position"
    assert state.attributes["icon"] == "mdi:window-shutter-open"
    assert hass.states.get("sensor.simplecoverplan_day_type").state == "workday"


async def test_schedule_drives_covers_with_group_gap(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon, freezer
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    await _tick(hass, freezer, hours=7, minutes=1)  # 19:01, night window
    assert [(c.data["entity_id"], c.data["position"]) for c in cover_calls] == [("cover.example_1", 0)]
    await _tick(hass, freezer, seconds=20)
    assert [c.data["entity_id"] for c in cover_calls] == ["cover.example_1", "cover.example_2"]
    assert hass.states.get("sensor.example_1_decision").state == "Night"


async def test_house_switch_stops_driving(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon, freezer
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.simplecoverplan_automation"}, blocking=True)
    await _tick(hass, freezer, hours=8)
    assert cover_calls == []
    assert hass.states.get("sensor.example_1_decision").attributes["kind"] == "off"


async def test_pause_service_and_manual_move(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon, freezer
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    set_cover(hass, "cover.example_1", 40)  # someone moves the cover
    await hass.async_block_till_done()
    assert hass.states.get("sensor.example_1_decision").attributes["paused"] is True
    await hass.services.async_call(DOMAIN, "resume", {"entity_id": ["cover.example_1"]}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.example_1_decision").attributes["paused"] is False
    await hass.services.async_call(DOMAIN, "pause", {"group": "g", "minutes": 30}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.example_2_decision").attributes["paused"] is True


async def test_service_rejects_unknown_target(hass: HomeAssistant, mock_entry, stored_model, noon) -> None:
    from homeassistant.exceptions import ServiceValidationError

    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "pause", {"entity_id": ["cover.nope"]}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)


async def test_special_day_service(hass: HomeAssistant, mock_entry, stored_model, noon) -> None:
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    await hass.services.async_call(DOMAIN, "set_special_day", {"date": "2026-03-11"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.simplecoverplan_day_type").state == "special_day"


async def test_websocket_get_and_save_model(hass: HomeAssistant, hass_ws_client, mock_entry, stored_model) -> None:
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/model/get"})
    reply = await client.receive_json()
    assert reply["success"] and len(reply["result"]["covers"]) == 2

    model = reply["result"]
    model["covers"].append({"id": "c3", "entity": "cover.example_3", "name": "Example 3"})
    await client.send_json({"id": 2, "type": "simple_cover_plan/model/save", "model": model})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("sensor.example_3_decision") is not None

    model["covers"][0]["id"] = "c2"  # duplicate id
    await client.send_json({"id": 3, "type": "simple_cover_plan/model/save", "model": model})
    reply = await client.receive_json()
    assert not reply["success"] and reply["error"]["code"] == "invalid_model"

    await client.send_json({"id": 4, "type": "simple_cover_plan/status"})
    reply = await client.receive_json()
    assert reply["success"] and "c1" in reply["result"]["covers"]


async def test_removing_cover_removes_its_device(hass: HomeAssistant, hass_ws_client, mock_entry, stored_model) -> None:
    from homeassistant.helpers import device_registry as dr

    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/model/get"})
    model = (await client.receive_json())["result"]
    model["covers"] = [c for c in model["covers"] if c["id"] != "c2"]
    model["groups"][0]["members"] = ["c1"]
    await client.send_json({"id": 2, "type": "simple_cover_plan/model/save", "model": model})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    registry = dr.async_get(hass)
    assert registry.async_get_device(identifiers={(DOMAIN, f"{mock_entry.entry_id}_c2")}) is None
    assert registry.async_get_device(identifiers={(DOMAIN, f"{mock_entry.entry_id}_c1")}) is not None


async def test_school_holidays_api_makes_ferien_day_type(
    hass: HomeAssistant, hass_ws_client, mock_entry, stored_model, aioclient_mock: AiohttpClientMocker, freezer
) -> None:
    client = await hass_ws_client(hass)  # authenticate before the clock is moved
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(datetime(2026, 3, 11, 12, 0, tzinfo=BERLIN))
    sample = [
        {"start": "2026-03-09T00:00Z", "end": "2026-03-13T23:59Z", "stateCode": "BY", "name": "test", "slug": "test-2026-BY"},
    ]
    aioclient_mock.get("https://schulferien-api.de/api/v2/2026?states=BY", json=sample)
    aioclient_mock.get("https://schulferien-api.de/api/v2/2027?states=BY", json=[])
    hass.config_entries.async_update_entry(mock_entry, options={"holiday_source": "api", "holiday_state": "BY"})
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.simplecoverplan_day_type").state == "school_holidays"
    assert aioclient_mock.call_count == 2
    await client.send_json({"id": 1, "type": "simple_cover_plan/settings/get"})
    table = (await client.receive_json())["result"]["holiday_list"]
    assert table == [{"name": "test", "start": "2026-03-09", "end": "2026-03-13"}]


async def test_school_holidays_failure_creates_repair_issue(
    hass: HomeAssistant, mock_entry, stored_model, aioclient_mock: AiohttpClientMocker, noon
) -> None:
    from homeassistant.helpers import issue_registry as ir

    aioclient_mock.get("https://schulferien-api.de/api/v2/2026?states=BY", status=500)
    hass.config_entries.async_update_entry(mock_entry, options={"holiday_source": "api", "holiday_state": "BY"})
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, "holidays_unavailable") is not None
    assert hass.states.get("sensor.simplecoverplan_day_type").state == "workday"


async def test_missing_cover_creates_issue_and_diagnostics(
    hass: HomeAssistant, mock_entry, stored_model, noon
) -> None:
    from homeassistant.helpers import issue_registry as ir
    from custom_components.simple_cover_plan.diagnostics import async_get_config_entry_diagnostics

    await hass.async_start()
    await _setup(hass, mock_entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "missing_cover_c1") is not None
    data = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert len(data["model"]["covers"]) == 2 and "status" in data


async def test_unload_and_reload(hass: HomeAssistant, mock_entry, stored_model, noon) -> None:
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(mock_entry.entry_id).state.value == "not_loaded"
    assert await hass.config_entries.async_setup(mock_entry.entry_id)


async def test_panel_is_registered_and_removed(hass: HomeAssistant, mock_entry, stored_model, noon) -> None:
    from homeassistant.components import frontend

    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    panel = hass.data[frontend.DATA_PANELS]["simple-cover-plan"]
    assert panel.require_admin and panel.sidebar_icon == "mdi:blinds"
    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    assert "simple-cover-plan" not in hass.data[frontend.DATA_PANELS]
    assert await hass.config_entries.async_setup(mock_entry.entry_id)  # re-registers without error
    assert "simple-cover-plan" in hass.data[frontend.DATA_PANELS]


async def test_websocket_effective_plans(hass: HomeAssistant, hass_ws_client, mock_entry, stored_model) -> None:
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/effective", "cover_id": "c1"})
    reply = await client.receive_json()
    assert reply["success"]
    plan = reply["result"]["plans"][0]
    assert (plan["plan_id"], plan["plan_type"], plan["target"]) == ("night", "schedule", {"kind": "group", "id": "g"})
    await client.send_json({"id": 2, "type": "simple_cover_plan/effective", "cover_id": "nope"})
    assert (await client.receive_json())["error"]["code"] == "unknown_cover"


async def test_websocket_settings_get_save_and_apply_live(
    hass: HomeAssistant, hass_ws_client, mock_entry, stored_model
) -> None:
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/settings/get"})
    reply = await client.receive_json()
    assert reply["success"]
    assert reply["result"]["options"]["weekend_days"] == [5, 6] and "BY" in reply["result"]["state_codes"]

    options = reply["result"]["options"] | {
        "weekend_days": [4, 5],
        "presence_entity": "person.someone",
        "day_entries": [{"id": "x", "name": "Day", "type": "special_day", "month": 1, "day": 2, "year": None}],
    }
    await client.send_json({"id": 2, "type": "simple_cover_plan/settings/save", "options": options})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    controller = mock_entry.runtime_data.controller
    assert controller.settings.weekend_days == [4, 5]
    assert controller.settings.presence_entity == "person.someone"
    assert mock_entry.state.value == "loaded"  # applied without a reload

    options["pause_minutes"] = 0  # out of range
    await client.send_json({"id": 3, "type": "simple_cover_plan/settings/save", "options": options})
    reply = await client.receive_json()
    assert not reply["success"] and reply["error"]["code"] == "invalid_settings"


async def test_websocket_preview(hass: HomeAssistant, hass_ws_client, mock_entry, stored_model, freezer) -> None:
    client = await hass_ws_client(hass)  # authenticate before the clock is moved
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(datetime(2026, 3, 11, 12, 0, tzinfo=BERLIN))
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    await client.send_json({"id": 1, "type": "simple_cover_plan/preview"})
    reply = await client.receive_json()
    assert reply["success"]
    result = reply["result"]
    assert result["day_type"] == "workday"
    night = result["plans"]["night"]
    assert night["active"] is False and night["start_day_type"] == "workday"
    assert night["start"].startswith("2026-03-11T19:00") and night["end"].startswith("2026-03-12T07:00")
    assert set(result["sun"]) == {"sunrise", "sunset", "dawn", "dusk"}
    await client.send_json({"id": 2, "type": "simple_cover_plan/preview", "date": "nonsense"})
    assert (await client.receive_json())["error"]["code"] == "invalid_date"


async def test_websocket_settings_drop_removed_keys_and_house_switch(
    hass: HomeAssistant, hass_ws_client, mock_entry, stored_model
) -> None:
    hass.config_entries.async_update_entry(
        mock_entry, options={"holiday_source": "calendar", "holiday_calendar": "calendar.x", "public_holiday_entity": "binary_sensor.w"}
    )
    set_cover(hass, "cover.example_1", 100)
    await _setup(hass, mock_entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/settings/get"})
    options = (await client.receive_json())["result"]["options"]
    assert options["holiday_source"] == "none" and "holiday_calendar" not in options and "public_holiday_entity" not in options
    assert "default_action" not in options and options["position_step"] == 10
    await client.send_json({"id": 2, "type": "simple_cover_plan/settings/save", "options": options | {"position_step": 5}})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert mock_entry.runtime_data.controller.settings.position_step == 5
    await client.send_json({"id": 3, "type": "simple_cover_plan/house/set", "enabled": False})
    assert (await client.receive_json())["success"]
    assert hass.states.get("switch.simplecoverplan_automation").state == "off"




async def test_timed_cover_uses_open_close_stop(
    hass: HomeAssistant, mock_entry, stored_model, hass_storage, noon, freezer
) -> None:
    for cover in stored_model["covers"]:
        cover.update(drive="time", travel_up_s=20, travel_down_s=20)
    closes = async_mock_service(hass, "cover", "close_cover")
    stops = async_mock_service(hass, "cover", "stop_cover")
    hass.states.async_set("cover.example_1", "open", {})
    hass.states.async_set("cover.example_2", "open", {})
    await _setup(hass, mock_entry)
    await _tick(hass, freezer, hours=7, minutes=1)
    await _tick(hass, freezer, seconds=20)  # group gap for the second cover
    assert [c.data["entity_id"] for c in closes] == ["cover.example_1", "cover.example_2"]
    await _tick(hass, freezer, seconds=30)
    await _tick(hass, freezer, seconds=30)
    assert len(stops) == 2
    assert mock_entry.runtime_data.controller.state.positions == {"c1": 0.0, "c2": 0.0}


async def test_websocket_manual_drive_and_panel_error(
    hass: HomeAssistant, hass_ws_client, mock_entry, stored_model, cover_calls
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    controller = mock_entry.runtime_data.controller
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "simple_cover_plan/manual", "action": "drive", "cover_id": "c1", "position": 40})
    reply = await client.receive_json()
    assert reply["success"] and reply["result"]["driven"] == ["c1"]
    await hass.async_block_till_done()
    assert cover_calls[-1].data == {"entity_id": "cover.example_1", "position": 40}
    assert "c1" in controller.state.pauses
    await client.send_json({"id": 2, "type": "simple_cover_plan/manual", "action": "drive", "group_id": "nope", "position": 1})
    assert not (await client.receive_json())["success"]
    error = {"at": "a", "where": "load", "tab": "status", "message": "boom", "version": "0.7.2", "browser": "x"}
    await client.send_json({"id": 3, "type": "simple_cover_plan/panel_error", "errors": [error]})
    assert (await client.receive_json())["success"]
    assert "message=boom" in controller.state.debug_log[-1]


async def test_websocket_sun_timeline_and_sensor_issue(
    hass: HomeAssistant, hass_ws_client, mock_entry, stored_model, freezer
) -> None:
    client = await hass_ws_client(hass)
    stored_model["covers"][0]["contact"] = "binary_sensor.door"
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    await client.send_json({"id": 1, "type": "simple_cover_plan/sun"})
    sun = (await client.receive_json())["result"]
    assert len(sun["path"]) == 145 and set(sun["covers"]) == {"c1", "c2"}
    await client.send_json({"id": 2, "type": "simple_cover_plan/day_plan"})
    assert (await client.receive_json())["success"]
    freezer.tick(timedelta(minutes=31))
    await mock_entry.runtime_data.async_refresh()
    assert ir.async_get(hass).async_get_issue(DOMAIN, "sensor_failed_binary_sensor.door")


async def test_websocket_test_mode(hass: HomeAssistant, hass_ws_client, mock_entry, stored_model) -> None:
    client = await hass_ws_client(hass)
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    await client.send_json({"id": 1, "type": "simple_cover_plan/test/set", "enabled": True})
    assert (await client.receive_json())["success"]
    await client.send_json({"id": 2, "type": "simple_cover_plan/status"})
    assert (await client.receive_json())["result"]["test_until"]
    await client.send_json({"id": 3, "type": "simple_cover_plan/test/set", "enabled": False})
    assert (await client.receive_json())["success"]


async def test_options_holiday_step_shows(hass: HomeAssistant, mock_entry, stored_model) -> None:
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "holidays"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"holiday_source": "none", "holiday_state": "BW"}
    )
    assert result["type"] == "create_entry"


async def test_sidebar_entry_follows_the_settings(hass: HomeAssistant, mock_entry, stored_model) -> None:
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    panel = hass.data["frontend_panels"]["simple-cover-plan"]
    assert (panel.sidebar_title, panel.sidebar_icon) == ("Cover Plan", "mdi:blinds")
    assert panel.config_panel_domain == "simple_cover_plan"
    hass.config_entries.async_update_entry(mock_entry, options={"panel_title": "Shutters", "panel_icon": "mdi:curtains"})
    await hass.async_block_till_done()
    panel = hass.data["frontend_panels"]["simple-cover-plan"]
    assert (panel.sidebar_title, panel.sidebar_icon) == ("Shutters", "mdi:curtains")
    hass.config_entries.async_update_entry(mock_entry, options={"panel_show": False})
    await hass.async_block_till_done()
    assert hass.data["frontend_panels"]["simple-cover-plan"].sidebar_title is None


async def test_pause_switches_for_house_and_group(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon
) -> None:
    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    for entity_id in ("switch.group_pause", "switch.simplecoverplan_pause"):
        assert hass.states.get(entity_id).state == "off"
        await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == "on"
        assert hass.states.get("sensor.example_2_decision").attributes["paused"] is True
        await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.example_2_decision").attributes["paused"] is False


async def test_pause_switch_keeps_off_and_follows_groups(
    hass: HomeAssistant, mock_entry, stored_model, cover_calls, noon
) -> None:
    from dataclasses import replace

    from custom_components.simple_cover_plan.engine.models import Group
    from homeassistant.helpers import device_registry as dr

    set_cover(hass, "cover.example_1", 100)
    set_cover(hass, "cover.example_2", 100)
    await _setup(hass, mock_entry)
    coordinator = mock_entry.runtime_data
    controller = coordinator.controller
    controller.pause(["c1", "c2"], minutes=None, until_plan_change=False)  # "off until revoked"
    await coordinator.async_refresh()
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.group_pause"}, blocking=True)
    await hass.async_block_till_done()
    assert set(controller.state.pauses) == {"c1", "c2"}

    model = controller.model
    registry = dr.async_get(hass)
    key = ("simple_cover_plan", f"{mock_entry.entry_id}_group_g")
    await coordinator.async_set_model(replace(model, groups={"g": replace(model.groups["g"], name="Upstairs")}))
    await hass.async_block_till_done()
    assert registry.async_get_device(identifiers={key}).name == "Upstairs"
    groups = {**controller.model.groups, "h": Group("h", "Hall", ("c1",))}
    await coordinator.async_set_model(replace(controller.model, groups=groups))
    await hass.async_block_till_done()
    assert hass.states.get("switch.hall_pause") is not None
    await coordinator.async_set_model(replace(controller.model, groups={}, assignments=[]))
    await hass.async_block_till_done()
    assert registry.async_get_device(identifiers={key}) is None
    assert hass.states.get("switch.hall_pause") is None
