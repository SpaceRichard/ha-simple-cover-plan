"""The panel's default objects must be accepted by the server-side model validation."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from custom_components.simple_cover_plan.engine import model_from_dict, model_to_dict
from custom_components.simple_cover_plan.engine.models import SchedulePlan, SunPlan

ROOT = Path(__file__).parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_panel_factories_produce_valid_models() -> None:
    result = subprocess.run(
        ["node", "tests/js/dump_defaults.mjs"], cwd=ROOT, capture_output=True, text=True, check=True, timeout=30
    )
    data = json.loads(result.stdout)
    model = model_from_dict(data)
    assert set(type(p) for p in model.plans.values()) >= {SchedulePlan, SunPlan}
    assert len(model.plans) == 4 and len(model.assignments) == 3
    assert model_to_dict(model_from_dict(model_to_dict(model))) == model_to_dict(model)


def test_protection_plan_without_sensor_can_be_saved() -> None:
    data = {"plans": [{"id": "p", "type": "protection", "conditions": [{"sensor": "", "op": ">", "value": 1}], "effect": {"kind": "hold"}}]}
    assert model_from_dict(data).plans["p"].conditions[0].sensor == ""


def test_panel_offers_the_same_sidebar_icons() -> None:
    from custom_components.simple_cover_plan.const import PANEL_ICONS

    source = (ROOT / "custom_components/simple_cover_plan/frontend/panel.js").read_text()
    line = next(line for line in source.splitlines() if line.startswith("const SIDEBAR_ICONS"))
    assert json.loads(line.split("=", 1)[1].strip().rstrip(";")) == PANEL_ICONS


def test_panel_module_imports_carry_the_current_version() -> None:
    """Browsers cache the panel modules: every import must change together with the version."""
    from custom_components.simple_cover_plan.const import VERSION

    source = (ROOT / "custom_components/simple_cover_plan/frontend/panel.js").read_text()
    manifest = json.loads((ROOT / "custom_components/simple_cover_plan/manifest.json").read_text())
    assert manifest["version"] == VERSION
    assert f'"./i18n.js?v={VERSION}"' in source and f'"./model.js?v={VERSION}"' in source
    assert f'"./sun.js?v={VERSION}"' in source and f'"./sketches.js?v={VERSION}"' in source
