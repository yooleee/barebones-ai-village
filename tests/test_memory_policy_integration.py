"""Configuration-based policy switching through the real cooperative runtime."""

import json

import pytest
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

from main import run_session
from village.config import load_config
from experiment.inspection import inspect_run_bundle


def runtime_config(tmp_path, policy):
    """Keep two different configured models and make local scripted sessions immediate."""
    config = load_config("tests/fixtures/pre_luna_config.yaml")
    config.agents.pop("gemini_flash")
    config.experiment.memory_policy_name = policy
    config.experiment.run_root = str(tmp_path / "runs")
    controls = config.cost_controls
    controls.max_turns_per_session = 1
    controls.inter_turn_delay_seconds = 0
    controls.user_input_enabled = False
    controls.thinking_enabled = False
    controls.web_search_enabled = False
    return config


def mock_provider_responses(monkeypatch, text):
    """Replace only external SDK clients, retaining actual adapters and room orchestration."""
    anthropic = MagicMock()
    anthropic.messages.create.return_value = NS(stop_reason="end_turn", content=[NS(type="text", text=text)], usage=NS(input_tokens=10, output_tokens=5))
    openai = MagicMock()
    openai.chat.completions.create.return_value = NS(choices=[NS(finish_reason="stop", message=NS(content=text, tool_calls=None))], usage=NS(prompt_tokens=10, completion_tokens=5))
    monkeypatch.setattr("village.agent.anthropic.Anthropic", lambda **_: anthropic)
    monkeypatch.setattr("village.agent.openai.OpenAI", lambda **_: openai)
    return anthropic, openai


def test_no_persistence_runtime_skips_shutdown_and_keeps_peer_history(tmp_path, monkeypatch):
    # Two actual model adapters cooperate in one session, without any persistence-generation calls.
    sdk_a, sdk_b = mock_provider_responses(monkeypatch, "[MESSAGE] Keep the garden accessible.\n[COMPLETE]")
    config = runtime_config(tmp_path, "no-persistence")
    root = tmp_path / "memory"
    result = run_session(config, "Plan a garden.", memory_root=root, log_root=tmp_path / "logs")
    assert sdk_a.messages.create.call_count == sdk_b.chat.completions.create.call_count == 1
    assert not root.exists()
    events = [json.loads(line) for line in (result.bundle_path / "events.jsonl").read_text().splitlines()]
    calls = [event for event in events if event["event_type"] == "model_operation_started"]
    assert [event["actor_id"] for event in calls] == ["haiku", "gpt4o_mini"]
    assert all(event["payload"]["purpose"] == "conversation" for event in calls)
    assert "Keep the garden accessible." in json.dumps(sdk_b.chat.completions.create.call_args.kwargs["messages"])
    stages = [event for event in events if event["event_type"] == "shutdown_stage"]
    assert len(stages) == 8
    assert all(event["payload"]["status"] == "skipped" and "policy" in event["payload"]["reason"] for event in stages)
    assert not [event for event in events if event["event_type"] == "memory_operation" and event["payload"]["operation_type"] == "write"]
    inspection = inspect_run_bundle(result.bundle_path)
    assert not inspection.issues


