"""Strict memory evidence contracts against real temporary recorders and policy operations."""

from dataclasses import replace
from hashlib import sha256
import json
from uuid import uuid4

import pytest

from experiment.inspection import inspect_run_bundle
from experiment.recorder import RecorderError, RunBundleRecorder
from experiment.schema import EventRecord, EventType, SchemaValidationError
from tests.test_experiment_recorder import _running_manifest
from village.memory import StructuredMemoryContext, observed_retrieval


def strict_recorder(tmp_path):
    """Create a real strict recorder from the explicitly historical test manifest."""
    old = _running_manifest()
    manifest = replace(old, schema_version="1.7.0", memory=replace(old.memory, evidence_version="1.0"))
    return RunBundleRecorder(tmp_path / "runs", manifest)


def events(recorder):
    """Read durable event bytes rather than trusting an in-memory observer."""
    return [json.loads(line) for line in recorder.events_path.read_text().splitlines()]


def test_all_policy_operations_emit_paired_evidence_only_when_requested(tmp_path):
    # Exercise all six conceptual operations against real local files without providers.
    recorder = strict_recorder(tmp_path)
    root = tmp_path / "memory"
    assert StructuredMemoryContext.reset(memory_root=root, recorder=recorder).status == "created"
    policy = StructuredMemoryContext.load(["haiku"], window=3, memory_root=root, recorder=recorder)
    contribution = observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    assert contribution.operation_id
    policy.write(scope="personal", owner_id="haiku", entries=[{"summary": "remember"}],
                 session_count=1, authorize=lambda _: True, account=lambda _: None, recorder=recorder)
    assert StructuredMemoryContext.inspect(["haiku"], memory_root=root, recorder=recorder)[0].status == "structured"
    assert policy.consolidate(recorder=recorder).status == "unsupported"
    recorded = events(recorder)
    assert len(recorded) == 14  # Two source loads, plus the other five operations.
    assert {event["payload"]["operation_type"] for event in recorded} == {"load", "write", "retrieve", "inspect", "reset", "consolidate"}
    for start, finish in zip(recorded[::2], recorded[1::2]):
        assert start["operation_id"] == finish["operation_id"]
        assert start["payload"]["phase"] == "started"
        assert finish["payload"]["phase"] == "finished"
    recorder.close()
    assert not [issue for issue in inspect_run_bundle(recorder.bundle_path).issues if issue.severity.value == "error"]


@pytest.mark.parametrize("mutation", ["version", "operation_id", "hash", "bytes", "selection"])
def test_retrieval_terminal_rejects_inconsistent_evidence(tmp_path, mutation):
    # Individually well-formed JSON is insufficient when its experimental fields disagree.
    recorder = strict_recorder(tmp_path)
    policy = StructuredMemoryContext(["haiku"], {"personal": {}}, window=3, memory_root=tmp_path)
    observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    data = events(recorder)[-1]
    if mutation == "version":
        del data["payload"]["payload_version"]
    elif mutation == "operation_id":
        data["operation_id"] = None
    elif mutation == "hash":
        data["payload"]["contribution_sha256"] = "0" * 64
    elif mutation == "bytes":
        data["payload"]["rendered_bytes"] += 1
    else:
        data["payload"]["selection"] = "content"
    with pytest.raises(SchemaValidationError):
        EventRecord.from_dict(data)
    recorder.close()


@pytest.mark.parametrize("mutation, code", [
    ("remove_terminal", "open_memory_operation"),
    ("duplicate_terminal", "duplicate_memory_operation_phase"),
    ("orphan", "orphan_memory_operation_terminal"),
    ("actor", "memory_operation_identity_mismatch"),
    ("downgrade", "memory_evidence_downgrade"),
])
def test_inspection_detects_lifecycle_corruption(tmp_path, mutation, code):
    # Mutate only synthetic evidence, preserving the repository's historical bundles.
    recorder = strict_recorder(tmp_path)
    policy = StructuredMemoryContext(["haiku"], {"personal": {}}, window=3, memory_root=tmp_path)
    observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    data = events(recorder)
    recorder.close()
    if mutation == "remove_terminal":
        data.pop()
    elif mutation == "duplicate_terminal":
        data.append(json.loads(json.dumps(data[-1])))
    elif mutation == "orphan":
        data.pop(0)
    elif mutation == "actor":
        data[-1]["actor_id"] = "other"
    else:
        data[-1]["schema_version"] = "1.6.0"
        del data[-1]["payload"]["payload_version"]
    for index, event in enumerate(data, 1):
        event["event_index"] = index
    recorder.events_path.write_text("".join(json.dumps(event) + "\n" for event in data))
    assert code in {issue.code for issue in inspect_run_bundle(recorder.bundle_path).issues}


