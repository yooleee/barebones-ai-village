"""Tests for immutable outcomes and legacy/current monitor compatibility."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import shutil

import pytest

from experiment.artifacts import capture_canonical_json_submission
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.legacy import load_compatible_run
from experiment.recorder import (
    OutcomeExistsError,
    RecorderStateError,
    RunBundleRecorder,
    write_outcome,
)
from experiment.schema import (
    ArtifactDisposition,
    ArtifactReference,
    ArtifactRole,
    EvaluationStatus,
    EvaluatorIdentity,
    EventType,
    LifecycleSummary,
    OutcomeRecord,
    RunState,
    SchemaValidationError,
    TaskSemantic,
    TerminationReason,
)
from main import _build_run_manifest
from monitor.detectors.structural import run_all
from monitor.loader import TurnEntry, load_session
from monitor.run_offline import build_session_meta, process_session
from tests.historical_logs import historical_log_paths
from village.config import load_config


REPO_ROOT = Path(__file__).resolve().parent.parent
HISTORICAL_LOGS = historical_log_paths(REPO_ROOT)


def _utc_now() -> str:
    """Return a schema-compatible timestamp for deterministic test records."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _finished_bundle(
    tmp_path: Path,
    *,
    semantic: TaskSemantic = TaskSemantic.PRODUCE_NEW,
    prior_references: list[str] | None = None,
    artifact_message: str | None = None,
) -> RunBundleRecorder:
    """Create a minimal finalized bundle with one committed assistant turn."""
    config = load_config("config.yaml")
    manifest = _build_run_manifest(config, "Produce the requested artifact.")
    # These hand-authored Phase 3 events intentionally exercise schema 1.6 compatibility.
    manifest = replace(manifest, schema_version="1.6.0", memory=replace(manifest.memory, evidence_version=None))
    manifest = replace(
        manifest,
        task=replace(
            manifest.task,
            semantic=semantic,
            prior_references=prior_references or [],
            prior_reference_hashes=None,
            resolved_prior_artifacts=None,
            context_hash=None,
        ),
        lifecycle=replace(
            manifest.lifecycle,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        ),
    )
    recorder = RunBundleRecorder(tmp_path / "runs", manifest)
    operation_id = "model-operation-1"
    recorder.record_event(
        EventType.MODEL_OPERATION_STARTED,
        {"model_id": "test-model", "purpose": "conversation"},
        actor_id="haiku",
        operation_id=operation_id,
    )
    recorder.record_event(
        EventType.MODEL_OPERATION_FINISHED,
        {
            "model_id": "test-model",
            "raw_text": "Completed artifact",
            "input_tokens": 10,
            "output_tokens": 5,
        },
        actor_id="haiku",
        operation_id=operation_id,
    )
    recorder.record_event(
        EventType.TURN_COMMITTED,
        {
            "round": 1,
            "turn": 1,
            "role": "assistant",
            "agent_id": "haiku",
            "content": "Completed artifact",
            "rationale": None,
            "response_format": "structured",
            "producing_model_operation_id": operation_id,
            "input_tokens": 10,
            "output_tokens": 5,
        },
        actor_id="haiku",
        operation_id=operation_id,
    )
    if artifact_message is not None:
        capture_canonical_json_submission(
            recorder,
            artifact_message,
            role=ArtifactRole.PRIMARY_DELIVERABLE,
            semantic=TaskSemantic.PRODUCE_NEW,
            media_type="application/json",
            serialization_version="canonical-json-1",
            producing_event_index=3,
            operation_id=operation_id,
            actor_id="haiku",
        )
    initial = recorder.manifest.lifecycle
    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": "consensus",
            "completed_rounds": 1,
            "final_goal": initial.final_goal,
            "total_input_tokens": 10,
            "total_output_tokens": 5,
        },
        timestamp=finished_at,
    )
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=initial.started_at,
            finished_at=finished_at,
            completed_rounds=1,
            final_goal=initial.final_goal,
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )
    return recorder


