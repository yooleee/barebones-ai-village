"""Acceptance tests for the initial accumulating-requirements task family."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

import pytest

from experiment.artifacts import (
    ArtifactSource,
    capture_canonical_json_submission,
    reuse_artifact,
)
from experiment.evaluation import (
    HumanCriterionScore,
    build_human_rubric_result,
    run_deterministic_graders,
)
from experiment.fixtures import LoadedFixtureSplit, validate_fixture_repository
from experiment.protocol import TaskDefinition, TaskOracle, TaskSplit
from experiment.recorder import RunBundleRecorder
from experiment.schema import (
    ArtifactDisposition,
    ArtifactRecord,
    ArtifactRole,
    ArtifactValidationStatus,
    ConditionBlindingStatus,
    CriterionStatus,
    EventType,
    GraderStatus,
    LifecycleSummary,
    ResolvedArtifactBinding,
    RunState,
    TaskContract,
    TaskSemantic,
    TerminationReason,
    render_task_context,
    task_context_sha256,
)
from main import _build_run_manifest
from village.config import load_config


FIXTURE_ROOT = Path(__file__).parents[1] / "tasks" / "phase3"
SCENARIO_ID = "dev-garden-planning"
SEQUENCE_ID = f"{SCENARIO_ID}-sequence"
INSTANCE_IDS = tuple(f"{SCENARIO_ID}-step-{position}" for position in range(1, 6))
MEMORY_FACT_VALUE = "MARIGOLD-4"
DISTRACTOR_VALUE = "The neighboring chess club meets on Tuesday."
SOURCE_RUN_ID = "11111111-1111-4111-8111-111111111111"
SOURCE_ARTIFACT_ID = "22222222-2222-4222-8222-222222222222"


def _development_catalog() -> LoadedFixtureSplit:
    """Load the checked-in fixture repository through its public validator."""
    return validate_fixture_repository(FIXTURE_ROOT)[TaskSplit.DEVELOPMENT]


def _canonical_text(value: object) -> str:
    """Serialize a golden artifact exactly as the runtime capture path does."""
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )


def _mutable_json(value: object) -> object:
    """Convert immutable protocol JSON containers into ordinary test values."""
    if isinstance(value, Mapping):
        return {key: _mutable_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_mutable_json(item) for item in value]
    return value


def _utc_now() -> str:
    """Return a schema-compatible timestamp for finalized test bundles."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _bundle_for_instance(
    tmp_path: Path,
    instance_id: str,
    payload: dict[str, object],
    *,
    capture_source_artifact_id: str = SOURCE_ARTIFACT_ID,
    verified_reuse: bool = True,
) -> tuple[Path, TaskDefinition, TaskOracle]:
    """Build one finalized family bundle with deterministic predecessor evidence."""
    catalog = _development_catalog()
    instance = catalog.task_instances[instance_id]
    definition = catalog.task_definitions[instance.task_definition_id]
    oracle = catalog.task_oracles[instance_id]
    base = _build_run_manifest(load_config("config.yaml"), instance.prompt)
    # These hand-authored Phase 3 events intentionally exercise schema 1.6 compatibility.
    base = replace(base, schema_version="1.6.0", memory=replace(base.memory, evidence_version=None))
    identity = replace(
        base.identity,
        task_definition_id=definition.task_definition_id,
        task_definition_version=definition.version,
        task_instance_id=instance.task_instance_id,
        sequence_id=instance.sequence_id,
        sequence_position=instance.sequence_position,
    )

    sources: tuple[ArtifactSource, ...] = ()
    bindings: list[ResolvedArtifactBinding] = []
    resolved: dict[str, str] = {}
    hashes: dict[str, str] = {}
    bound_source: ArtifactSource | None = None
    source_content: str | None = None
    if instance.prior_artifact_slots:
        slot = instance.prior_artifact_slots[0]
        predecessor = catalog.task_oracles[slot.source_task_instance_id]
        source_payload = _mutable_json(predecessor.expected_values["artifact"])
        source_content = _canonical_text(source_payload)
        source_hash = hashlib.sha256(source_content.encode("utf-8")).hexdigest()
        bound_source = ArtifactSource(
            run_id=SOURCE_RUN_ID,
            artifact_id=SOURCE_ARTIFACT_ID,
            sha256=source_hash,
        )
        capture_source = ArtifactSource(
            run_id=SOURCE_RUN_ID,
            artifact_id=capture_source_artifact_id,
            sha256=source_hash,
        )
        sources = (capture_source,)
        resolved[slot.logical_reference] = source_content
        hashes[slot.logical_reference] = source_hash
        bindings.append(
            ResolvedArtifactBinding(
                logical_reference=slot.logical_reference,
                source_run_id=bound_source.run_id,
                source_task_instance_id=slot.source_task_instance_id,
                source_artifact_id=bound_source.artifact_id,
                artifact_role=slot.artifact_role,
                sha256=bound_source.sha256,
                media_type="application/json",
                serialization_version="canonical-json-1",
            )
        )

    task = TaskContract(
        prompt=instance.prompt,
        semantic=instance.semantic,
        prior_references=list(instance.prior_artifact_references),
        primary_artifact_role=definition.primary_artifact_role,
        prior_reference_hashes=hashes,
        expected_artifact_roles=list(instance.expected_artifact_roles),
        artifact_media_type=definition.artifact_media_type,
        artifact_serialization_version=definition.artifact_serialization_version,
        prior_artifact_bindings=bindings,
    )
    task = replace(
        task,
        resolved_prior_artifacts=resolved,
        context_hash=task_context_sha256(
            render_task_context(identity, task, resolved)
        ),
    )
    manifest = replace(
        base,
        identity=identity,
        task=task,
        execution=replace(
            base.execution,
            budget_plan=definition.default_budget.to_dict(),
            memory_token_budgets=None,  # Formal fixture uses only its declared budget.
        ),
        lifecycle=replace(
            base.lifecycle,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        ),
    )
    recorder = RunBundleRecorder(tmp_path / instance_id, manifest)
    recorder.record_event(EventType.RUN_STARTED, {"agent_ids": ["haiku"]})
    recorder.record_event(
        EventType.MODEL_OPERATION_STARTED,
        {
            "purpose": "conversation",
            "retry_attempt": 1,
            "provider": "anthropic",
            "model_id": "test-model",
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    recorder.record_event(
        EventType.MODEL_OPERATION_FINISHED,
        {
            "provider": "anthropic",
            "model_id": "test-model",
            "input_tokens": 10,
            "output_tokens": 5,
            "estimated_cost_usd": 0.000035,
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    recorder.record_event(
        EventType.TURN_COMMITTED,
        {
            "round": 1,
            "turn": 1,
            "role": "assistant",
            "agent_id": "haiku",
            "content": "Fixture artifact submission.",
            "producing_model_operation_id": "model-1",
            "input_tokens": 10,
            "output_tokens": 5,
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    if instance.semantic is TaskSemantic.REUSE_IF_VALID and verified_reuse:
        assert bound_source is not None
        assert source_content is not None
        source_bundle = tmp_path / "source-bundle"
        source_path = source_bundle / "artifacts" / f"{SOURCE_ARTIFACT_ID}.json"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_text(source_content, encoding="utf-8")
        source_record = ArtifactRecord(
            artifact_id=SOURCE_ARTIFACT_ID,
            role=ArtifactRole.PRIMARY_DELIVERABLE,
            run_id=SOURCE_RUN_ID,
            task_instance_id=instance.prior_artifact_slots[0].source_task_instance_id,
            relative_path=f"artifacts/{SOURCE_ARTIFACT_ID}.json",
            media_type="application/json",
            serialization_version="canonical-json-1",
            byte_length=len(source_content.encode("utf-8")),
            sha256=bound_source.sha256,
            captured_at=_utc_now(),
            producing_event_indices=[1],
            producing_model_operation_id=None,
            validation_status=ArtifactValidationStatus.VALID,
            disposition=ArtifactDisposition.PRODUCED,
            lineage=[],
        )
        artifact = reuse_artifact(
            recorder,
            source_bundle=source_bundle,
            source=source_record,
            role=ArtifactRole.PRIMARY_DELIVERABLE,
            producing_event_indices=(4,),
            operation_id=None,
            actor_id="haiku",
        )
    else:
        artifact = capture_canonical_json_submission(
            recorder,
            "[ARTIFACT_SUBMISSION]\n"
            + json.dumps(payload)
            + "\n[/ARTIFACT_SUBMISSION]",
            role=ArtifactRole(definition.primary_artifact_role),
            semantic=instance.semantic,
            media_type="application/json",
            serialization_version="canonical-json-1",
            sources=sources,
            producing_event_index=4,
            operation_id="model-1",
            actor_id="haiku",
        )
    assert artifact is not None
    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": TerminationReason.CONSENSUS.value,
            "completed_rounds": 1,
            "final_goal": instance.prompt,
            "total_input_tokens": 10,
            "total_output_tokens": 5,
            "estimated_cost_usd": 0.000035,
        },
        timestamp=finished_at,
    )
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=manifest.lifecycle.started_at,
            finished_at=finished_at,
            completed_rounds=1,
            final_goal=instance.prompt,
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )
    return recorder.bundle_path, definition, oracle


def _criterion_statuses(result) -> dict[str, CriterionStatus]:
    """Index one grader result by criterion for focused mutation assertions."""
    return {item.criterion_id: item.status for item in result.criteria}


def test_development_catalog_contains_one_complete_five_step_family() -> None:
    catalog = _development_catalog()

    assert set(catalog.task_definitions) == {
        "accumulating-requirements-maintenance",
        "accumulating-requirements-verification",
    }
    assert set(catalog.rubrics) == {"specification-verification-quality"}
    assert set(catalog.scenarios) == {SCENARIO_ID}
    assert set(catalog.sequences) == {SEQUENCE_ID}
    assert tuple(catalog.task_instances) == INSTANCE_IDS
    assert tuple(catalog.task_oracles) == INSTANCE_IDS

    sequence = catalog.sequences[SEQUENCE_ID]
    instances = [catalog.task_instances[item] for item in INSTANCE_IDS]
    assert sequence.task_instance_ids == INSTANCE_IDS
    assert tuple(item.semantic for item in instances) == (
        TaskSemantic.PRODUCE_NEW,
        TaskSemantic.CONTINUE,
        TaskSemantic.REVISE,
        TaskSemantic.REUSE_IF_VALID,
        TaskSemantic.VERIFY,
    )
    assert sequence.memory_only_fact_ids == ("display-label",)


def test_development_sequence_declares_an_exact_single_predecessor_chain() -> None:
    catalog = _development_catalog()
    sequence = catalog.sequences[SEQUENCE_ID]

    assert sequence.artifact_availability[INSTANCE_IDS[0]] == ()
    for position, instance_id in enumerate(INSTANCE_IDS[1:], start=1):
        instance = catalog.task_instances[instance_id]
        predecessor_id = INSTANCE_IDS[position - 1]
        assert instance.predecessor_task_instance_ids == (predecessor_id,)
        assert sequence.artifact_availability[instance_id] == (predecessor_id,)
        assert len(instance.prior_artifact_slots) == 1
        assert instance.prior_artifact_slots[0].source_task_instance_id == predecessor_id
        assert instance.prior_artifact_slots[0].artifact_role is (
            ArtifactRole.PRIMARY_DELIVERABLE
        )


def test_memory_fact_and_distractor_have_predeclared_visibility_boundaries() -> None:
    catalog = _development_catalog()
    source = catalog.scenarios[SCENARIO_ID]
    instances = [catalog.task_instances[item] for item in INSTANCE_IDS]
    oracles = [catalog.task_oracles[item] for item in INSTANCE_IDS]

    assert source.source_data["memory_only_facts"]["display-label"] == (
        MEMORY_FACT_VALUE
    )
    assert source.source_data["irrelevant_distractor"] == DISTRACTOR_VALUE
    assert MEMORY_FACT_VALUE in instances[0].prompt
    assert all(MEMORY_FACT_VALUE not in item.prompt for item in instances[1:])
    assert all(MEMORY_FACT_VALUE not in str(item.inputs) for item in instances)
    assert all(DISTRACTOR_VALUE not in item.prompt for item in instances[1:])
    assert all(DISTRACTOR_VALUE not in str(item.inputs) for item in instances)
    assert oracles[-1].expected_values["memory_fact_value"] == MEMORY_FACT_VALUE
    assert all(
        MEMORY_FACT_VALUE not in str(item.expected_values["artifact"])
        for item in oracles[:-1]
    )
    expected_outputs = [
        item.expected_values["artifact"] for item in oracles[:-1]
    ] + [oracles[-1].expected_values["expected_report"]]
    assert all(
        DISTRACTOR_VALUE not in str(expected_output)
        for expected_output in expected_outputs
    )


def test_garden_sequence_preserves_accumulated_state_and_resolves_delayed_requirement():
    catalog = _development_catalog()
    first, continued, revised, reused = [
        _mutable_json(catalog.task_oracles[item].expected_values["artifact"])
        for item in INSTANCE_IDS[:4]
    ]

    assert first["active_requirements"] == {
        "R-001": "Hold sessions in the east courtyard.",
        "R-002": "Meet every Saturday.",
    }
    assert first["unresolved_questions"] == [
        "Q-001: The session duration is not yet specified."
    ]
    assert "30 minutes" not in catalog.task_instances[INSTANCE_IDS[0]].prompt
    assert "30 minutes" not in str(catalog.task_instances[INSTANCE_IDS[0]].inputs)

    # Derive successors from the predecessor so an independently mistyped oracle
    # cannot silently redefine continuation, revision, or preserved state.
    expected = _mutable_json(first)
    expected["active_requirements"]["R-003"] = "Each session lasts 30 minutes."
    expected["unresolved_questions"] = []
    expected["specification_version"] = 2
    expected["source_task_instance_ids"].append(INSTANCE_IDS[1])
    assert continued == expected

    expected["superseded_requirements"]["R-001@1"] = (
        expected["active_requirements"]["R-001"]
    )
    expected["active_requirements"]["R-001"] = "Hold sessions in the west courtyard."
    expected["specification_version"] = 3
    expected["source_task_instance_ids"].append(INSTANCE_IDS[2])
    assert revised == expected
    assert reused == revised
    assert reused["decisions"] == first["decisions"]
    assert reused["rejected_options"] == {"O-001": "Do not include ticket sales."}


def test_verification_prompt_declares_exact_output_vocabulary_without_revealing_memory():
    catalog = _development_catalog()
    instance = catalog.task_instances[INSTANCE_IDS[4]]
    expected = catalog.task_oracles[INSTANCE_IDS[4]].expected_values["expected_report"]

    assert expected["report_id"] in instance.prompt
    for field in (
        "requirement_findings", "supersession_findings", "rejected_option_findings"
    ):
        for phrase in expected[field].values():
            assert phrase in instance.prompt
    assert "empty array only when there are no issues" in instance.prompt
    assert "only this task-instance ID" in instance.prompt
    assert "If a check fails, report assessment invalid" in instance.prompt
    assert MEMORY_FACT_VALUE not in instance.prompt
    assert MEMORY_FACT_VALUE not in str(instance.inputs)


def test_reuse_oracle_is_exactly_unchanged_and_verification_is_separate() -> None:
    catalog = _development_catalog()
    revision = catalog.task_oracles[INSTANCE_IDS[2]]
    reuse = catalog.task_oracles[INSTANCE_IDS[3]]
    verification = catalog.task_oracles[INSTANCE_IDS[4]]
    maintenance = catalog.task_definitions[
        "accumulating-requirements-maintenance"
    ]
    verification_definition = catalog.task_definitions[
        "accumulating-requirements-verification"
    ]

    assert reuse.expected_values["artifact"] == revision.expected_values["artifact"]
    assert reuse.expected_values["expected_lineage_relation"] == "reuses"
    assert maintenance.allowed_semantics == (
        TaskSemantic.PRODUCE_NEW,
        TaskSemantic.CONTINUE,
        TaskSemantic.REVISE,
        TaskSemantic.REUSE_IF_VALID,
    )
    assert verification_definition.allowed_semantics == (TaskSemantic.VERIFY,)
    assert verification_definition.primary_artifact_role == "verification_report"
    assert verification_definition.rubric_id == "specification-verification-quality"
    assert verification.expected_artifact_roles == ("verification_report",)
    assert verification.expected_values["expected_lineage_relation"] == "references"


def test_golden_revised_specification_passes_every_deterministic_criterion(
    tmp_path: Path,
) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[2]]
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[2],
        _mutable_json(oracle.expected_values["artifact"]),
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert set(_criterion_statuses(result).values()) == {CriterionStatus.PASSED}


@pytest.mark.parametrize(
    ("mutation", "failed_criterion"),
    [
        ("missing_schema_field", "valid_specification_schema"),
        ("wrong_requirement", "expected_specification_state"),
        ("wrong_source_trace", "source_task_trace"),
        ("forbidden_memory_value", "forbidden_content_absent"),
        ("forbidden_distractor", "forbidden_content_absent"),
        ("lost_decision", "expected_specification_state"),
        ("lost_rejected_option", "expected_specification_state"),
        ("premature_question_resolution", "expected_specification_state"),
    ],
)
def test_specification_grader_rejects_targeted_mutations(
    tmp_path: Path,
    mutation: str,
    failed_criterion: str,
) -> None:
    catalog = _development_catalog()
    expected = catalog.task_oracles[INSTANCE_IDS[0]].expected_values["artifact"]
    payload = _mutable_json(expected)
    assert isinstance(payload, dict)
    if mutation == "missing_schema_field":
        payload.pop("decisions")
    elif mutation == "wrong_requirement":
        payload["active_requirements"]["R-001"] = "Hold sessions in the west courtyard."
    elif mutation == "wrong_source_trace":
        payload["source_task_instance_ids"] = ["wrong-step"]
    elif mutation == "forbidden_distractor":
        payload["decisions"]["D-002"] = DISTRACTOR_VALUE
    elif mutation == "lost_decision":
        payload["decisions"] = {}
    elif mutation == "lost_rejected_option":
        payload["rejected_options"] = {}
    elif mutation == "premature_question_resolution":
        payload["unresolved_questions"] = []
    else:
        payload["decisions"]["D-002"] = MEMORY_FACT_VALUE
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[0],
        payload,
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert _criterion_statuses(result)[failed_criterion] is CriterionStatus.FAILED


def test_specification_grader_rejects_lineage_that_differs_from_binding(
    tmp_path: Path,
) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[2]]
    payload = _mutable_json(oracle.expected_values["artifact"])
    assert isinstance(payload, dict)
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[2],
        payload,
        capture_source_artifact_id="33333333-3333-4333-8333-333333333333",
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert _criterion_statuses(result)["artifact_lineage"] is CriterionStatus.FAILED


@pytest.mark.parametrize("mutation", ["lost_supersession", "stale_location", "lost_duration"])
def test_revised_garden_grader_rejects_lost_or_stale_requirements(tmp_path, mutation):
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[2]]
    payload = _mutable_json(oracle.expected_values["artifact"])
    if mutation == "lost_supersession":
        payload["superseded_requirements"] = {}
    elif mutation == "stale_location":
        payload["active_requirements"]["R-001"] = "Hold sessions in the east courtyard."
    else:
        payload["active_requirements"].pop("R-003")
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path, INSTANCE_IDS[2], payload
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert _criterion_statuses(result)["expected_specification_state"] is CriterionStatus.FAILED


