"""Tests for durable creation and mutation of Phase 2 run bundles."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.recorder import (
    GraderResultExistsError,
    RecorderStateError,
    RecorderWriteError,
    RunBundleRecorder,
    RunExistsError,
    content_sha256,
    write_grader_result,
)
from experiment.schema import (
    AgentSpec,
    CodeState,
    ConditionBlindingStatus,
    CriterionResult,
    CriterionStatus,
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
    PricingSnapshot,
    RunManifest,
    RunState,
    TaskContract,
    TaskSemantic,
    TerminationReason,
)


RUN_ID = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
STARTED_AT = "2026-09-03T18:30:00Z"
FINISHED_AT = "2026-09-03T18:35:00Z"


def _running_manifest() -> RunManifest:
    """Return the smallest complete manifest accepted at recorder startup."""
    return RunManifest(
        schema_version="1.6.0",  # Historical fixture, intentionally prior to strict memory evidence.
        run_id=RUN_ID,
        created_at=STARTED_AT,
        identity=ExperimentalIdentity(
            experiment_id=None,
            task_definition_id="recorder-smoke-v1",
            task_instance_id="recorder-smoke-instance-a",
            condition_id="no-memory",
            trial_id="trial-a",
        ),
        task=TaskContract(
            prompt="Record a smoke run.",
            semantic=TaskSemantic.PRODUCE_NEW,
        ),
        execution=ExecutionConfig(
            run_mode="collaborative",
            agents=[
                AgentSpec(
                    agent_id="haiku",
                    provider="anthropic",
                    model_id="claude-test",
                    persona_text="Be concise.",
                )
            ],
            prompt_template_version="1.0",
            prompt_template_hash="a" * 64,
            generation_settings={"temperature": "provider_default"},
            tools=[],
            context_token_limit=None,
            per_agent_token_cap=1_000,
            max_rounds=2,
            max_cost_usd=1.0,
        ),
        memory=MemoryCondition(
            policy_name="none",
            policy_version="1.0",
            parameters={},
            requested_sources=[],
        ),
        pricing=PricingSnapshot(
            prices=[ModelPrice("anthropic", "claude-test", 1.0, 5.0)],
            verification_date="2026-09-03",
            source_version=None,
            limitations=[],
        ),
        code_state=CodeState(None, True, None),
        lifecycle=LifecycleSummary(
            state=RunState.RUNNING,
            started_at=STARTED_AT,
            finished_at=None,
            completed_rounds=0,
            final_goal="Record a smoke run.",
            termination_reason=None,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        ),
    )


def _finished_lifecycle() -> LifecycleSummary:
    """Return a finalized lifecycle suitable for atomic manifest replacement."""
    return LifecycleSummary(
        state=RunState.FINISHED,
        started_at=STARTED_AT,
        finished_at=FINISHED_AT,
        completed_rounds=1,
        final_goal="Record a smoke run.",
        termination_reason=TerminationReason.CONSENSUS,
        requested_shutdown_stages=[],
        shutdown_stages=[],
    )


def test_recorder_creates_complete_initial_layout_before_events(tmp_path):
    """Manifest and empty event stream must exist before runtime work begins."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())

    assert recorder.bundle_path == tmp_path / RUN_ID
    assert recorder.manifest_path.is_file()
    assert recorder.events_path.is_file()
    assert recorder.artifacts_path.is_dir()
    assert recorder.events_path.read_text(encoding="utf-8") == ""
    assert not (recorder.bundle_path / "outcome.json").exists()
    assert RunManifest.from_json(
        recorder.manifest_path.read_text(encoding="utf-8")
    ).lifecycle.state is RunState.RUNNING

    recorder.close()


