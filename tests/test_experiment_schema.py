"""Tests for the Phase 2 experiment record vocabulary and validation contract."""

from __future__ import annotations

from dataclasses import replace

import pytest

from experiment.schema import (
    AgentSpec,
    ArtifactDisposition,
    ArtifactReference,
    CodeState,
    EvaluationStatus,
    EvaluatorIdentity,
    EventRecord,
    EventType,
    ExecutionConfig,
    ExperimentalIdentity,
    LifecycleSummary,
    MemoryCondition,
    ModelPrice,
    OutcomeRecord,
    PricingSnapshot,
    RunManifest,
    RunState,
    SchemaValidationError,
    ShutdownStage,
    ShutdownStageResult,
    ShutdownStageStatus,
    TaskContract,
    TaskSemantic,
    TerminationReason,
)


RUN_ID = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
STARTED_AT = "2026-09-03T18:30:00Z"
FINISHED_AT = "2026-09-03T18:35:00+00:00"


@pytest.fixture
def normal_manifest() -> RunManifest:
    """Build a complete representative manifest with nested Phase 2 records."""
    return RunManifest(
        run_id=RUN_ID,
        created_at=STARTED_AT,
        identity=ExperimentalIdentity(
            experiment_id="poem-memory-pilot",
            task_definition_id="raven-poem-v1",
            task_instance_id="raven-poem-trial-a-new-artifact",
            condition_id="no-persistent-memory",
            trial_id="trial-a",
        ),
        task=TaskContract(
            prompt="Write a new collaborative poem about a raven.",
            semantic=TaskSemantic.PRODUCE_NEW,
        ),
        execution=ExecutionConfig(
            run_mode="collaborative",
            agents=[
                AgentSpec(
                    agent_id="haiku",
                    provider="anthropic",
                    model_id="claude-haiku-test",
                    persona_text="Be concise.",
                )
            ],
            prompt_template_version="1.0",
            prompt_template_hash="a" * 64,
            generation_settings={"temperature": "provider_default"},
            tools=[],
            context_token_limit=None,
            per_agent_token_cap=5_000,
            max_rounds=3,
            max_cost_usd=2.0,
        ),
        memory=MemoryCondition(
            policy_name="none",
            policy_version="1.0",
            parameters={},
            requested_sources=[],
        ),
        pricing=PricingSnapshot(
            prices=[
                ModelPrice(
                    provider="anthropic",
                    model_id="claude-haiku-test",
                    input_usd_per_million=1.0,
                    output_usd_per_million=5.0,
                )
            ],
            verification_date="2026-09-03",
            source_version=None,
            limitations=["Application estimate, not a provider invoice."],
        ),
        code_state=CodeState(
            git_commit="a" * 40,
            dirty_worktree=True,
            source_state_hash=None,
        ),
        lifecycle=LifecycleSummary(
            state=RunState.FINISHED,
            started_at=STARTED_AT,
            finished_at=FINISHED_AT,
            completed_rounds=2,
            final_goal="Write a new collaborative poem about a raven.",
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[ShutdownStage.PERSONAL_SUMMARY],
            shutdown_stages=[
                ShutdownStageResult(
                    stage=ShutdownStage.PERSONAL_SUMMARY,
                    status=ShutdownStageStatus.COMPLETED,
                )
            ],
        ),
    )


def test_manifest_round_trips_through_json_with_nested_types(normal_manifest):
    """JSON serialization must rebuild nested records and enum members exactly."""
    restored = RunManifest.from_json(normal_manifest.to_json())

    assert restored == normal_manifest
    assert isinstance(restored.identity, ExperimentalIdentity)
    assert restored.task.semantic is TaskSemantic.PRODUCE_NEW
    assert isinstance(restored.pricing.prices[0], ModelPrice)
    assert isinstance(restored.lifecycle.shutdown_stages[0], ShutdownStageResult)


def test_event_round_trip_preserves_json_payload():
    """An event payload should survive JSON without losing nested observable values."""
    event = EventRecord(
        run_id=RUN_ID,
        event_index=1,
        timestamp=STARTED_AT,
        event_type=EventType.RUN_STARTED,
        actor_id=None,
        operation_id=None,
        payload={"round": 0, "memory_sources": [], "active": True},
    )

    assert EventRecord.from_json(event.to_json()) == event


def test_outcome_round_trip_preserves_artifact_records():
    """Outcome JSON must preserve evaluator and artifact provenance records."""
    outcome = OutcomeRecord(
        run_id=RUN_ID,
        task_instance_id="raven-poem-trial-a-new-artifact",
        evaluator=EvaluatorIdentity(
            evaluator_id="poem-file-check",
            evaluator_type="deterministic",
            version="1.0",
        ),
        evaluated_at=FINISHED_AT,
        status=EvaluationStatus.SUCCESS,
        artifact_disposition=ArtifactDisposition.PRODUCED,
        artifacts=[
            ArtifactReference(
                reference="artifacts/raven.md",
                media_type="text/markdown",
                sha256="b" * 64,
                producing_event_indices=[8],
            )
        ],
        metrics={"required_stanzas": 3, "contains_raven": True},
        evidence_event_indices=[8],
    )

    assert OutcomeRecord.from_json(outcome.to_json()) == outcome


