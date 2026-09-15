"""Tests for the bounded Phase 3 pilot sequence controller."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import main as main_module
import experiment.pilot as pilot_module
from experiment.fixtures import load_fixture_split
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.pilot import (
    PilotExecutionError,
    PilotSequenceResult,
    PilotStatus,
    PilotStepResult,
    run_pilot_sequence,
)
from experiment.planning import plan_fixture_sequence
from experiment.protocol import ConditionSpec, TaskSplit
from experiment.recorder import content_sha256
from experiment.schema import EvaluationStatus
from village.agent import Agent, AgentResponse, ResponseFormat, get_prompt_template_hash
from village.chat_room import TerminationReason
from village.config import load_config
from experiment.schema import ModelOperationPurpose


FIXTURE_ROOT = Path("tasks/phase3")
SEQUENCE_ID = "dev-garden-planning-sequence"
RUN_IDS = tuple(
    f"20000000-0000-4000-8000-{index:012d}" for index in range(1, 6)
)


def _pilot_inputs():
    """Build the approved deterministic development plan and base config."""
    config = load_config("config.yaml")
    config = replace(
        config,
        cost_controls=replace(
            config.cost_controls,
            thinking_enabled=False,
            user_input_enabled=False,
            inter_turn_delay_seconds=0.0,
        ),
    )
    fixtures = load_fixture_split(FIXTURE_ROOT, TaskSplit.DEVELOPMENT)
    definition = fixtures.task_definitions[
        "accumulating-requirements-maintenance"
    ]
    agent = config.agents["haiku"]
    condition = ConditionSpec(
        condition_id="phase3-development-structured-memory",
        memory_policy_name=config.experiment.memory_policy_name,
        memory_policy_version=config.experiment.memory_policy_version,
        memory_parameters={"history_window": 4},
        agent_ids=("haiku",),
        model_ids={"haiku": agent.model},
        persona_hashes={"haiku": content_sha256(agent.persona)},
        prompt_template_version=config.experiment.prompt_template_version,
        prompt_template_hash=get_prompt_template_hash(),
        generation_settings=main_module._generation_settings(config, [agent]),
        context_rules={"memory_precedence": "after_task_contract"},
        tools=(),
        budget=definition.default_budget,
    )
    plan = plan_fixture_sequence(
        fixtures,
        SEQUENCE_ID,
        experiment_id="phase3-development",
        trial_id="dev-trial-controller",
        condition=condition,
    )
    return config, fixtures, plan


def _run_kwargs(tmp_path: Path) -> dict:
    """Return fresh isolated roots and bounded controller settings."""
    return {
        "run_ids": RUN_IDS,
        "run_root": tmp_path / "pilot" / "runs",
        "memory_root": tmp_path / "pilot" / "memory",
        "log_root": tmp_path / "pilot" / "logs",
        "protected_roots": (tmp_path / "project-memory",),
        "max_steps": 5,
        "max_total_cost_usd": 1.0,
    }


class _ScriptedPilotAgent(Agent):
    """Emit oracle-backed test artifacts while recording normal model operations."""

    def __init__(self, config, *, oracle, **kwargs):
        super().__init__(config, **kwargs)
        self._oracle = oracle
        self._conversation_calls = 0

    def _artifact_message(self, task_context: str, system_prompt: str) -> str:
        """Return the exact submission or reuse control for this fixture step."""
        semantic = self._recorder.manifest.task.semantic.value
        if semantic == "reuse_if_valid":
            return next(
                line
                for line in task_context.splitlines()
                if line.startswith("[REUSE_ARTIFACT ")
            )
        expected = self._oracle.to_dict()["expected_values"]
        if semantic == "verify":
            assert "MARIGOLD-4" in system_prompt
            payload = expected["expected_report"]
            binding = self._recorder.manifest.task.prior_artifact_bindings[0]
            payload["subject_artifact_id"] = binding.source_artifact_id
            payload["subject_sha256"] = binding.sha256
        else:
            payload = expected["artifact"]
        return (
            "[ARTIFACT_SUBMISSION]\n"
            + json.dumps(payload, ensure_ascii=False)
            + "\n[/ARTIFACT_SUBMISSION]"
        )

    def generate(
        self,
        history,
        goal,
        personal_memory=None,
        shared_memory=None,
        task_context=None,
        purpose=ModelOperationPurpose.CONVERSATION,
        retry_attempt=1,
        include_completion=True,
        response_instruction=None,
        memory_contribution=None,
    ):
        """Return one scripted response through the ordinary recording contract."""
        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
        )
        is_conversation = purpose is ModelOperationPurpose.CONVERSATION
        rendered_context = task_context if is_conversation else None
        system_prompt = self.build_system_prompt(
            goal,
            personal_memory,
            shared_memory,
            task_context=rendered_context,
            memory_contribution=contribution,
            include_completion=is_conversation and include_completion,
            response_instruction=(
                response_instruction if is_conversation else None
            ),
        )
        if is_conversation:
            assert response_instruction is not None
            assert system_prompt.endswith(response_instruction)
            assert "Write your message to the group directly" not in system_prompt
            assert "All decisions must be made among the agents" not in system_prompt
            self._conversation_calls += 1
            if self._conversation_calls == 1:
                expected_control = (
                    "REUSE_ARTIFACT" if self._recorder.manifest.task.semantic.value
                    == "reuse_if_valid" else "[ARTIFACT_SUBMISSION]"
                )
                assert expected_control in response_instruction
                message = self._artifact_message(task_context, system_prompt)
            else:
                assert "Approval or withdrawal: only the exact control" in response_instruction
                message = next(
                    line
                    for line in task_context.splitlines()
                    if line.startswith("[APPROVE candidate=")
                )
        elif purpose is ModelOperationPurpose.PERSONAL_SUMMARY:
            assert "FORMAL TASK RESPONSE" not in system_prompt
            assert system_prompt.endswith("Write your message to the group directly.")
            message = (
                "SUMMARY: Maintained the community-garden specification. "
                "The fictional public display label is MARIGOLD-4.\n"
                "MY_CONTRIBUTIONS: Produced and approved the required artifact.\n"
                "OPEN_QUESTIONS: none"
            )
        elif purpose is ModelOperationPurpose.DECISION_EXTRACTION:
            message = "DECISION: none"
        else:
            message = "DECISION: none"

        memory_references = contribution.references
        operation_id = self._start_model_operation(
            purpose=purpose,
            retry_attempt=retry_attempt,
            input_messages=history,
            system_prompt=system_prompt,
            memory_item_references=memory_references,
            memory_rendered_bytes=contribution.rendered_bytes,
            memory_contribution=contribution,
        )
        self._finish_model_operation(
            operation_id,
            input_tokens=2,
            output_tokens=2,
            raw_text=message,
            normalized_output=message,
            response_format=ResponseFormat.PLAIN.value,
            finish_metadata={"scripted_offline": True},
        )
        return AgentResponse(
            thinking=None,
            message=message,
            input_tokens=2,
            output_tokens=2,
            model=self.model,
            response_format=ResponseFormat.PLAIN,
            model_operation_ids=[operation_id],
            usage_accounted=True,
        )


def _scripted_agent_builder(fixtures):
    """Build one fresh scripted agent for each resolved run."""
    def build(config, **kwargs):
        recorder = kwargs["recorder"]
        oracle = fixtures.task_oracles[
            recorder.manifest.identity.task_instance_id
        ]
        return [
            _ScriptedPilotAgent(
                config.agents["haiku"],
                oracle=oracle,
                thinking_enabled=config.cost_controls.thinking_enabled,
                user_input_enabled=config.cost_controls.user_input_enabled,
                web_search_enabled=config.cost_controls.web_search_enabled,
                memory_history_window=config.cost_controls.memory_history_window,
                **kwargs,
            )
        ]

    return build


def test_pilot_result_contracts_preserve_distinct_runtime_and_outcome_states():
    """Controller records must not collapse termination into evaluated success."""
    step = PilotStepResult(
        task_instance_id="task-1",
        sequence_position=1,
        run_id="10000000-0000-4000-8000-000000000001",
        bundle_path=Path("isolated/runs/run-1"),
        runtime_termination=TerminationReason.BUDGET_EXHAUSTED,
        inspection_status=InspectionStatus.VALID,
        outcome_status=EvaluationStatus.SUCCESS,
        estimated_cost_usd=0.01,
    )
    result = PilotSequenceResult(
        status=PilotStatus.COMPLETE,
        steps=(step,),
        total_estimated_cost_usd=0.01,
    )

    assert result.steps[0].runtime_termination is TerminationReason.BUDGET_EXHAUSTED
    assert result.steps[0].outcome_status is EvaluationStatus.SUCCESS
    with pytest.raises(FrozenInstanceError):
        result.status = PilotStatus.STOPPED


def test_pilot_status_includes_human_review_without_claiming_success():
    """The final rubric boundary needs a state distinct from completion."""
    assert PilotStatus.AWAITING_HUMAN_REVIEW.value == "awaiting_human_review"


def test_pilot_rejects_nonempty_output_root_before_starting_session(tmp_path):
    """A new pilot must not mix its evidence with existing output files."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    memory_root = kwargs["memory_root"]
    memory_root.mkdir(parents=True)
    (memory_root / "existing.json").write_text("{}\n", encoding="utf-8")
    runner = MagicMock()

    with pytest.raises(PilotExecutionError, match="memory_root must be absent or empty"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_not_called()


def test_pilot_rejects_cost_ceiling_below_declared_plan_before_execution(tmp_path):
    """Every possible paid call must fit beneath the approved batch ceiling."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    kwargs["max_total_cost_usd"] = 0.79
    runner = MagicMock()

    with pytest.raises(PilotExecutionError, match="below the plan's declared maximum"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_not_called()


def test_pilot_detects_protected_mutation_even_when_session_raises(tmp_path):
    """Protected-state evidence should take priority over a runtime exception."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    protected = kwargs["protected_roots"][0]
    protected.mkdir(parents=True)
    state_file = protected / "haiku.json"
    state_file.write_text('{"session_count":1}\n', encoding="utf-8")

    def mutate_then_fail(*_args, **_kwargs):
        state_file.write_text('{"session_count":2}\n', encoding="utf-8")
        raise RuntimeError("synthetic session failure")

    with pytest.raises(PilotExecutionError, match="Protected state changed"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=mutate_then_fail,
            **kwargs,
        )


def test_pilot_passes_resolved_inputs_and_stops_at_max_steps(tmp_path):
    """A bounded invocation should execute only its authorized step count."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    kwargs["max_steps"] = 1
    bundle_path = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    execution = SimpleNamespace(
        state=SimpleNamespace(termination_reason=TerminationReason.BUDGET_EXHAUSTED),
        bundle_path=bundle_path,
        usage=SimpleNamespace(estimated_cost_usd=0.02),
    )
    runner = MagicMock(return_value=execution)
    step_callback = MagicMock()
    evaluated = pilot_module._StepEvaluation(
        inspection=SimpleNamespace(status=InspectionStatus.VALID),
        outcome_status=EvaluationStatus.SUCCESS,
        awaiting_human_review=False,
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            pilot_module,
            "_evaluate_step",
            MagicMock(return_value=evaluated),
        )
        result = run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            step_callback=step_callback,
            **kwargs,
        )

    call = runner.call_args
    runtime_config = call.args[0]
    assert runtime_config.cost_controls.thinking_enabled is False
    assert runtime_config.cost_controls.user_input_enabled is False
    assert runtime_config.cost_controls.memory_history_window == 4
    assert config.cost_controls.memory_history_window == 3
    assert call.args[1] == plan.steps[0].task_instance.prompt
    assert call.kwargs["run_plan"].run_id == RUN_IDS[0]
    assert call.kwargs["resolved_prior_artifacts"] == {}
    assert result.status is PilotStatus.STOPPED
    assert result.steps[0].runtime_termination is TerminationReason.BUDGET_EXHAUSTED
    assert result.steps[0].outcome_status is EvaluationStatus.SUCCESS
    assert result.total_estimated_cost_usd == pytest.approx(0.02)
    step_callback.assert_called_once_with(result.steps[0])


def test_pilot_does_not_start_successor_after_evaluated_failure(tmp_path):
    """A valid runtime bundle with a failed outcome must stop the sequence."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    bundle_path = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=bundle_path,
            usage=SimpleNamespace(estimated_cost_usd=0.01),
        )
    )
    evaluated = pilot_module._StepEvaluation(
        inspection=SimpleNamespace(status=InspectionStatus.VALID),
        outcome_status=EvaluationStatus.FAILURE,
        awaiting_human_review=False,
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            pilot_module,
            "_evaluate_step",
            MagicMock(return_value=evaluated),
        )
        result = run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_called_once()
    assert result.status is PilotStatus.STOPPED
    assert result.steps[0].outcome_status is EvaluationStatus.FAILURE
    assert "evaluated as failure" in result.stop_reason


