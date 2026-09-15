"""Tests for read-only Phase 3 sequence planning and predecessor resolution."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType

import pytest

from experiment.artifacts import (
    ArtifactSource,
    capture_canonical_json_submission,
    reuse_artifact,
)
from experiment.evaluation import load_evaluation_bundle
from experiment.fixtures import load_fixture_split
from experiment.planning import (
    SequencePlanningError,
    StepReadiness,
    plan_fixture_sequence,
    preflight_sequence,
    resolve_sequence_step,
)
from experiment.protocol import ConditionSpec, TaskSplit
from experiment.recorder import RunBundleRecorder, content_sha256
from experiment.schema import (
    ArtifactRole,
    EventType,
    LifecycleSummary,
    RunState,
    TerminationReason,
)
from main import _build_run_manifest
from village.agent import get_prompt_template_hash
from village.config import load_config


FIXTURE_ROOT = Path("tasks/phase3")
SEQUENCE_ID = "dev-garden-planning-sequence"
RUN_IDS = (
    "10000000-0000-4000-8000-000000000001",
    "10000000-0000-4000-8000-000000000002",
    "10000000-0000-4000-8000-000000000003",
    "10000000-0000-4000-8000-000000000004",
    "10000000-0000-4000-8000-000000000005",
)


def _utc_now() -> str:
    """Return a schema-compatible timestamp for finalized test bundles."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _condition() -> ConditionSpec:
    """Build the proposed one-agent development condition from current controls."""
    config = load_config("tests/fixtures/pre_luna_config.yaml")
    agent = config.agents["haiku"]
    catalog = load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT)
    definition = catalog.task_definitions["accumulating-requirements-maintenance"]
    return ConditionSpec(
        condition_id="phase3-development-structured-memory",
        memory_policy_name=config.experiment.memory_policy_name,
        memory_policy_version=config.experiment.memory_policy_version,
        memory_parameters={
            "history_window": config.cost_controls.memory_history_window
        },
        agent_ids=("haiku",),
        model_ids={"haiku": agent.model},
        persona_hashes={"haiku": content_sha256(agent.persona)},
        prompt_template_version=config.experiment.prompt_template_version,
        prompt_template_hash=get_prompt_template_hash(),
        generation_settings={
            "haiku": {
                "max_output_tokens": 1024,
                "temperature": "provider_default",
                "thinking_enabled": config.cost_controls.thinking_enabled,
                "user_input_enabled": config.cost_controls.user_input_enabled,
            }
        },
        context_rules={"memory_precedence": "after_task_contract"},
        tools=(),
        budget=definition.default_budget,
    )


def _plan():
    """Return the immutable development sequence plan used by focused tests."""
    return plan_fixture_sequence(
        load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT),
        SEQUENCE_ID,
        experiment_id="phase3-development",
        trial_id="dev-trial-1",
        condition=_condition(),
    )


def _runtime_config(run_plan, run_root: Path):
    """Return an in-memory config matching one planned run without editing YAML."""
    config = load_config("tests/fixtures/pre_luna_config.yaml")
    agents = {
        name: replace(agent, enabled=(name == "haiku"))
        for name, agent in config.agents.items()
    }
    experiment = replace(
        config.experiment,
        run_root=str(run_root),
        experiment_id=run_plan.experiment_id,
        task_definition_id=run_plan.task_definition.task_definition_id,
        task_definition_version=run_plan.task_definition.version,
        condition_id=run_plan.condition.condition_id,
        task_semantic=run_plan.task_instance.semantic.value,
        prior_references=list(run_plan.task_instance.prior_artifact_references),
    )
    return replace(config, agents=agents, experiment=experiment)