def test_failed_start_record_prevents_memory_write(tmp_path, monkeypatch):
    # Failing the evidence sink must stop before directory creation or persistence.
    recorder = strict_recorder(tmp_path)
    root = tmp_path / "memory"
    policy = StructuredMemoryContext(["haiku"], {"personal": {}}, window=3, memory_root=root)

    def fail_sync(_descriptor):
        raise OSError("simulated event synchronization failure")

    monkeypatch.setattr("os.fsync", fail_sync)
    with pytest.raises(RecorderError):
        policy.write(scope="personal", owner_id="haiku", entries=[{"summary": "new"}],
                     session_count=1, authorize=lambda _: True, account=lambda _: None, recorder=recorder)
    assert recorder.failed and not root.exists()


def test_invalid_evidence_stops_recorder_before_following_operation(tmp_path):
    # Schema errors must block later recording just as filesystem errors do.
    recorder = strict_recorder(tmp_path)
    with pytest.raises(RecorderError):
        recorder.record_event(EventType.MEMORY_OPERATION, {"operation_type": "write"})
    assert recorder.failed
    with pytest.raises(RecorderError):
        recorder.record_event(EventType.RUN_STARTED, {})
    assert recorder.events_path.read_bytes() == b""


def test_provider_reference_must_exist_before_recording_call(tmp_path):
    # A forged retrieval ID must fail before any adapter can call the provider.
    recorder = strict_recorder(tmp_path)
    text = "No prior sessions."
    payload = {"purpose": "conversation", "system_prompt": text,
               "memory_item_references": [], "memory_rendered_bytes": len(text),
               "memory_application": {"mode": "retrieved", "operation_id": str(uuid4()),
                                      "text": text, "sha256": sha256(text.encode()).hexdigest()}}
    with pytest.raises(RecorderError):
        recorder.record_event(EventType.MODEL_OPERATION_STARTED, payload, actor_id="haiku", operation_id="model-1")
    assert recorder.failed


@pytest.mark.parametrize("legacy_save", [False, True])
def test_failed_load_start_preserves_root_and_legacy_bytes(tmp_path, monkeypatch, legacy_save):
    # Even compatibility migration must wait for a durable source-load start.
    from village.memory import save_personal
    recorder = strict_recorder(tmp_path)
    root = tmp_path / "memory"
    raw = b'{"summary":"old reflection","session_count":1}'
    if legacy_save:
        root.mkdir()
        (root / "haiku.json").write_bytes(raw)

    def fail_sync(_descriptor):
        raise OSError("simulated synchronization failure")

    monkeypatch.setattr("os.fsync", fail_sync)
    with pytest.raises(RecorderError):
        if legacy_save:
            save_personal("haiku", {"summary": "new"}, 2, memory_root=root, recorder=recorder)
        else:
            StructuredMemoryContext.load(["haiku"], window=3, memory_root=root, recorder=recorder)
    if legacy_save:
        assert (root / "haiku.json").read_bytes() == raw
    else:
        assert not root.exists()


