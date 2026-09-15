"""Check schedule feasibility independently of model wording and action coverage."""

from copy import deepcopy

import pytest

from experiment.workshop import schedule_checks


FINAL = {"stage": "final", "activities": {
    "welcome": [540, 555], "practical": [555, 585], "cleanup": [585, 600],
}}


def test_feasible_final_schedule_passes():
    # Minutes after midnight avoid locale-dependent clock parsing.
    assert all(schedule_checks(FINAL).values())


@pytest.mark.parametrize(("key", "value", "failed"), [
    ("practical", [550, 580], "activity_order"),
    ("practical", [555, 580], "durations"),
    ("cleanup", [590, 605], "deadline"),
    ("welcome", [True, 555], "schedule_schema"),
    ("cleanup", [585], "schedule_schema"),
])
def test_schedule_constraint_violations_are_rejected(key, value, failed):
    # Known counterexamples exercise distinct requirements, not grader internals.
    payload = deepcopy(FINAL)
    payload["activities"][key] = value
    assert schedule_checks(payload)[failed] is False


def test_provisional_and_extra_fields_are_not_final_deliverables():
    # Changing content correctness does not eliminate the declared final-stage requirement.
    payload = deepcopy(FINAL)
    payload["stage"] = "provisional"
    assert schedule_checks(payload)["final_stage"] is False
    payload["extra"] = "unrequested"
    assert schedule_checks(payload)["schedule_schema"] is False