def _write_finished_artifact_bundle(
    run_root: Path,
    resolved_input,
    payload: dict[str, object],
    *,
    completed_bundles: dict[str, Path] | None = None,
    duplicate_artifact: bool = False,
) -> Path:
    """Create one inspected predecessor bundle without invoking a provider."""
    run_plan = resolved_input.run_plan
    manifest = _build_run_manifest(
        _runtime_config(run_plan, run_root),
        run_plan.task_instance.prompt,
        run_plan=run_plan,
        resolved_prior_artifacts=resolved_input.resolved_prior_artifacts,
    )
    # These hand-authored Phase 3 events intentionally exercise schema 1.6 compatibility.
    manifest = replace(manifest, schema_version="1.6.0", memory=replace(manifest.memory, evidence_version=None))
    manifest = replace(
        manifest,
        lifecycle=replace(
            manifest.lifecycle,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        ),
    )
    recorder = RunBundleRecorder(run_root, manifest)
    recorder.record_event(EventType.RUN_STARTED, {"agent_ids": ["haiku"]})
    recorder.record_event(
        EventType.MODEL_OPERATION_STARTED,
        {
            "purpose": "conversation",
            "retry_attempt": 1,
            "provider": "test",
            "model_id": "test-model",
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    recorder.record_event(
        EventType.MODEL_OPERATION_FINISHED,
        {
            "provider": "test",
            "model_id": "test-model",
            "input_tokens": 1,
            "output_tokens": 1,
            "estimated_cost_usd": 0.0,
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
            "content": "Synthetic deterministic artifact.",
            "producing_model_operation_id": "model-1",
            "input_tokens": 1,
            "output_tokens": 1,
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    sources = tuple(
        ArtifactSource(
            run_id=binding.source_run_id,
            artifact_id=binding.source_artifact_id,
            sha256=binding.sha256,
        )
        for binding in run_plan.prior_artifact_bindings
    )
    if run_plan.task_instance.semantic.value == "reuse_if_valid":
        assert completed_bundles is not None
        binding = run_plan.prior_artifact_bindings[0]
        source_bundle = completed_bundles[binding.source_task_instance_id]
        source_records = load_evaluation_bundle(source_bundle).artifacts
        source_record = next(
            item for item in source_records if item.artifact_id == binding.source_artifact_id
        )
        artifact = reuse_artifact(
            recorder,
            source_bundle=source_bundle,
            source=source_record,
            role=ArtifactRole(run_plan.task_definition.primary_artifact_role),
            producing_event_indices=(4,),
            operation_id=None,
            actor_id="haiku",
        )
    else:
        message = (
            "[ARTIFACT_SUBMISSION]\n"
            + json.dumps(payload)
            + "\n[/ARTIFACT_SUBMISSION]"
        )
        artifact = capture_canonical_json_submission(
            recorder,
            message,
            role=ArtifactRole(run_plan.task_definition.primary_artifact_role),
            semantic=run_plan.task_instance.semantic,
            media_type=run_plan.task_definition.artifact_media_type,
            serialization_version=(
                run_plan.task_definition.artifact_serialization_version
            ),
            sources=sources,
            producing_event_index=4,
            operation_id="model-1",
            actor_id="haiku",
        )
        if duplicate_artifact:
            duplicate = capture_canonical_json_submission(
                recorder,
                message,
                role=ArtifactRole(run_plan.task_definition.primary_artifact_role),
                semantic=run_plan.task_instance.semantic,
                media_type=run_plan.task_definition.artifact_media_type,
                serialization_version=(
                    run_plan.task_definition.artifact_serialization_version
                ),
                sources=sources,
                producing_event_index=4,
                operation_id="model-1",
                actor_id="haiku",
            )
            assert duplicate is not None
    assert artifact is not None
    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": TerminationReason.CONSENSUS.value,
            "completed_rounds": 1,
            "final_goal": run_plan.task_instance.prompt,
            "total_input_tokens": 1,
            "total_output_tokens": 1,
            "estimated_cost_usd": 0.0,
        },
        timestamp=finished_at,
    )
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=manifest.lifecycle.started_at,
            finished_at=finished_at,
            completed_rounds=1,
            final_goal=run_plan.task_instance.prompt,
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )
    return recorder.bundle_path


def test_plan_preserves_fixture_order_and_excludes_oracles() -> None:
    """Planning should expose only condition-neutral, model-visible run inputs."""
    plan = _plan()

    assert [step.task_instance.semantic.value for step in plan.steps] == [
        "produce_new",
        "continue",
        "revise",
        "reuse_if_valid",
        "verify",
    ]
    assert [step.task_instance.sequence_position for step in plan.steps] == [
        1,
        2,
        3,
        4,
        5,
    ]
    assert not hasattr(plan, "task_oracles")
    assert plan == _plan()


def test_initial_preflight_distinguishes_ready_from_waiting() -> None:
    """An untouched valid sequence has one ready step and four waiting steps."""
    report = preflight_sequence(_plan(), completed_bundles={})

    assert [step.readiness for step in report.steps] == [
        StepReadiness.READY,
        StepReadiness.AWAITING_PREDECESSOR,
        StepReadiness.AWAITING_PREDECESSOR,
        StepReadiness.AWAITING_PREDECESSOR,
        StepReadiness.AWAITING_PREDECESSOR,
    ]
    assert report.next_task_instance_id == "dev-garden-planning-step-1"


def test_first_step_resolves_without_predecessor_evidence() -> None:
    """The produce-new step should become an ordinary validated RunPlan."""
    resolved = resolve_sequence_step(
        _plan(),
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )

    assert resolved.run_plan.run_id == RUN_IDS[0]
    assert resolved.run_plan.prior_artifact_bindings == ()
    assert dict(resolved.resolved_prior_artifacts) == {}


def test_finished_predecessor_makes_only_the_next_step_ready(tmp_path: Path) -> None:
    """Exact finalized output should unlock its declared immediate successor."""
    plan = _plan()
    first = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )
    bundle = _write_finished_artifact_bundle(tmp_path / "runs", first, {"version": 1})
    completed = {"dev-garden-planning-step-1": bundle}

    report = preflight_sequence(plan, completed_bundles=completed)
    second = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-2",
        run_id=RUN_IDS[1],
        completed_bundles=completed,
    )

    assert [step.readiness for step in report.steps] == [
        StepReadiness.COMPLETED,
        StepReadiness.READY,
        StepReadiness.AWAITING_PREDECESSOR,
        StepReadiness.AWAITING_PREDECESSOR,
        StepReadiness.AWAITING_PREDECESSOR,
    ]
    binding = second.run_plan.prior_artifact_bindings[0]
    assert binding.source_task_instance_id == "dev-garden-planning-step-1"
    assert binding.source_run_id == RUN_IDS[0]
    assert binding.sha256 == hashlib.sha256(b'{"version":1}\n').hexdigest()
    assert dict(second.resolved_prior_artifacts) == {
        "specification-step-1": '{"version":1}\n'
    }


