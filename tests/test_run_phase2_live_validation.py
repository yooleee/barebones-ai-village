"""Tests for the bounded Phase 2 live-validation protocol."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_phase2_live_validation import (
    PROJECT_ROOT,
    POEM_PROMPT,
    SMOKE_PROMPT,
    ValidationStop,
    _configure_run,
    _validate_memory_boundary,
    build_run_specs,
    hash_tree,
)
from village.config import load_config


def test_protocol_has_exact_prompts_order_and_run_count():
    """The paid plan should match the approved 3 + 3 + 9 protocol."""
    specs = build_run_specs()

    assert len(specs) == 15
    assert [spec.stage for spec in specs[:3]] == ["smoke"] * 3
    assert [spec.prompt for spec in specs[:3]] == [SMOKE_PROMPT] * 3
    assert [spec.stage for spec in specs[3:6]] == ["independent_poem"] * 3
    assert [spec.prompt for spec in specs[3:]] == [POEM_PROMPT] * 12
    assert [spec.expected_prior_count for spec in specs[6:]] == [
        0,
        1,
        2,
        0,
        1,
        2,
        0,
        1,
        2,
    ]


def test_protocol_isolates_independent_runs_and_shares_only_within_sequence():
    """Memory paths should prevent contamination across replications."""
    specs = build_run_specs()

    independent_groups = [spec.memory_group for spec in specs[:6]]
    assert len(independent_groups) == len(set(independent_groups))
    for offset, sequence in zip((6, 9, 12), ("A", "B", "C"), strict=True):
        groups = {spec.memory_group for spec in specs[offset : offset + 3]}
        assert groups == {f"cumulative_poem/sequence_{sequence}"}


def test_memory_boundary_preserves_absent_and_partial_shared_memory():
    """Personal counts are exact while shared counts may lag validly."""
    counts = {
        "personal": {"haiku": 2, "gpt4o_mini": 2, "gemini_flash": 2},
        "shared": 1,
    }

    _validate_memory_boundary(counts, 2, boundary="test")

    counts["personal"]["haiku"] = 1
    with pytest.raises(ValidationStop, match="Unexpected personal memory"):
        _validate_memory_boundary(counts, 2, boundary="test")


def test_hash_tree_detects_file_content_without_using_absolute_paths(tmp_path):
    """Protected-state hashes should be stable and safe to store in metadata."""
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "memory.json").write_text(
        json.dumps({"session_count": 1}), encoding="utf-8"
    )

    first = hash_tree(tmp_path)
    (nested / "memory.json").write_text(
        json.dumps({"session_count": 2}), encoding="utf-8"
    )
    second = hash_tree(tmp_path)

    assert set(first) == {"nested/memory.json"}
    assert first != second


def test_run_bundles_stay_outside_legacy_log_tree(tmp_path):
    """Phase 2 events should not be mistaken for historical session JSONL."""
    config = load_config(PROJECT_ROOT / "tests/fixtures/pre_luna_config.yaml")
    spec = build_run_specs()[0]
    output_root = tmp_path / "study-one"

    _configure_run(
        config,
        spec,
        output_root=output_root,
        experiment_id="test-study",
    )

    assert Path(config.experiment.run_root) == (
        PROJECT_ROOT / "data" / "runs" / "validation" / "study-one"
    )


@pytest.fixture
def accounting_harness(tmp_path, monkeypatch):
    """Isolate the real orchestration/accounting path from credentials and providers."""
    from types import SimpleNamespace
    from scripts import run_phase2_live_validation as runner

    config = load_config(PROJECT_ROOT / "tests/fixtures/pre_luna_config.yaml")
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(runner, "load_config", lambda path: config)
    monkeypatch.setattr(runner, "load_dotenv", lambda path: None)
    for name in runner.REQUIRED_API_KEYS:
        monkeypatch.setenv(name, "offline-test-placeholder")
    monkeypatch.setattr(runner, "build_agents", lambda *args, **kwargs: [])
    # Recorder integrity has its own tests. This fixture isolates post-call failures
    # while preserving the manifest identities consumed by the study harness.
    monkeypatch.setattr(runner, "RunBundleRecorder", lambda root, manifest: SimpleNamespace(
        manifest=manifest, bundle_path=Path(root) / manifest.run_id,
    ))
    return runner


@pytest.mark.parametrize("failure", ["agent_failure", "runtime_error", "memory_boundary", "invalid_bundle", "metadata_write", "interrupt", "protected_memory", "provider_consensus", "provider_budget_exhausted"])
def test_stopped_attempt_keeps_usage_and_prevents_successor(accounting_harness, tmp_path, monkeypatch, failure):
    from types import SimpleNamespace
    from experiment.inspection import InspectionStatus
    from village.chat_room import TerminationReason

    runner = accounting_harness
    calls = []
    memory_loads = []

    def load_memories(names, **kwargs):
        memory_loads.append(True)
        count = 0 if len(memory_loads) == 1 or failure == "memory_boundary" else 1
        return {"personal": {name: {"session_count": count} for name in names}, "shared": None}

    monkeypatch.setattr(runner.memory_module, "load_all", load_memories)

    class Room:
        def __init__(self, **kwargs):
            self.cost = kwargs["cost_controller"]

        def run(self, prompt):
            calls.append(prompt)
            # A paid operation can finish before a later runtime/inspection failure.
            self.cost.record("haiku", 100, 20)
            if failure in {"provider_consensus", "provider_budget_exhausted"}:
                # Consensus must not hide another agent permanently losing eligibility.
                self.cost.silence("gemini_flash")
            if failure == "runtime_error":
                raise RuntimeError("failure after recorded usage")
            if failure == "interrupt":
                raise KeyboardInterrupt()
            if failure == "protected_memory":
                memory = tmp_path / "data" / "memory"
                memory.mkdir(parents=True)
                (memory / "unexpected.json").write_text("{}")
            log_dir = runner.chat_room_module.LOGS_BASE_DIR / "smoke_run_1"
            log_dir.mkdir(parents=True)
            (log_dir / "session_synthetic.jsonl").write_text("{}\n")
            return SimpleNamespace(
                termination_reason=(
                    TerminationReason.BUDGET_EXHAUSTED if failure == "provider_budget_exhausted"
                    else TerminationReason.CONSENSUS if failure in {"metadata_write", "provider_consensus"}
                    else TerminationReason.AGENT_FAILURES
                ),
                completed_rounds=1,
            )

    monkeypatch.setattr(runner, "ChatRoom", Room)
    valid = failure != "invalid_bundle"
    monkeypatch.setattr(runner, "inspect_run_bundle", lambda path: SimpleNamespace(
        valid=valid, status=InspectionStatus.VALID if valid else InspectionStatus.INVALID,
        to_dict=lambda: {"status": "valid" if valid else "invalid"},
    ))
    original_write = runner._write_json

    def write(path, payload):
        if failure == "metadata_write" and path.parent.name == "run_metadata":
            raise OSError("metadata publication failed")
        original_write(path, payload)

    monkeypatch.setattr(runner, "_write_json", write)
    output = tmp_path / "study"
    exit_code = runner.run_validation(output, 1.25)
    study = json.loads((output / "study_manifest.json").read_text())
    assert exit_code == (130 if failure == "interrupt" else 2)
    assert len(calls) == 1
    assert study["status"] == ("interrupted" if failure == "interrupt" else "stopped")
    assert study["total_estimated_cost_usd"] == pytest.approx(0.0002)
    assert study["usage_accounting_complete"] is True
    (attempt,) = study["run_attempts"]
    assert attempt["usage"]["total_input_tokens"] == 100
    assert attempt["usage"]["total_output_tokens"] == 20
    if failure == "metadata_write":
        assert attempt["metadata_path"] is None
        assert study["run_records"] == []
        assert attempt["validation_status"] == "completed"
    else:
        assert attempt["validation_status"] == "stopped"
        assert len(study["run_records"]) == 1
        record = json.loads((output / study["run_records"][0]).read_text())
        assert record["usage"] == attempt["usage"]
    expected_inspection = {"agent_failure": "valid", "invalid_bundle": "invalid", "metadata_write": "valid", "provider_consensus": "valid", "provider_budget_exhausted": "valid"}.get(failure, "not_checked")
    assert attempt["inspection_status"] == expected_inspection
    if failure in {"provider_consensus", "provider_budget_exhausted"}:
        assert "provider failed permanently" in study["stop_reason"]
        assert attempt["usage"]["per_agent"]["gemini_flash"]["silence_reason"] == "provider_error"


def test_successful_attempt_is_counted_once_before_next_cost_gate(accounting_harness, tmp_path, monkeypatch):
    runner = accounting_harness
    calls = []

    def run_one(spec, *, attempt_record, **kwargs):
        calls.append(spec.label)
        attempt_record.update(
            validation_status="completed", inspection_status="valid",
            usage={"estimated_cost_usd": 0.2}, completed_rounds=1,
        )
        return attempt_record

    monkeypatch.setattr(runner, "_run_one", run_one)
    output = tmp_path / "study"
    assert runner.run_validation(output, 0.1) == 2
    study = json.loads((output / "study_manifest.json").read_text())
    assert calls == ["smoke_run_1"]
    assert study["total_estimated_cost_usd"] == 0.2
    assert len(study["run_records"]) == len(study["run_attempts"]) == 1
    assert "stop threshold" in study["stop_reason"]


def test_unavailable_attempt_usage_is_not_reported_as_known_zero(accounting_harness, tmp_path, monkeypatch):
    runner = accounting_harness

    def unavailable(*args, **kwargs):
        raise RuntimeError("stopped before accounting was available")

    monkeypatch.setattr(runner, "_run_one", unavailable)
    output = tmp_path / "study"
    assert runner.run_validation(output, 1.25) == 2
    study = json.loads((output / "study_manifest.json").read_text())
    assert study["usage_accounting_complete"] is False
    assert study["run_attempts"][0]["usage"] is None
    assert study["run_attempts"][0]["inspection_status"] == "not_checked"


def test_execution_time_guard_stop_retains_completed_call_cost(accounting_harness, tmp_path, monkeypatch):
    runner = accounting_harness

    def guarded_run(spec, *, attempt_record, **kwargs):
        attempt_record.update(validation_status="completed", inspection_status="valid",
                              usage={"estimated_cost_usd": 0.2})
        raise ValidationStop("Approved source state changed after session")

    monkeypatch.setattr(runner, "_run_one", guarded_run)
    output = tmp_path / "study"
    assert runner.run_validation(output, 1.25) == 2
    study = json.loads((output / "study_manifest.json").read_text())
    assert study["total_estimated_cost_usd"] == 0.2
    assert len(study["run_attempts"]) == 1
    assert study["run_attempts"][0]["validation_status"] == "stopped"
    assert "source state changed" in study["stop_reason"]
