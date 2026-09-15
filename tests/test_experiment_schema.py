"""Tests for the compatible experiment record vocabulary and validation contract."""

from __future__ import annotations

from dataclasses import replace

import pytest

from experiment.schema import (
    EXPERIMENT_SCHEMA_VERSION,
    SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS,
    AgentSpec,
    ArtifactDisposition,
    ArtifactReference,
    ArtifactRole,
    CodeState,
    ConditionBlindingStatus,
    CriterionResult,
    CriterionStatus,
    EvaluationStatus,
    EvaluationUsage,
    EvaluatorIdentity,
    EventRecord,
    EventType,
    ExecutionConfig,
    ExperimentalIdentity,
    GraderResult,
    GraderStatus,
    GraderType,
    LifecycleSummary,
    MemoryCondition,
    ModelPrice,
    OutcomeRecord,
    PricingSnapshot,
    ResolvedArtifactBinding,
    RunManifest,
    RunState,
    SchemaValidationError,
    ShutdownStage,
    ShutdownStageResult,
    ShutdownStageStatus,
    TaskContract,
    TaskSemantic,
    TerminationReason,
    render_task_context,
    task_context_sha256,
)


RUN_ID = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
STARTED_AT = "2026-09-03T18:30:00Z"
FINISHED_AT = "2026-09-03T18:35:00+00:00"