def test_resolution_rejects_skips_and_nonprefix_evidence(tmp_path: Path) -> None:
    """A runner cannot skip the ready step or inject a later sequence result."""
    plan = _plan()
    with pytest.raises(SequencePlanningError, match="next ready step"):
        resolve_sequence_step(
            plan,
            task_instance_id="dev-garden-planning-step-2",
            run_id=RUN_IDS[1],
            completed_bundles={},
        )

    with pytest.raises(SequencePlanningError, match="contiguous prefix"):
        preflight_sequence(
            plan,
            completed_bundles={
                "dev-garden-planning-step-2": tmp_path / "not-used"
            },
        )


def test_all_five_steps_resolve_through_finalized_synthetic_bundles(
    tmp_path: Path,
) -> None:
    """Every semantic should resolve in order using exact predecessor evidence."""
    plan = _plan()
    completed: dict[str, Path] = {}
    payloads = (
        {"version": 1},
        {"version": 2},
        {"version": 3},
        {},
        {"report": 5},
    )

    for step, run_id, payload in zip(plan.steps, RUN_IDS, payloads, strict=True):
        resolved = resolve_sequence_step(
            plan,
            task_instance_id=step.task_instance.task_instance_id,
            run_id=run_id,
            completed_bundles=completed,
        )
        bundle = _write_finished_artifact_bundle(
            tmp_path / "runs",
            resolved,
            payload,
            completed_bundles=completed,
        )
        completed[step.task_instance.task_instance_id] = bundle

    report = preflight_sequence(plan, completed_bundles=completed)

    assert all(
        step.readiness is StepReadiness.COMPLETED for step in report.steps
    )
    assert report.next_task_instance_id is None
    reused = load_evaluation_bundle(
        completed["dev-garden-planning-step-4"]
    ).artifacts[0]
    revised = load_evaluation_bundle(
        completed["dev-garden-planning-step-3"]
    ).artifacts[0]
    assert reused.sha256 == revised.sha256
    assert reused.artifact_id != revised.artifact_id


def test_preflight_rejects_bundle_for_a_different_planned_step(
    tmp_path: Path,
) -> None:
    """A valid bundle cannot be relabeled as another task-instance result."""
    plan = _plan()
    first = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )
    first_bundle = _write_finished_artifact_bundle(
        tmp_path / "runs", first, {"version": 1}
    )
    completed = {"dev-garden-planning-step-1": first_bundle}
    second = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-2",
        run_id=RUN_IDS[1],
        completed_bundles=completed,
    )
    second_bundle = _write_finished_artifact_bundle(
        tmp_path / "runs",
        second,
        {"version": 2},
        completed_bundles=completed,
    )

    with pytest.raises(SequencePlanningError, match="task_instance_id"):
        preflight_sequence(
            plan,
            completed_bundles={
                "dev-garden-planning-step-1": second_bundle,
            },
        )


