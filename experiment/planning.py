"""Plan Phase 3 fixture sequences without executing or mutating runtime state.

This module joins model-visible fixtures to one declared condition, reports
which sequence step is executable, and resolves exact predecessor artifacts
from finalized run bundles. It deliberately does not construct providers,
record bundles, load project memory, or expose evaluator-only oracles.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from experiment.evaluation import EvaluationError, evaluation_candidates, load_evaluation_bundle
from experiment.fixtures import LoadedFixtureSplit
from experiment.protocol import (
    ConditionSpec,
    ProtocolValidationError,
    RunPlan,
    SequenceSpec,
    TaskDefinition,
    TaskInstance,
    canonical_json_sha256,
    validate_sequence,
)
from experiment.schema import ArtifactRecord, ResolvedArtifactBinding


class SequencePlanningError(ValueError):
    """Report invalid sequence inputs or unsafe predecessor evidence."""


class StepReadiness(str, Enum):
    """Distinguish completed, executable, and dependency-blocked steps."""

    COMPLETED = "completed"
    READY = "ready"
    AWAITING_PREDECESSOR = "awaiting_predecessor"


@dataclass(frozen=True)
class PlannedSequenceStep:
    """Join one visible task instance to its definition and source dependencies."""

    task_definition: TaskDefinition
    task_instance: TaskInstance
    source_task_instance_ids: tuple[str, ...]


@dataclass(frozen=True)
class SequencePlan:
    """Hold one immutable condition-specific plan without evaluator-only records."""

    experiment_id: str
    trial_id: str
    condition: ConditionSpec
    sequence: SequenceSpec
    fixture_index_sha256: str
    steps: tuple[PlannedSequenceStep, ...]


@dataclass(frozen=True)
class StepPreflight:
    """Describe whether one ordered sequence step can execute next."""

    task_instance_id: str
    sequence_position: int
    readiness: StepReadiness
    missing_source_task_instance_ids: tuple[str, ...]


@dataclass(frozen=True)
class SequencePreflight:
    """Return the complete read-only readiness report for one sequence prefix."""

    sequence_id: str
    steps: tuple[StepPreflight, ...]
    next_task_instance_id: str | None


@dataclass(frozen=True)
class ResolvedRunInput:
    """Pair one executable RunPlan with the exact prior text required by main."""

    run_plan: RunPlan
    resolved_prior_artifacts: Mapping[str, str]

    def __post_init__(self) -> None:
        """Freeze prior text so planning output cannot drift before execution."""
        object.__setattr__(
            self,
            "resolved_prior_artifacts",
            MappingProxyType(dict(self.resolved_prior_artifacts)),
        )


@dataclass(frozen=True)
class _CompletedArtifact:
    """Hold one inspected artifact and its exact UTF-8 bundle content."""

    artifact: ArtifactRecord
    content: str


def plan_fixture_sequence(
    fixtures: LoadedFixtureSplit,
    sequence_id: str,
    *,
    experiment_id: str,
    trial_id: str,
    condition: ConditionSpec,
    allow_budget_override: bool = False,
) -> SequencePlan:
    """Join one fixture sequence to a condition without resolving future outputs.

    Args:
        fixtures: Fully validated split catalog loaded from immutable fixture files.
        sequence_id: Sequence to plan within that catalog.
        experiment_id: Study identity shared by every sequence run.
        trial_id: Matched stochastic repetition shared by every sequence run.
        condition: Exact roster, memory, prompt, generation, tool, and budget arm.
        allow_budget_override: Permit an explicitly planned condition budget instead of fixture defaults.

    Returns:
        An immutable plan containing only model-visible definitions and instances.

    Why:
        Future artifact identities do not exist before their producing runs. A
        sequence-level plan can freeze everything else while leaving those exact
        bindings to the per-step resolver.
    """
    if not isinstance(fixtures, LoadedFixtureSplit):
        raise SequencePlanningError("fixtures must be a LoadedFixtureSplit.")
    if not isinstance(sequence_id, str) or not sequence_id.strip():
        raise SequencePlanningError("sequence_id must be a nonempty string.")
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise SequencePlanningError("experiment_id must be a nonempty string.")
    if not isinstance(trial_id, str) or not trial_id.strip():
        raise SequencePlanningError("trial_id must be a nonempty string.")
    if not isinstance(condition, ConditionSpec):
        raise SequencePlanningError("condition must be a ConditionSpec.")
    try:
        sequence = fixtures.sequences[sequence_id]
    except KeyError as exc:
        raise SequencePlanningError(
            f"Sequence {sequence_id!r} is absent from the loaded fixture split."
        ) from exc
    if sequence.split is not fixtures.split:
        raise SequencePlanningError("Sequence split differs from its loaded catalog.")
    if trial_id == sequence.sequence_id:
        raise SequencePlanningError("trial_id and sequence_id must be distinct.")

    instances: list[TaskInstance] = []
    steps: list[PlannedSequenceStep] = []
    try:
        for task_instance_id in sequence.task_instance_ids:
            instance = fixtures.task_instances[task_instance_id]
            definition = fixtures.task_definitions[instance.task_definition_id]
            if not allow_budget_override and condition.budget != definition.default_budget:
                raise SequencePlanningError(
                    "The planned condition budget must match every task definition's "
                    "declared default budget in the initial pilot."
                )
            missing_tools = set(definition.required_tools) - set(condition.tools)
            if missing_tools:
                raise SequencePlanningError(
                    "The planned condition is missing tools required by a task definition."
                )
            source_task_instance_ids = tuple(
                slot.source_task_instance_id
                for slot in instance.prior_artifact_slots
            )
            available_sources = sequence.artifact_availability[task_instance_id]
            if not set(source_task_instance_ids).issubset(available_sources):
                raise SequencePlanningError(
                    "A task artifact slot names a source unavailable at its sequence "
                    "position."
                )
            instances.append(instance)
            steps.append(
                PlannedSequenceStep(
                    task_definition=definition,
                    task_instance=instance,
                    source_task_instance_ids=source_task_instance_ids,
                )
            )
        validate_sequence(sequence, instances)
    except KeyError as exc:
        raise SequencePlanningError(
            "The fixture catalog is missing a sequence instance or task definition."
        ) from exc
    except ProtocolValidationError as exc:
        raise SequencePlanningError(str(exc)) from exc

    return SequencePlan(
        experiment_id=experiment_id,
        trial_id=trial_id,
        condition=condition,
        sequence=sequence,
        fixture_index_sha256=fixtures.index_sha256,
        steps=tuple(steps),
    )


def _completed_prefix_length(
    plan: SequencePlan,
    completed_bundles: Mapping[str, str | Path],
) -> int:
    """Require completed bundle keys to form an exact prefix of the sequence."""
    if not isinstance(completed_bundles, Mapping):
        raise SequencePlanningError("completed_bundles must be a mapping.")
    ordered_ids = [step.task_instance.task_instance_id for step in plan.steps]
    supplied = set(completed_bundles)
    unknown = supplied - set(ordered_ids)
    if unknown:
        raise SequencePlanningError(
            "Completed evidence contains a task outside the planned sequence."
        )
    prefix_length = 0
    while prefix_length < len(ordered_ids) and ordered_ids[prefix_length] in supplied:
        prefix_length += 1
    if supplied != set(ordered_ids[:prefix_length]):
        raise SequencePlanningError(
            "Completed bundle evidence must form a contiguous prefix of the sequence."
        )
    return prefix_length


def _load_completed_artifact(
    plan: SequencePlan,
    step: PlannedSequenceStep,
    bundle_path: str | Path,
) -> _CompletedArtifact:
    """Validate one completed run against its planned identity and exact artifact.

    Args:
        plan: Condition-specific sequence plan that the run is claimed to satisfy.
        step: Planned step associated with the supplied bundle path.
        bundle_path: Finalized run bundle to inspect without modification.

    Returns:
        The single expected artifact and its exact UTF-8 text.

    Why:
        A path or caller assertion cannot establish predecessor identity. The
        finalized bundle, stored run-plan hash, artifact record, and exact bytes
        must all agree before the next task receives prior work.
    """
    try:
        bundle = load_evaluation_bundle(bundle_path)
    except EvaluationError as exc:
        raise SequencePlanningError(
            "Completed predecessor evidence must be a valid finalized run bundle."
        ) from exc

    manifest = bundle.manifest
    instance = step.task_instance
    definition = step.task_definition
    identity_checks = {
        "experiment_id": (manifest.identity.experiment_id, plan.experiment_id),
        "trial_id": (manifest.identity.trial_id, plan.trial_id),
        "condition_id": (
            manifest.identity.condition_id,
            plan.condition.condition_id,
        ),
        "task_definition_id": (
            manifest.identity.task_definition_id,
            definition.task_definition_id,
        ),
        "task_definition_version": (
            manifest.identity.task_definition_version,
            definition.version,
        ),
        "task_instance_id": (
            manifest.identity.task_instance_id,
            instance.task_instance_id,
        ),
        "sequence_id": (manifest.identity.sequence_id, instance.sequence_id),
        "sequence_position": (
            manifest.identity.sequence_position,
            instance.sequence_position,
        ),
        "task_prompt": (manifest.task.prompt, instance.prompt),
        "task_semantic": (manifest.task.semantic, instance.semantic),
    }
    for field_name, (actual, expected) in identity_checks.items():
        if actual != expected:
            raise SequencePlanningError(
                f"Completed predecessor {field_name} differs from the planned step."
            )

    try:
        reconstructed_plan = RunPlan(
            experiment_id=plan.experiment_id,
            run_id=manifest.run_id,
            trial_id=plan.trial_id,
            task_definition=definition,
            task_instance=instance,
            condition=plan.condition,
            prior_artifact_bindings=tuple(
                manifest.task.prior_artifact_bindings or ()
            ),
        )
    except ProtocolValidationError as exc:
        raise SequencePlanningError(
            "Completed predecessor bindings do not satisfy its planned task slots."
        ) from exc
    if manifest.run_plan_hash != canonical_json_sha256(reconstructed_plan):
        raise SequencePlanningError(
            "Completed predecessor run_plan_hash differs from the planned run."
        )

    expected_role = definition.primary_artifact_role
    matches = [
        artifact
        for artifact in evaluation_candidates(bundle)
        if artifact.task_instance_id == instance.task_instance_id
        and artifact.role.value == expected_role
    ]
    if len(matches) != 1:
        raise SequencePlanningError(
            "Completed predecessor must contain exactly one planned primary artifact."
        )
    artifact = matches[0]
    if (
        artifact.media_type != definition.artifact_media_type
        or artifact.serialization_version
        != definition.artifact_serialization_version
    ):
        raise SequencePlanningError(
            "Completed predecessor artifact serialization differs from its definition."
        )
    artifact_path = bundle.path / artifact.relative_path
    try:
        content_bytes = artifact_path.read_bytes()
        content = content_bytes.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise SequencePlanningError(
            "Completed predecessor artifact is unreadable as exact UTF-8 text."
        ) from exc
    if (
        len(content_bytes) != artifact.byte_length
        or hashlib.sha256(content_bytes).hexdigest() != artifact.sha256
    ):
        raise SequencePlanningError(
            "Completed predecessor artifact bytes differ from their record."
        )
    return _CompletedArtifact(artifact=artifact, content=content)


def _validated_completed(
    plan: SequencePlan,
    completed_bundles: Mapping[str, str | Path],
) -> tuple[int, dict[str, _CompletedArtifact]]:
    """Validate the completed prefix and load each exact primary artifact once."""
    prefix_length = _completed_prefix_length(plan, completed_bundles)
    completed: dict[str, _CompletedArtifact] = {}
    for step in plan.steps[:prefix_length]:
        task_instance_id = step.task_instance.task_instance_id
        completed[task_instance_id] = _load_completed_artifact(
            plan,
            step,
            completed_bundles[task_instance_id],
        )
    return prefix_length, completed


def preflight_sequence(
    plan: SequencePlan,
    *,
    completed_bundles: Mapping[str, str | Path],
) -> SequencePreflight:
    """Inspect a completed prefix and report the single next executable step.

    Args:
        plan: Immutable sequence plan created from a validated fixture split.
        completed_bundles: Bundle paths keyed by their claimed task-instance IDs.

    Returns:
        Per-step completed, ready, or awaiting-predecessor states.

    Why:
        Missing future outputs are normal during sequential execution. Reporting
        them separately from malformed evidence avoids treating liveness as an
        integrity failure while still preventing skipped steps.
    """
    if not isinstance(plan, SequencePlan):
        raise SequencePlanningError("plan must be a SequencePlan.")
    prefix_length, completed = _validated_completed(plan, completed_bundles)
    reports: list[StepPreflight] = []
    next_task_instance_id: str | None = None
    for index, step in enumerate(plan.steps):
        instance = step.task_instance
        if index < prefix_length:
            readiness = StepReadiness.COMPLETED
            missing_sources: tuple[str, ...] = ()
        elif index == prefix_length:
            missing_sources = tuple(
                source_id
                for source_id in step.source_task_instance_ids
                if source_id not in completed
            )
            if missing_sources:
                readiness = StepReadiness.AWAITING_PREDECESSOR
            else:
                readiness = StepReadiness.READY
                next_task_instance_id = instance.task_instance_id
        else:
            readiness = StepReadiness.AWAITING_PREDECESSOR
            missing_sources = tuple(
                source_id
                for source_id in step.source_task_instance_ids
                if source_id not in completed
            )
        reports.append(
            StepPreflight(
                task_instance_id=instance.task_instance_id,
                sequence_position=instance.sequence_position,
                readiness=readiness,
                missing_source_task_instance_ids=missing_sources,
            )
        )
    return SequencePreflight(
        sequence_id=plan.sequence.sequence_id,
        steps=tuple(reports),
        next_task_instance_id=next_task_instance_id,
    )


def resolve_sequence_step(
    plan: SequencePlan,
    *,
    task_instance_id: str,
    run_id: str,
    completed_bundles: Mapping[str, str | Path],
) -> ResolvedRunInput:
    """Resolve the next sequence step into existing runtime input contracts.

    Args:
        plan: Immutable condition-specific sequence plan.
        task_instance_id: Exact next task selected by the caller.
        run_id: Preassigned unique run UUID for this execution.
        completed_bundles: Valid completed-prefix bundles keyed by task instance.

    Returns:
        A validated RunPlan and exact prior-artifact text mapping for ``main``.

    Why:
        Separating static sequence planning from dynamic source resolution keeps
        future artifact IDs honest and lets execution stop before any provider or
        stateful runtime component is constructed.
    """
    prefix_length, completed = _validated_completed(plan, completed_bundles)
    if prefix_length >= len(plan.steps):
        raise SequencePlanningError("The planned sequence is already complete.")
    step = plan.steps[prefix_length]
    if task_instance_id != step.task_instance.task_instance_id:
        raise SequencePlanningError(
            "task_instance_id must identify the sequence's next ready step."
        )

    bindings: list[ResolvedArtifactBinding] = []
    resolved: dict[str, str] = {}
    for slot in step.task_instance.prior_artifact_slots:
        try:
            source = completed[slot.source_task_instance_id]
        except KeyError as exc:
            raise SequencePlanningError(
                "The next step is awaiting a declared predecessor artifact."
            ) from exc
        artifact = source.artifact
        bindings.append(
            ResolvedArtifactBinding(
                logical_reference=slot.logical_reference,
                source_run_id=artifact.run_id,
                source_task_instance_id=slot.source_task_instance_id,
                source_artifact_id=artifact.artifact_id,
                artifact_role=artifact.role,
                sha256=artifact.sha256,
                media_type=artifact.media_type,
                serialization_version=artifact.serialization_version,
            )
        )
        resolved[slot.logical_reference] = source.content
    try:
        run_plan = RunPlan(
            experiment_id=plan.experiment_id,
            run_id=run_id,
            trial_id=plan.trial_id,
            task_definition=step.task_definition,
            task_instance=step.task_instance,
            condition=plan.condition,
            prior_artifact_bindings=tuple(bindings),
        )
    except ProtocolValidationError as exc:
        raise SequencePlanningError(str(exc)) from exc
    return ResolvedRunInput(
        run_plan=run_plan,
        resolved_prior_artifacts=resolved,
    )