@pytest.mark.parametrize("mutation", ["positive_rejected_growth", "rejected_accounting", "missing_proposal", "incomplete_inspection", "invalid_reference_scope", "lifecycle_content", "persisted_growth", "parentless_followup"])
def test_strict_evidence_rejects_unsubstantiated_claims(tmp_path, mutation):
    # Start from real evidence, then test claims that would distort a memory comparison.
    recorder = strict_recorder(tmp_path)
    root = tmp_path / "memory"
    policy = StructuredMemoryContext(["haiku"], {"personal": {}}, window=3, memory_root=root)
    policy.write(scope="personal", owner_id="haiku", entries=[{"summary": "kept"}],
                 session_count=1, authorize=lambda _: True, account=lambda _: None, recorder=recorder)
    persisted = events(recorder)[-1]
    policy.write(scope="personal", owner_id="haiku", entries=[{"summary": "rejected"}],
                 session_count=2, authorize=lambda _: False, account=lambda _: None, recorder=recorder)
    rejected = events(recorder)[-1]
    StructuredMemoryContext.inspect(["haiku"], memory_root=root, recorder=recorder)
    inspection = events(recorder)[-1]
    observed_retrieval(lambda: policy.retrieve("haiku"), "haiku", recorder)
    retrieval = events(recorder)[-1]
    recorder.close()
    data = rejected
    if mutation == "positive_rejected_growth":
        data["payload"]["growth_bytes"] = 500
    elif mutation == "rejected_accounting":
        data["payload"]["accounting_status"] = "completed"
    elif mutation == "missing_proposal":
        del data["payload"]["proposed_growth_bytes"]
    elif mutation == "incomplete_inspection":
        data = inspection
        data["payload"]["sources"] = [{"status": "structured"}]
    elif mutation == "invalid_reference_scope":
        data = retrieval
        data["payload"]["records_read"][0]["scope"] = "invented"
    elif mutation == "persisted_growth":
        data = persisted
        data["payload"]["growth_bytes"] += 1
    else:
        data = retrieval
        text = "No prior sessions." if mutation == "parentless_followup" else "arbitrary leaked memory"
        data["event_type"] = "model_operation_started"
        data["payload"] = {"purpose": "tool_followup" if mutation == "parentless_followup" else "personal_summary", "system_prompt": text,
            "memory_item_references": [], "memory_rendered_bytes": len(text),
            "memory_application": {"mode": "lifecycle_skip", "operation_id": None,
                "text": text, "sha256": sha256(text.encode()).hexdigest()}}
    with pytest.raises(SchemaValidationError):
        EventRecord.from_dict(data)


@pytest.mark.parametrize("provider, name", [("claude", "haiku"), ("openai", "gpt4o_mini"), ("gemini", "gemini_flash")])
def test_provider_and_tool_followup_apply_same_recorded_retrieval(tmp_path, monkeypatch, provider, name):
    # Real adapters and tool orchestration run against SDK boundaries. No provider/network calls occur.
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock
    from tests.test_agent import _make_agent_config
    from village.agent import ClaudeAgent, OpenAIAgent, GeminiAgent
    client = MagicMock()
    monkeypatch.setenv("GOOGLE_API_KEY", "synthetic-key")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    answer = "[MESSAGE] The garden decision remains recorded."
    if provider == "claude":
        monkeypatch.setattr("village.agent.anthropic.Anthropic", lambda **_: client)
        first = NS(stop_reason="tool_use", content=[NS(type="tool_use", id="tool-1", name="web_search", input={"query": "garden"})], usage=NS(input_tokens=10, output_tokens=3))
        final = NS(stop_reason="end_turn", content=[NS(type="text", text=answer)], usage=NS(input_tokens=12, output_tokens=5))
        call = client.messages.create
        agent_type = ClaudeAgent
    elif provider == "openai":
        monkeypatch.setattr("village.agent.openai.OpenAI", lambda **_: client)
        first = NS(choices=[NS(finish_reason="tool_calls", message=NS(content=None, tool_calls=[NS(id="tool-1", function=NS(name="web_search", arguments='{"query":"garden"}'))]))], usage=NS(prompt_tokens=10, completion_tokens=3))
        final = NS(choices=[NS(finish_reason="stop", message=NS(content=answer, tool_calls=None))], usage=NS(prompt_tokens=12, completion_tokens=5))
        call = client.chat.completions.create
        agent_type = OpenAIAgent
    else:
        monkeypatch.setattr("village.agent.genai.Client", lambda **_: client)
        first = NS(candidates=[NS(content=NS(parts=[NS(text=None, function_call=NS(name="web_search", args={"query": "garden"}))]))], text=None, usage_metadata=NS(prompt_token_count=10, candidates_token_count=3))
        final = NS(text=answer, usage_metadata=NS(prompt_token_count=12, candidates_token_count=5))
        call = client.models.generate_content
        agent_type = GeminiAgent
    call.side_effect = [first, final]
    recorder = strict_recorder(tmp_path)
    policy = StructuredMemoryContext([name], {"personal": {name: {"reflections": [{"summary": "Use rain barrels."}]}}}, window=3, memory_root=tmp_path / "memory")
    contribution = observed_retrieval(lambda: policy.retrieve(name), name, recorder)
    agent = agent_type(_make_agent_config(name), thinking_enabled=False, web_search_enabled=True, recorder=recorder, cost_estimator=lambda *_: 0.0, usage_recorder=lambda *_: None)
    result = agent.generate(history=[], goal="Plan a garden.", memory_contribution=contribution)
    assert "garden decision" in result.message
    assert call.call_count == 2
    recorded = events(recorder)
    starts = [event for event in recorded if event["event_type"] == "model_operation_started"]
    assert [event["payload"]["purpose"] for event in starts] == ["conversation", "tool_followup"]
    assert starts[0]["payload"]["memory_application"] == starts[1]["payload"]["memory_application"]
    for event, sdk_call in zip(starts, call.call_args_list):
        payload = event["payload"]
        assert payload["memory_application"]["operation_id"] == contribution.operation_id
        assert payload["memory_item_references"] == contribution.references
        if provider == "claude":
            actual_prompt = sdk_call.kwargs["system"]
        elif provider == "openai":
            actual_prompt = sdk_call.kwargs["messages"][0]["content"]
        else:
            actual_prompt = sdk_call.kwargs["config"].system_instruction
        assert payload["system_prompt"] == actual_prompt
        assert "Use rain barrels." in actual_prompt
    recorder.close()
    assert not [issue for issue in inspect_run_bundle(recorder.bundle_path).issues if issue.severity.value == "error"]
    # Offline inspection must also reject a forged parent in externally edited evidence.
    starts[1]["payload"]["parent_operation_id"] = "missing-parent"
    recorder.events_path.write_text("".join(json.dumps(event) + "\n" for event in recorded))
    assert "memory_followup_mismatch" in {issue.code for issue in inspect_run_bundle(recorder.bundle_path).issues}


