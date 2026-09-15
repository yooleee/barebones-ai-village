"""Exercise supplemental grading, ordered cycle evidence, and launch safety offline."""

import json
from unittest.mock import Mock

import pytest

from experiment.evaluation import run_deterministic_graders, aggregate_outcome
from experiment.fixtures import load_fixture_split
from experiment.recorder import write_grader_result, write_outcome
from scripts.run_phase5a_supplement import cycle_evidence, prepare_plan, review_plan, execute_plan, LiveGateError
from tests.test_cooperative_protocol import cooperative_run


def grade_workshop(result, plan):
    """Persist real grader evidence for a scripted session.

    Args:
        result: Finalized scripted session.
        plan: Its authoritative definition and task instance.
    Returns:
        Aggregate outcome written to the bundle.
    Why:
        Coverage checks must consume actual graded evidence rather than fabricated labels.
    """
    fixtures = load_fixture_split("tasks/phase5", "development")
    oracle = fixtures.task_oracles[plan.task_instance.task_instance_id]
    grades = run_deterministic_graders(result.bundle_path, plan.task_definition, oracle)
    for grade in grades:
        write_grader_result(result.bundle_path, grade)
    outcome = aggregate_outcome(result.bundle_path, plan.task_definition, oracle, grades)
    write_outcome(result.bundle_path, outcome)
    return outcome


@pytest.mark.parametrize("script,complete", [
    (None, True),
    (["discuss", "submit", "discuss", "approve", "revise", "discuss", "approve", "approve", "approve"], False),
    (["discuss", "submit", "review", "discuss", "revise", "approve", "discuss", "approve", "approve"], False),
])
def test_actual_adapter_cycle_and_negative_coverage(tmp_path, monkeypatch, script, complete):
    # Real adapter requests and recording run against mocked SDK outputs. The two
    # negative cases retain a correct final artifact but lack review or full quorum.
    result, events, plan = cooperative_run(tmp_path, monkeypatch, workshop=True,
                                           return_plan=True, script=script, gemini_comparison=True)
    assert grade_workshop(result, plan).status.value == "success"
    assert cycle_evidence(result.bundle_path)["complete"] is complete


def test_unrevised_provisional_fails_grading_and_cycle(tmp_path, monkeypatch):
    # A provisional artifact can be captured and approved, but it is not a final deliverable.
    result, events, plan = cooperative_run(tmp_path, monkeypatch, workshop=True, return_plan=True,
        script=["discuss", "submit", "review", "approve", "approve", "approve"])
    assert grade_workshop(result, plan).status.value == "failure"
    assert cycle_evidence(result.bundle_path)["complete"] is False


def test_plan_checks_precede_credentials_and_consumed_claim_blocks_retry(tmp_path, monkeypatch):
    # Missing credentials consumes a claim, but wrong hashes and DNS errors do not.
    path, digest = prepare_plan(tmp_path / "attempt")
    assert review_plan(path, digest)["max_steps"] == 1
    loader = Mock()
    runner = Mock()
    with pytest.raises(LiveGateError, match="hash"):
        execute_plan(path, "0" * 64, environment_loader=loader, session_runner=runner)
    with pytest.raises(OSError):
        execute_plan(path, digest, environment_loader=loader, session_runner=runner,
                     resolve=Mock(side_effect=OSError("offline")))
    loader.assert_not_called()
    assert not (path.parent / "execution-claim.json").exists()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = json.loads(execute_plan(path, digest, environment_loader=loader,
                                    session_runner=runner, resolve=lambda *_: None).read_text())
    assert result["error_category"] == "LiveGateError"
    runner.assert_not_called()
    with pytest.raises(LiveGateError, match="existing execution"):
        review_plan(path, digest)