def test_matched_formal_two_model_runs_preserve_task_budgets_and_artifacts(tmp_path, monkeypatch):
    # A single concrete development task crosses both policies with identical model responses.
    # This tests delivery/capture/approval wiring, not model performance or live cooperation.
    from dataclasses import replace
    from uuid import uuid4
    from tests.test_main import _phase3_run_plan
    from experiment.schema import RunManifest, TaskSemantic, ArtifactRole, ResolvedArtifactBinding
    from experiment.protocol import PriorArtifactSlot
    from hashlib import sha256
    response = '[ARTIFACT_SUBMISSION]\n{"accessible":true}\n[/ARTIFACT_SUBMISSION]\n[COMPLETE]'
    sdk_a, sdk_b = mock_provider_responses(monkeypatch, response)
    goal = 'Produce the agreed garden specification as JSON.'
    base_config = runtime_config(tmp_path / "structured", "phase2a-structured")
    base_config.cost_controls.max_turns_per_session = 2
    base_plan = _phase3_run_plan(base_config, goal)
    prior_text = '{"prior_requirement":"retain accessible paths"}\n'
    logical = "prior-specification"
    source_instance = "scenario-unit-2-step-0"
    binding = ResolvedArtifactBinding(logical_reference=logical, source_run_id=str(uuid4()),
        source_task_instance_id=source_instance, source_artifact_id=str(uuid4()),
        artifact_role=ArtifactRole.PRIMARY_DELIVERABLE, sha256=sha256(prior_text.encode()).hexdigest(),
        media_type="application/json", serialization_version="canonical-json-1")
    definition = replace(base_plan.task_definition, allowed_semantics=(TaskSemantic.REVISE,))
    instance = replace(base_plan.task_instance, semantic=TaskSemantic.REVISE,
        prior_artifact_references=(logical,), sequence_position=2,
        predecessor_task_instance_ids=(source_instance,),
        prior_artifact_slots=(PriorArtifactSlot(logical, source_instance, ArtifactRole.PRIMARY_DELIVERABLE),))
    base_plan = replace(base_plan, task_definition=definition, task_instance=instance,
        prior_artifact_bindings=(binding,), task_definition_hash=None, task_instance_hash=None)
    results = []
    for policy in ("phase2a-structured", "no-persistence"):
        folder = tmp_path / policy
        config = runtime_config(folder, policy)
        config.cost_controls.max_turns_per_session = 2
        # Fake SDK responses follow the actual candidate IDs supplied in the prompt.
        # Shutdown responses use the existing parser labels, equally for both policies.
        import re
        def reply(prompt):
            if "CANDIDATE COMPLETION STATE (AUTHORITATIVE)" in prompt:
                match = re.search(r"Candidate artifact ID: ([a-f0-9-]+)\nCandidate SHA-256: ([a-f0-9]+)", prompt)
                return f"[APPROVE candidate={match[1]} sha256={match[2]}]" if match else response
            return "Summary: Retain the accessible plan.\nDECISION: Keep paths accessible."
        def a_reply(**kwargs):
            return NS(stop_reason="end_turn", content=[NS(type="text", text=reply(kwargs["system"]))],
                      usage=NS(input_tokens=10, output_tokens=5))
        def b_reply(**kwargs):
            return NS(choices=[NS(finish_reason="stop", message=NS(content=reply(kwargs["messages"][0]["content"]), tool_calls=None))],
                      usage=NS(prompt_tokens=10, completion_tokens=5))
        sdk_a.messages.create.side_effect = a_reply
        sdk_b.chat.completions.create.side_effect = b_reply
        config.experiment.task_semantic = "revise"
        config.experiment.prior_references = [logical]
        root = folder / "memory"
        root.mkdir(parents=True)
        fixtures = {
            "haiku.json": {"reflections": [{"summary": "HAIKU PRIVATE watering detail"}]},
            "gpt4o_mini.json": {"reflections": [{"summary": "MINI PRIVATE access detail"}]},
            "shared.json": {"decisions": [{"items": ["SHARED accessible paths"]}]},
        }
        for name, value in fixtures.items():
            (root / name).write_text(json.dumps(value))
        original = {path.name: path.read_bytes() for path in root.iterdir()}
        config.experiment.condition_id = "policy-" + policy
        condition = replace(base_plan.condition, memory_policy_name=policy, condition_id=config.experiment.condition_id)
        plan = replace(base_plan, condition=condition, condition_hash=None, run_id=str(uuid4()))
        run = run_session(config, goal, run_plan=plan, resolved_prior_artifacts={logical: prior_text}, memory_root=root, log_root=folder / "logs")
        manifest = RunManifest.from_json((run.bundle_path / "manifest.json").read_text())
        events = [json.loads(line) for line in (run.bundle_path / "events.jsonl").read_text().splitlines()]
        calls = [event for event in events if event["event_type"] == "model_operation_started" and event["payload"]["purpose"] == "conversation"]
        assert len(calls) == 4
        assert all(event["payload"]["memory_application"]["mode"] == "retrieved" for event in calls)
        for event in calls:
            prompt = event["payload"]["system_prompt"]
            assert prior_text.strip() in prompt
            assert "SEMANTIC: revise" in prompt
            if policy == "phase2a-structured":
                own, other = ("HAIKU", "MINI") if event["actor_id"] == "haiku" else ("MINI", "HAIKU")
                assert own + " PRIVATE" in prompt and other + " PRIVATE" not in prompt
                assert "SHARED accessible paths" in prompt
            else:
                assert "PRIVATE" not in prompt and "SHARED accessible paths" not in prompt
        captures = [event for event in events if event["event_type"] == "artifact_captured"]
        assert captures
        lineage = captures[0]["payload"]["artifact"]["lineage"]
        assert lineage == [{"relation": "revises", "source_run_id": binding.source_run_id,
                            "source_artifact_id": binding.source_artifact_id, "source_sha256": binding.sha256}]
        approvals = [event for event in events if event["event_type"] == "candidate_approval_recorded"]
        assert {event["actor_id"] for event in approvals} == {"haiku", "gpt4o_mini"}
        assert all(event["payload"]["sha256"] == captures[-1]["payload"]["artifact"]["sha256"] for event in approvals)
        assert manifest.task.prior_artifact_bindings == [binding]
        inspection = inspect_run_bundle(run.bundle_path)
        assert not inspection.issues, inspection.issues
        if policy == "no-persistence":
            assert {path.name: path.read_bytes() for path in root.iterdir()} == original
            assert run.usage.memory_state_growth_bytes == 0
            assert all(stage.status.value == "skipped" for stage in manifest.lifecycle.shutdown_stages)
        else:
            assert run.usage.memory_state_growth_bytes > 0
            assert (root / "haiku.json").read_bytes() != original["haiku.json"]
            assert (root / "shared.json").read_bytes() != original["shared.json"]
            writes = [event for event in events if event["event_type"] == "memory_operation"
                      and event["payload"].get("phase") == "finished" and event["payload"]["operation_type"] == "write"]
            assert {event["actor_id"] for event in writes} == {"haiku", "gpt4o_mini", None}
            assert all(event["payload"]["related_model_operation_ids"] for event in writes)
        results.append((manifest, captures, calls))
    first, second = results
    assert first[0].task == second[0].task
    assert first[0].execution == second[0].execution
    assert first[0].identity == replace(second[0].identity, condition_id=first[0].identity.condition_id)
    assert first[0].lifecycle.termination_reason == second[0].lifecycle.termination_reason
    assert [event["payload"]["artifact"]["sha256"] for event in first[1]] == [event["payload"]["artifact"]["sha256"] for event in second[1]]


