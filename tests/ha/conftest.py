"""Fixtures for tests that run inside a Home Assistant test instance."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.simple_cover_plan.const import DOMAIN, MODEL_STORAGE_KEY
from custom_components.simple_cover_plan.engine import model_to_dict
from custom_components.simple_cover_plan.engine.models import TARGET_GROUP, Assignment, Cover, Group, Target
from tests.conftest import build, night_plan


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the integration from this repository."""


def example_model_dict() -> dict:
    covers = [
        Cover(id="c1", entity="cover.example_1", name="Example 1", orientation="S"),
        Cover(id="c2", entity="cover.example_2", name="Example 2", orientation="W"),
    ]
    group = Group("g", "Group", ("c1", "c2"), drive_gap_s=15)
    return model_to_dict(build(covers, [night_plan()], [Assignment("a1", Target(TARGET_GROUP, "g"), "night")], [group]))


@pytest.fixture
def stored_model(hass_storage) -> dict:
    data = example_model_dict()
    hass_storage[MODEL_STORAGE_KEY] = {"version": 1, "minor_version": 1, "key": MODEL_STORAGE_KEY, "data": data}
    return data


@pytest.fixture
def cover_calls(hass):
    return async_mock_service(hass, "cover", "set_cover_position")


@pytest.fixture
def mock_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, title="SimpleCoverPlan", options={"holiday_source": "none"})
    entry.add_to_hass(hass)
    return entry


def set_cover(hass, entity_id: str, position: int, state: str = "open") -> None:
    hass.states.async_set(entity_id, state, {"current_position": position})
