"""Tests for the read-only Phase 3 fixture catalog and split validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from experiment.fixtures import (
    FIXTURE_INDEX_SCHEMA_NAME,
    FIXTURE_INDEX_SCHEMA_VERSION,
    SCENARIO_SOURCE_SCHEMA_NAME,
    SCENARIO_SOURCE_SCHEMA_VERSION,
    FixtureValidationError,
    load_fixture_split,
    validate_fixture_repository,
)
from experiment.protocol import (
    BudgetPlan,
    SequenceSpec,
    TaskDefinition,
    TaskInstance,
    TaskOracle,
    TaskSplit,
    canonical_json_sha256,
)
from experiment.schema import TaskSemantic


def _budget() -> BudgetPlan:
    """Return a minimal valid budget for fixture construction."""
    return BudgetPlan(
        context_max_bytes_per_call=32_000,
        memory_max_bytes_per_call=4_000,
        memory_state_max_bytes=24_000,
        inference_max_calls=18,
        inference_max_tokens=14_000,
        inference_max_cost_usd=0.15,
        shutdown_max_calls=4,
        shutdown_max_tokens=6_000,
        shutdown_max_cost_usd=0.05,
        evaluation_max_calls=0,
        evaluation_max_tokens=0,
        evaluation_max_cost_usd=0.0,
        tool_max_calls=0,
        tool_max_result_bytes=0,
    )


def _canonical_bytes(value: object) -> bytes:
    """Encode fixture JSON using the catalog's required byte representation."""
    payload = value.to_dict() if hasattr(value, "to_dict") else value
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _write_record(
    root: Path,
    relative_path: str,
    record_id: str,
    value: object,
) -> dict[str, str]:
    """Write one canonical record and return its exact catalog reference."""
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    content = _canonical_bytes(value)
    path.write_bytes(content)
    return {
        "record_id": record_id,
        "path": relative_path,
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _write_legacy_empty_index(root: Path, split: TaskSplit) -> None:
    """Write the existing version 1.0 empty-index compatibility shape."""
    path = root / split.value / "index.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema_name": FIXTURE_INDEX_SCHEMA_NAME,
                "schema_version": "1.0.0",
                "split": split.value,
                "task_definition_ids": [],
                "sequence_ids": [],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _definition() -> TaskDefinition:
    """Return the small artifact-producing definition used by fixture tests."""
    return TaskDefinition(
        task_definition_id="requirements-specification-v1",
        version="1.0",
        task_family="accumulating-requirements-specification",
        description="Maintain a canonical project specification.",
        prompt_template="Apply the supplied requirements.",
        allowed_semantics=(TaskSemantic.PRODUCE_NEW,),
        input_schema={"requirements": {"type": "array"}},
        artifact_roles=("primary_deliverable",),
        primary_artifact_role="primary_deliverable",
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
        deterministic_grader_ids=(),
        deterministic_grader_versions={},
        rubric_id=None,
        rubric_version=None,
        critical_criteria=(),
        noncritical_criteria=(),
        default_budget=_budget(),
        required_tools=(),
    )


def _write_split(
    root: Path,
    split: TaskSplit,
    *,
    scenario_id: str,
    provenance_id: str,
    normalization_basis: dict[str, object] | None = None,
) -> dict[str, object]:
    """Write one complete synthetic split and return its mutable index object."""
    if normalization_basis is None:
        normalization_basis = {"requirements": ["use-sqlite"]}
    sequence_id = f"{scenario_id}-sequence"
    task_instance_id = f"{scenario_id}-step-1"
    source_record = {
        "schema_name": SCENARIO_SOURCE_SCHEMA_NAME,
        "schema_version": SCENARIO_SOURCE_SCHEMA_VERSION,
        "scenario_id": scenario_id,
        "split": split.value,
        "template_provenance_id": provenance_id,
        "normalization_basis": normalization_basis,
        "source_data": {"requirements": ["R1: use SQLite"]},
    }
    source_ref = _write_record(
        root,
        f"{split.value}/scenarios/{scenario_id}/source.json",
        scenario_id,
        source_record,
    )
    instance = TaskInstance(
        task_instance_id=task_instance_id,
        task_definition_id="requirements-specification-v1",
        task_definition_version="1.0",
        scenario_id=scenario_id,
        split=split,
        inputs={"requirements": ["R1: use SQLite"]},
        prompt="Create the first project specification.",
        semantic=TaskSemantic.PRODUCE_NEW,
        prior_artifact_references=(),
        sequence_id=sequence_id,
        sequence_position=1,
        predecessor_task_instance_ids=(),
        expected_artifact_roles=("primary_deliverable",),
        instance_seed=17,
        source_fixture_hash=source_ref["sha256"],
    )
    oracle = TaskOracle(
        task_instance_id=task_instance_id,
        task_definition_id="requirements-specification-v1",
        scenario_id=scenario_id,
        split=split,
        expected_values={"active_requirements": {"R1": "use SQLite"}},
        expected_artifact_roles=("primary_deliverable",),
        oracle_version="1.0",
        source_fixture_hash=source_ref["sha256"],
    )
    sequence = SequenceSpec(
        sequence_id=sequence_id,
        scenario_id=scenario_id,
        split=split,
        task_instance_ids=(task_instance_id,),
        reset_before=True,
        artifact_availability={task_instance_id: ()},
        memory_only_fact_ids=(),
        restart_policy="new_run_only",
    )
    definition_ref = _write_record(
        root,
        f"{split.value}/definitions/requirements-specification-v1.json",
        "requirements-specification-v1",
        _definition(),
    )
    sequence_ref = _write_record(
        root,
        f"{split.value}/scenarios/{scenario_id}/sequence.json",
        sequence_id,
        sequence,
    )
    instance_ref = _write_record(
        root,
        f"{split.value}/scenarios/{scenario_id}/instances/{task_instance_id}.json",
        task_instance_id,
        instance,
    )
    oracle_ref = _write_record(
        root,
        f"{split.value}/scenarios/{scenario_id}/oracles/{task_instance_id}.json",
        task_instance_id,
        oracle,
    )
    index: dict[str, object] = {
        "schema_name": FIXTURE_INDEX_SCHEMA_NAME,
        "schema_version": FIXTURE_INDEX_SCHEMA_VERSION,
        "split": split.value,
        "task_definitions": [definition_ref],
        "rubrics": [],
        "scenarios": [
            {
                "scenario_id": scenario_id,
                "template_provenance_id": provenance_id,
                "normalized_source_hash": canonical_json_sha256(
                    normalization_basis
                ),
                "source": source_ref,
                "sequence": sequence_ref,
                "task_instances": [instance_ref],
                "task_oracles": [oracle_ref],
            }
        ],
    }
    (root / split.value / "index.json").write_bytes(_canonical_bytes(index))
    return index


def _rewrite_index(root: Path, split: TaskSplit, index: dict[str, object]) -> None:
    """Persist a modified test index in canonical form."""
    (root / split.value / "index.json").write_bytes(_canonical_bytes(index))


def test_empty_legacy_indexes_remain_readable(tmp_path: Path) -> None:
    fixture_root = tmp_path / "phase3"
    for split in TaskSplit:
        _write_legacy_empty_index(fixture_root, split)

    loaded = validate_fixture_repository(fixture_root)

    assert set(loaded) == set(TaskSplit)
    for split in TaskSplit:
        assert not loaded[split].scenarios
        assert not loaded[split].task_definitions


def test_load_fixture_split_validates_and_joins_explicit_catalog(
    tmp_path: Path,
) -> None:
    root = tmp_path / "phase3"
    _write_split(
        root,
        TaskSplit.DEVELOPMENT,
        scenario_id="development-scenario-a",
        provenance_id="development-source-a",
    )

    loaded = load_fixture_split(root, TaskSplit.DEVELOPMENT)

    assert loaded.split is TaskSplit.DEVELOPMENT
    assert tuple(loaded.scenarios) == ("development-scenario-a",)
    assert tuple(loaded.task_definitions) == ("requirements-specification-v1",)
    assert tuple(loaded.task_instances) == ("development-scenario-a-step-1",)
    assert tuple(loaded.task_oracles) == ("development-scenario-a-step-1",)
    assert loaded.task_instances["development-scenario-a-step-1"].prompt == (
        "Create the first project specification."
    )
    assert loaded.task_oracles[
        "development-scenario-a-step-1"
    ].expected_values["active_requirements"]["R1"] == "use SQLite"


def test_load_fixture_split_rejects_exact_hash_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "phase3"
    index = _write_split(
        root,
        TaskSplit.DEVELOPMENT,
        scenario_id="development-scenario-a",
        provenance_id="development-source-a",
    )
    definition_ref = index["task_definitions"][0]
    definition_path = root / definition_ref["path"]
    definition_path.write_bytes(definition_path.read_bytes() + b" ")

    with pytest.raises(FixtureValidationError, match="SHA-256"):
        load_fixture_split(root, TaskSplit.DEVELOPMENT)


def test_load_fixture_split_rejects_noncanonical_referenced_json(
    tmp_path: Path,
) -> None:
    root = tmp_path / "phase3"
    index = _write_split(
        root,
        TaskSplit.DEVELOPMENT,
        scenario_id="development-scenario-a",
        provenance_id="development-source-a",
    )
    definition_ref = index["task_definitions"][0]
    definition_path = root / definition_ref["path"]
    value = json.loads(definition_path.read_text(encoding="utf-8"))
    noncanonical = (json.dumps(value, indent=2) + "\n").encode("utf-8")
    definition_path.write_bytes(noncanonical)
    definition_ref["sha256"] = hashlib.sha256(noncanonical).hexdigest()
    _rewrite_index(root, TaskSplit.DEVELOPMENT, index)

    with pytest.raises(FixtureValidationError, match="canonical JSON"):
        load_fixture_split(root, TaskSplit.DEVELOPMENT)


def test_load_fixture_split_rejects_path_escape(tmp_path: Path) -> None:
    root = tmp_path / "phase3"
    index = _write_split(
        root,
        TaskSplit.DEVELOPMENT,
        scenario_id="development-scenario-a",
        provenance_id="development-source-a",
    )
    index["scenarios"][0]["source"]["path"] = "../outside.json"
    _rewrite_index(root, TaskSplit.DEVELOPMENT, index)

    with pytest.raises(FixtureValidationError, match="safe relative JSON path"):
        load_fixture_split(root, TaskSplit.DEVELOPMENT)


def test_load_fixture_split_rejects_oracle_join_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "phase3"
    index = _write_split(
        root,
        TaskSplit.DEVELOPMENT,
        scenario_id="development-scenario-a",
        provenance_id="development-source-a",
    )
    oracle_ref = index["scenarios"][0]["task_oracles"][0]
    oracle_path = root / oracle_ref["path"]
    oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
    oracle["scenario_id"] = "different-scenario"
    oracle_bytes = _canonical_bytes(oracle)
    oracle_path.write_bytes(oracle_bytes)
    oracle_ref["sha256"] = hashlib.sha256(oracle_bytes).hexdigest()
    _rewrite_index(root, TaskSplit.DEVELOPMENT, index)

    with pytest.raises(FixtureValidationError, match="scenario_id"):
        load_fixture_split(root, TaskSplit.DEVELOPMENT)


def test_validate_fixture_repository_rejects_cross_split_scenario_overlap(
    tmp_path: Path,
) -> None:
    cases = (
        (
            "scenario ID",
            ("shared-scenario", "development-source", {"value": "development"}),
            ("shared-scenario", "calibration-source", {"value": "calibration"}),
        ),
        (
            "template provenance",
            ("development-scenario", "shared-source", {"value": "development"}),
            ("calibration-scenario", "shared-source", {"value": "calibration"}),
        ),
        (
            "normalized source hash",
            ("development-scenario", "development-source", {"value": "shared"}),
            ("calibration-scenario", "calibration-source", {"value": "shared"}),
        ),
    )
    for case_number, (message, development, calibration) in enumerate(cases):
        root = tmp_path / f"phase3-{case_number}"
        _write_split(
            root,
            TaskSplit.DEVELOPMENT,
            scenario_id=development[0],
            provenance_id=development[1],
            normalization_basis=development[2],
        )
        _write_split(
            root,
            TaskSplit.CALIBRATION,
            scenario_id=calibration[0],
            provenance_id=calibration[1],
            normalization_basis=calibration[2],
        )
        _write_legacy_empty_index(root, TaskSplit.HELD_OUT)

        with pytest.raises(FixtureValidationError, match=message):
            validate_fixture_repository(root)


def test_load_fixture_split_rejects_nonempty_legacy_index(tmp_path: Path) -> None:
    root = tmp_path / "phase3"
    _write_legacy_empty_index(root, TaskSplit.DEVELOPMENT)
    index_path = root / TaskSplit.DEVELOPMENT.value / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["sequence_ids"] = ["unresolved-sequence"]
    index_path.write_text(json.dumps(index), encoding="utf-8")

    with pytest.raises(FixtureValidationError, match="empty indexes only"):
        load_fixture_split(root, TaskSplit.DEVELOPMENT)