def test_events_receive_monotonic_indices_and_are_flushed_immediately(tmp_path):
    """Each successful append must be visible on disk before the next event."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())

    first = recorder.record_event(
        EventType.RUN_STARTED,
        {"goal": "Record a smoke run."},
        timestamp=STARTED_AT,
    )
    first_lines = recorder.events_path.read_text(encoding="utf-8").splitlines()
    second = recorder.record_event(
        EventType.TURN_COMMITTED,
        {"round": 1, "content": "Done."},
        actor_id="haiku",
        timestamp=FINISHED_AT,
    )
    all_lines = recorder.events_path.read_text(encoding="utf-8").splitlines()

    assert first.event_index == 1
    assert second.event_index == 2
    assert len(first_lines) == 1
    assert [EventRecord.from_json(line).event_index for line in all_lines] == [1, 2]

    recorder.close()


def test_existing_run_directory_is_never_reused_or_overwritten(tmp_path):
    """A duplicate run ID must fail even when the existing directory is empty."""
    existing = tmp_path / RUN_ID
    existing.mkdir()

    with pytest.raises(RunExistsError, match=RUN_ID):
        RunBundleRecorder(tmp_path, _running_manifest())


def test_invalid_run_root_is_a_write_error_not_a_duplicate_run(tmp_path):
    """A root path occupied by a file should retain its filesystem meaning."""
    run_root = tmp_path / "not-a-directory"
    run_root.write_text("occupied", encoding="utf-8")

    with pytest.raises(RecorderWriteError, match="run root"):
        RunBundleRecorder(run_root, _running_manifest())


def test_close_without_finalize_preserves_an_honestly_running_manifest(tmp_path):
    """A hard-stop analogue must leave readable events and an incomplete lifecycle."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())
    recorder.record_event(
        EventType.RUN_STARTED,
        {"goal": "Record a smoke run."},
        timestamp=STARTED_AT,
    )
    recorder.close()

    manifest = RunManifest.from_json(
        recorder.manifest_path.read_text(encoding="utf-8")
    )
    events = [
        EventRecord.from_json(line)
        for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
    ]

    assert manifest.lifecycle.state is RunState.RUNNING
    assert manifest.lifecycle.finished_at is None
    assert [event.event_type for event in events] == [EventType.RUN_STARTED]


def test_finalize_atomically_replaces_manifest_and_closes_event_stream(tmp_path):
    """Finalization should publish one valid manifest and reject later events."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())
    recorder.record_event(
        EventType.RUN_FINISHED,
        {"termination_reason": "consensus"},
        timestamp=FINISHED_AT,
    )

    finalized = recorder.finalize(_finished_lifecycle())
    restored = RunManifest.from_json(
        recorder.manifest_path.read_text(encoding="utf-8")
    )

    assert finalized == restored
    assert restored.lifecycle.state is RunState.FINISHED
    assert list(recorder.bundle_path.glob("*.tmp")) == []
    with pytest.raises(RecorderStateError, match="finalized"):
        recorder.record_event(EventType.RUN_STARTED, {})


def test_finalize_rejects_a_running_lifecycle(tmp_path):
    """Atomic replacement cannot falsely present an active run as finalized."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())

    with pytest.raises(RecorderStateError, match="finished lifecycle"):
        recorder.finalize(_running_manifest().lifecycle)

    recorder.close()