def test_task_definition_and_instance_require_distinct_identifiers():
    """One identifier cannot stand in for both the reusable task and its execution."""
    with pytest.raises(SchemaValidationError, match="must be distinct"):
        ExperimentalIdentity(
            experiment_id=None,
            task_definition_id="same-id",
            task_instance_id="same-id",
            condition_id="control",
            trial_id="trial-a",
        )


def test_experimental_identifiers_cannot_be_empty(normal_manifest):
    """Condition and trial joins must not degrade into unusable empty strings."""
    with pytest.raises(SchemaValidationError, match="condition_id"):
        replace(
            normal_manifest,
            identity=replace(normal_manifest.identity, condition_id="  "),
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("run_id", "not-a-uuid"),
        ("created_at", "2026-09-03T18:30:00"),
        ("created_at", "2026-09-03T11:30:00-07:00"),
    ],
)
def test_manifest_rejects_invalid_identity_or_non_utc_timestamps(
    normal_manifest, field, value
):
    """Run identity and timestamps should fail before records reach persistence."""
    with pytest.raises(SchemaValidationError, match=field):
        replace(normal_manifest, **{field: value})


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_counts_require_nonnegative_integers(normal_manifest, value):
    """Counts must not accept negative, boolean, or fractional values."""
    with pytest.raises(SchemaValidationError, match="completed_rounds"):
        replace(
            normal_manifest,
            lifecycle=replace(normal_manifest.lifecycle, completed_rounds=value),
        )


@pytest.mark.parametrize("value", [-0.01, float("inf"), True])
def test_costs_require_finite_nonnegative_numbers(normal_manifest, value):
    """Estimated monetary controls must reject invalid numeric values."""
    with pytest.raises(SchemaValidationError, match="max_cost_usd"):
        replace(
            normal_manifest,
            execution=replace(normal_manifest.execution, max_cost_usd=value),
        )


def test_unrecognized_task_semantic_fails_clearly(normal_manifest):
    """Free-form task semantic strings must not bypass the controlled vocabulary."""
    data = normal_manifest.to_dict()
    data["task"]["semantic"] = "make_something"

    with pytest.raises(SchemaValidationError, match="task.semantic"):
        RunManifest.from_dict(data)


def test_unrecognized_artifact_disposition_fails_clearly():
    """Artifact handling must use the declared vocabulary rather than free text."""
    data = {
        "run_id": RUN_ID,
        "task_instance_id": "task-instance",
        "evaluator": {
            "evaluator_id": "artifact-check",
            "evaluator_type": "deterministic",
            "version": "1.0",
        },
        "evaluated_at": FINISHED_AT,
        "status": "failure",
        "artifact_disposition": "lost_somewhere",
    }

    with pytest.raises(SchemaValidationError, match="artifact_disposition"):
        OutcomeRecord.from_dict(data)


def test_prior_reference_is_required_when_task_semantic_depends_on_prior_work():
    """Continuation-like requests need an explicit prior artifact or state reference."""
    with pytest.raises(SchemaValidationError, match="prior_references"):
        TaskContract(prompt="Revise the poem.", semantic=TaskSemantic.REVISE)


def test_consensus_without_artifact_can_be_recorded_as_failure(normal_manifest):
    """Runtime consensus must remain independent from evaluated results."""
    outcome = OutcomeRecord(
        run_id=normal_manifest.run_id,
        task_instance_id=normal_manifest.identity.task_instance_id,
        evaluator=EvaluatorIdentity(
            evaluator_id="artifact-presence",
            evaluator_type="deterministic",
            version="1.0",
        ),
        evaluated_at=FINISHED_AT,
        status=EvaluationStatus.FAILURE,
        artifact_disposition=ArtifactDisposition.MISSING,
        failure_categories=["required_artifact_missing"],
    )

    assert normal_manifest.lifecycle.termination_reason is TerminationReason.CONSENSUS
    assert outcome.status is EvaluationStatus.FAILURE
    assert outcome.artifact_disposition is ArtifactDisposition.MISSING
    assert outcome.artifacts == []


def test_unevaluated_run_has_no_fabricated_outcome(normal_manifest):
    """A manifest must contain runtime facts only, leaving evaluation absent."""
    serialized = normal_manifest.to_dict()

    assert "outcome" not in serialized
    assert "evaluation_status" not in serialized["lifecycle"]


def test_artifact_disposition_requires_matching_references():
    """Produced artifacts need references while a missing artifact cannot have one."""
    evaluator = EvaluatorIdentity("artifact-check", "deterministic", "1.0")

    with pytest.raises(SchemaValidationError, match="requires at least one artifact"):
        OutcomeRecord(
            run_id=RUN_ID,
            task_instance_id="task-instance",
            evaluator=evaluator,
            evaluated_at=FINISHED_AT,
            status=EvaluationStatus.SUCCESS,
            artifact_disposition=ArtifactDisposition.PRODUCED,
        )


def test_finished_run_requires_a_finish_time_and_termination_reason(normal_manifest):
    """A finalized lifecycle cannot omit either of its essential runtime facts."""
    with pytest.raises(SchemaValidationError, match="finished_at"):
        replace(
            normal_manifest,
            lifecycle=replace(normal_manifest.lifecycle, finished_at=None),
        )


def test_event_payload_rejects_non_json_values():
    """Opaque Python objects cannot enter a portable event record."""
    with pytest.raises(SchemaValidationError, match="payload"):
        EventRecord(
            run_id=RUN_ID,
            event_index=1,
            timestamp=STARTED_AT,
            event_type=EventType.RUN_STARTED,
            payload={"bad": object()},
        )
