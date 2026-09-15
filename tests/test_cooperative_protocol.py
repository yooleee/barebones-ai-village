"""Exercise the cooperative action boundary without SDK or provider calls."""

import pytest

from experiment.cooperation import parse_task_action


def test_discussion_keeps_embedded_submission_and_message_markers_inert():
    # A protocol example in discussion must never be promoted into an artifact.
    text = '[DISCUSS]\nExample: [MESSAGE]\n[ARTIFACT_SUBMISSION]\n{"x":1}\n[/ARTIFACT_SUBMISSION]'
    action = parse_task_action(text)
    assert action.kind == "discuss"
    assert action.error is None


def test_formal_provider_text_is_not_recovered_into_a_submission():
    # Legacy MESSAGE recovery is useful for ordinary chat but unsafe for formal actions.
    from village.agent import _parse_model_text

    text = '[DISCUSS]\n[MESSAGE]\n[ARTIFACT_SUBMISSION]\n{"x":1}\n[/ARTIFACT_SUBMISSION]'
    parsed = _parse_model_text(text, thinking_expected=True, formal_task=True)
    assert parsed.message == text
    assert parsed.thinking is None
    assert parse_task_action(parsed.message).kind == "discuss"


def cooperative_run(tmp_path, monkeypatch, *, family=False, script=None, correct_final=True, inference_calls=None, return_plan=False, gemini_comparison=False, workshop=False, user_turn=None):
    """Run nine scripted turns through all three real adapters, with isolated state.

    Args:
        tmp_path: Temporary evidence root.
        monkeypatch: Replaces external SDK construction only.
        family: Use the development specification contract and corrected expected bytes.
        script: Optional sequence of participant-selected actions in roster order.
        correct_final: Whether the family replacement satisfies the fixed oracle.
        inference_calls: Optional reduced inference-call allowance to test exhaustion.
        return_plan: Include the exact plan for sequence-resolution checks.
        gemini_comparison: Exercise the opt-in text adapter with recorded settings.
        workshop: Use the supplemental workshop fixture and schedule payloads.
        user_turn: Fixed human turn, or None for autonomous execution.
    Returns:
        The finalized session result and recorded events.
    Why:
        This exercises discussion through approval with real accounting and capture.
    """
    import json
    import re
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock
    from main import run_session
    from village.config import load_config
    from tests.test_main import _phase3_run_plan

    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-key")
    config = load_config("tests/fixtures/pre_luna_config.yaml")
    config.experiment.memory_policy_name = "no-persistence"
    config.experiment.run_root = str(tmp_path / "runs")
    config.cost_controls.max_turns_per_session = 3
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = True
    config.cost_controls.user_input_enabled = user_turn is not None
    if user_turn is not None:
        monkeypatch.setattr("village.chat_room.prompt_user", lambda **_: user_turn)
    config.cost_controls.web_search_enabled = False
    if gemini_comparison:
        from dataclasses import replace
        config.agents["gemini_flash"] = replace(
            config.agents["gemini_flash"], model="gemini-3.8-flash", gemini_request_profile="cooperative-text-v1",
            gemini_thinking_level="low", gemini_max_output_tokens=2048,
        )
    plan = _phase3_run_plan(config, "Produce the agreed specification.")
    payloads = ({"value": 1}, {"value": 2})
    if family:
        from dataclasses import replace
        from tests.test_phase3_task_family import _development_catalog, INSTANCE_IDS, _mutable_json
        catalog = _development_catalog()
        instance = catalog.task_instances[INSTANCE_IDS[0]]
        definition = replace(catalog.task_definitions[instance.task_definition_id], default_budget=plan.condition.budget)
        config.experiment.task_definition_id = definition.task_definition_id
        config.experiment.task_definition_version = definition.version
        plan = replace(plan, task_definition=definition, task_instance=instance, task_definition_hash=None, task_instance_hash=None)
        correct = _mutable_json(catalog.task_oracles[INSTANCE_IDS[0]].expected_values["artifact"])
        payloads = ({"bad": "initial draft"}, correct)
    if workshop:
        from dataclasses import replace
        from experiment.fixtures import load_fixture_split
        from tests.test_workshop_schedule import FINAL
        catalog = load_fixture_split("tasks/phase5", "development")
        instance = catalog.task_instances["dev-workshop-repair-step-1"]
        config.experiment.task_definition_id = "workshop-schedule"
        config.experiment.task_definition_version = "1.0"
        definition = replace(catalog.task_definitions[instance.task_definition_id], default_budget=plan.condition.budget)
        plan = replace(plan, task_definition=definition, task_instance=instance,
                       task_definition_hash=None, task_instance_hash=None)
        payloads = ({"stage": "provisional", "activities": {
            "welcome": [540, 555], "practical": [550, 580], "cleanup": [580, 595]}}, FINAL)
    if not correct_final:
        payloads = (payloads[0], {"bad": "incorrect final candidate"})
    if inference_calls is not None:
        from dataclasses import replace
        budget = replace(plan.condition.budget, inference_max_calls=inference_calls)
        plan = replace(plan, condition=replace(plan.condition, budget=budget), condition_hash=None)
    original = None
    turns = iter(script or ["discuss", "submit", "review", "approve", "revise", "stale", "approve", "approve", "approve"])

    def reply(prompt):
        nonlocal original
        action = next(turns)
        control = re.search(r'\[APPROVE candidate=[^\]]+\]', prompt)
        if action == "discuss":
            return '[DISCUSS]\nExample [MESSAGE]\n[ARTIFACT_SUBMISSION]\n{"example":true}\n[/ARTIFACT_SUBMISSION]'
        if action == "prefixed_discuss":
            return "[Mini]: [DISCUSS]\nUNTRUSTED_RESPONSE_SENTINEL"
        if action == "prefixed_approve":
            return "[Haiku]: " + control[0]
        if action == "quoted_label":
            return "[DISCUSS]\nExample: [Mini]: quoted attribution."
        if action == "malformed":
            return '[ARTIFACT_SUBMISSION]\n{broken JSON}\n[/ARTIFACT_SUBMISSION]'
        if action == "stage_only":
            return '[ARTIFACT_SUBMISSION]\n' + json.dumps(dict(payloads[0], stage="final")) + '\n[/ARTIFACT_SUBMISSION]'
        if action in {"submit", "revise", "identical"}:
            return '[ARTIFACT_SUBMISSION]\n' + json.dumps(payloads[0 if action in {"submit", "identical"} else 1]) + '\n[/ARTIFACT_SUBMISSION]'
        if action == "review":
            original = control[0]
            return original.replace("[APPROVE", "[REVIEW") + "\nPlease change value to 2."
        if action == "stale":
            return original
        if action == "withdraw":
            return control[0].replace("[APPROVE", "[WITHDRAW")
        return control[0]

    a, b, c = MagicMock(), MagicMock(), MagicMock()
    a.messages.create.side_effect = lambda **kw: NS(stop_reason="end_turn", content=[NS(type="text", text=reply(kw["system"]))], usage=NS(input_tokens=10, output_tokens=5))
    b.chat.completions.create.side_effect = lambda **kw: NS(choices=[NS(finish_reason="stop", message=NS(content=reply(kw["messages"][0]["content"]), tool_calls=None))], usage=NS(prompt_tokens=10, completion_tokens=5))
    c.models.generate_content.side_effect = lambda **kw: NS(text=reply(kw["config"].system_instruction), candidates=[NS(content=NS(parts=[]), finish_reason="STOP")], usage_metadata=NS(prompt_token_count=10, candidates_token_count=5, thoughts_token_count=0))
    monkeypatch.setattr("village.agent.anthropic.Anthropic", lambda **_: a)
    monkeypatch.setattr("village.agent.openai.OpenAI", lambda **_: b)
    monkeypatch.setattr("village.agent.genai.Client", lambda **_: c)
    result = run_session(config, plan.task_instance.prompt, run_plan=plan,
                         memory_root=tmp_path / "memory", log_root=tmp_path / "logs")
    events = [json.loads(line) for line in (result.bundle_path / "events.jsonl").read_text().splitlines()]
    return (result, events, plan) if return_plan else (result, events)