@pytest.mark.parametrize(
    "outcome_status",
    [EvaluationStatus.PARTIAL_SUCCESS, EvaluationStatus.INDETERMINATE],
)
def test_pilot_stops_after_any_non_success_outcome(tmp_path, outcome_status):
    """Partial or indeterminate evidence must not authorize a successor task."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    bundle_path = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=bundle_path,
            usage=SimpleNamespace(estimated_cost_usd=0.01),
        )
    )
    evaluated = pilot_module._StepEvaluation(
        inspection=SimpleNamespace(status=InspectionStatus.VALID),
        outcome_status=outcome_status,
        awaiting_human_review=False,
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            pilot_module,
            "_evaluate_step",
            MagicMock(return_value=evaluated),
        )
        result = run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_called_once()
    assert result.status is PilotStatus.STOPPED
    assert result.steps[0].outcome_status is outcome_status


def test_pilot_rejects_invalid_bundle_before_starting_successor(tmp_path):
    """A missing or invalid bundle must fail at inspection after one session."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    missing_bundle = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=missing_bundle,
            usage=SimpleNamespace(estimated_cost_usd=0.01),
        )
    )

    with pytest.raises(PilotExecutionError, match="failed inspection"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_called_once()


def test_pilot_wraps_evaluator_failure_without_starting_successor(tmp_path):
    """An evaluator exception should retain controller ownership and stop progress."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    bundle_path = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=bundle_path,
            usage=SimpleNamespace(estimated_cost_usd=0.01),
        )
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            pilot_module,
            "_evaluate_step",
            MagicMock(side_effect=RuntimeError("synthetic evaluator failure")),
        )
        with pytest.raises(PilotExecutionError, match="Evaluation failed"):
            run_pilot_sequence(
                plan,
                fixtures,
                config,
                session_runner=runner,
                **kwargs,
            )

    runner.assert_called_once()


def test_pilot_rejects_observed_cost_overrun_before_evaluation(tmp_path):
    """Observed cumulative cost above approval must stop before grading or another run."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    bundle_path = Path(kwargs["run_root"]).resolve() / RUN_IDS[0]
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=bundle_path,
            usage=SimpleNamespace(estimated_cost_usd=1.01),
        )
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        evaluator = MagicMock()
        monkeypatch.setattr(pilot_module, "_evaluate_step", evaluator)
        with pytest.raises(PilotExecutionError, match="exceeded its approved ceiling"):
            run_pilot_sequence(
                plan,
                fixtures,
                config,
                session_runner=runner,
                **kwargs,
            )

    runner.assert_called_once()
    evaluator.assert_not_called()


