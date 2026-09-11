"""Tests for read-only cross-record run-bundle inspection."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from experiment.artifacts import capture_canonical_json_submission
from experiment.inspection import InspectionStatus, cli_main, inspect_run_bundle
from experiment.recorder import RunBundleRecorder, write_grader_result, write_outcome
from experiment.schema import (
    ArtifactDisposition,
    ArtifactReference,
    ArtifactRole,
    ConditionBlindingStatus,
    CriterionResult,
    CriterionStatus,
    EvaluationStatus,
    EvaluationUsage,
    EvaluatorIdentity,
    EventType,
    GraderResult,
    GraderStatus,
    GraderType,
    LifecycleSummary,
    OutcomeRecord,
    RunState,
    TerminationReason,
    TaskSemantic,
)
from main import _build_run_manifest
from village.config import load_config


def _utc_now() -> str:
    """Return a schema-compatible current UTC timestamp for test records."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _bundle(
    tmp_path: Path,
    *,
    finalize: bool = True,
    artifact_message: str | None = None,
) -> RunBundleRecorder:
    """Create a minimal internally consistent bundle for mutation-based checks."""
    manifest = _build_run_manifest(
        load_config("config.yaml"),
        "Produce one inspection artifact.",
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
    recorder = RunBundleRecorder(tmp_path / "runs", manifest)
    recorder.record_event(
        EventType.RUN_STARTED,
        {"initial_goal": manifest.task.prompt, "agent_ids": ["haiku"]},
    )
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
            "content": "Artifact complete.",
            "producing_model_operation_id": "model-1",
            "input_tokens": 10,
            "output_tokens": 5,
        },
        actor_id="haiku",
        operation_id="model-1",
    )
    if artifact_message is not None:
        capture_canonical_json_submission(
            recorder,
            artifact_message,
            role=ArtifactRole.PRIMARY_DELIVERABLE,
            semantic=TaskSemantic.PRODUCE_NEW,
            media_type="application/json",
            serialization_version="canonical-json-1",
            producing_event_index=4,
            operation_id="model-1",
            actor_id="haiku",
        )
    if not finalize:
        recorder.close()
        return recorder

    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": "consensus",
            "completed_rounds": 1,
            "final_goal": manifest.task.prompt,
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
            final_goal=manifest.task.prompt,
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )
    return recorder


def _rewrite_event_payload(
    recorder: RunBundleRecorder,
    event_index: int,
    **changes,
) -> None:
    """Apply a controlled test corruption to one persisted event payload."""
    lines = recorder.events_path.read_text(encoding="utf-8").splitlines()
    raw = json.loads(lines[event_index - 1])
    raw["payload"].update(changes)
    lines[event_index - 1] = json.dumps(raw)
    recorder.events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _issue_codes(recorder: RunBundleRecorder) -> set[str]:
    """Return issue codes from inspecting one test bundle."""
    return {issue.code for issue in inspect_run_bundle(recorder.bundle_path).issues}


def test_valid_finished_bundle_has_bounded_complete_summary(tmp_path):
    """A coherent finalized bundle should pass without exposing recorded content."""
    recorder = _bundle(tmp_path)

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.VALID
    assert report.valid is True
    assert report.event_count == 5
    assert report.model_operations_started == 1
    assert report.model_operations_finished == 1
    assert report.committed_turns == 1
    assert report.outcome_status is None
    assert report.issues == ()
    assert "Artifact complete" not in json.dumps(report.to_dict())


def test_intermediate_grader_usage_is_inspected_outside_runtime_totals(tmp_path):
    """A result may precede aggregation and must retain separate usage fields."""
    recorder = _bundle(tmp_path)
    identity = recorder.manifest.identity
    result = GraderResult(
        result_id="11111111-1111-4111-8111-111111111111",
        run_id=recorder.manifest.run_id,
        task_definition_id=identity.task_definition_id,
        task_definition_version=identity.task_definition_version or "1.0",
        task_instance_id=identity.task_instance_id,
        oracle_version="1.0",
        oracle_source_fixture_hash="c" * 64,
        evaluator=EvaluatorIdentity("human-review", "human_rubric", "1.0"),
        grader_type=GraderType.HUMAN_RUBRIC,
        evaluated_at=_utc_now(),
        status=GraderStatus.PASSED,
        artifact_ids=[],
        criteria=[
            CriterionResult(
                criterion_id="clarity",
                critical=False,
                status=CriterionStatus.PASSED,
                evidence_references=["manifest.json"],
                score=2,
            )
        ],
        metrics={},
        evidence_event_indices=[],
        missing_evidence=[],
        invalid_evidence=[],
        latency_ms=12,
        usage=EvaluationUsage(
            provider_calls=1,
            input_tokens=20,
            output_tokens=5,
            estimated_cost_usd=0.001,
        ),
        condition_blinding=ConditionBlindingStatus.BLINDED,
    )
    write_grader_result(recorder.bundle_path, result)

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.VALID
    assert report.grader_results == 1
    assert report.evaluation_provider_calls == 1
    assert report.evaluation_input_tokens == 20
    assert report.evaluation_output_tokens == 5


def test_terminal_purpose_usage_must_reconcile_with_provider_operations(tmp_path):
    """The inspector should reject purpose totals that disagree with call evidence."""
    recorder = _bundle(tmp_path)
    _rewrite_event_payload(
        recorder,
        5,
        provider_usage_by_purpose={
            "inference": {
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_cost_usd": 0.0,
            },
            "shutdown": {
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_cost_usd": 0.0,
            },
            "evaluation": {
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_cost_usd": 0.0,
            },
        },
    )

    assert "purpose_usage_mismatch" in _issue_codes(recorder)


