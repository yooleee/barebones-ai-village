"""Standalone no-persistence operation and evidence contracts."""

from dataclasses import replace
import json

import pytest

from experiment.recorder import RunBundleRecorder
from experiment.schema import RunManifest, SchemaValidationError
from tests.test_experiment_recorder import _running_manifest
from village import memory


def no_persistence_manifest():
    """Declare the new evidence contract without switching the runtime writer."""
    old = _running_manifest()
    return replace(old, schema_version="1.8.0", memory=replace(
        old.memory, policy_name="no-persistence", policy_version="1.0",
        requested_sources=[], evidence_version="1.1",
    ))


def test_new_memory_evidence_version_is_explicit_and_round_trips():
    # New outcomes must not be silently accepted under an older evidence contract.
    manifest = no_persistence_manifest()
    assert RunManifest.from_json(manifest.to_json()) == manifest
    with pytest.raises(SchemaValidationError):
        replace(manifest, schema_version="1.7.0")
    assert memory.resolve_memory_policy("no-persistence", "1.0") is memory.NoPersistenceMemoryContext


def test_operations_ignore_inherited_files_and_decline_retention(tmp_path, monkeypatch):
    # Existing invalid memory must be irrelevant, not parsed, migrated, or mistaken for missing.
    root = tmp_path / "memory"
    root.mkdir()
    path = root / "haiku.json"
    raw = b'not valid memory'
    path.write_bytes(raw)
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())

    def forbidden_read(*_args, **_kwargs):
        raise AssertionError("No-persistence operation read a file")

    with monkeypatch.context() as guarded:
        guarded.setattr(type(path), "read_bytes", forbidden_read)
        guarded.setattr(type(path), "read_text", forbidden_read)
        policy = memory.NoPersistenceMemoryContext.load(["haiku", "mini"], window=3, memory_root=root, recorder=recorder)
        assert policy.requested_sources(["haiku"], memory_root=root) == []
        contribution = memory.observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
        assert contribution.text == "No prior sessions."
        assert contribution.references == [] and contribution.memory_bytes == 0
        assert contribution.rendered_bytes == 18
        result = policy.write(scope="personal", owner_id="haiku", entries=[{"summary": "discard"}],
            session_count=1, authorize=forbidden_read, account=forbidden_read, recorder=recorder)
        assert (result.outcome, result.persistence, result.growth_bytes) == ("policy_declined", "unchanged", 0)
        inspection = policy.inspect(["haiku"], memory_root=root, recorder=recorder)
        assert inspection.status == "retention_disabled" and inspection.sources == ()
        assert policy.consolidate(recorder=recorder).status == "unsupported"
    assert path.read_bytes() == raw
    assert policy.reset(memory_root=root, recorder=recorder).status == "rejected"
    recorder.close()
    events = [json.loads(line) for line in recorder.events_path.read_text().splitlines()]
    assert len(events) == 12
    assert all(event["payload"]["payload_version"] == "1.1" for event in events)
    from experiment.inspection import inspect_run_bundle
    assert not [issue for issue in inspect_run_bundle(recorder.bundle_path).issues if issue.severity.value == "error"]


@pytest.mark.parametrize("operation", ["load", "retrieve", "write", "inspect", "reset", "consolidate"])
def test_failed_start_stops_standalone_operations(tmp_path, monkeypatch, operation):
    # Recording must precede even successful no-op outcomes and root initialization.
    from experiment.recorder import RecorderError
    root = tmp_path / "memory"
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3, memory_root=root)

    def fail_sync(_descriptor):
        raise OSError("simulated synchronization failure")

    monkeypatch.setattr("os.fsync", fail_sync)
    with pytest.raises(RecorderError):
        if operation == "load":
            policy.load(["haiku"], window=3, memory_root=root, recorder=recorder)
        elif operation == "retrieve":
            memory.observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
        elif operation == "write":
            policy.write(scope="shared", entries=[], session_count=1, authorize=lambda _: True,
                         account=lambda _: None, recorder=recorder)
        elif operation in {"inspect", "reset"}:
            kwargs = {"memory_root": root, "recorder": recorder}
            policy.inspect(["haiku"], **kwargs) if operation == "inspect" else policy.reset(**kwargs)
        else:
            policy.consolidate(recorder=recorder)
    assert recorder.failed and not root.exists()


@pytest.mark.parametrize("operation", ["load", "retrieve", "write"])
def test_invalid_recipient_configuration_records_failure_not_empty_success(tmp_path, operation):
    # Policy-disabled memory does not suppress invalid ownership or binding failures.
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3, memory_root=tmp_path / "memory")
    with pytest.raises(memory.MemoryContextError):
        if operation == "load":
            policy.load(["haiku", "haiku"], window=3, recorder=recorder)
        elif operation == "retrieve":
            memory.observed_retrieval(lambda: policy.retrieve("other"), "other", recorder)
        else:
            policy.write(scope="personal", owner_id="other", entries=[], session_count=1,
                         authorize=lambda _: True, account=lambda _: None, recorder=recorder)
    recorder.close()
    events = [json.loads(line) for line in recorder.events_path.read_text().splitlines()]
    assert len(events) == 2 and events[-1]["payload"]["status"] == "failed"
    assert events[0]["operation_id"] == events[1]["operation_id"]