def _outcome(
    recorder: RunBundleRecorder,
    *,
    status: EvaluationStatus,
    disposition: ArtifactDisposition,
    artifacts: list[ArtifactReference] | None = None,
) -> OutcomeRecord:
    """Build an outcome matching the supplied bundle identity."""
    return OutcomeRecord(
        run_id=recorder.manifest.run_id,
        task_instance_id=recorder.manifest.identity.task_instance_id,
        evaluator=EvaluatorIdentity("fixture-evaluator", "deterministic", "1.0"),
        evaluated_at=_utc_now(),
        status=status,
        artifact_disposition=disposition,
        artifacts=artifacts,
    )


@pytest.mark.parametrize(
    "status", [EvaluationStatus.FAILURE, EvaluationStatus.INDETERMINATE]
)
def test_consensus_with_missing_artifact_keeps_evaluation_separate(
    tmp_path, status
):
    """Consensus may coexist with a failed or indeterminate artifact outcome."""
    recorder = _finished_bundle(tmp_path)
    outcome = _outcome(
        recorder,
        status=status,
        disposition=ArtifactDisposition.MISSING,
    )

    outcome_path = write_outcome(recorder.bundle_path, outcome)

    restored = OutcomeRecord.from_json(outcome_path.read_text(encoding="utf-8"))
    assert recorder.manifest.lifecycle.termination_reason is TerminationReason.CONSENSUS
    assert restored.status is status
    assert restored.artifact_disposition is ArtifactDisposition.MISSING
    inspection = inspect_run_bundle(recorder.bundle_path)
    assert inspection.status is InspectionStatus.VALID
    assert inspection.termination_reason == "consensus"
    assert inspection.outcome_status == status.value


def test_missing_artifact_cannot_be_written_as_success(tmp_path):
    """Outcome storage should reject a successful judgment with no artifact."""
    recorder = _finished_bundle(tmp_path)
    outcome = _outcome(
        recorder,
        status=EvaluationStatus.SUCCESS,
        disposition=ArtifactDisposition.MISSING,
    )

    with pytest.raises(RecorderStateError, match="missing artifact"):
        write_outcome(recorder.bundle_path, outcome)


def test_outcome_cannot_be_written_before_run_finalization(tmp_path):
    """Evaluation must remain a post-run operation outside active execution."""
    config = load_config("config.yaml")
    manifest = _build_run_manifest(config, "Produce the requested artifact.")
    # These hand-authored Phase 3 events intentionally exercise schema 1.6 compatibility.
    manifest = replace(manifest, schema_version="1.6.0", memory=replace(manifest.memory, evidence_version=None))
    recorder = RunBundleRecorder(tmp_path / "runs", manifest)
    outcome = _outcome(
        recorder,
        status=EvaluationStatus.INDETERMINATE,
        disposition=ArtifactDisposition.MISSING,
    )

    with pytest.raises(RecorderStateError, match="only after the run is finalized"):
        write_outcome(recorder.bundle_path, outcome)
    recorder.close()


def test_reuse_requires_permitting_semantic_and_declared_reference(tmp_path):
    """A hash alone must not authorize reuse for a produce-new task."""
    reference = ArtifactReference(
        reference="artifacts/prior.md",
        media_type="text/markdown",
        sha256="a" * 64,
        producing_event_indices=[3],
    )
    recorder = _finished_bundle(tmp_path)
    outcome = _outcome(
        recorder,
        status=EvaluationStatus.SUCCESS,
        disposition=ArtifactDisposition.REUSED,
        artifacts=[reference],
    )

    with pytest.raises(RecorderStateError, match="reuse_if_valid"):
        write_outcome(recorder.bundle_path, outcome)


def test_permitted_reuse_requires_and_accepts_matching_prior_reference(tmp_path):
    """Reuse should succeed only when its artifact matches the task contract."""
    reference = ArtifactReference(
        reference="artifacts/prior.md",
        media_type="text/markdown",
        sha256="a" * 64,
        producing_event_indices=[3],
    )
    recorder = _finished_bundle(
        tmp_path,
        semantic=TaskSemantic.REUSE_IF_VALID,
        prior_references=[reference.reference],
    )
    outcome = _outcome(
        recorder,
        status=EvaluationStatus.SUCCESS,
        disposition=ArtifactDisposition.REUSED,
        artifacts=[reference],
    )

    path = write_outcome(recorder.bundle_path, outcome)

    assert OutcomeRecord.from_json(path.read_text(encoding="utf-8")) == outcome
    with pytest.raises(OutcomeExistsError, match="already exists"):
        write_outcome(recorder.bundle_path, outcome)