def test_preflight_rejects_modified_or_ambiguous_artifact_evidence(
    tmp_path: Path,
) -> None:
    """Changed bytes and multiple primary artifacts must stop sequence progress."""
    plan = _plan()
    first = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )
    changed_bundle = _write_finished_artifact_bundle(
        tmp_path / "changed", first, {"version": 1}
    )
    changed_artifact = load_evaluation_bundle(changed_bundle).artifacts[0]
    (changed_bundle / changed_artifact.relative_path).write_text(
        '{"version":999}\n', encoding="utf-8"
    )
    with pytest.raises(SequencePlanningError, match="valid finalized"):
        preflight_sequence(
            plan,
            completed_bundles={
                "dev-garden-planning-step-1": changed_bundle,
            },
        )

    ambiguous_bundle = _write_finished_artifact_bundle(
        tmp_path / "ambiguous",
        first,
        {"version": 1},
        duplicate_artifact=True,
    )
    with pytest.raises(SequencePlanningError, match="exactly one"):
        preflight_sequence(
            plan,
            completed_bundles={
                "dev-garden-planning-step-1": ambiguous_bundle,
            },
        )


def test_planning_rejects_budget_drift() -> None:
    """Pilot planning must not silently replace task-declared budgets."""
    condition = _condition()
    drifted_budget = replace(
        condition.budget,
        inference_max_tokens=condition.budget.inference_max_tokens + 1,
    )

    with pytest.raises(SequencePlanningError, match="budget"):
        plan_fixture_sequence(
            load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT),
            SEQUENCE_ID,
            experiment_id="phase3-development",
            trial_id="dev-trial-1",
            condition=replace(condition, budget=drifted_budget),
        )


def test_planning_rejects_a_slot_hidden_by_sequence_availability() -> None:
    """A task slot cannot access an artifact the sequence says is unavailable."""
    fixtures = load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT)
    sequence = fixtures.sequences[SEQUENCE_ID]
    availability = dict(sequence.artifact_availability)
    availability["dev-garden-planning-step-2"] = ()
    sequences = dict(fixtures.sequences)
    sequences[SEQUENCE_ID] = replace(
        sequence,
        artifact_availability=availability,
    )

    with pytest.raises(SequencePlanningError, match="unavailable"):
        plan_fixture_sequence(
            replace(fixtures, sequences=MappingProxyType(sequences)),
            SEQUENCE_ID,
            experiment_id="phase3-development",
            trial_id="dev-trial-1",
            condition=_condition(),
        )


def test_preflight_rejects_unfinished_bundle(tmp_path: Path) -> None:
    """A merely created run directory is not completed predecessor evidence."""
    plan = _plan()
    first = resolve_sequence_step(
        plan,
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )
    run_plan = first.run_plan
    manifest = _build_run_manifest(
        _runtime_config(run_plan, tmp_path / "runs"),
        run_plan.task_instance.prompt,
        run_plan=run_plan,
        resolved_prior_artifacts=first.resolved_prior_artifacts,
    )
    # These hand-authored Phase 3 events intentionally exercise schema 1.6 compatibility.
    manifest = replace(manifest, schema_version="1.6.0", memory=replace(manifest.memory, evidence_version=None))
    recorder = RunBundleRecorder(tmp_path / "runs", manifest)
    recorder.record_event(EventType.RUN_STARTED, {"agent_ids": ["haiku"]})
    recorder.close()

    with pytest.raises(SequencePlanningError, match="valid finalized"):
        preflight_sequence(
            plan,
            completed_bundles={
                "dev-garden-planning-step-1": recorder.bundle_path,
            },
        )


def test_preflight_rejects_condition_drift(tmp_path: Path) -> None:
    """A valid artifact from another experimental arm cannot unlock this plan."""
    original_plan = _plan()
    first = resolve_sequence_step(
        original_plan,
        task_instance_id="dev-garden-planning-step-1",
        run_id=RUN_IDS[0],
        completed_bundles={},
    )
    bundle = _write_finished_artifact_bundle(
        tmp_path / "runs", first, {"version": 1}
    )
    drifted_condition = replace(
        original_plan.condition,
        condition_id="phase3-development-other-condition",
    )
    drifted_plan = plan_fixture_sequence(
        load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT),
        SEQUENCE_ID,
        experiment_id=original_plan.experiment_id,
        trial_id=original_plan.trial_id,
        condition=drifted_condition,
    )

    with pytest.raises(SequencePlanningError, match="condition_id"):
        preflight_sequence(
            drifted_plan,
            completed_bundles={
                "dev-garden-planning-step-1": bundle,
            },
        )


def test_resolution_reports_invalid_run_identity() -> None:
    """Malformed run IDs should remain planning failures before execution."""
    with pytest.raises(SequencePlanningError, match="run_plan.run_id"):
        resolve_sequence_step(
            _plan(),
            task_instance_id="dev-garden-planning-step-1",
            run_id="not-a-uuid",
            completed_bundles={},
        )
