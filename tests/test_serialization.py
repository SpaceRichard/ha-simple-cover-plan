from datetime import time

import pytest

from custom_components.simple_cover_plan.engine import model_from_dict, model_to_dict
from custom_components.simple_cover_plan.engine.models import (
    TARGET_GROUP,
    Assignment,
    Condition,
    Cover,
    DayType,
    Group,
    SpecialPlan,
    SunPlan,
    Target,
    TimeRow,
    TimeSpec,
    at,
)
from tests.conftest import alarm, build, frost_limit, house, night_plan


def _model():
    covers = [Cover(id="c1", entity="cover.c1", orientation="S"), Cover(id="c2", entity="cover.c2")]
    plans = [
        night_plan(),
        SunPlan("sun", "Sun", season=((4, 1), (9, 30)), conditions=(Condition("sensor.t", ">=", 20.0), Condition("sensor.l", ">", 1000)), combine="any", mode="fixed", fixed_position=30, min_position=10),
        SpecialPlan("fest", "Festive", (12, 1), (1, 6), TimeRow(TimeSpec(sun_event="sunset", offset_min=-30, random_min=15, earliest=time(16, 0), latest=time(18, 0)), at(21))),
        frost_limit(),
        alarm(),
    ]
    assignments = [house("night"), Assignment("a2", Target(TARGET_GROUP, "g"), "sun", priority=25),
                   Assignment("a3", Target(TARGET_GROUP, "g"), None, slot="sun")]
    return build(covers, plans, assignments, [Group("g", "G", ("c1", "c2"), 15, 5)], house_drive_gap_s=3)


def test_roundtrip_is_lossless():
    model = _model()
    data = model_to_dict(model)
    assert model_to_dict(model_from_dict(data)) == data
    assert model_from_dict(data).plans["night"].rows[DayType.SCHOOL_HOLIDAYS].end == at(8, 30)


def test_rejects_bad_input():
    data = model_to_dict(_model())
    data["groups"][0]["members"].append("missing")
    with pytest.raises(ValueError):
        model_from_dict(data)
    with pytest.raises(ValueError):
        model_from_dict({"plans": [{"id": "x", "type": "nope"}]})
    with pytest.raises(ValueError):
        model_from_dict({"covers": [{"entity": "cover.x"}]})
    with pytest.raises(ValueError):
        model_from_dict({"plans": [{"id": "p", "type": "schedule", "rows": {"workday": {"start": {"time": "25:00"}, "end": {"time": "07:00"}}}}]})