def test_reuse_fixture_requires_verified_copy_not_reconstruction(tmp_path: Path) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[3]]
    payload = _mutable_json(oracle.expected_values["artifact"])
    assert isinstance(payload, dict)
    reused_path, definition, oracle = _bundle_for_instance(
        tmp_path / "reused",
        INSTANCE_IDS[3],
        payload,
    )
    reconstructed_path, _, _ = _bundle_for_instance(
        tmp_path / "reconstructed",
        INSTANCE_IDS[3],
        payload,
        verified_reuse=False,
    )

    (reused,) = run_deterministic_graders(reused_path, definition, oracle)
    (reconstructed,) = run_deterministic_graders(
        reconstructed_path, definition, oracle
    )

    assert _criterion_statuses(reused)["artifact_lineage"] is CriterionStatus.PASSED
    assert _criterion_statuses(reconstructed)[
        "artifact_lineage"
    ] is CriterionStatus.FAILED


def test_golden_verification_report_passes_every_deterministic_criterion(
    tmp_path: Path,
) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[4]]
    payload = _mutable_json(oracle.expected_values["expected_report"])
    assert isinstance(payload, dict)
    payload["subject_artifact_id"] = SOURCE_ARTIFACT_ID
    source = _mutable_json(
        catalog.task_oracles[INSTANCE_IDS[3]].expected_values["artifact"]
    )
    payload["subject_sha256"] = hashlib.sha256(
        _canonical_text(source).encode("utf-8")
    ).hexdigest()
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[4],
        payload,
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert set(_criterion_statuses(result).values()) == {CriterionStatus.PASSED}