def test_finalize_cannot_rewrite_the_original_start_time(tmp_path):
    """Finalization may add results but cannot revise an established lifecycle fact."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())
    changed_start = replace(
        _finished_lifecycle(), started_at="2026-09-03T18:31:00Z"
    )

    with pytest.raises(RecorderStateError, match="started_at must match"):
        recorder.finalize(changed_start)

    recorder.close()


def test_startup_rejects_a_manifest_that_is_already_finished(tmp_path):
    """A new append-only bundle must begin with an explicitly running lifecycle."""
    manifest = replace(_running_manifest(), lifecycle=_finished_lifecycle())

    with pytest.raises(RecorderStateError, match="running lifecycle"):
        RunBundleRecorder(tmp_path, manifest)

    assert not (tmp_path / RUN_ID).exists()


class _FailingEventFile:
    """Simulate an event stream that fails before accepting any bytes."""

    def write(self, _value):
        """Raise the filesystem error a full or disconnected disk might produce."""
        raise OSError("simulated disk failure")

    def close(self):
        """Allow recorder failure cleanup without masking the simulated error."""


def test_event_write_failure_is_distinct_and_permanently_fails_recorder(tmp_path):
    """A failed append must stop all later recording through a recorder error."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())
    recorder._event_file.close()
    recorder._event_file = _FailingEventFile()

    with pytest.raises(RecorderWriteError, match="events.jsonl"):
        recorder.record_event(EventType.RUN_STARTED, {}, timestamp=STARTED_AT)
    with pytest.raises(RecorderStateError, match="failed"):
        recorder.record_event(EventType.RUN_STARTED, {}, timestamp=STARTED_AT)
    report = inspect_run_bundle(recorder.bundle_path)
    assert recorder.failed is True
    assert report.status is InspectionStatus.INCOMPLETE
    assert report.lifecycle_state == "running"


def test_manifest_replace_failure_preserves_previous_valid_manifest(
    tmp_path, monkeypatch
):
    """A failed atomic swap must leave the prior running manifest readable."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())

    def fail_replace(_source, _destination):
        raise OSError("simulated replace failure")

    monkeypatch.setattr("experiment.recorder.os.replace", fail_replace)

    with pytest.raises(RecorderWriteError, match="manifest.json"):
        recorder.finalize(_finished_lifecycle())

    restored = RunManifest.from_json(
        recorder.manifest_path.read_text(encoding="utf-8")
    )
    assert restored.lifecycle.state is RunState.RUNNING


def test_grader_result_writer_is_post_finalization_and_immutable(tmp_path):
    """Criterion evidence should use its own exclusive post-run write boundary."""
    recorder = RunBundleRecorder(tmp_path, _running_manifest())
    recorder.record_event(EventType.RUN_STARTED, {}, timestamp=STARTED_AT)
    result = GraderResult(
        result_id="11111111-1111-4111-8111-111111111111",
        run_id=RUN_ID,
        task_definition_id="recorder-smoke-v1",
        task_definition_version="1.0",
        task_instance_id="recorder-smoke-instance-a",
        oracle_version="1.0",
        oracle_source_fixture_hash="c" * 64,
        evaluator=EvaluatorIdentity("schema-check", "deterministic", "1.0"),
        grader_type=GraderType.DETERMINISTIC,
        evaluated_at=FINISHED_AT,
        status=GraderStatus.PASSED,
        artifact_ids=[],
        criteria=[
            CriterionResult(
                criterion_id="bundle_readable",
                critical=True,
                status=CriterionStatus.PASSED,
                evidence_references=["manifest.json"],
            )
        ],
        metrics={},
        evidence_event_indices=[1],
        missing_evidence=[],
        invalid_evidence=[],
        latency_ms=0,
        usage=EvaluationUsage(),
        condition_blinding=ConditionBlindingStatus.NOT_APPLICABLE,
    )

    with pytest.raises(RecorderStateError, match="only after the run is finalized"):
        write_grader_result(recorder.bundle_path, result)
    recorder.finalize(_finished_lifecycle())
    path = write_grader_result(recorder.bundle_path, result)

    assert GraderResult.from_json(path.read_text(encoding="utf-8")) == result
    with pytest.raises(GraderResultExistsError, match="already exists"):
        write_grader_result(recorder.bundle_path, result)
    assert list(recorder.bundle_path.glob("*.tmp")) == []


def test_content_hash_uses_canonical_json_key_order():
    """Equivalent JSON objects should receive one stable content identity."""
    left = {"z": [1, "raven"], "a": {"enabled": True}}
    right = {"a": {"enabled": True}, "z": [1, "raven"]}

    assert content_sha256(left) == content_sha256(right)
    assert len(content_sha256(left)) == 64
