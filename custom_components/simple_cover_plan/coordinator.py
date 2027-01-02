"""Coordinator: evaluation loop, storage, listeners, holidays and repair issues."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import EventStateChangedData, async_track_state_change_event
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    HOLIDAY_REFRESH_DAYS,
    ISSUE_HOLIDAYS_UNAVAILABLE,
    ISSUE_MISSING_COVER,
    ISSUE_MOVE_FAILED,
    ISSUE_SENSOR_FAILED,
    SCAN_INTERVAL_MINUTES,
    STATE_SAVE_DELAY,
)
from .controller import REPEATED_FAILURES, Controller
from .engine import Decision, model_to_dict
from .engine.models import Model
from .panel import async_register_panel
from .state import Settings
from .holidays_source import HolidayFetchError, async_fetch_api

_LOGGER = logging.getLogger(__name__)

type SimpleCoverPlanConfigEntry = ConfigEntry[SimpleCoverPlanCoordinator]


class SimpleCoverPlanCoordinator(DataUpdateCoordinator[dict[str, Decision]]):
    config_entry: SimpleCoverPlanConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SimpleCoverPlanConfigEntry,
        controller: Controller,
        model_store: Store,
        state_store: Store,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(minutes=SCAN_INTERVAL_MINUTES),
        )
        self.controller = controller
        self.model_store = model_store
        self.state_store = state_store
        self._unsub_listeners: list[Callable[[], None]] = []
        self._entity_to_cover: dict[str, str] = {}
        self._issue_ids: set[str] = set()
        controller.request_refresh = self._request_refresh
        controller.save_state = self._save_state

    # ------------------------------------------------------------------- plumbing

    @callback
    def _request_refresh(self) -> None:
        self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _save_state(self) -> None:
        self.state_store.async_delay_save(self.controller.state.to_dict, STATE_SAVE_DELAY)

    async def _async_update_data(self) -> dict[str, Decision]:
        decisions = await self.controller.async_evaluate()
        self._sync_issues()
        return decisions

    # ------------------------------------------------------------------ listeners

    @callback
    def async_setup_listeners(self) -> None:
        self.async_remove_listeners()
        model = self.controller.model
        self._entity_to_cover = {cover.entity: cover.id for cover in model.covers.values()}
        if self._entity_to_cover:
            self._unsub_listeners.append(
                async_track_state_change_event(self.hass, list(self._entity_to_cover), self._cover_event)
            )
        watched = self.controller.watched_entities()
        if watched:
            self._unsub_listeners.append(
                async_track_state_change_event(self.hass, list(watched), self._sensor_event)
            )

    @callback
    def async_remove_listeners(self) -> None:
        while self._unsub_listeners:
            self._unsub_listeners.pop()()

    @callback
    def _cover_event(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        cover_id = self._entity_to_cover.get(entity_id)
        if cover_id is None or event.data["new_state"] is None:
            return
        cover = self.controller.model.covers.get(cover_id)
        if cover is not None and cover.drive == "time":
            state = event.data["new_state"].state
            old = event.data.get("old_state")
            if old is None or old.state != state:
                self.controller.on_timed_state(cover_id, None if state in ("unavailable", "unknown") else state)
            return
        info = self.controller.host.cover_info(entity_id)
        self.controller.on_cover_state(cover_id, info.position if info else None, info.moving if info else False)

    @callback
    def _sensor_event(self, event: Event[EventStateChangedData]) -> None:
        self._request_refresh()

    # ---------------------------------------------------------------------- model

    async def async_set_model(self, model: Model) -> None:
        """Replace and persist the model (used by the WebSocket API)."""
        removed = set(self.controller.model.covers) - set(model.covers)
        removed_groups = set(self.controller.model.groups) - set(model.groups)
        await self.model_store.async_save(model_to_dict(model))
        self.controller.replace_model(model)
        self.async_setup_listeners()
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for key in [*removed, *(f"group_{g}" for g in removed_groups)]:
            device = registry.async_get_device(identifiers={(DOMAIN, f"{entry_id}_{key}")})
            if device:
                registry.async_update_device(device.id, remove_config_entry_id=entry_id)
        for group in model.groups.values():  # a renamed group renames its device
            device = registry.async_get_device(identifiers={(DOMAIN, f"{entry_id}_group_{group.id}")})
            if device:
                registry.async_update_device(device.id, name=group.name or group.id)
        await self.async_refresh()

    async def async_apply_settings(self) -> None:
        """Apply changed options without reloading the integration."""
        old = self.controller.settings
        new = Settings.from_options(self.config_entry.options)
        self.controller.settings = new
        self.controller.trace("settings_changed", settings=new)
        self.async_setup_listeners()
        await async_register_panel(self.hass, new)  # title, icon or visibility may have changed
        source_changed = (old.holiday_source, old.holiday_state) != (new.holiday_source, new.holiday_state)
        if source_changed:
            await self.async_refresh_holidays()
        await self.async_refresh()

    # ------------------------------------------------------------------- holidays

    async def async_refresh_holidays(self) -> None:
        settings = self.controller.settings
        today = dt_util.now().date()
        if settings.holiday_source != "api" or not settings.holiday_state:
            if self.controller.state.holidays:
                self.controller.set_holidays([], dt_util.now())
            self._sync_issues()
            return
        try:
            holidays = await async_fetch_api(self.hass, settings.holiday_state, today)
        except HolidayFetchError as err:
            _LOGGER.warning("%s; keeping previously loaded data", err)
            self.controller.trace("holidays_failed", error=err)
            self._sync_issues()
            return
        self.controller.set_holidays([(h.start, h.end, h.name) for h in holidays], dt_util.now())
        self._sync_issues()

    async def _weekly_refresh(self, _now) -> None:
        await self.async_refresh_holidays()

    @callback
    def async_start_holiday_schedule(self) -> None:
        entry = self.config_entry
        entry.async_on_unload(
            async_track_time_interval(self.hass, self._weekly_refresh, timedelta(days=HOLIDAY_REFRESH_DAYS))
        )
        fetched = self.controller.state.holidays_fetched
        stale = fetched is None or dt_util.now() - fetched > timedelta(days=HOLIDAY_REFRESH_DAYS)
        if self.controller.settings.holiday_source != "none" and stale:
            entry.async_create_background_task(self.hass, self.async_refresh_holidays(), "simple_cover_plan_holidays")

    # --------------------------------------------------------------------- issues

    def _set_issue(self, issue_id: str, active: bool, key: str, placeholders: dict[str, str] | None = None) -> None:
        if active:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=key,
                translation_placeholders=placeholders,
            )
            self._issue_ids.add(issue_id)
        elif issue_id in self._issue_ids:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            self._issue_ids.discard(issue_id)

    def _sync_issues(self) -> None:
        controller = self.controller
        wanted_holidays = controller.settings.holiday_source == "api" and not controller.state.holidays
        self._set_issue(ISSUE_HOLIDAYS_UNAVAILABLE, wanted_holidays, ISSUE_HOLIDAYS_UNAVAILABLE)
        known = set()
        for cover in controller.model.covers.values():
            missing_id = f"{ISSUE_MISSING_COVER}_{cover.id}"
            failed_id = f"{ISSUE_MOVE_FAILED}_{cover.id}"
            known.update((missing_id, failed_id))
            placeholders = {"cover": cover.name or cover.entity, "entity": cover.entity}
            missing = self.hass.is_running and self.hass.states.get(cover.entity) is None
            self._set_issue(missing_id, missing, ISSUE_MISSING_COVER, placeholders)
            failed = controller.failures.get(cover.id, 0) >= REPEATED_FAILURES
            self._set_issue(failed_id, failed, ISSUE_MOVE_FAILED, placeholders)
        for entity_id, names in controller.failed_sensors().items():
            issue_id = f"{ISSUE_SENSOR_FAILED}_{entity_id}"
            known.add(issue_id)
            self._set_issue(issue_id, True, ISSUE_SENSOR_FAILED, {"entity": entity_id, "used_by": ", ".join(names)})
        for issue_id in list(self._issue_ids):
            if issue_id != ISSUE_HOLIDAYS_UNAVAILABLE and issue_id not in known:
                self._set_issue(issue_id, False, "")