@pytest.mark.parametrize("mutation", ["old_envelope", "old_payload", "other_policy", "growth", "proposal", "accounting", "state", "records", "budget_rejection"])
def test_declined_retention_rejects_contradictory_evidence(tmp_path, mutation):
    # A policy choice must never be relabeled as a write, a budget rejection, or inherited state.
    from experiment.schema import EventRecord
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3)
    policy.write(scope="shared", entries=[], session_count=1, authorize=lambda _: True,
                 account=lambda _: None, recorder=recorder)
    recorder.close()
    event = json.loads(recorder.events_path.read_text().splitlines()[-1])
    payload = event["payload"]
    if mutation == "old_envelope":
        event["schema_version"] = "1.7.0"
    elif mutation == "old_payload":
        payload["payload_version"] = "1.0"
    elif mutation == "other_policy":
        payload["memory_policy"]["name"] = "phase2a-structured"
    elif mutation == "growth":
        payload["growth_bytes"] = 1
    elif mutation == "proposal":
        payload["proposed_growth_bytes"] = 0
    elif mutation == "accounting":
        payload["accounting_status"] = "completed"
    elif mutation == "state":
        payload["state_hash_before"] = "0" * 64
    elif mutation == "records":
        payload["records_written"] = [{"content": "fabricated"}]
    else:
        payload["write_outcome"] = "budget_rejected"
    with pytest.raises(SchemaValidationError):
        EventRecord.from_dict(event)


def test_version_18_provider_linkage_and_offline_downgrade_check(tmp_path):
    # Adding a version cannot disable the recorder or inspector's linkage checks.
    from hashlib import sha256
    from experiment.recorder import RecorderError
    from experiment.schema import EventType
    from experiment.inspection import inspect_run_bundle
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3)
    contribution = memory.observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    payload = {"purpose": "conversation", "system_prompt": contribution.text,
               "memory_item_references": [], "memory_rendered_bytes": 18,
               "memory_application": {"mode": "retrieved", "operation_id": contribution.operation_id,
                    "text": contribution.text, "sha256": sha256(contribution.text.encode()).hexdigest()}}
    recorder.record_event(EventType.MODEL_OPERATION_STARTED, payload, actor_id="haiku", operation_id="call-1")
    with pytest.raises(RecorderError):
        recorder.record_event(EventType.MODEL_OPERATION_STARTED, payload, actor_id="other", operation_id="call-2")
    assert recorder.failed
    events = [json.loads(line) for line in recorder.events_path.read_text().splitlines()]
    events[-1]["schema_version"] = "1.7.0"
    recorder.events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
    assert "memory_evidence_downgrade" in {issue.code for issue in inspect_run_bundle(recorder.bundle_path).issues}


def test_fresh_reset_and_recording_independence(tmp_path):
    # Explicit root setup is safe, and recording adds evidence without changing selection or state.
    root = tmp_path / "memory"
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    assert memory.NoPersistenceMemoryContext.reset(memory_root=root, recorder=recorder).status == "created"
    assert memory.NoPersistenceMemoryContext.reset(memory_root=root).status == "already_empty"
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3, memory_root=root)
    observed = memory.observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    plain = policy.retrieve("haiku")
    assert replace(observed, operation_id=None) == plain
    assert list(root.iterdir()) == []
    with pytest.raises(memory.MemoryContextError):
        policy.check_session(["other"], window=3, memory_root=root)
    recorder.close()


@pytest.mark.parametrize("operation, field, value", [
    ("load", "load_outcome", "retention_disabled"),
    ("write", "write_outcome", "completed"),
    ("retrieve", "records_read", [{"content": "leaked"}]),
    ("retrieve", "contribution_text", "leaked memory"),
])
def test_failed_operations_cannot_claim_success_or_retained_content(tmp_path, operation, field, value):
    # Failure evidence must remain failure even when it is externally edited.
    from experiment.schema import EventRecord
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    policy = memory.NoPersistenceMemoryContext.load(["haiku"], window=3)
    with pytest.raises(memory.MemoryContextError):
        if operation == "load":
            policy.load(["haiku", "haiku"], window=3, recorder=recorder)
        elif operation == "write":
            policy.write(scope="personal", owner_id="other", entries=[], session_count=1,
                         authorize=lambda _: True, account=lambda _: None, recorder=recorder)
        else:
            memory.observed_retrieval(lambda: policy.retrieve("other"), "other", recorder)
    recorder.close()
    event = json.loads(recorder.events_path.read_text().splitlines()[-1])
    event["payload"][field] = value
    with pytest.raises(SchemaValidationError):
        EventRecord.from_dict(event)


def test_invalid_inspection_records_failure_without_failing_the_evidence_sink(tmp_path):
    # Invalid operator input is an operation failure, not an internally invalid event.
    recorder = RunBundleRecorder(tmp_path / "runs", no_persistence_manifest())
    with pytest.raises(memory.MemoryContextError):
        memory.NoPersistenceMemoryContext.inspect(["haiku"], memory_root=None, recorder=recorder)
    assert not recorder.failed
    recorder.close()
    events = [json.loads(line) for line in recorder.events_path.read_text().splitlines()]
    assert len(events) == 2
    assert events[-1]["payload"]["status"] == "failed"
    assert events[-1]["payload"]["sources"] == []


def test_old_evidence_keeps_original_metadata_validation(tmp_path):
    # Version 1.0 treated policy names as metadata. New policy meanings must not rewrite that reader.
    from experiment.schema import EventRecord
    from tests.test_memory_evidence import strict_recorder
    recorder = strict_recorder(tmp_path)
    policy = memory.StructuredMemoryContext(["haiku"], {"personal": {}}, window=3, memory_root=tmp_path / "memory")
    memory.observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    recorder.close()
    event = json.loads(recorder.events_path.read_text().splitlines()[-1])
    event["payload"]["memory_policy"]["name"] = "no-persistence"
    assert EventRecord.from_dict(event).schema_version == "1.7.0"