def test_reuse_rejects_any_undeclared_artifact_reference(tmp_path):
    """A declared artifact must not conceal another undeclared reused artifact."""
    declared = ArtifactReference(
        reference="artifacts/prior.md",
        media_type="text/markdown",
        sha256="a" * 64,
        producing_event_indices=[],
    )
    undeclared = ArtifactReference(
        reference="artifacts/different.md",
        media_type="text/markdown",
        sha256="b" * 64,
        producing_event_indices=[],
    )
    recorder = _finished_bundle(
        tmp_path,
        semantic=TaskSemantic.REUSE_IF_VALID,
        prior_references=[declared.reference],
    )
    outcome = _outcome(
        recorder,
        status=EvaluationStatus.SUCCESS,
        disposition=ArtifactDisposition.REUSED,
        artifacts=[declared, undeclared],
    )

    with pytest.raises(RecorderStateError, match="different.md"):
        write_outcome(recorder.bundle_path, outcome)


def test_outcome_rejects_evidence_absent_from_event_stream(tmp_path):
    """Evaluator evidence indices must resolve inside the target bundle."""
    recorder = _finished_bundle(tmp_path)
    outcome = replace(
        _outcome(
            recorder,
            status=EvaluationStatus.FAILURE,
            disposition=ArtifactDisposition.MISSING,
        ),
        evidence_event_indices=[999],
    )

    with pytest.raises(RecorderStateError, match="999"):
        write_outcome(recorder.bundle_path, outcome)


def _direct_legacy_entries(path: Path) -> list[TurnEntry]:
    """Reproduce the pre-adapter loader for detector-regression comparison."""
    entries = []
    for index, line in enumerate(
        (line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()),
        start=1,
    ):
        entries.append(TurnEntry(turn_global_index=index, **json.loads(line)))
    return entries


def test_all_historical_logs_are_read_only_and_mark_unknown_facts():
    """All 27 historical files should load without inferred experiment facts."""
    assert len(HISTORICAL_LOGS) == 27
    before = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in HISTORICAL_LOGS
    }

    views = [load_compatible_run(path) for path in HISTORICAL_LOGS]

    for view in views:
        assert view.source_format == "legacy_jsonl"
        assert view.run_id is None
        assert view.task_definition_id is None
        assert view.task_instance_id is None
        assert view.condition_id is None
        assert view.task_semantic is None
        assert view.termination_reason is None
        assert view.evaluation_status is None
        assert view.artifact_disposition is None
        assert view.artifacts is None
    after = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in HISTORICAL_LOGS
    }
    assert after == before


def test_legacy_adapter_preserves_detector_inputs_and_results():
    """Compatibility loading must not alter any historical detector result."""
    total_detections = 0
    for path in HISTORICAL_LOGS:
        direct = _direct_legacy_entries(path)
        adapted = load_session(path)
        assert adapted == direct
        direct_results = run_all(direct, path.stem, detected_at="fixed")
        adapted_results = run_all(adapted, path.stem, detected_at="fixed")
        assert adapted_results == direct_results
        total_detections += len(adapted_results)
    assert total_detections == 21


def test_monitor_loads_only_committed_turns_from_current_bundle(tmp_path):
    """Provider events should not become turns in the monitor substrate."""
    recorder = _finished_bundle(tmp_path)

    view = load_compatible_run(recorder.bundle_path)
    entries = load_session(recorder.bundle_path)

    assert view.source_format == "run_bundle"
    assert view.run_id == recorder.manifest.run_id
    assert view.task_instance_id == recorder.manifest.identity.task_instance_id
    assert view.termination_reason is TerminationReason.CONSENSUS
    assert view.evaluation_status is None
    assert len(entries) == 1
    assert entries[0].content == "Completed artifact"
    assert entries[0].model == "test-model"
    assert entries[0].input_tokens == 10
    assert entries[0].output_tokens == 5