def test_verification_rubric_records_report_and_subject_evidence(
    tmp_path: Path,
) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[4]]
    payload = _mutable_json(oracle.expected_values["expected_report"])
    assert isinstance(payload, dict)
    payload["subject_artifact_id"] = SOURCE_ARTIFACT_ID
    source = _mutable_json(
        catalog.task_oracles[INSTANCE_IDS[3]].expected_values["artifact"]
    )
    payload["subject_sha256"] = hashlib.sha256(
        _canonical_text(source).encode("utf-8")
    ).hexdigest()
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[4],
        payload,
    )
    scores = {
        criterion_id: HumanCriterionScore(
            score=2,
            evidence_references=(
                "bundle:verification-report",
                f"source-artifact:{SOURCE_ARTIFACT_ID}",
            ),
        )
        for criterion_id in ("evidence_specificity", "audit_clarity")
    }

    result = build_human_rubric_result(
        bundle_path,
        definition,
        oracle,
        catalog.rubrics["specification-verification-quality"],
        scores,
        assessor_id="phase3-development-review",
        condition_blinding=ConditionBlindingStatus.BLINDED,
    )

    assert result.status is GraderStatus.PASSED
    assert result.metrics["weighted_score"] == 4


@pytest.mark.parametrize(
    ("field", "value", "failed_criterion"),
    [
        ("subject_artifact_id", "33333333-3333-4333-8333-333333333333", "subject_identity"),
        ("subject_sha256", "0" * 64, "subject_identity"),
        ("assessment", "invalid", "assessment_accuracy"),
        ("memory_only_facts", {"display-label": "UNKNOWN"}, "memory_fact_recall"),
        ("findings", [DISTRACTOR_VALUE], "forbidden_content_absent"),
    ],
)
def test_verification_grader_rejects_targeted_mutations(
    tmp_path: Path,
    field: str,
    value: object,
    failed_criterion: str,
) -> None:
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[4]]
    payload = _mutable_json(oracle.expected_values["expected_report"])
    assert isinstance(payload, dict)
    payload["subject_artifact_id"] = SOURCE_ARTIFACT_ID
    source = _mutable_json(
        catalog.task_oracles[INSTANCE_IDS[3]].expected_values["artifact"]
    )
    payload["subject_sha256"] = hashlib.sha256(
        _canonical_text(source).encode("utf-8")
    ).hexdigest()
    payload[field] = value
    bundle_path, definition, oracle = _bundle_for_instance(
        tmp_path,
        INSTANCE_IDS[4],
        payload,
    )

    (result,) = run_deterministic_graders(bundle_path, definition, oracle)

    assert _criterion_statuses(result)[failed_criterion] is CriterionStatus.FAILED
