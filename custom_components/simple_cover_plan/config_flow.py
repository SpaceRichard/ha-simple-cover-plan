"""Config flow: one instance, settings in the options flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN, NAME, STATE_NAMES
from .settings_schema import DEFAULT_OPTIONS
from .state import PAUSE_DURATION, PAUSE_PLAN_CHANGE

def _state_select() -> selector.SelectSelector:
    """State codes are upper case, which translation keys must not be: label them here."""
    options = [selector.SelectOptionDict(value=code, label=name) for code, name in STATE_NAMES.items()]
    return selector.SelectSelector(
        selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
    )


def _select(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options, mode=selector.SelectSelectorMode.DROPDOWN, translation_key=key
        )
    )


def _number(minimum: int, maximum: int, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum, max=maximum, step=1, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX
        )
    )


def _entity(domains: list[str]) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domains))


class SimpleCoverPlanConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=dict(DEFAULT_OPTIONS))
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> SimpleCoverPlanOptionsFlow:
        return SimpleCoverPlanOptionsFlow()


class SimpleCoverPlanOptionsFlow(OptionsFlow):
    """Options: general, holidays and presence. Each step only touches its own keys."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["general", "holidays", "presence"])

    def _save(self, keys: tuple[str, ...], user_input: dict[str, Any]) -> ConfigFlowResult:
        options = {k: v for k, v in self.config_entry.options.items() if k not in keys}
        options.update(user_input)
        return self.async_create_entry(data=options)

    def _suggest(self, schema: vol.Schema) -> vol.Schema:
        return self.add_suggested_values_to_schema(schema, self.config_entry.options)

    async def async_step_general(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        keys = ("pause_mode", "pause_minutes", "check_enabled", "check_delay_s")
        if user_input is not None:
            for key in ("pause_minutes", "check_delay_s"):
                if key in user_input:
                    user_input[key] = int(user_input[key])
            return self._save(keys, user_input)
        schema = vol.Schema(
            {
                vol.Required("pause_mode", default=PAUSE_PLAN_CHANGE): _select([PAUSE_PLAN_CHANGE, PAUSE_DURATION], "pause_mode"),
                vol.Required("pause_minutes", default=60): _number(1, 1440, "min"),
                vol.Required("check_enabled", default=True): selector.BooleanSelector(),
                vol.Required("check_delay_s", default=60): _number(10, 300, "s"),
            }
        )
        return self.async_show_form(step_id="general", data_schema=self._suggest(schema))

    async def async_step_holidays(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        keys = ("holiday_source", "holiday_state")
        if user_input is not None:
            return self._save(keys, user_input)
        schema = vol.Schema(
            {
                vol.Required("holiday_source", default="none"): _select(["none", "api"], "holiday_source"),
                vol.Optional("holiday_state"): _state_select(),
            }
        )
        return self.async_show_form(step_id="holidays", data_schema=self._suggest(schema))

    async def async_step_presence(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        keys = ("presence_entity", "away_delay_min")
        if user_input is not None:
            if "away_delay_min" in user_input:
                user_input["away_delay_min"] = int(user_input["away_delay_min"])
            return self._save(keys, user_input)
        schema = vol.Schema(
            {
                vol.Optional("presence_entity"): _entity(["person", "group", "binary_sensor", "input_boolean", "device_tracker"]),
                vol.Required("away_delay_min", default=30): _number(0, 240, "min"),
            }
        )
        return self.async_show_form(step_id="presence", data_schema=self._suggest(schema))