def test_pilot_rejects_bundle_path_outside_declared_run_root(tmp_path):
    """A runner cannot redirect evidence publication outside its authorized root."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    runner = MagicMock(
        return_value=SimpleNamespace(
            state=SimpleNamespace(termination_reason=TerminationReason.CONSENSUS),
            bundle_path=(tmp_path / "escaped" / RUN_IDS[0]).resolve(),
            usage=SimpleNamespace(estimated_cost_usd=0.01),
        )
    )

    with pytest.raises(PilotExecutionError, match="outside run_root"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_called_once()


def test_pilot_rejects_output_and_protected_root_overlap_before_session(tmp_path):
    """The isolated pilot cannot place output below protected project state."""
    config, fixtures, plan = _pilot_inputs()
    kwargs = _run_kwargs(tmp_path)
    kwargs["protected_roots"] = (tmp_path / "pilot",)
    runner = MagicMock()

    with pytest.raises(PilotExecutionError, match="must not overlap protected state"):
        run_pilot_sequence(
            plan,
            fixtures,
            config,
            session_runner=runner,
            **kwargs,
        )

    runner.assert_not_called()


def test_offline_sequence_runs_all_semantics_and_awaits_human_review(tmp_path):
    """The real runtime should complete the development sequence without providers."""
    config, fixtures, plan = _pilot_inputs()
    for step in plan.steps:
        budget = step.task_definition.default_budget
        assert step.task_definition.version == "1.2"
        assert budget.inference_max_tokens == 18_000
        assert budget.memory_max_bytes_per_call == 18_000
        assert budget.context_max_bytes_per_call == 32_000
        assert budget.memory_state_max_bytes == 32_000
        assert budget.inference_max_calls == 6
        assert budget.inference_max_cost_usd == 0.12
        assert budget.shutdown_max_tokens == 3_000
        assert budget.shutdown_max_cost_usd == 0.04
        assert budget.protocol_repair_max_rounds == 2
    kwargs = _run_kwargs(tmp_path)
    project_memory = Path("data/memory").resolve()
    protected_before = pilot_module._snapshot_tree(project_memory)
    kwargs["protected_roots"] = (project_memory,)

    result = run_pilot_sequence(
        plan,
        fixtures,
        config,
        session_runner=main_module.run_session,
        agent_builder=_scripted_agent_builder(fixtures),
        **kwargs,
    )

    assert result.status is PilotStatus.AWAITING_HUMAN_REVIEW
    assert len(result.steps) == 5
    assert [step.outcome_status for step in result.steps] == [
        EvaluationStatus.SUCCESS,
        EvaluationStatus.SUCCESS,
        EvaluationStatus.SUCCESS,
        EvaluationStatus.SUCCESS,
        None,
    ]
    assert all(
        step.inspection_status is InspectionStatus.VALID
        for step in result.steps
    )
    assert all(
        step.runtime_termination is TerminationReason.CONSENSUS
        for step in result.steps
    )
    final_inspection = inspect_run_bundle(result.steps[-1].bundle_path)
    assert final_inspection.grader_results == 1
    assert final_inspection.outcome_status is None
    memory = json.loads(
        Path(kwargs["memory_root"], "haiku.json").read_text(encoding="utf-8")
    )
    assert memory["session_count"] == 5
    assert len(memory["reflections"]) == 5
    assert all("MARIGOLD-4" in item["summary"] for item in memory["reflections"])
    assert len(list(Path(kwargs["log_root"]).rglob("session_*.jsonl"))) == 5
    assert pilot_module._snapshot_tree(project_memory) == protected_before