def test_running_bundle_is_a_valid_incomplete_prefix(tmp_path):
    """A clean hard-stop prefix should be incomplete rather than corrupted."""
    recorder = _bundle(tmp_path, finalize=False)

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INCOMPLETE
    assert report.lifecycle_state == "running"
    assert report.last_valid_event_index == 4
    assert report.issues == ()


def test_finished_bundle_rejects_unpaired_model_operation(tmp_path):
    """A finished run cannot leave a paid-call start without a terminal fact."""
    recorder = _bundle(tmp_path)
    lines = recorder.events_path.read_text(encoding="utf-8").splitlines()
    del lines[2]
    for index, line in enumerate(lines, start=1):
        raw = json.loads(line)
        raw["event_index"] = index
        lines[index - 1] = json.dumps(raw)
    recorder.events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INVALID
    assert "open_model_operation" in {issue.code for issue in report.issues}
    assert "assistant_turn_invalid_producer" in {
        issue.code for issue in report.issues
    }


def test_terminal_lifecycle_mismatch_is_invalid(tmp_path):
    """The terminal event cannot disagree with the finalized manifest."""
    recorder = _bundle(tmp_path)
    _rewrite_event_payload(recorder, 5, termination_reason="turn_limit")

    assert "termination_reason_mismatch" in _issue_codes(recorder)


def test_operation_usage_must_reconcile_with_terminal_totals(tmp_path):
    """Final accounting should equal the sum of completed provider operations."""
    recorder = _bundle(tmp_path)
    _rewrite_event_payload(recorder, 5, total_input_tokens=999)

    assert "usage_total_mismatch" in _issue_codes(recorder)


def test_local_artifact_hash_is_recomputed(tmp_path):
    """A local artifact modified after evaluation should invalidate the bundle."""
    recorder = _bundle(tmp_path)
    artifact_path = recorder.bundle_path / "artifact.txt"
    artifact_path.write_text("original", encoding="utf-8")
    recorded_hash = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    outcome = OutcomeRecord(
        run_id=recorder.manifest.run_id,
        task_instance_id=recorder.manifest.identity.task_instance_id,
        evaluator=EvaluatorIdentity("fixture", "deterministic", "1.0"),
        evaluated_at=_utc_now(),
        status=EvaluationStatus.SUCCESS,
        artifact_disposition=ArtifactDisposition.PRODUCED,
        artifacts=[
            ArtifactReference(
                reference="artifact.txt",
                media_type="text/plain",
                sha256=recorded_hash,
                producing_event_indices=[4],
            )
        ],
    )
    write_outcome(recorder.bundle_path, outcome)
    artifact_path.write_text("modified", encoding="utf-8")

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INVALID
    assert "artifact_hash_mismatch" in {issue.code for issue in report.issues}


def test_captured_artifact_bytes_and_provenance_are_inspected(tmp_path):
    """A valid captured artifact should appear only as bounded disposition counts."""
    recorder = _bundle(
        tmp_path,
        artifact_message=(
            "[ARTIFACT_SUBMISSION]\n{\"answer\":42}\n"
            "[/ARTIFACT_SUBMISSION]"
        ),
    )

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.VALID
    assert report.artifacts_captured == 1
    assert report.artifact_dispositions == {"produced": 1}
    assert "answer" not in json.dumps(report.to_dict())


def test_tampered_captured_artifact_invalidates_bundle(tmp_path):
    """Inspector recomputation must detect changes made after capture."""
    recorder = _bundle(
        tmp_path,
        artifact_message=(
            "[ARTIFACT_SUBMISSION]\n{\"answer\":42}\n"
            "[/ARTIFACT_SUBMISSION]"
        ),
    )
    artifact_path = next(recorder.artifacts_path.glob("*.json"))
    artifact_path.write_bytes(b'{"answer":41}\n')

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INVALID
    assert "captured_artifact_hash_mismatch" in {
        issue.code for issue in report.issues
    }


def test_orphan_artifact_file_is_not_silently_adopted(tmp_path):
    """A file without a capture event cannot become experimental evidence."""
    recorder = _bundle(tmp_path)
    (recorder.artifacts_path / "unrecorded.json").write_text(
        "{}\n", encoding="utf-8"
    )

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INVALID
    assert "orphan_artifact_file" in {issue.code for issue in report.issues}


def test_forbidden_secret_field_name_is_reported_without_its_value(tmp_path):
    """Obvious credential fields should fail without echoing credential content."""
    recorder = _bundle(tmp_path)
    _rewrite_event_payload(recorder, 2, api_key="do-not-repeat-this-value")

    report = inspect_run_bundle(recorder.bundle_path)
    rendered = json.dumps(report.to_dict())

    assert report.status is InspectionStatus.INVALID
    assert "sensitive_field_recorded" in {issue.code for issue in report.issues}
    assert "do-not-repeat-this-value" not in rendered


def test_cli_emits_machine_readable_status_and_nonzero_for_invalid(
    tmp_path,
    capsys,
):
    """Local automation should receive bounded JSON and a failure exit status."""
    recorder = _bundle(tmp_path)
    _rewrite_event_payload(recorder, 5, completed_rounds=99)

    exit_code = cli_main([str(recorder.bundle_path), "--json"])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["status"] == "invalid"
    assert output["run_id"] == recorder.manifest.run_id
    assert "Produce one inspection artifact" not in json.dumps(output)