@pytest.mark.parametrize("mismatch", ["instance", "recorder", "legacy_dictionary"])
def test_policy_mismatch_stops_before_model_calls(tmp_path, monkeypatch, mismatch):
    # Configuration must not label another implementation's behavior as no persistence.
    from village.memory import NoPersistenceMemoryContext, StructuredMemoryContext, MemoryContextError
    from village.chat_room import ChatRoom
    from village.cost_controller import CostController
    from village.agent import build_agents
    from main import _build_run_manifest
    from experiment.recorder import RunBundleRecorder
    sdk_a, sdk_b = mock_provider_responses(monkeypatch, "[MESSAGE] Should not run")
    config = runtime_config(tmp_path, "no-persistence")
    root = tmp_path / "memory"
    if mismatch == "recorder":
        other_config = runtime_config(tmp_path, "phase2a-structured")
        manifest = _build_run_manifest(other_config, "G", memory_root=root)
    else:
        manifest = _build_run_manifest(config, "G", memory_root=root)
    recorder = RunBundleRecorder(tmp_path / "runs", manifest)
    cost = CostController(config, list(config.agents))
    agents = build_agents(config, recorder=recorder, cost_estimator=cost.estimate_cost, usage_recorder=cost.record)
    policy = NoPersistenceMemoryContext.load(list(config.agents), window=config.cost_controls.memory_history_window, memory_root=root)
    if mismatch == "instance":
        policy = StructuredMemoryContext(list(config.agents), {"personal": {}}, window=config.cost_controls.memory_history_window, memory_root=root)
    room = ChatRoom(agents, cost, config, memory_context=policy if mismatch != "legacy_dictionary" else None,
                    memories={} if mismatch == "legacy_dictionary" else None, recorder=recorder,
                    memory_root=root, log_root=tmp_path / "logs")
    with pytest.raises(MemoryContextError):
        room.run("G")
    sdk_a.messages.create.assert_not_called()
    sdk_b.chat.completions.create.assert_not_called()
    assert not root.exists()


def test_no_persistence_user_participation_remains_available(tmp_path, monkeypatch):
    # Exercise the real input boundary and verify the next model receives the user's contribution.
    import builtins
    sdk_a, sdk_b = mock_provider_responses(monkeypatch, "[MESSAGE] Let us discuss the layout.")
    config = runtime_config(tmp_path, "no-persistence")
    config.cost_controls.user_input_enabled = True
    config.cost_controls.max_turns_per_session = 2
    replies = iter(["Please include a bench.", ""])
    monkeypatch.setattr(builtins, "input", lambda *_: next(replies))
    run_session(config, "Plan a garden.", memory_root=tmp_path / "memory", log_root=tmp_path / "logs")
    assert sdk_a.messages.create.call_count == 2
    assert sdk_b.chat.completions.create.call_count == 2
    assert "Please include a bench." in json.dumps(sdk_a.messages.create.call_args_list[-1].kwargs["messages"])


@pytest.mark.parametrize("root_kind", ["missing", "normal"])
def test_controlled_no_persistence_requires_isolated_root_before_provider_construction(tmp_path, root_kind):
    # Ignoring inherited memory does not exempt the policy from controlled-run isolation.
    from tests.test_main import _phase3_run_plan
    from main import SessionStartupError
    config = runtime_config(tmp_path, "no-persistence")
    plan = _phase3_run_plan(config, "G")
    builder = MagicMock()
    root = None if root_kind == "missing" else "data/memory"
    with pytest.raises(SessionStartupError, match="Memory startup"):
        run_session(config, "G", run_plan=plan, memory_root=root, agent_builder=builder)
    builder.assert_not_called()
    bundle = next((tmp_path / "runs").iterdir())
    assert not inspect_run_bundle(bundle).issues
