"""Provider-free launch-boundary checks for the bounded cooperative live gate."""

from dataclasses import replace

import pytest

from experiment.pilot import planned_cost_ceiling
from experiment.planning import plan_fixture_sequence
from tests.test_experiment_pilot import _pilot_inputs, SEQUENCE_ID


def test_explicit_group_budget_and_prefix_cost_are_authoritative():
    # The launch estimate must use the executable group budget, not single-agent defaults.
    config, fixtures, plan = _pilot_inputs()
    budget = replace(plan.condition.budget, inference_max_calls=12,
                     inference_max_cost_usd=0.20, shutdown_max_calls=9,
                     shutdown_max_cost_usd=0.05)
    group = plan_fixture_sequence(fixtures, SEQUENCE_ID, experiment_id=plan.experiment_id,
                                  trial_id=plan.trial_id,
                                  condition=replace(plan.condition, budget=budget),
                                  allow_budget_override=True)
    assert planned_cost_ceiling(group, max_steps=3) == pytest.approx(0.75)
    with pytest.raises(ValueError):
        plan_fixture_sequence(fixtures, SEQUENCE_ID, experiment_id=plan.experiment_id,
                              trial_id=plan.trial_id, condition=group.condition)


def test_plan_is_provider_free_and_rejects_changed_source(tmp_path, monkeypatch):
    # Hash confirmation must precede credentials and source drift must invalidate it.
    from scripts.run_phase5a_live import prepare_plan, review_plan, execute_plan, LiveGateError
    from unittest.mock import Mock
    import scripts.run_phase5a_live as live
    path, digest = prepare_plan(tmp_path / "attempt")
    record = review_plan(path, digest)
    assert record["condition"]["agent_ids"] == ["haiku", "gpt4o_mini", "gemini_flash"]
    assert record["max_steps"] == 3
    assert record["scheduled_cost_gates_usd"] == pytest.approx(0.75)
    loader = Mock()
    with pytest.raises(LiveGateError, match="hash"):
        execute_plan(path, "0" * 64, environment_loader=loader)
    loader.assert_not_called()
    original = live.read_source_state()
    monkeypatch.setattr(live, "read_source_state", lambda: (original[0], original[1], "0" * 64))
    with pytest.raises(LiveGateError, match="changed"):
        execute_plan(path, digest, environment_loader=loader)
    loader.assert_not_called()


@pytest.mark.parametrize("variant", ["legacy", "2.5", "3.8"])
def test_three_model_prefix_executes_once_with_scripted_boundary(tmp_path, monkeypatch, variant):
    # Each model independently submits identical bytes then approves. This validates
    # sequence resolution and launch plumbing but deliberately lacks discussion/review coverage.
    import json
    monkeypatch.setattr("village.chat_room.time.sleep", lambda _seconds: None)
    import main as main_module
    from scripts.run_phase5a_live import prepare_plan, execute_plan, review_plan, LiveGateError, build_inputs
    from tests.test_experiment_pilot import _ScriptedPilotAgent
    from experiment.inspection import inspect_run_bundle
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.setenv(key, "offline-test-key")
    _, fixtures, _ = build_inputs("test-experiment", "test-trial")

    def builder(config, **kwargs):
        oracle = fixtures.task_oracles[kwargs["recorder"].manifest.identity.task_instance_id]
        return [_ScriptedPilotAgent(agent, oracle=oracle, thinking_enabled=False,
                                   user_input_enabled=False, memory_history_window=config.cost_controls.memory_history_window, **kwargs)
                for agent in config.agents.values() if agent.enabled]

    def runner(config, goal, **kwargs):
        return main_module.run_session(config, goal, agent_builder=builder, **kwargs)

    path, digest = prepare_plan(tmp_path / "attempt", variant)
    result_path = execute_plan(path, digest, environment_loader=lambda *_args, **_kwargs: None,
                               session_runner=runner, resolve=lambda *_: None)
    result = json.loads(result_path.read_text())
    assert result["error_category"] is None, result
    assert len(result["bundle_paths"]) == 3
    assert result["gate"]["task_outcomes"] == ["success"] * 3
    assert result["gate"]["complete"] is False
    assert result["gate"]["criteria"]["discussion"] is False
    for bundle in result["bundle_paths"]:
        assert inspect_run_bundle(bundle).status.value == "valid"
    with pytest.raises(LiveGateError, match="existing execution"):
        review_plan(path, digest)


def test_missing_credentials_consumes_attempt_without_calling_runtime(tmp_path, monkeypatch):
    # A failed launch is observable and cannot silently be retried with the old approval.
    import json
    from unittest.mock import Mock
    from scripts.run_phase5a_live import prepare_plan, execute_plan, review_plan, LiveGateError
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    path, digest = prepare_plan(tmp_path / "attempt")
    runner = Mock()
    result = json.loads(execute_plan(path, digest, environment_loader=lambda *_a, **_kw: None,
                                     session_runner=runner).read_text())
    assert result["error_category"] == "LiveGateError"
    assert result["estimated_cost_usd"] is None
    runner.assert_not_called()
    with pytest.raises(LiveGateError):
        review_plan(path, digest)


def test_comparison_arms_match_controls_and_freeze_correct_prices(tmp_path):
    # The roster slot changes model, not persona, permissions, tasks, or budget.
    from scripts.run_phase5a_live import build_inputs, prepare_plan, review_plan
    a, _, pa = build_inputs("experiment", "trial", "2.5")
    b, _, pb = build_inputs("experiment", "trial", "3.8")
    assert pa.condition.budget == pb.condition.budget
    assert pa.condition.persona_hashes == pb.condition.persona_hashes
    assert pa.condition.agent_ids == pb.condition.agent_ids
    assert pa.condition.generation_settings["gemini_flash"]["gemini_thinking_budget"] == -1
    assert "gemini_thinking_level" not in pa.condition.generation_settings["gemini_flash"]
    assert pb.condition.generation_settings["gemini_flash"]["gemini_thinking_level"] == "low"
    for variant, prices in [("2.5", {"input": 0.30, "output": 2.50}), ("3.8", {"input": 0.75, "output": 3.75})]:
        path, sha = prepare_plan(tmp_path / variant, variant)
        plan = review_plan(path, sha)
        assert plan["gemini_variant"] == variant
        assert plan["gemini_prices"] == prices


@pytest.fixture(autouse=True)
def historical_roster(monkeypatch):
    # These operator checks retain their declared Mini roster as ordinary defaults evolve.
    from village.config import load_config
    monkeypatch.setattr("scripts.run_phase5a_live.load_config",
                        lambda _path: load_config("tests/fixtures/pre_luna_config.yaml"))