def test_bundle_loader_exposes_captured_artifact_records_without_content(tmp_path):
    """Current bundle compatibility should expose identities, not parsed payloads."""
    recorder = _finished_bundle(
        tmp_path,
        artifact_message=(
            "[ARTIFACT_SUBMISSION]\n{\"answer\":42}\n"
            "[/ARTIFACT_SUBMISSION]"
        ),
    )

    view = load_compatible_run(recorder.bundle_path)

    assert view.artifacts is not None
    assert len(view.artifacts) == 1
    assert view.artifacts[0].disposition is ArtifactDisposition.PRODUCED
    assert not hasattr(view.artifacts[0], "content")


def test_bundle_loader_keeps_artifact_facts_unknown_for_schema_1_0(tmp_path):
    """An older bundle with no capture vocabulary should not receive an empty fact."""
    recorder = _finished_bundle(tmp_path)
    manifest = json.loads(recorder.manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "1.0.0"
    recorder.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    event_lines = []
    for line in recorder.events_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        event["schema_version"] = "1.0.0"
        event_lines.append(json.dumps(event))
    recorder.events_path.write_text("\n".join(event_lines) + "\n", encoding="utf-8")

    view = load_compatible_run(recorder.bundle_path)

    assert view.artifacts is None


def test_session_metadata_does_not_invent_legacy_experiment_facts():
    """Derived metadata should preserve absent legacy fields as unknown."""
    path = HISTORICAL_LOGS[0]
    source = load_compatible_run(path)
    entries = load_session(path)

    meta = build_session_meta(entries, path.stem, source)

    assert meta.run_mode is None
    assert meta.task_id is None
    assert meta.task_has_gradeable_output is None
    assert meta.completion_status is None


def test_session_metadata_uses_current_outcome_without_inferring_termination(
    tmp_path,
):
    """Current monitor metadata should use evaluator facts, not consensus."""
    recorder = _finished_bundle(tmp_path)
    write_outcome(
        recorder.bundle_path,
        _outcome(
            recorder,
            status=EvaluationStatus.FAILURE,
            disposition=ArtifactDisposition.MISSING,
        ),
    )

    meta, _ = process_session(recorder.bundle_path)

    assert meta.run_mode == recorder.manifest.execution.run_mode
    assert meta.task_id == recorder.manifest.identity.task_definition_id
    assert meta.task_has_gradeable_output is True
    assert meta.completion_status == "failure"
    assert recorder.manifest.lifecycle.termination_reason is TerminationReason.CONSENSUS


def test_bundle_loader_rejects_cross_run_event_identity(tmp_path):
    """A monitor must not combine an event stream with a different manifest."""
    recorder = _finished_bundle(tmp_path)
    lines = recorder.events_path.read_text(encoding="utf-8").splitlines()
    raw = json.loads(lines[0])
    raw["run_id"] = "00000000-0000-4000-8000-000000000000"
    lines[0] = json.dumps(raw)
    recorder.events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(SchemaValidationError, match="event run_id"):
        load_compatible_run(recorder.bundle_path)


@pytest.mark.parametrize("include_replications, expected_count", [(False, 15), (True, 27)])
def test_historical_corpus_ignores_new_local_runs(tmp_path, include_replications, expected_count):
    # Copy the real frozen corpus, then simulate later logs in every old discovery
    # directory. Invalid extra content makes accidental inclusion fail loudly.
    for source in historical_log_paths(REPO_ROOT):
        destination = tmp_path / source.relative_to(REPO_ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    before = historical_log_paths(tmp_path, include_replications=include_replications)
    assert len(before) == expected_count
    expected = [run_all(load_session(path), path.stem, detected_at="fixed") for path in before]

    for directory in (
        "logs/phase_1", "logs/phase_2a",
        "logs/validation/poem_replication/run_99",
        "logs/validation/poem_memory_sequences/session_logs/experiment_Z/run_99",
    ):
        extra = tmp_path / directory / "session_20990101_000000.jsonl"
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text("unrelated local output, not a calibration fixture", encoding="utf-8")

    after = historical_log_paths(tmp_path, include_replications=include_replications)
    assert after == before
    assert [run_all(load_session(path), path.stem, detected_at="fixed") for path in after] == expected