def test_operator_evidence_requires_external_versioned_sink(tmp_path):
    # An explicit recorder must not silently turn into an unrecorded control call.
    from village.memory import MemoryContextError
    root = tmp_path / "memory"
    old = RunBundleRecorder(tmp_path / "old-runs", _running_manifest())
    with pytest.raises(MemoryContextError):
        StructuredMemoryContext.reset(memory_root=root, recorder=old)
    assert not root.exists()
    old.close()
    recorder = strict_recorder(tmp_path)
    with pytest.raises(MemoryContextError):
        StructuredMemoryContext.inspect(["haiku"], memory_root=tmp_path, recorder=recorder)
    assert events(recorder) == []
    recorder.close()


@pytest.mark.parametrize("nested", ['{"x":NaN}', '{"x":1,"x":2}'])
def test_invalid_nested_inspection_json_permanently_stops_recorder(tmp_path, nested):
    # Nested serialized state is untrusted too. Invalid JSON must not escape fail-closed handling.
    recorder = strict_recorder(tmp_path)
    operation_id = str(uuid4())
    common = {"payload_version": "1.0", "operation_type": "inspect", "scope": "root",
              "purpose": "operator_request", "memory_policy": {"name": recorder.manifest.memory.policy_name, "version": recorder.manifest.memory.policy_version}}
    recorder.record_event(EventType.MEMORY_OPERATION, {**common, "phase": "started"}, operation_id=operation_id)
    source = {"scope": "shared", "owner_id": None, "path": "memory/shared.json", "status": "empty",
              "bytes_sha256": "0" * 64, "state_sha256": sha256(b'{"x":2}').hexdigest(), "state_json": nested, "references_json": "[]"}
    with pytest.raises(RecorderError):
        recorder.record_event(EventType.MEMORY_OPERATION, {**common, "phase": "finished", "status": "completed", "related_model_operation_ids": [], "sources": [source]}, operation_id=operation_id)
    assert recorder.failed
    assert len(events(recorder)) == 1
