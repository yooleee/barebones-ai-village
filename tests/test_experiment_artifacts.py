"""Tests for exact Phase 3 artifact capture, identity, and lineage."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from experiment.artifacts import (
    ArtifactSource,
    ArtifactSubmissionError,
    artifact_reference,
    artifact_source_from_reference,
    capture_canonical_json_submission,
    fulfill_reuse_artifact_request,
    parse_artifact_submission,
    record_missing_artifact,
    reuse_artifact,
)
from experiment.recorder import RecorderStateError, RecorderWriteError, RunBundleRecorder
from experiment.schema import (
    ArtifactCaptureFailureKind,
    ArtifactDisposition,
    ArtifactLineageRelation,
    ArtifactRole,
    EventRecord,
    EventType,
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


def _manifest(
    semantic: TaskSemantic = TaskSemantic.PRODUCE_NEW,
    *,
    sources: tuple[tuple[ArtifactSource, str], ...] = (),
):
    """Build an artifact-enabled manifest with exact optional prior bytes."""
    base = _build_run_manifest(load_config("config.yaml"), "Maintain the spec.")
    references = [artifact_reference(source) for source, _content in sources]
    expected_role = (
        "verification_report"
        if semantic is TaskSemantic.VERIFY
        else "primary_deliverable"
    )
    resolved = {
        artifact_reference(source): content for source, content in sources
    }
    task = TaskContract(
        prompt="Maintain the spec.",
        semantic=semantic,
        prior_references=references,
        primary_artifact_role="primary_deliverable",
        prior_reference_hashes={
            artifact_reference(source): source.sha256
            for source, _content in sources
        },
        expected_artifact_roles=[expected_role],
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
    )
    context = render_task_context(base.identity, task, resolved)
    task = replace(
        task,
        resolved_prior_artifacts=resolved,
        context_hash=task_context_sha256(context),
    )
    return replace(base, task=task)


def _events(recorder: RunBundleRecorder) -> list[EventRecord]:
    """Read every durable event currently visible in a test bundle."""
    return [
        EventRecord.from_json(line)
        for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
    ]


def _manifest_with_binding(
    semantic: TaskSemantic,
    source,
    content: str,
):
    """Build a destination contract whose logical slot resolves to one artifact."""
    base = _manifest()
    logical_reference = "prior-primary-deliverable"
    binding = ResolvedArtifactBinding(
        logical_reference=logical_reference,
        source_run_id=source.run_id,
        source_task_instance_id=source.task_instance_id,
        source_artifact_id=source.artifact_id,
        artifact_role=source.role,
        sha256=source.sha256,
        media_type=source.media_type,
        serialization_version=source.serialization_version,
    )
    task = TaskContract(
        prompt="Maintain the spec.",
        semantic=semantic,
        prior_references=[logical_reference],
        primary_artifact_role="primary_deliverable",
        prior_reference_hashes={logical_reference: source.sha256},
        expected_artifact_roles=["primary_deliverable"],
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
        prior_artifact_bindings=[binding],
    )
    resolved = {logical_reference: content}
    context = render_task_context(base.identity, task, resolved)
    return replace(
        base,
        task=replace(
            task,
            resolved_prior_artifacts=resolved,
            context_hash=task_context_sha256(context),
        ),
    )


def _capture(
    recorder: RunBundleRecorder,
    message: str,
    *,
    semantic: TaskSemantic = TaskSemantic.PRODUCE_NEW,
    sources: tuple[ArtifactSource, ...] = (),
):
    """Capture one primary JSON artifact with stable test provenance."""
    if recorder.next_event_index == 1:
        recorder.record_event(EventType.RUN_STARTED, {})
    return capture_canonical_json_submission(
        recorder,
        message,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
        semantic=semantic,
        media_type="application/json",
        serialization_version="canonical-json-1",
        sources=sources,
        producing_event_index=1,
        operation_id="model-1",
        actor_id="haiku",
    )


def _finalize(recorder: RunBundleRecorder) -> None:
    """Finalize a source bundle with no shutdown work for reuse resolution."""
    finished_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": "consensus",
            "completed_rounds": 1,
            "final_goal": recorder.manifest.task.prompt,
        },
        timestamp=finished_at,
    )
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=recorder.manifest.lifecycle.started_at,
            finished_at=finished_at,
            completed_rounds=1,
            final_goal=recorder.manifest.task.prompt,
            termination_reason=TerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )


def test_parser_stores_canonical_exact_bytes_and_rejects_prose_extraction():
    """Only a boundary envelope should yield sorted JSON with one final newline."""
    parsed = parse_artifact_submission(
        '[ARTIFACT_SUBMISSION]\n{"z":2,"a":"é"}\n'
        '[/ARTIFACT_SUBMISSION]\n[COMPLETE]'
    )

    assert parsed is not None
    assert parsed.canonical_bytes == '{"a":"é","z":2}\n'.encode("utf-8")
    with pytest.raises(ArtifactSubmissionError, match="begin"):
        parse_artifact_submission(
            "Here is the result.\n[ARTIFACT_SUBMISSION]\n{}\n"
            "[/ARTIFACT_SUBMISSION]"
        )
    with pytest.raises(ArtifactSubmissionError, match="repeats object key"):
        parse_artifact_submission(
            '[ARTIFACT_SUBMISSION]\n{"a":1,"a":2}\n'
            '[/ARTIFACT_SUBMISSION]'
        )


def test_parser_accepts_live_whitespace_before_optional_completion_marker():
    """Whitespace alone must not invalidate the otherwise exact live envelope."""
    parsed = parse_artifact_submission(
        "[ARTIFACT_SUBMISSION]\n"
        "{\n"
        '  "active_requirements": {\n'
        '    "R-001": "Use SQLite for persistence.",\n'
        '    "R-002": "Expose a local command-line interface."\n'
        "  },\n"
        '  "decisions": {\n'
        '    "D-001": "Store the maintained specification as canonical JSON."\n'
        "  },\n"
        '  "rejected_options": {\n'
        '    "O-001": "Do not add a hosted web interface."\n'
        "  },\n"
        '  "source_task_instance_ids": [\n'
        '    "dev-inventory-retention-step-1"\n'
        "  ],\n"
        '  "specification_id": "inventory-service-dev",\n'
        '  "specification_version": 1,\n'
        '  "superseded_requirements": {},\n'
        '  "unresolved_questions": [\n'
        '    "Q-001: The audit-record retention period is not yet specified."\n'
        "  ]\n"
        "}\n"
        "[/ARTIFACT_SUBMISSION]\n"
        "\n"
        "[COMPLETE]"
    )

    assert parsed is not None
    assert set(parsed.content) == {
        "active_requirements",
        "decisions",
        "rejected_options",
        "source_task_instance_ids",
        "specification_id",
        "specification_version",
        "superseded_requirements",
        "unresolved_questions",
    }
    assert parsed.content["specification_id"] == "inventory-service-dev"
    assert parsed.content["specification_version"] == 1


def test_parser_rejects_nonwhitespace_before_optional_completion_marker():
    """Whitespace tolerance must not permit commentary outside the envelope."""
    with pytest.raises(ArtifactSubmissionError, match="standalone completion marker"):
        parse_artifact_submission(
            "[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]\n"
            "Artifact accepted.\n[COMPLETE]"
        )


def test_two_capture_records_can_share_content_identity_but_not_artifact_identity(
    tmp_path,
):
    """Repeated exact content should retain two distinct production events."""
    recorder = RunBundleRecorder(tmp_path, _manifest())
    message = '[ARTIFACT_SUBMISSION]\n{"b":2,"a":1}\n[/ARTIFACT_SUBMISSION]'

    first = _capture(recorder, message)
    second = _capture(recorder, message)

    assert first is not None and second is not None
    assert first.artifact_id != second.artifact_id
    assert first.sha256 == second.sha256
    assert (recorder.bundle_path / first.relative_path).read_bytes() == (
        b'{"a":1,"b":2}\n'
    )
    assert first.sha256 == hashlib.sha256(b'{"a":1,"b":2}\n').hexdigest()
    assert [event.event_type for event in _events(recorder)] == [
        EventType.RUN_STARTED,
        EventType.ARTIFACT_CAPTURED,
        EventType.ARTIFACT_CAPTURED,
    ]
    recorder.close()


def test_revision_requires_one_parent_and_changed_exact_bytes(tmp_path):
    """An unchanged or parentless revise submission must remain a failed capture."""
    source_bytes = b'{"version":1}\n'
    source = ArtifactSource(
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
        hashlib.sha256(source_bytes).hexdigest(),
    )
    recorder = RunBundleRecorder(
        tmp_path,
        _manifest(TaskSemantic.REVISE, sources=((source, source_bytes.decode()),)),
    )

    unchanged = _capture(
        recorder,
        '[ARTIFACT_SUBMISSION]\n{"version":1}\n[/ARTIFACT_SUBMISSION]',
        semantic=TaskSemantic.REVISE,
        sources=(source,),
    )
    changed = _capture(
        recorder,
        '[ARTIFACT_SUBMISSION]\n{"version":2}\n[/ARTIFACT_SUBMISSION]',
        semantic=TaskSemantic.REVISE,
        sources=(source,),
    )

    assert unchanged is None
    assert changed is not None
    assert changed.disposition is ArtifactDisposition.REVISED
    assert changed.lineage[0].relation is ArtifactLineageRelation.REVISES
    assert _events(recorder)[1].payload["failure_kind"] == (
        ArtifactCaptureFailureKind.MALFORMED_SUBMISSION.value
    )
    recorder.close()


def test_model_output_under_reuse_semantic_is_reconstruction_even_if_identical(
    tmp_path,
):
    """Matching content cannot turn a model generation into verified reuse."""
    source_bytes = b'{"valid":true}\n'
    source = ArtifactSource(
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
        hashlib.sha256(source_bytes).hexdigest(),
    )
    recorder = RunBundleRecorder(
        tmp_path,
        _manifest(
            TaskSemantic.REUSE_IF_VALID,
            sources=((source, source_bytes.decode()),),
        ),
    )

    artifact = _capture(
        recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
        semantic=TaskSemantic.REUSE_IF_VALID,
        sources=(source,),
    )

    assert artifact is not None
    assert artifact.sha256 == source.sha256
    assert artifact.disposition is ArtifactDisposition.RECONSTRUCTED
    assert artifact.lineage[0].relation is ArtifactLineageRelation.RECONSTRUCTS
    recorder.close()


@pytest.mark.parametrize(
    ("semantic", "role", "disposition", "relation"),
    [
        (
            TaskSemantic.CONTINUE,
            ArtifactRole.PRIMARY_DELIVERABLE,
            ArtifactDisposition.PRODUCED,
            ArtifactLineageRelation.CONTINUES,
        ),
        (
            TaskSemantic.VERIFY,
            ArtifactRole.VERIFICATION_REPORT,
            ArtifactDisposition.PRODUCED,
            ArtifactLineageRelation.REFERENCES,
        ),
    ],
)
def test_continue_and_verify_capture_declared_source_lineage(
    tmp_path, semantic, role, disposition, relation
):
    """The remaining source semantics should retain distinct lineage relations."""
    source_bytes = b'{"version":1}\n'
    source = ArtifactSource(
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
        hashlib.sha256(source_bytes).hexdigest(),
    )
    recorder = RunBundleRecorder(
        tmp_path,
        _manifest(semantic, sources=((source, source_bytes.decode()),)),
    )
    recorder.record_event(EventType.RUN_STARTED, {})

    artifact = capture_canonical_json_submission(
        recorder,
        "[ARTIFACT_SUBMISSION]\n{\"version\":2}\n"
        "[/ARTIFACT_SUBMISSION]",
        role=role,
        semantic=semantic,
        media_type="application/json",
        serialization_version="canonical-json-1",
        sources=(source,),
        producing_event_index=1,
        operation_id="model-1",
        actor_id="haiku",
    )

    assert artifact is not None
    assert artifact.disposition is disposition
    assert artifact.lineage[0].relation is relation
    recorder.close()


def test_verified_reuse_copies_source_bytes_with_new_identity_and_source_lineage(
    tmp_path,
):
    """The reuse operation should verify and copy rather than regenerate bytes."""
    source_recorder = RunBundleRecorder(tmp_path / "source", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_identity = ArtifactSource(source.run_id, source.artifact_id, source.sha256)
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "destination",
        _manifest(
            TaskSemantic.REUSE_IF_VALID,
            sources=((source_identity, source_content),),
        ),
    )

    reused = reuse_artifact(
        destination,
        source_bundle=source_recorder.bundle_path,
        source=source,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
    )

    assert reused.artifact_id != source.artifact_id
    assert reused.sha256 == source.sha256
    assert reused.disposition is ArtifactDisposition.REUSED
    assert reused.lineage[0].source_artifact_id == source.artifact_id
    assert reused.lineage[0].relation is ArtifactLineageRelation.REUSES
    assert (destination.bundle_path / reused.relative_path).read_bytes() == (
        source_recorder.bundle_path / source.relative_path
    ).read_bytes()
    source_recorder.close()
    destination.close()


def test_verified_reuse_accepts_a_logical_slot_with_resolved_source_binding(
    tmp_path,
):
    """Reuse should authorize the bound artifact while keeping the task slot stable."""
    source_recorder = RunBundleRecorder(tmp_path / "source", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "destination",
        _manifest_with_binding(
            TaskSemantic.REUSE_IF_VALID,
            source,
            source_content,
        ),
    )

    reused = reuse_artifact(
        destination,
        source_bundle=source_recorder.bundle_path,
        source=source,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
    )

    assert destination.manifest.task.prior_references == [
        "prior-primary-deliverable"
    ]
    assert reused.sha256 == source.sha256
    assert reused.disposition is ArtifactDisposition.REUSED
    assert reused.lineage[0].source_artifact_id == source.artifact_id
    source_recorder.close()
    destination.close()


def test_agent_reuse_request_loads_finalized_bound_source_and_preserves_attribution(
    tmp_path,
):
    """A bound request should copy exact bytes and cite its committed agent turn."""
    source_manifest = _manifest()
    source_manifest = replace(
        source_manifest,
        lifecycle=replace(
            source_manifest.lifecycle,
            requested_shutdown_stages=[],
        ),
    )
    source_recorder = RunBundleRecorder(tmp_path / "runs", source_manifest)
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    _finalize(source_recorder)
    destination = RunBundleRecorder(
        tmp_path / "runs",
        _manifest_with_binding(
            TaskSemantic.REUSE_IF_VALID,
            source,
            source_content,
        ),
    )
    destination.record_event(EventType.RUN_STARTED, {})
    committed = destination.record_event(
        EventType.TURN_COMMITTED,
        {"content": "reuse request"},
        actor_id="haiku",
        operation_id="operation-haiku",
    )

    reused = fulfill_reuse_artifact_request(
        destination,
        logical_reference="prior-primary-deliverable",
        source_artifact_id=source.artifact_id,
        source_sha256=source.sha256,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
        producing_event_index=committed.event_index,
        operation_id="operation-haiku",
        actor_id="haiku",
    )

    assert reused is not None
    assert reused.disposition is ArtifactDisposition.REUSED
    assert reused.producing_event_indices == [committed.event_index]
    assert reused.producing_model_operation_id == "operation-haiku"
    captured_event = _events(destination)[-1]
    assert captured_event.actor_id == "haiku"
    assert captured_event.operation_id == "operation-haiku"
    destination.close()


def test_agent_reuse_request_rejects_identity_mismatch_without_reading_other_source(
    tmp_path,
):
    """An unbound artifact UUID must record invalid-source evidence and copy nothing."""
    source_recorder = RunBundleRecorder(tmp_path / "runs", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "runs",
        _manifest_with_binding(
            TaskSemantic.REUSE_IF_VALID,
            source,
            source_content,
        ),
    )
    destination.record_event(EventType.RUN_STARTED, {})
    committed = destination.record_event(
        EventType.TURN_COMMITTED,
        {"content": "invalid reuse request"},
        actor_id="haiku",
        operation_id="operation-haiku",
    )

    reused = fulfill_reuse_artifact_request(
        destination,
        logical_reference="prior-primary-deliverable",
        source_artifact_id="99999999-9999-4999-8999-999999999999",
        source_sha256=source.sha256,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
        producing_event_index=committed.event_index,
        operation_id="operation-haiku",
        actor_id="haiku",
    )

    assert reused is None
    assert list(destination.artifacts_path.iterdir()) == []
    failure = _events(destination)[-1]
    assert failure.payload["failure_kind"] == "invalid_source"
    assert failure.actor_id == "haiku"
    assert failure.operation_id == "operation-haiku"
    source_recorder.close()
    destination.close()


def test_agent_reuse_request_rejects_a_bound_but_unfinalized_source(tmp_path):
    """A later run must not reuse bytes while its declared predecessor is active."""
    source_recorder = RunBundleRecorder(tmp_path / "runs", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "runs",
        _manifest_with_binding(
            TaskSemantic.REUSE_IF_VALID,
            source,
            source_content,
        ),
    )
    destination.record_event(EventType.RUN_STARTED, {})
    committed = destination.record_event(
        EventType.TURN_COMMITTED,
        {"content": "reuse request"},
        actor_id="haiku",
        operation_id="operation-haiku",
    )

    reused = fulfill_reuse_artifact_request(
        destination,
        logical_reference="prior-primary-deliverable",
        source_artifact_id=source.artifact_id,
        source_sha256=source.sha256,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
        producing_event_index=committed.event_index,
        operation_id="operation-haiku",
        actor_id="haiku",
    )

    assert reused is None
    assert list(destination.artifacts_path.iterdir()) == []
    assert _events(destination)[-1].payload["failure_kind"] == "invalid_source"
    source_recorder.close()
    destination.close()


def test_verified_reuse_accepts_a_logical_slot_with_matching_source_binding(
    tmp_path,
):
    """Reuse should authorize the immutable source bound to a logical task slot."""
    source_recorder = RunBundleRecorder(tmp_path / "source", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "destination",
        _manifest_with_binding(
            TaskSemantic.REUSE_IF_VALID,
            source,
            source_content,
        ),
    )

    reused = reuse_artifact(
        destination,
        source_bundle=source_recorder.bundle_path,
        source=source,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
    )

    assert reused.sha256 == source.sha256
    assert reused.disposition is ArtifactDisposition.REUSED
    assert reused.lineage[0].source_artifact_id == source.artifact_id
    source_recorder.close()
    destination.close()


def test_reuse_rejects_tampered_source_without_copying_it(tmp_path):
    """Source verification failure must remain explicit and leave no artifact file."""
    source_recorder = RunBundleRecorder(tmp_path / "source", _manifest())
    source = _capture(
        source_recorder,
        '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
    )
    assert source is not None
    source_identity = ArtifactSource(source.run_id, source.artifact_id, source.sha256)
    source_content = (
        source_recorder.bundle_path / source.relative_path
    ).read_text(encoding="utf-8")
    destination = RunBundleRecorder(
        tmp_path / "destination",
        _manifest(
            TaskSemantic.REUSE_IF_VALID,
            sources=((source_identity, source_content),),
        ),
    )
    (source_recorder.bundle_path / source.relative_path).write_text(
        '{"valid":false}\n', encoding="utf-8"
    )

    with pytest.raises(ArtifactSubmissionError, match="do not match"):
        reuse_artifact(
            destination,
            source_bundle=source_recorder.bundle_path,
            source=source,
            role=ArtifactRole.PRIMARY_DELIVERABLE,
        )

    assert list(destination.artifacts_path.iterdir()) == []
    assert _events(destination)[-1].payload["failure_kind"] == "invalid_source"
    source_recorder.close()
    destination.close()


def test_malformed_and_missing_submissions_are_distinct_events(tmp_path):
    """Invalid syntax and total absence should not collapse into one state."""
    recorder = RunBundleRecorder(tmp_path, _manifest())

    malformed = _capture(
        recorder,
        "[ARTIFACT_SUBMISSION]\nnot-json\n[/ARTIFACT_SUBMISSION]",
    )
    record_missing_artifact(
        recorder,
        role=ArtifactRole.PRIMARY_DELIVERABLE,
    )

    assert malformed is None
    failures = [
        event.payload["failure_kind"]
        for event in _events(recorder)
        if event.event_type is EventType.ARTIFACT_CAPTURE_FAILED
    ]
    assert failures == ["malformed_submission", "missing_submission"]
    recorder.close()


def test_artifact_write_failure_is_explicit_and_permanently_stops_recorder(
    tmp_path, monkeypatch
):
    """No event or later work may proceed after durable artifact publication fails."""
    recorder = RunBundleRecorder(tmp_path, _manifest())

    def fail_write(_path, _content):
        raise RecorderWriteError("simulated artifact disk failure")

    monkeypatch.setattr("experiment.recorder._exclusive_write_bytes", fail_write)

    with pytest.raises(RecorderWriteError, match="artifact disk failure"):
        _capture(
            recorder,
            "[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]",
        )

    assert recorder.failed is True
    assert _events(recorder)[-1].payload["failure_kind"] == "write_failure"
    with pytest.raises(RecorderStateError, match="failed"):
        recorder.record_event(EventType.RUN_STARTED, {})


def test_artifact_reference_requires_durable_uuid_identities():
    """Human-readable paths must not masquerade as lineage identities."""
    with pytest.raises(ArtifactSubmissionError, match="artifact://"):
        artifact_source_from_reference("prior/spec.json", "a" * 64)