@pytest.mark.parametrize("variant", ["original", "explicit-draft"])
def test_single_session_operator_executes_and_grades_with_mocked_sdks(tmp_path, monkeypatch, variant):
    # Run the exact operator, configuration, memory shutdown, adapters, grader, and
    # inspector. Only provider SDK requests and DNS are replaced with local replies.
    import re
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock
    from tests.test_workshop_schedule import FINAL

    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.setenv(key, "offline-test-key")
    monkeypatch.setattr("village.chat_room.time.sleep", lambda _: None)
    actions = iter(["discuss", "submit", "review", "discuss", "revise", "approve", "approve", "approve", "approve"])
    draft = {"stage": "provisional", "activities": {
        "welcome": [540, 555], "practical": [550, 580], "cleanup": [580, 595]}}

    def reply(prompt):
        if "COOPERATIVE TASK RESPONSE" not in prompt:
            return "No new durable decisions."
        action = next(actions)
        if action == "discuss":
            return "[DISCUSS]\nThe practical session overlaps the welcome."
        if action in ("submit", "revise"):
            return "[ARTIFACT_SUBMISSION]\n" + json.dumps(draft if action == "submit" else FINAL) + "\n[/ARTIFACT_SUBMISSION]"
        control = re.search(r"\[APPROVE candidate=[^\]]+\]", prompt)[0]
        return control.replace("APPROVE", "REVIEW") + "\nMove practical after welcome and cleanup after practical." if action == "review" else control

    a, b, c = MagicMock(), MagicMock(), MagicMock()
    a.messages.create.side_effect = lambda **kw: NS(stop_reason="end_turn", content=[NS(type="text", text=reply(kw["system"]))], usage=NS(input_tokens=10, output_tokens=5))
    b.chat.completions.create.side_effect = lambda **kw: NS(choices=[NS(finish_reason="stop", message=NS(content=reply(kw["messages"][0]["content"]), tool_calls=None))], usage=NS(prompt_tokens=10, completion_tokens=5))
    c.models.generate_content.side_effect = lambda **kw: NS(text=reply(kw["config"].system_instruction), candidates=[NS(content=NS(parts=[]), finish_reason="STOP")], usage_metadata=NS(prompt_token_count=10, candidates_token_count=5, thoughts_token_count=0))
    monkeypatch.setattr("village.agent.anthropic.Anthropic", lambda **_: a)
    monkeypatch.setattr("village.agent.openai.OpenAI", lambda **_: b)
    monkeypatch.setattr("village.agent.genai.Client", lambda **_: c)
    path, digest = prepare_plan(tmp_path / "operator", variant)
    output = execute_plan(path, digest, environment_loader=lambda *_a, **_k: None, resolve=lambda *_: None)
    result = json.loads(output.read_text())
    assert result["error_category"] is None, result
    assert result["cycle"]["complete"] is True, result
    from pathlib import Path
    bundle = Path(result["bundle_paths"][0])
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert ("inputs.draft" in manifest["task"]["prompt"]) is (variant == "explicit-draft")
    requests = [json.loads(line) for line in (bundle / "events.jsonl").read_text().splitlines()
                if json.loads(line)["event_type"] == "model_operation_started"]
    conversation = [e for e in requests if e["payload"]["purpose"] == "conversation"]
    assert all(("The first artifact content is the JSON object at inputs.draft." in
                e["payload"]["system_prompt"]) is (variant == "explicit-draft") for e in conversation)

    assert len(result["bundle_paths"]) == 1
    assert result["estimated_cost_usd"] < .60
    with pytest.raises(LiveGateError, match="existing execution"):
        review_plan(path, digest)


def test_source_drift_is_rejected_before_credentials(tmp_path, monkeypatch):
    # Source changes invalidate the bounded plan before a claim or secret loading.
    import scripts.run_phase5a_supplement as operator
    path, digest = prepare_plan(tmp_path / "attempt")
    state = operator.read_source_state()
    monkeypatch.setattr(operator, "read_source_state", lambda: (state[0], state[1], "0" * 64))
    loader = Mock()
    with pytest.raises(LiveGateError, match="changed"):
        execute_plan(path, digest, environment_loader=loader)
    loader.assert_not_called()
    assert not (path.parent / "execution-claim.json").exists()


@pytest.mark.parametrize("script", [
    ["discuss", "submit", "review", "discuss", "stage_only", "approve", "approve", "approve", "approve"],
    ["discuss", "submit", "review", "discuss", "revise", "stale", "discuss", "approve", "approve"],
])
def test_label_only_replacement_and_stale_approval_cannot_complete_cycle(tmp_path, monkeypatch, script):
    # A replacement must fix the schedule, and a stale vote cannot supply missing quorum.
    result, events, plan = cooperative_run(tmp_path, monkeypatch, workshop=True,
                                           return_plan=True, script=script)
    grade_workshop(result, plan)
    assert cycle_evidence(result.bundle_path)["complete"] is False


def test_explicit_draft_variant_changes_only_prompt_identity_and_freezes_choice(tmp_path):
    # This is the same schedule problem under clearer task wording, not independent data.
    from scripts.run_phase5a_supplement import build_inputs

    _, original, baseline = build_inputs("experiment", "trial")
    _, clarified, revised = build_inputs("experiment", "trial", "explicit-draft")
    before = baseline.steps[0].task_instance
    after = revised.steps[0].task_instance
    assert "The first artifact content is the JSON object at inputs.draft." in after.prompt
    assert before.inputs == after.inputs
    assert before.source_fixture_hash == after.source_fixture_hash
    assert before.task_instance_id != after.task_instance_id
    assert baseline.condition.budget == revised.condition.budget
    assert baseline.condition.generation_settings == revised.condition.generation_settings
    assert original.task_definitions == clarified.task_definitions
    assert original.index_sha256 == "734ea8527cb3abee2a6e8b8e614c02fafdf7bd3ffaebb75480f352057ff50257"
    path, digest = prepare_plan(tmp_path / "explicit", "explicit-draft")
    record = review_plan(path, digest)
    assert record["task_variant"] == "explicit-draft"
    assert record["fixture_index_sha256"] == clarified.index_sha256
    with pytest.raises(LiveGateError, match="variant"):
        build_inputs("experiment", "trial", "unknown")



def test_changing_frozen_task_variant_is_rejected(tmp_path):
    # Even recomputing the file digest cannot make mismatched fixture hashes valid.
    import hashlib
    path, _ = prepare_plan(tmp_path / "explicit", "explicit-draft")
    record = json.loads(path.read_text())
    record["task_variant"] = "original"
    path.write_text(json.dumps(record))
    with pytest.raises(LiveGateError, match="changed"):
        review_plan(path, hashlib.sha256(path.read_bytes()).hexdigest())


@pytest.fixture(autouse=True)
def historical_roster(monkeypatch):
    # These operator checks retain their declared Mini roster as ordinary defaults evolve.
    from village.config import load_config
    monkeypatch.setattr("scripts.run_phase5a_live.load_config",
                        lambda _path: load_config("tests/fixtures/pre_luna_config.yaml"))