@pytest.fixture
def normal_manifest() -> RunManifest:
    """Build a complete representative manifest with nested Phase 2 records."""
    return RunManifest(
        schema_version="1.6.0",  # Historical fixture, intentionally prior to strict memory evidence.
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


def test_purpose_budget_manifest_requires_current_schema(normal_manifest):
    """Older readers must not silently accept the Unit 4 budget contract."""
    execution = replace(
        normal_manifest.execution,
        budget_plan={"inference_max_calls": 3, "shutdown_max_calls": 1},
    )
    current = replace(normal_manifest, execution=execution)
    assert RunManifest.from_json(current.to_json()) == current

    with pytest.raises(SchemaValidationError, match="budget plans require"):
        replace(current, schema_version="1.2.0")


def test_phase2_schema_remains_readable_without_inventing_phase3_fields(
    normal_manifest,
):
    """A 1.0.0 bundle should load with unavailable Phase 3 facts left absent."""
    data = normal_manifest.to_dict()
    data["schema_version"] = "1.0.0"
    data.pop("run_plan_hash")
    for field_name in (
        "task_definition_version",
        "sequence_id",
        "sequence_position",
    ):
        data["identity"].pop(field_name)
    for field_name in (
        "primary_artifact_role",
        "prior_reference_hashes",
        "resolved_prior_artifacts",
        "context_hash",
        "expected_artifact_roles",
        "artifact_media_type",
        "artifact_serialization_version",
        "prior_artifact_bindings",
        "inputs",
    ):
        data["task"].pop(field_name)

    restored = RunManifest.from_dict(data)

    assert EXPERIMENT_SCHEMA_VERSION == "1.9.0"
    assert SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS == {
        "1.0.0",
        "1.1.0",
        "1.2.0",
        "1.3.0",
        "1.4.0",
        "1.5.0",
        "1.6.0",
        "1.7.0",
        "1.8.0",
        "1.9.0",
    }
    assert restored.schema_version == "1.0.0"
    assert restored.run_plan_hash is None
    assert restored.identity.sequence_id is None
    assert restored.task.context_hash is None


def test_unit2_schema_version_remains_readable_without_artifact_capture_fields(
    normal_manifest,
):
    """A 1.1.0 manifest should not require the Unit 3 artifact contract."""
    data = normal_manifest.to_dict()
    data["schema_version"] = "1.1.0"
    for field_name in (
        "expected_artifact_roles",
        "artifact_media_type",
        "artifact_serialization_version",
        "prior_artifact_bindings",
    ):
        data["task"].pop(field_name)

    restored = RunManifest.from_dict(data)

    assert restored.schema_version == "1.1.0"
    assert restored.task.expected_artifact_roles == []
    assert restored.task.artifact_media_type is None


def test_unit5_schema_remains_readable_without_source_binding_evidence(
    normal_manifest,
):
    """A 1.4.0 manifest should preserve absent Unit 6A bindings as unknown."""
    data = normal_manifest.to_dict()
    data["schema_version"] = "1.4.0"
    data["task"].pop("prior_artifact_bindings")

    restored = RunManifest.from_dict(data)

    assert restored.schema_version == "1.4.0"
    assert restored.task.prior_artifact_bindings is None


def test_task_contract_round_trip_preserves_resolved_source_binding(
    normal_manifest,
):
    """A logical reference should retain its exact immutable source identity."""
    content = '{"version":1}\n'
    digest = task_context_sha256(content)
    binding = ResolvedArtifactBinding(
        logical_reference="prior-primary-deliverable",
        source_run_id="11111111-1111-4111-8111-111111111111",
        source_task_instance_id="scenario-a-step-1",
        source_artifact_id="22222222-2222-4222-8222-222222222222",
        artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
        sha256=digest,
        media_type="application/json",
        serialization_version="canonical-json-1",
    )
    task = TaskContract(
        prompt="Revise the specification.",
        semantic=TaskSemantic.REVISE,
        prior_references=[binding.logical_reference],
        prior_reference_hashes={binding.logical_reference: digest},
        prior_artifact_bindings=[binding],
    )

    restored = RunManifest.from_json(
        replace(normal_manifest, task=task).to_json()
    ).task
    rendered = render_task_context(
        ExperimentalIdentity(
            experiment_id="phase3-development",
            task_definition_id="specification-v1",
            task_instance_id="scenario-a-step-2",
            condition_id="structured-current",
            trial_id="trial-1",
        ),
        restored,
        {binding.logical_reference: content},
    )

    assert restored.prior_artifact_bindings == [binding]
    assert (
        "SOURCE ARTIFACT: artifact://11111111-1111-4111-8111-111111111111/"
        "22222222-2222-4222-8222-222222222222" in rendered
    )


def test_event_round_trip_preserves_json_payload():
    """An event payload should survive JSON without losing nested observable values."""
    event = EventRecord(
        schema_version="1.6.0",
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


def test_grader_result_round_trip_preserves_explicit_criterion_evidence():
    """Unit 5 records must retain criterion, usage, and blinding provenance."""
    result = GraderResult(
        result_id="11111111-1111-4111-8111-111111111111",
        run_id=RUN_ID,
        task_definition_id="requirements-specification-v1",
        task_definition_version="1.0",
        task_instance_id="scenario-a-step-1",
        oracle_version="1.0",
        oracle_source_fixture_hash="c" * 64,
        evaluator=EvaluatorIdentity(
            "requirements-specification-v1", "deterministic", "1.0"
        ),
        grader_type=GraderType.DETERMINISTIC,
        evaluated_at=FINISHED_AT,
        status=GraderStatus.PASSED,
        artifact_ids=["22222222-2222-4222-8222-222222222222"],
        criteria=[
            CriterionResult(
                criterion_id="valid_schema",
                critical=True,
                status=CriterionStatus.PASSED,
                evidence_references=["artifact:22222222-2222-4222-8222-222222222222"],
            )
        ],
        metrics={"schema_valid": True},
        evidence_event_indices=[8],
        missing_evidence=[],
        invalid_evidence=[],
        latency_ms=0.5,
        usage=EvaluationUsage(),
        condition_blinding=ConditionBlindingStatus.NOT_APPLICABLE,
    )

    assert GraderResult.from_json(result.to_json()) == result


def test_determinate_criterion_requires_an_evidence_reference():
    """A pass or failure cannot exist as an unsupported bare label."""
    with pytest.raises(SchemaValidationError, match="requires an evidence reference"):
        CriterionResult(
            criterion_id="valid_schema",
            critical=True,
            status=CriterionStatus.PASSED,
        )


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


@pytest.mark.parametrize("semantic", list(TaskSemantic))
def test_task_context_renders_every_semantic_as_an_authoritative_contract(semantic):
    """Every controlled semantic should reach agents as operational instructions."""
    prior_references = [] if semantic is TaskSemantic.PRODUCE_NEW else ["artifact-1"]
    resolved = {} if not prior_references else {"artifact-1": "exact prior bytes"}
    identity = ExperimentalIdentity(
        experiment_id="phase3-development",
        task_definition_id="specification-v1",
        task_instance_id="scenario-a-step-2",
        condition_id="structured-current",
        trial_id="trial-1",
        task_definition_version="1.0",
        sequence_id="scenario-a-sequence",
        sequence_position=2,
    )
    task = TaskContract(
        prompt="Apply the declared change.",
        semantic=semantic,
        prior_references=prior_references,
        primary_artifact_role="primary_deliverable",
    )

    rendered = render_task_context(identity, task, resolved)

    assert "TASK CONTRACT (AUTHORITATIVE)" in rendered
    assert "scenario-a-step-2" in rendered
    assert f"SEMANTIC: {semantic.value}" in rendered
    assert "Apply the declared change." in rendered
    assert "supersedes any conflicting memory claim" in rendered
    if semantic is TaskSemantic.PRODUCE_NEW:
        assert "earlier completion claim does not fulfill" in rendered
    else:
        assert "artifact-1" in rendered
        assert "exact prior bytes" in rendered


def test_task_context_requires_exactly_the_declared_prior_references():
    """A continuation cannot start with absent or undeclared artifact content."""
    identity = ExperimentalIdentity(
        experiment_id=None,
        task_definition_id="specification-v1",
        task_instance_id="scenario-a-step-2",
        condition_id="structured-current",
        trial_id="trial-1",
    )
    task = TaskContract(
        prompt="Revise the specification.",
        semantic=TaskSemantic.REVISE,
        prior_references=["artifact-1"],
    )

    with pytest.raises(SchemaValidationError, match="unresolved prior reference"):
        render_task_context(identity, task, {})
    with pytest.raises(SchemaValidationError, match="undeclared prior reference"):
        render_task_context(
            identity,
            task,
            {"artifact-1": "content", "artifact-2": "leaked content"},
        )


def test_task_context_hash_changes_with_semantic_and_exact_prior_content():
    """The content identity must detect task meaning and prior-artifact drift."""
    identity = ExperimentalIdentity(
        experiment_id=None,
        task_definition_id="specification-v1",
        task_instance_id="scenario-a-step-2",
        condition_id="structured-current",
        trial_id="trial-1",
    )
    base = TaskContract(
        prompt="Inspect the specification.",
        semantic=TaskSemantic.VERIFY,
        prior_references=["artifact-1"],
    )
    revised = replace(base, semantic=TaskSemantic.REVISE)

    first = render_task_context(identity, base, {"artifact-1": "version one"})
    second = render_task_context(identity, base, {"artifact-1": "version two"})
    semantic_change = render_task_context(
        identity, revised, {"artifact-1": "version one"}
    )

    assert task_context_sha256(first) != task_context_sha256(second)
    assert task_context_sha256(first) != task_context_sha256(semantic_change)


def test_task_context_renders_canonical_inputs_and_hashes_input_drift():
    """Exact task-instance inputs must reach agents and affect context identity."""
    identity = ExperimentalIdentity(
        experiment_id="phase3-development",
        task_definition_id="requirements-specification-v1",
        task_instance_id="scenario-a-step-1",
        condition_id="structured-current",
        trial_id="trial-1",
    )
    base = TaskContract(
        prompt="Apply the supplied changes.",
        semantic=TaskSemantic.PRODUCE_NEW,
        inputs={"changes": {"R-002": "CLI", "R-001": "SQLite"}},
    )
    changed = replace(
        base,
        inputs={"changes": {"R-002": "CLI", "R-001": "PostgreSQL"}},
    )

    rendered = render_task_context(identity, base, {})
    changed_rendered = render_task_context(identity, changed, {})

    assert "STRUCTURED INPUTS (AUTHORITATIVE JSON):" in rendered
    assert '{"changes":{"R-001":"SQLite","R-002":"CLI"}}' in rendered
    assert "make the entire message exactly the [ARTIFACT_SUBMISSION] line" in rendered
    assert task_context_sha256(rendered) != task_context_sha256(changed_rendered)


def test_task_context_without_inputs_preserves_historical_envelope_wording():
    """Old manifests must retain the exact pre-1.6 prompt-template branch."""
    identity = ExperimentalIdentity(
        experiment_id=None,
        task_definition_id="legacy-task",
        task_instance_id="legacy-instance",
        condition_id="legacy-condition",
        trial_id="legacy-trial",
    )
    task = TaskContract(
        prompt="Produce the artifact.",
        semantic=TaskSemantic.PRODUCE_NEW,
    )

    rendered = render_task_context(identity, task, {})

    assert "STRUCTURED INPUTS" not in rendered
    assert (
        "When an artifact is required, submit it only between a line containing "
        "[ARTIFACT_SUBMISSION] and a line containing [/ARTIFACT_SUBMISSION]."
        in rendered
    )


def test_structured_inputs_are_versioned_and_required_for_planned_1_6_runs(
    normal_manifest,
):
    """New input evidence cannot leak into old schemas or vanish from new plans."""
    with pytest.raises(SchemaValidationError, match="inputs require schema version"):
        replace(
            normal_manifest,
            schema_version="1.5.0",
            task=replace(normal_manifest.task, inputs={"change": "required"}),
        )

    with pytest.raises(SchemaValidationError, match="requires explicit structured"):
        replace(
            normal_manifest,
            run_plan_hash="f" * 64,
            task=replace(
                normal_manifest.task,
                prior_reference_hashes={},
                prior_artifact_bindings=[],
            ),
        )


def test_manifest_rejects_task_fields_that_drift_from_the_context_hash(
    normal_manifest,
):
    """Changing structured task meaning must invalidate its recorded prompt identity."""
    rendered = render_task_context(normal_manifest.identity, normal_manifest.task, {})
    resolved_task = replace(
        normal_manifest.task,
        prior_reference_hashes={},
        resolved_prior_artifacts={},
        context_hash=task_context_sha256(rendered),
    )
    replace(normal_manifest, task=resolved_task)

    with pytest.raises(SchemaValidationError, match="structured task context"):
        replace(
            normal_manifest,
            task=replace(resolved_task, prompt="A different objective."),
        )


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
        schema_version="1.6.0",
            run_id=RUN_ID,
            event_index=1,
            timestamp=STARTED_AT,
            event_type=EventType.RUN_STARTED,
            payload={"bad": object()},
        )


def test_strict_memory_manifest_requires_explicit_evidence_contract(normal_manifest):
    # Schema 1.7 must not fall back to historical validation when the marker is absent.
    data = normal_manifest.to_dict()
    data["schema_version"] = "1.7.0"
    data["memory"]["evidence_version"] = "1.0"
    strict = RunManifest.from_dict(data)
    assert strict.memory.evidence_version == "1.0"
    del data["memory"]["evidence_version"]
    with pytest.raises(SchemaValidationError):
        RunManifest.from_dict(data)
