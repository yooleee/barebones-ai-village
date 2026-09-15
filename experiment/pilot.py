"""Coordinate bounded Phase 3 sequences across existing runtime boundaries.

This module owns controller-level state and safety gates. It accepts an injected
single-session runner so experiment orchestration does not import the interactive
application entry point or construct provider clients during deterministic tests.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Protocol
from uuid import UUID

from experiment.evaluation import aggregate_outcome, run_deterministic_graders
from experiment.fixtures import LoadedFixtureSplit
from experiment.inspection import (
    InspectionStatus,
    RunInspection,
    inspect_run_bundle,
)
from experiment.planning import (
    SequencePlan,
    preflight_sequence,
    resolve_sequence_step,
)
from experiment.recorder import write_grader_result, write_outcome
from experiment.protocol import TaskDefinition, TaskOracle, TaskSplit
from experiment.schema import (
    EvaluationStatus,
    GraderStatus,
    RubricDefinition,
)
from village.config import Config
from village.cost_controller import UsageReport

if TYPE_CHECKING:
    from village.chat_room import SessionState, TerminationReason


class PilotExecutionError(RuntimeError):
    """Report a fail-closed controller or isolation failure."""


class PilotStatus(str, Enum):
    """Distinguish complete, human-review-blocked, and bounded stops."""

    COMPLETE = "complete"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    STOPPED = "stopped"


class SessionExecutionResult(Protocol):
    """Describe the structural result required from a single-session runner."""

    state: SessionState
    bundle_path: Path
    usage: UsageReport


SessionRunner = Callable[..., SessionExecutionResult]


@dataclass(frozen=True)
class PilotStepResult:
    """Summarize one inspected and evaluated sequence step."""

    task_instance_id: str
    sequence_position: int
    run_id: str
    bundle_path: Path
    runtime_termination: TerminationReason | None
    inspection_status: InspectionStatus
    outcome_status: EvaluationStatus | None
    estimated_cost_usd: float


@dataclass(frozen=True)
class PilotSequenceResult:
    """Return bounded sequence progress without rewriting run-bundle evidence."""

    status: PilotStatus
    steps: tuple[PilotStepResult, ...]
    total_estimated_cost_usd: float
    stop_reason: str | None = None


@dataclass(frozen=True)
class _TreeSnapshot:
    """Identify one protected path and every regular file below it."""

    exists: bool
    is_directory: bool
    files: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class _StepEvaluation:
    """Return post-publication inspection and any immutable outcome status."""

    inspection: RunInspection
    outcome_status: EvaluationStatus | None
    awaiting_human_review: bool


def _resolved_path(path: str | Path, field_name: str) -> Path:
    """Return one absolute normalized path or reject an invalid path value."""
    if not isinstance(path, (str, Path)) or not str(path).strip():
        raise PilotExecutionError(f"{field_name} must be a nonempty path.")
    return Path(path).expanduser().resolve()


def _paths_overlap(left: Path, right: Path) -> bool:
    """Return whether either normalized path contains the other."""
    return left == right or left in right.parents or right in left.parents


def _is_within(path: Path, root: Path) -> bool:
    """Return whether a normalized path is equal to or below a root."""
    return path == root or root in path.parents


def _require_fresh_root(path: Path, field_name: str) -> None:
    """Require an absent or empty directory before a new bounded pilot."""
    if not path.exists():
        return
    if not path.is_dir():
        raise PilotExecutionError(f"{field_name} must be a directory.")
    try:
        populated = next(path.iterdir(), None) is not None
    except OSError as exc:
        raise PilotExecutionError(f"Cannot inspect {field_name}: {exc}") from exc
    if populated:
        raise PilotExecutionError(f"{field_name} must be absent or empty.")


def _snapshot_tree(path: Path) -> _TreeSnapshot:
    """Hash a protected file tree without retaining its content."""
    if not path.exists():
        return _TreeSnapshot(False, False, ())
    if path.is_file():
        return _TreeSnapshot(
            True,
            False,
            ((path.name, hashlib.sha256(path.read_bytes()).hexdigest()),),
        )
    if not path.is_dir():
        raise PilotExecutionError(f"Protected path {path} is not a file or directory.")
    try:
        files = tuple(
            (
                item.relative_to(path).as_posix(),
                hashlib.sha256(item.read_bytes()).hexdigest(),
            )
            for item in sorted(path.rglob("*"))
            if item.is_file()
        )
    except OSError as exc:
        raise PilotExecutionError(f"Cannot snapshot protected path {path}: {exc}") from exc
    return _TreeSnapshot(True, True, files)


def _require_protected_unchanged(
    baselines: tuple[tuple[Path, _TreeSnapshot], ...],
) -> None:
    """Stop when any protected path differs from its pre-pilot bytes."""
    changed = [path for path, before in baselines if _snapshot_tree(path) != before]
    if changed:
        rendered = ", ".join(str(path) for path in changed)
        raise PilotExecutionError(f"Protected state changed during pilot: {rendered}.")


def planned_cost_ceiling(plan: SequencePlan, *, max_steps: int | None = None) -> float:
    """Sum executable condition-cost limits for the authorized sequence prefix.

    Args:
        plan: Resolved sequence with the condition budget used by each session.
        max_steps: Optional number of steps to include, otherwise the full sequence.
    Returns:
        Sum of declared cost gates in USD, not an invoice guarantee.
    Why:
        Group conditions can explicitly override single-agent fixture defaults.
        Counting unscheduled steps would misrepresent a bounded prefix run.
    """
    count = len(plan.steps) if max_steps is None else max_steps
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(plan.steps):
        raise PilotExecutionError("Costed step count must be within the planned sequence.")
    total = 0.0
    for _ in plan.steps[:count]:
        budget = plan.condition.budget
        for purpose in ("inference", "shutdown", "evaluation", "tool"):
            calls = getattr(budget, f"{purpose}_max_calls")
            cost = getattr(budget, f"{purpose}_max_cost_usd")
            if calls > 0 and cost is None:
                raise PilotExecutionError(
                    f"{purpose} cost must be bounded for every pilot step."
                )
            total += float(cost or 0.0)
    return total


def _validate_run_ids(run_ids: tuple[str, ...], expected_count: int) -> None:
    """Require one distinct preassigned UUID for every planned sequence step."""
    if not isinstance(run_ids, tuple) or len(run_ids) != expected_count:
        raise PilotExecutionError(
            "run_ids must contain one preassigned UUID per sequence step."
        )
    if len(set(run_ids)) != len(run_ids):
        raise PilotExecutionError("run_ids must not contain duplicates.")
    for run_id in run_ids:
        try:
            UUID(run_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise PilotExecutionError("Every run ID must be a valid UUID.") from exc


def _prompt_mode(plan: SequencePlan, field_name: str) -> bool:
    """Read one uniform boolean prompt mode from per-agent settings."""
    values = {
        settings.get(field_name) if isinstance(settings, dict) else None
        for settings in plan.condition.to_dict()["generation_settings"].values()
    }
    if len(values) != 1 or not all(isinstance(value, bool) for value in values):
        raise PilotExecutionError(
            f"condition generation settings must declare uniform {field_name}."
        )
    return values.pop()


def _runtime_config(
    base_config: Config,
    plan: SequencePlan,
    task_instance_id: str,
    run_root: Path,
) -> Config:
    """Derive one isolated in-memory runtime configuration from the plan."""
    try:
        step = next(
            item
            for item in plan.steps
            if item.task_instance.task_instance_id == task_instance_id
        )
    except StopIteration as exc:
        raise PilotExecutionError("Resolved task is absent from the sequence plan.") from exc
    unknown_agents = set(plan.condition.agent_ids) - set(base_config.agents)
    if unknown_agents:
        raise PilotExecutionError("The condition names an agent absent from config.")
    agents = {
        name: replace(agent, enabled=name in plan.condition.agent_ids)
        for name, agent in base_config.agents.items()
    }
    active_order = tuple(name for name, agent in agents.items() if agent.enabled)
    if active_order != plan.condition.agent_ids:
        raise PilotExecutionError(
            "Condition agent order differs from configuration declaration order."
        )
    history_window = plan.condition.memory_parameters.get("history_window")
    if (
        isinstance(history_window, bool)
        or not isinstance(history_window, int)
        or history_window < 0
    ):
        raise PilotExecutionError(
            "condition memory_parameters.history_window must be a nonnegative integer."
        )
    controls = replace(
        base_config.cost_controls,
        thinking_enabled=_prompt_mode(plan, "thinking_enabled"),
        user_input_enabled=_prompt_mode(plan, "user_input_enabled"),
        memory_history_window=history_window,
    )
    experiment = replace(
        base_config.experiment,
        run_root=str(run_root),
        experiment_id=plan.experiment_id,
        task_definition_id=step.task_definition.task_definition_id,
        task_definition_version=step.task_definition.version,
        condition_id=plan.condition.condition_id,
        task_semantic=step.task_instance.semantic.value,
        prior_references=list(step.task_instance.prior_artifact_references),
        memory_policy_name=plan.condition.memory_policy_name,
        memory_policy_version=plan.condition.memory_policy_version,
        prompt_template_version=plan.condition.prompt_template_version,
    )
    return replace(
        base_config,
        agents=agents,
        cost_controls=controls,
        experiment=experiment,
    )


def _require_valid_inspection(
    bundle_path: Path,
    *,
    expected_run_id: str,
) -> RunInspection:
    """Inspect one bundle and reject invalid identity or evidence."""
    report = inspect_run_bundle(bundle_path)
    if report.status is not InspectionStatus.VALID:
        raise PilotExecutionError(
            f"Run bundle failed inspection with status {report.status.value}."
        )
    if report.run_id != expected_run_id:
        raise PilotExecutionError("Run bundle ID differs from its preassigned ID.")
    return report


def _evaluate_step(
    bundle_path: Path,
    *,
    expected_run_id: str,
    definition: TaskDefinition,
    oracle: TaskOracle,
    rubric: RubricDefinition | None,
) -> _StepEvaluation:
    """Publish deterministic evidence and a finalizable aggregate outcome."""
    before_evaluation = _require_valid_inspection(
        bundle_path,
        expected_run_id=expected_run_id,
    )
    if before_evaluation.grader_results or before_evaluation.outcome_status is not None:
        raise PilotExecutionError("Session runner returned pre-evaluated evidence.")
    grader_results = run_deterministic_graders(
        bundle_path,
        definition,
        oracle,
    )
    for result in grader_results:
        write_grader_result(bundle_path, result)

    deterministic_passed = all(
        result.status is GraderStatus.PASSED for result in grader_results
    )
    if rubric is not None and deterministic_passed:
        return _StepEvaluation(
            inspection=_require_valid_inspection(
                bundle_path,
                expected_run_id=expected_run_id,
            ),
            outcome_status=None,
            awaiting_human_review=True,
        )

    outcome = aggregate_outcome(
        bundle_path,
        definition,
        oracle,
        grader_results,
        rubric=rubric,
    )
    write_outcome(bundle_path, outcome)
    return _StepEvaluation(
        inspection=_require_valid_inspection(
            bundle_path,
            expected_run_id=expected_run_id,
        ),
        outcome_status=outcome.status,
        awaiting_human_review=False,
    )


def run_pilot_sequence(
    plan: SequencePlan,
    fixtures: LoadedFixtureSplit,
    base_config: Config,
    *,
    run_ids: tuple[str, ...],
    run_root: str | Path,
    memory_root: str | Path,
    log_root: str | Path,
    protected_roots: tuple[str | Path, ...],
    max_steps: int,
    max_total_cost_usd: float,
    session_runner: SessionRunner,
    agent_builder: Callable[..., object] | None = None,
    step_callback: Callable[[PilotStepResult], None] | None = None,
) -> PilotSequenceResult:
    """Execute a fresh bounded development sequence through existing seams.

    Args:
        plan: Validated condition-specific sequence plan.
        fixtures: Development catalog containing evaluator-only oracles.
        base_config: Loaded configuration used to construct per-step runtime config.
        run_ids: One distinct preassigned UUID for every planned step.
        run_root: Fresh root for all generated run bundles.
        memory_root: Fresh cumulative memory root shared only by this sequence.
        log_root: Fresh root for legacy JSONL transcripts.
        protected_roots: Existing project paths that must remain byte-identical.
        max_steps: Hard upper bound on sessions started by this invocation.
        max_total_cost_usd: Approved ceiling covering all declared step maxima.
        session_runner: Injected single-session function, normally ``run_session``.
        agent_builder: Optional provider-construction replacement for offline tests.
        step_callback: Optional observer called after each inspected, graded step.

    Returns:
        Immutable progress ending in completion, human review, or a bounded stop.

    Why:
        A synchronous fail-closed controller makes every transition depend on
        inspected and evaluated predecessor evidence. Runtime consensus alone
        never authorizes the next task.
    """
    if not isinstance(plan, SequencePlan):
        raise PilotExecutionError("plan must be a SequencePlan.")
    if not isinstance(fixtures, LoadedFixtureSplit):
        raise PilotExecutionError("fixtures must be a LoadedFixtureSplit.")
    if fixtures.split is not TaskSplit.DEVELOPMENT:
        raise PilotExecutionError("The initial pilot accepts development fixtures only.")
    if fixtures.index_sha256 != plan.fixture_index_sha256:
        raise PilotExecutionError("Fixture index differs from the planned sequence.")
    if fixtures.sequences.get(plan.sequence.sequence_id) != plan.sequence:
        raise PilotExecutionError("Fixture sequence differs from the planned sequence.")
    rubric_positions = [
        index
        for index, step in enumerate(plan.steps)
        if step.task_definition.rubric_id is not None
    ]
    if rubric_positions and rubric_positions != [len(plan.steps) - 1]:
        raise PilotExecutionError(
            "The initial pilot permits a human rubric only on its final step."
        )
    if _prompt_mode(plan, "thinking_enabled"):
        raise PilotExecutionError("The initial pilot requires prompted rationales disabled.")
    if _prompt_mode(plan, "user_input_enabled"):
        raise PilotExecutionError("The initial pilot requires autonomous user input mode.")
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
        raise PilotExecutionError("max_steps must be a positive integer.")
    if max_steps > len(plan.steps):
        raise PilotExecutionError("max_steps cannot exceed the sequence length.")
    if (
        isinstance(max_total_cost_usd, bool)
        or not isinstance(max_total_cost_usd, (int, float))
        or not math.isfinite(float(max_total_cost_usd))
        or max_total_cost_usd < 0
    ):
        raise PilotExecutionError("max_total_cost_usd must be finite and nonnegative.")
    _validate_run_ids(run_ids, len(plan.steps))
    planned_ceiling = planned_cost_ceiling(plan, max_steps=max_steps)
    if planned_ceiling > float(max_total_cost_usd):
        raise PilotExecutionError(
            "The approved total cost ceiling is below the plan's declared maximum."
        )
    if not callable(session_runner):
        raise PilotExecutionError("session_runner must be callable.")
    if step_callback is not None and not callable(step_callback):
        raise PilotExecutionError("step_callback must be callable when supplied.")

    resolved_run_root = _resolved_path(run_root, "run_root")
    resolved_memory_root = _resolved_path(memory_root, "memory_root")
    resolved_log_root = _resolved_path(log_root, "log_root")
    output_roots = (
        (resolved_run_root, "run_root"),
        (resolved_memory_root, "memory_root"),
        (resolved_log_root, "log_root"),
    )
    for index, (left, left_name) in enumerate(output_roots):
        _require_fresh_root(left, left_name)
        for right, right_name in output_roots[index + 1 :]:
            if _paths_overlap(left, right):
                raise PilotExecutionError(
                    f"{left_name} and {right_name} must not overlap."
                )
    if not isinstance(protected_roots, tuple) or not protected_roots:
        raise PilotExecutionError("protected_roots must contain at least one path.")
    protected = tuple(
        _resolved_path(path, f"protected_roots[{index}]")
        for index, path in enumerate(protected_roots)
    )
    for protected_path in protected:
        for output_path, output_name in output_roots:
            if _paths_overlap(protected_path, output_path):
                raise PilotExecutionError(
                    f"{output_name} must not overlap protected state."
                )
    baselines = tuple((path, _snapshot_tree(path)) for path in protected)

    completed_bundles: dict[str, Path] = {}
    step_results: list[PilotStepResult] = []
    total_cost = 0.0
    for index, step in enumerate(plan.steps[:max_steps]):
        task_instance_id = step.task_instance.task_instance_id
        preflight = preflight_sequence(
            plan,
            completed_bundles=completed_bundles,
        )
        if preflight.next_task_instance_id != task_instance_id:
            raise PilotExecutionError("Preflight did not authorize the next planned step.")
        resolved = resolve_sequence_step(
            plan,
            task_instance_id=task_instance_id,
            run_id=run_ids[index],
            completed_bundles=completed_bundles,
        )
        runtime_config = _runtime_config(
            base_config,
            plan,
            task_instance_id,
            resolved_run_root,
        )
        runner_kwargs = {
            "run_plan": resolved.run_plan,
            "resolved_prior_artifacts": resolved.resolved_prior_artifacts,
            "memory_root": resolved_memory_root,
            "log_root": resolved_log_root / run_ids[index],
        }
        if agent_builder is not None:
            runner_kwargs["agent_builder"] = agent_builder
        try:
            execution = session_runner(
                runtime_config,
                step.task_instance.prompt,
                **runner_kwargs,
            )
        except Exception as exc:
            raise PilotExecutionError(
                f"Session execution failed at {task_instance_id}: {exc}"
            ) from exc
        finally:
            _require_protected_unchanged(baselines)

        bundle_path = Path(execution.bundle_path).resolve()
        if not _is_within(bundle_path, resolved_run_root):
            raise PilotExecutionError("Session bundle was written outside run_root.")
        cost = execution.usage.estimated_cost_usd
        if (
            isinstance(cost, bool)
            or not isinstance(cost, (int, float))
            or not math.isfinite(float(cost))
            or cost < 0
        ):
            raise PilotExecutionError("Session returned invalid cost accounting.")
        total_cost += float(cost)
        if total_cost > float(max_total_cost_usd):
            raise PilotExecutionError("Observed pilot cost exceeded its approved ceiling.")

        oracle = fixtures.task_oracles[task_instance_id]
        rubric = (
            fixtures.rubrics[step.task_definition.rubric_id]
            if step.task_definition.rubric_id is not None
            else None
        )
        try:
            evaluated = _evaluate_step(
                bundle_path,
                expected_run_id=run_ids[index],
                definition=step.task_definition,
                oracle=oracle,
                rubric=rubric,
            )
        except Exception as exc:
            if isinstance(exc, PilotExecutionError):
                raise
            raise PilotExecutionError(
                f"Evaluation failed at {task_instance_id}: {exc}"
            ) from exc
        finally:
            _require_protected_unchanged(baselines)
        if evaluated.awaiting_human_review:
            step_result = PilotStepResult(
                task_instance_id=task_instance_id,
                sequence_position=step.task_instance.sequence_position,
                run_id=run_ids[index],
                bundle_path=bundle_path,
                runtime_termination=execution.state.termination_reason,
                inspection_status=evaluated.inspection.status,
                outcome_status=None,
                estimated_cost_usd=float(cost),
            )
            step_results.append(step_result)
            if step_callback is not None:
                step_callback(step_result)
            return PilotSequenceResult(
                status=PilotStatus.AWAITING_HUMAN_REVIEW,
                steps=tuple(step_results),
                total_estimated_cost_usd=total_cost,
                stop_reason="The final task requires human rubric evidence.",
            )

        step_result = PilotStepResult(
            task_instance_id=task_instance_id,
            sequence_position=step.task_instance.sequence_position,
            run_id=run_ids[index],
            bundle_path=bundle_path,
            runtime_termination=execution.state.termination_reason,
            inspection_status=evaluated.inspection.status,
            outcome_status=evaluated.outcome_status,
            estimated_cost_usd=float(cost),
        )
        step_results.append(step_result)
        if step_callback is not None:
            step_callback(step_result)
        if evaluated.outcome_status is not EvaluationStatus.SUCCESS:
            outcome_label = (
                evaluated.outcome_status.value
                if evaluated.outcome_status is not None
                else "absent"
            )
            return PilotSequenceResult(
                status=PilotStatus.STOPPED,
                steps=tuple(step_results),
                total_estimated_cost_usd=total_cost,
                stop_reason=(
                    f"Task {task_instance_id} evaluated as {outcome_label}."
                ),
            )
        completed_bundles[task_instance_id] = bundle_path

    if max_steps < len(plan.steps):
        return PilotSequenceResult(
            status=PilotStatus.STOPPED,
            steps=tuple(step_results),
            total_estimated_cost_usd=total_cost,
            stop_reason=f"Stopped at the configured max_steps limit of {max_steps}.",
        )
    return PilotSequenceResult(
        status=PilotStatus.COMPLETE,
        steps=tuple(step_results),
        total_estimated_cost_usd=total_cost,
    )