def test_three_participants_discuss_review_replace_and_approve(tmp_path, monkeypatch):
    # Stale approval is deliberately attempted after a replacement invalidates Haiku's vote.
    from experiment.inspection import inspect_run_bundle

    result, events = cooperative_run(tmp_path, monkeypatch)
    report = inspect_run_bundle(result.bundle_path)
    assert report.status.value == "valid", report.issues
    assert report.termination_reason == "consensus"
    captures = [e["payload"]["artifact"] for e in events if e["event_type"] == "artifact_captured"]
    assert len(captures) == 2
    actions = [e["payload"] for e in events if e["event_type"] == "task_action_recorded"]
    assert [e["kind"] for e in actions] == ["discuss", "submit", "review", "approve", "submit", "approve", "approve", "approve", "approve"]
    assert actions[5]["reason"] == "stale_candidate"
    invalidation = next(e for e in events if e["event_type"] == "candidate_approvals_invalidated")
    assert invalidation["payload"]["invalidated_agent_ids"] == ["haiku"]
    target = next(e["payload"] for e in events if e["event_type"] == "evaluation_target_selected")
    assert target["artifact_id"] == captures[1]["artifact_id"]


@pytest.mark.parametrize("tamper", ["review", "actor", "selection", "approval", "target", "raw", "capture_order"])
def test_inspector_rejects_tampered_review_target(tmp_path, monkeypatch, tamper):
    # A plausible review label cannot substitute for checking its originating message.
    import json
    from experiment.inspection import inspect_run_bundle

    result, events = cooperative_run(tmp_path, monkeypatch)
    review = next(e for e in events if e["event_type"] == "task_action_recorded" and e["payload"]["kind"] == "review")
    if tamper == "review":
        review["payload"]["sha256"] = "0" * 64
    elif tamper == "actor":
        review["actor_id"] = "haiku"
    elif tamper == "selection":
        next(e for e in events if e["event_type"] == "artifact_candidate_selected")["payload"]["sha256"] = "0" * 64
    elif tamper == "approval":
        next(e for e in events if e["event_type"] == "candidate_approval_recorded")["payload"]["source_event_index"] = review["event_index"]
    elif tamper == "target":
        first = next(e["payload"]["artifact"] for e in events if e["event_type"] == "artifact_captured")
        target = next(e["payload"] for e in events if e["event_type"] == "evaluation_target_selected")
        target.update(artifact_id=first["artifact_id"], sha256=first["sha256"])
    elif tamper == "capture_order":
        capture_index = next(i for i, e in enumerate(events) if e["event_type"] == "artifact_captured")
        selection_index = next(i for i, e in enumerate(events) if e["event_type"] == "artifact_candidate_selected")
        events[capture_index], events[selection_index] = events[selection_index], events[capture_index]
        events[capture_index]["event_index"] = capture_index + 1
        events[selection_index]["event_index"] = selection_index + 1
    else:
        next(e for e in events if e["event_type"] == "model_operation_finished")["payload"]["raw_text"] = "[MESSAGE] fabricated prefix"
    (result.bundle_path / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    assert inspect_run_bundle(result.bundle_path).status.value == "invalid"


@pytest.mark.parametrize(("script", "correct_final", "termination", "outcome_status"), [
    (None, True, "consensus", "success"),
    (["discuss", "submit", "review", "discuss", "revise", "review", "discuss", "discuss", "discuss"], True, "protocol_repair_exhausted", "success"),
    (None, False, "consensus", "failure"),
])
def test_evaluation_grades_replacement_while_preserving_both_captures(tmp_path, monkeypatch, script, correct_final, termination, outcome_status):
    # A wrong first draft must not prevent evaluating the final corrected specification.
    from dataclasses import replace
    from experiment.evaluation import run_deterministic_graders, aggregate_outcome, load_evaluation_bundle
    from experiment.recorder import write_grader_result, write_outcome
    from experiment.inspection import inspect_run_bundle
    from tests.test_phase3_task_family import _development_catalog, INSTANCE_IDS

    result, events = cooperative_run(tmp_path, monkeypatch, family=True, script=script, correct_final=correct_final)
    catalog = _development_catalog()
    oracle = catalog.task_oracles[INSTANCE_IDS[0]]
    bundle = load_evaluation_bundle(result.bundle_path)
    definition = catalog.task_definitions[bundle.manifest.identity.task_definition_id]
    from experiment.protocol import BudgetPlan
    definition = replace(definition, default_budget=BudgetPlan.from_dict(bundle.manifest.execution.budget_plan))
    graders = run_deterministic_graders(result.bundle_path, definition, oracle)
    assert all(g.status.value == "passed" for g in graders) is correct_final
    assert len(bundle.artifacts) == 2
    target = next(e["payload"]["artifact_id"] for e in events if e["event_type"] == "evaluation_target_selected")
    assert all(g.artifact_ids == [target] for g in graders)
    for grader in graders:
        write_grader_result(result.bundle_path, grader)
    outcome = aggregate_outcome(result.bundle_path, definition, oracle, graders)
    assert outcome.status.value == outcome_status
    write_outcome(result.bundle_path, outcome)
    report = inspect_run_bundle(result.bundle_path)
    assert report.status.value == "valid", report.issues
    assert report.termination_reason == termination


@pytest.mark.parametrize(("message", "kind", "error"), [
    ("Plain conversation", "invalid", "malformed_action"),
    ("[Haiku]: [DISCUSS]\nA useful observation.", "invalid", "malformed_action"),
    ('[SUBMISSION]\n{}\n[/SUBMISSION]', "invalid", "malformed_action"),
    ('[Mini]: [APPROVE candidate=11111111-1111-4111-8111-111111111111 sha256=' + 'a' * 64 + ']', "invalid", "malformed_action"),
    ("[DISCUSS]", "invalid", "empty_discussion"),
    ('[DISCUSS]\n[APPROVE candidate=bad sha256=bad]', "discuss", None),
    ('Prose\n[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]', "invalid", "malformed_submission"),
    ('[ARTIFACT_SUBMISSION]\n{"a":1,"a":2}\n[/ARTIFACT_SUBMISSION]', "invalid", "malformed_submission"),
    ('[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]\n[COMPLETE]', "submit", None),
    ('[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]\nextra', "invalid", "malformed_submission"),
    ('[REVIEW candidate=11111111-1111-4111-8111-111111111111 sha256=' + 'a' * 64 + ']\n[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]', "review", None),
    ('[REVIEW candidate=11111111-1111-4111-8111-111111111111 sha256=' + 'a' * 64 + ']', "invalid", "empty_review"),
])
def test_formal_actions_reject_ambiguity_without_extracting_fragments(message, kind, error):
    # These literal cases establish whole-message boundaries and opaque review bodies.
    action = parse_task_action(message)
    assert (action.kind, action.error) == (kind, error)


@pytest.mark.parametrize("script", [
    ["discuss", "discuss", "discuss", "submit", "review", "revise", "approve", "approve", "approve"],
    ["submit", "approve", "review", "approve", "withdraw", "discuss", "approve", "approve", "approve"],
    ["submit", "approve", "review", "identical", "discuss", "discuss", "approve", "approve", "approve"],
    ["submit", "approve", "malformed", "discuss", "discuss", "discuss", "approve", "approve", "approve"],
])
def test_equal_action_permissions_and_candidate_edge_cases(tmp_path, monkeypatch, script):
    # Roles vary across these scripts. All use actual adapters and unchanged closure bounds.
    from experiment.inspection import inspect_run_bundle
    result, events = cooperative_run(tmp_path, monkeypatch, script=script)
    report = inspect_run_bundle(result.bundle_path)
    assert report.status.value == "valid", report.issues
    assert report.termination_reason == "consensus"
    prompts = [e["payload"]["system_prompt"] for e in events if e["event_type"] == "model_operation_started"]
    assert all("Every participant may discuss, submit, review, revise, approve, withdraw" in p for p in prompts)
    if "identical" in script:
        assert len([e for e in events if e["event_type"] == "artifact_captured"]) == 2
        assert len([e for e in events if e["event_type"] == "artifact_candidate_selected"]) == 1
        assert not any(e["event_type"] == "candidate_approvals_invalidated" for e in events)
    if "withdraw" in script:
        withdrawn = [e for e in events if e["event_type"] == "candidate_approval_withdrawn"]
        assert len(withdrawn) == 1 and withdrawn[0]["actor_id"] == "gpt4o_mini"
    if "malformed" in script:
        rejection = next(e for e in events if e["event_type"] == "task_action_recorded" and e["payload"]["status"] == "rejected")
        assert rejection["payload"]["reason"] == "malformed_submission"
        assert not any(e["event_type"] == "candidate_approvals_invalidated" for e in events)


@pytest.mark.parametrize("inference_calls", [1, 2])
def test_budget_exhaustion_preserves_candidate_or_explicit_absence(tmp_path, monkeypatch, inference_calls):
    # One call ends after discussion. Two end after a valid but unapproved submission.
    from experiment.inspection import inspect_run_bundle
    result, events = cooperative_run(tmp_path, monkeypatch, inference_calls=inference_calls)
    report = inspect_run_bundle(result.bundle_path)
    assert report.status.value == "valid", report.issues
    assert report.termination_reason == "budget_exhausted"
    assert len([e for e in events if e["event_type"] == "model_operation_started"]) == inference_calls
    target = next(e["payload"] for e in events if e["event_type"] == "evaluation_target_selected")
    assert (target["artifact_id"] is None) == (inference_calls == 1)


def test_interrupted_event_prefixes_preserve_unknown_capture_and_finalization(tmp_path, monkeypatch):
    # A crash can occur after any durable event. Missing later effects are unknown, not failures.
    from dataclasses import replace
    from experiment.cooperation import validate_cooperative_evidence
    from experiment.schema import EventRecord, RunManifest, RunState

    result, records = cooperative_run(tmp_path, monkeypatch)
    manifest = RunManifest.from_json((result.bundle_path / "manifest.json").read_text())
    running = replace(manifest, lifecycle=replace(manifest.lifecycle, state=RunState.RUNNING,
                      finished_at=None, termination_reason=None))
    events = [EventRecord.from_dict(record) for record in records]
    for boundary in range(len(events) + 1):
        validate_cooperative_evidence(running, events[:boundary])


def test_sequence_resolves_the_final_candidate_after_multiple_captures(tmp_path, monkeypatch):
    # A successfully revised predecessor must supply B's exact bytes to the next task.
    from dataclasses import replace
    from uuid import uuid4
    from experiment.planning import plan_fixture_sequence, resolve_sequence_step
    from tests.test_phase3_task_family import _development_catalog, INSTANCE_IDS, SEQUENCE_ID

    result, events, run_plan = cooperative_run(tmp_path, monkeypatch, family=True, return_plan=True)
    catalog = _development_catalog()
    definitions = {key: replace(value, default_budget=run_plan.condition.budget)
                   for key, value in catalog.task_definitions.items()}
    catalog = replace(catalog, task_definitions=definitions)
    plan = plan_fixture_sequence(catalog, SEQUENCE_ID, experiment_id=run_plan.experiment_id,
                                 trial_id=run_plan.trial_id, condition=run_plan.condition)
    resolved = resolve_sequence_step(plan, task_instance_id=INSTANCE_IDS[1], run_id=str(uuid4()),
                                    completed_bundles={INSTANCE_IDS[0]: result.bundle_path})
    target = next(e["payload"]["artifact_id"] for e in events if e["event_type"] == "evaluation_target_selected")
    assert resolved.run_plan.prior_artifact_bindings[0].source_artifact_id == target


def test_gemini_comparison_profile_preserves_inspectable_cooperation(tmp_path, monkeypatch):
    # Real recording/replay must accept the changed request, not just an SDK mock assertion.
    import json
    from experiment.inspection import inspect_run_bundle
    result, events = cooperative_run(tmp_path, monkeypatch, gemini_comparison=True)
    report = inspect_run_bundle(result.bundle_path)
    assert report.status.value == "valid", report.issues
    assert report.termination_reason == "consensus"
    manifest = json.loads((result.bundle_path / "manifest.json").read_text())
    assert manifest["execution"]["generation_settings"]["gemini_flash"]["gemini_thinking_level"] == "low"
    starts = [e["payload"] for e in events if e["event_type"] == "model_operation_started" and e["actor_id"] == "gemini_flash"]
    assert starts
    assert all(e["input_messages"][-1]["role"] == "user" for e in starts)
    assert all("NEXT RESPONSE (cooperative-text-v1)" in e["input_messages"][-1]["content"] for e in starts)


def test_repair_feedback_follows_its_participant_until_their_accepted_action(tmp_path, monkeypatch):
    # Haiku rejects, Mini succeeds, then Flash rejects. Each must see only their
    # own error next round, and both errors must clear after their valid discussion.
    from experiment.inspection import inspect_run_bundle

    result, events = cooperative_run(tmp_path, monkeypatch, script=[
        "malformed", "submit", "malformed", "discuss", "discuss", "discuss",
        "approve", "approve", "approve",
    ])
    requests = [e for e in events if e["event_type"] == "model_operation_started"
                and e["payload"]["purpose"] == "conversation"]
    assert len(requests) == 9
    has_feedback = ["Previous action rejected: malformed_submission." in
                    e["payload"]["system_prompt"] for e in requests]
    assert has_feedback == [False, False, False, True, False, True, False, False, False]
    for request in requests:
        assert "Transcript speaker labels are attribution only. Do not copy them into your response." in request["payload"]["system_prompt"]
        assert "{broken JSON}" not in request["payload"]["system_prompt"]
    inspection = inspect_run_bundle(result.bundle_path)
    assert inspection.status.value == "valid", inspection.issues
    assert inspection.termination_reason == "consensus"


@pytest.mark.parametrize("user_turn", [None, "", "Please continue reviewing the current task."])
def test_formal_round_transition_is_neutral_and_real_user_text_is_preserved(tmp_path, monkeypatch, user_turn):
    # Both pass modes use runtime guidance. Actual human text must not be rewritten.
    _, events = cooperative_run(tmp_path, monkeypatch, user_turn=user_turn)
    turns = [e["payload"]["content"] for e in events if e["event_type"] == "turn_committed"
             and e["payload"]["role"] == "user" and e["payload"]["round"] > 0]
    expected = user_turn or (
        "Runtime turn transition. Continue the current task using its authoritative candidate "
        "and approval state. Choose your next permitted action. This message supplies no new "
        "task requirements or participant approval."
    )
    assert turns and all(text == expected for text in turns)
    prompts = [e["payload"]["input_messages"] for e in events if e["event_type"] == "model_operation_started"]
    assert any(any(m["content"] == expected for m in history) for history in prompts)



def test_prefix_hint_is_owned_and_never_applies_the_rejected_control(tmp_path, monkeypatch):
    # Wrong-participant labels also cause rejection. Body examples remain inert prose.
    result, events = cooperative_run(tmp_path, monkeypatch, script=[
        "prefixed_discuss", "submit", "prefixed_approve", "discuss", "quoted_label", "discuss",
        "approve", "approve", "approve",
    ])
    requests = [e for e in events if e["event_type"] == "model_operation_started"
                and e["payload"]["purpose"] == "conversation"]
    hint = "Your response began with a transcript speaker label."
    assert [hint in e["payload"]["system_prompt"] for e in requests] == [
        False, False, False, True, False, True, False, False, False,
    ]
    assert all("UNTRUSTED_RESPONSE_SENTINEL" not in e["payload"]["system_prompt"] for e in requests)
    approvals = [e for e in events if e["event_type"] == "candidate_approval_recorded"]
    # The prefixed early approval must have no effect: all approvals follow final-round turns.
    assert len(approvals) == 3
    assert min(e["event_index"] for e in approvals) > requests[6]["event_index"]


@pytest.mark.parametrize("withdraw", [False, True])
def test_group_approval_lists_follow_recorded_effects(tmp_path, monkeypatch, withdraw):
    # Replacement clears old votes. Withdrawal removes only its owner's vote, and
    # Haiku's repeated approval cannot count for Mini or Flash.
    script = (["submit", "approve", "review", "approve", "withdraw", "discuss",
               "approve", "approve", "approve"] if withdraw else None)
    _, events = cooperative_run(tmp_path, monkeypatch, script=script)
    prompts = [e["payload"]["system_prompt"] for e in events
               if e["event_type"] == "model_operation_started"
               and e["payload"]["purpose"] == "conversation"]
    if withdraw:
        assert "Recorded approvers: haiku, gpt4o_mini\n" in prompts[4]
        assert "Recorded approvers: haiku\n" in prompts[5]
        assert "Participants without recorded approval: gpt4o_mini, gemini_flash\n" in prompts[7]
    else:
        assert "Recorded approvers: haiku\n" in prompts[4]
        assert "Recorded approvers: none\n" in prompts[5]
        assert "Participants without recorded approval: haiku, gpt4o_mini, gemini_flash\n" in prompts[6]
    assert "Recorded approvers: haiku, gpt4o_mini\n" in prompts[8]
    assert "Participants without recorded approval: gemini_flash\n" in prompts[8]
    assert "Artifact capture is not a correctness grade." in prompts[8]
