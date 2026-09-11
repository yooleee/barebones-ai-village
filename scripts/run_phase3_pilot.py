"""Prepare, explicitly execute, or review one bounded Phase 3 development pilot.

The ``plan`` command is deliberately provider-free. It freezes the selected
development condition, identities, isolation roots, source state, and cost
ceiling into one immutable file. The separate ``execute`` command must consume
those exact reviewed bytes and a matching operator-supplied hash.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from uuid import UUID, uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main as main_module
from dotenv import load_dotenv
from experiment.evaluation import (
    EvaluationError,
    HumanCriterionScore,
    aggregate_outcome,
    build_human_rubric_result,
    load_evaluation_bundle,
    load_persisted_grader_results,
)
from experiment.fixtures import (
    LoadedFixtureSplit,
    load_fixture_split,
    validate_fixture_repository,
)
from experiment.pilot import (
    PilotSequenceResult,
    PilotStatus,
    PilotStepResult,
    planned_cost_ceiling,
    run_pilot_sequence,
)
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.planning import (
    SequencePlan,
    SequencePlanningError,
    StepReadiness,
    plan_fixture_sequence,
    preflight_sequence,
)
from experiment.protocol import ConditionSpec, ProtocolValidationError, TaskSplit
from experiment.recorder import (
    RecorderError,
    content_sha256,
    write_grader_result,
    write_outcome,
)
from experiment.schema import (
    ConditionBlindingStatus,
    EvaluationStatus,
    GraderResult,
    GraderType,
    OutcomeRecord,
)
from village.agent import get_prompt_template_hash
from village.chat_room import TerminationReason
from village.config import Config, load_config


FIXTURE_ROOT = PROJECT_ROOT / "tasks" / "phase3"
SEQUENCE_ID = "dev-garden-planning-sequence"
PILOT_PLAN_SCHEMA_NAME = "ai-village-phase3-pilot-plan"
PILOT_PLAN_SCHEMA_VERSION = "1.0.0"
PILOT_STEP_COUNT = 5
PILOT_MEMORY_HISTORY_WINDOW = 4
ASSESSMENT_SCHEMA_NAME = "ai-village-phase3-human-review-assessment"
ASSESSMENT_SCHEMA_VERSION = "1.0.0"
REVIEW_RESULT_SCHEMA_NAME = "ai-village-phase3-human-review-result"
REVIEW_RESULT_SCHEMA_VERSION = "1.0.0"


class PilotPlanError(ValueError):
    """Report an invalid or unsafe operator planning request."""


class PilotLaunchError(RuntimeError):
    """Report a live-launch gate or controlled execution failure."""


class PilotReviewError(RuntimeError):
    """Report invalid, incomplete, or conflicting human-review evidence."""


@dataclass(frozen=True)
class PilotPlanRecord:
    """Freeze the exact provider-free inputs for one development pilot.

    Why:
        Live authorization should identify reviewed bytes rather than whichever
        configuration happens to be present when an execution command starts.
    """

    plan_id: str
    created_at: str
    project_root: str
    config_path: str
    config_sha256: str
    git_commit: str
    dirty_worktree: bool
    source_state_hash: str
    fixture_root: str
    fixture_index_sha256: str
    sequence_id: str
    experiment_id: str
    trial_id: str
    run_ids: tuple[str, ...]
    agent_id: str
    provider: str
    model_id: str
    condition: ConditionSpec
    output_root: str
    run_root: str
    memory_root: str
    log_root: str
    protected_roots: tuple[str, ...]
    max_steps: int
    planned_cost_ceiling_usd: float
    max_total_cost_usd: float
    expected_final_status: str = "awaiting_human_review"
    schema_name: str = PILOT_PLAN_SCHEMA_NAME
    schema_version: str = PILOT_PLAN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Reject malformed identities, hashes, paths, and safety limits."""
        if self.schema_name != PILOT_PLAN_SCHEMA_NAME:
            raise PilotPlanError("Unsupported pilot plan schema name.")
        if self.schema_version != PILOT_PLAN_SCHEMA_VERSION:
            raise PilotPlanError("Unsupported pilot plan schema version.")
        for field_name in (
            "plan_id",
            "created_at",
            "project_root",
            "config_path",
            "git_commit",
            "fixture_root",
            "sequence_id",
            "experiment_id",
            "trial_id",
            "agent_id",
            "provider",
            "model_id",
            "output_root",
            "run_root",
            "memory_root",
            "log_root",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise PilotPlanError(f"{field_name} must be a nonempty string.")
        _require_uuid(self.plan_id, "plan_id")
        try:
            datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise PilotPlanError("created_at must be an ISO 8601 timestamp.") from exc
        for field_name in (
            "config_sha256",
            "source_state_hash",
            "fixture_index_sha256",
        ):
            _require_sha256(getattr(self, field_name), field_name)
        if not isinstance(self.dirty_worktree, bool):
            raise PilotPlanError("dirty_worktree must be a boolean.")
        if not isinstance(self.condition, ConditionSpec):
            raise PilotPlanError("condition must be a ConditionSpec.")
        if self.condition.agent_ids != (self.agent_id,):
            raise PilotPlanError("condition must contain exactly the selected agent.")
        if self.condition.model_ids[self.agent_id] != self.model_id:
            raise PilotPlanError("condition model differs from the selected model.")
        if len(self.run_ids) != PILOT_STEP_COUNT or len(set(self.run_ids)) != len(
            self.run_ids
        ):
            raise PilotPlanError("run_ids must contain five distinct UUIDs.")
        for run_id in self.run_ids:
            _require_uuid(run_id, "run_ids[]")
        if self.max_steps != PILOT_STEP_COUNT:
            raise PilotPlanError("The initial operator pilot must plan all five steps.")
        for field_name in (
            "planned_cost_ceiling_usd",
            "max_total_cost_usd",
        ):
            value = getattr(self, field_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise PilotPlanError(f"{field_name} must be finite and nonnegative.")
        if self.max_total_cost_usd < self.planned_cost_ceiling_usd:
            raise PilotPlanError(
                "max_total_cost_usd is below the sequence's declared maximum."
            )
        if not isinstance(self.protected_roots, tuple) or not self.protected_roots:
            raise PilotPlanError("protected_roots must contain at least one path.")
        output_root = Path(self.output_root)
        path_expectations = {
            "run_root": output_root / "runs",
            "memory_root": output_root / "memory",
            "log_root": output_root / "logs",
        }
        if not output_root.is_absolute():
            raise PilotPlanError("output_root must be absolute.")
        for field_name, expected in path_expectations.items():
            actual = Path(getattr(self, field_name))
            if not actual.is_absolute() or actual != expected:
                raise PilotPlanError(
                    f"{field_name} must be the declared child of output_root."
                )
        for protected_root in self.protected_roots:
            protected = Path(protected_root)
            if not protected.is_absolute():
                raise PilotPlanError("protected_roots entries must be absolute.")
            if (
                protected == output_root
                or protected in output_root.parents
                or output_root in protected.parents
            ):
                raise PilotPlanError("Pilot output must not overlap protected state.")
        if self.expected_final_status != "awaiting_human_review":
            raise PilotPlanError(
                "The development pilot must stop at awaiting_human_review."
            )

    def to_dict(self) -> dict[str, Any]:
        """Return the exact JSON-safe operator record."""
        return {
            "schema_name": self.schema_name,
            "schema_version": self.schema_version,
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "project_root": self.project_root,
            "config_path": self.config_path,
            "config_sha256": self.config_sha256,
            "git_commit": self.git_commit,
            "dirty_worktree": self.dirty_worktree,
            "source_state_hash": self.source_state_hash,
            "fixture_root": self.fixture_root,
            "fixture_index_sha256": self.fixture_index_sha256,
            "sequence_id": self.sequence_id,
            "experiment_id": self.experiment_id,
            "trial_id": self.trial_id,
            "run_ids": list(self.run_ids),
            "agent_id": self.agent_id,
            "provider": self.provider,
            "model_id": self.model_id,
            "condition": self.condition.to_dict(),
            "output_root": self.output_root,
            "run_root": self.run_root,
            "memory_root": self.memory_root,
            "log_root": self.log_root,
            "protected_roots": list(self.protected_roots),
            "max_steps": self.max_steps,
            "planned_cost_ceiling_usd": self.planned_cost_ceiling_usd,
            "max_total_cost_usd": self.max_total_cost_usd,
            "expected_final_status": self.expected_final_status,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PilotPlanRecord":
        """Rebuild a plan while rejecting missing or unexpected fields."""
        if not isinstance(value, Mapping):
            raise PilotPlanError("Pilot plan must be a JSON object.")
        expected = {
            "schema_name",
            "schema_version",
            "plan_id",
            "created_at",
            "project_root",
            "config_path",
            "config_sha256",
            "git_commit",
            "dirty_worktree",
            "source_state_hash",
            "fixture_root",
            "fixture_index_sha256",
            "sequence_id",
            "experiment_id",
            "trial_id",
            "run_ids",
            "agent_id",
            "provider",
            "model_id",
            "condition",
            "output_root",
            "run_root",
            "memory_root",
            "log_root",
            "protected_roots",
            "max_steps",
            "planned_cost_ceiling_usd",
            "max_total_cost_usd",
            "expected_final_status",
        }
        actual = set(value)
        if actual != expected:
            raise PilotPlanError(
                "Pilot plan fields differ from the supported schema."
            )
        try:
            return cls(
                **{
                    **dict(value),
                    "run_ids": tuple(value["run_ids"]),
                    "protected_roots": tuple(value["protected_roots"]),
                    "condition": ConditionSpec.from_dict(value["condition"]),
                }
            )
        except (KeyError, TypeError, ProtocolValidationError) as exc:
            raise PilotPlanError(f"Invalid pilot plan: {exc}") from exc


@dataclass(frozen=True)
class PreparedPilotPlan:
    """Return the typed plan, immutable path, and exact file digest."""

    record: PilotPlanRecord
    path: Path
    sha256: str


@dataclass(frozen=True)
class ReviewedPilotPlan:
    """Hold an exact reviewed record and its reconstructed runtime inputs."""

    record: PilotPlanRecord
    path: Path
    sha256: str
    config: Config
    fixtures: LoadedFixtureSplit
    sequence_plan: SequencePlan


@dataclass(frozen=True)
class PilotExecutionRecord:
    """Record one attempted execution separately from its immutable plan."""

    plan_id: str
    plan_sha256: str
    started_at: str
    finished_at: str
    status: str
    steps: tuple[PilotStepResult, ...]
    completed_step_cost_usd: float
    total_estimated_cost_usd: float | None
    stop_reason: str | None
    error_category: str | None
    schema_name: str = "ai-village-phase3-pilot-result"
    schema_version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe summary without prompts, artifacts, or secrets."""
        return {
            "schema_name": self.schema_name,
            "schema_version": self.schema_version,
            "plan_id": self.plan_id,
            "plan_sha256": self.plan_sha256,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "steps": [
                {
                    "task_instance_id": step.task_instance_id,
                    "sequence_position": step.sequence_position,
                    "run_id": step.run_id,
                    "bundle_path": str(step.bundle_path),
                    "runtime_termination": (
                        step.runtime_termination.value
                        if step.runtime_termination is not None
                        else None
                    ),
                    "inspection_status": step.inspection_status.value,
                    "outcome_status": (
                        step.outcome_status.value
                        if step.outcome_status is not None
                        else None
                    ),
                    "estimated_cost_usd": step.estimated_cost_usd,
                }
                for step in self.steps
            ],
            "completed_step_cost_usd": self.completed_step_cost_usd,
            "total_estimated_cost_usd": self.total_estimated_cost_usd,
            "stop_reason": self.stop_reason,
            "error_category": self.error_category,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PilotExecutionRecord":
        """Rebuild one operator result while rejecting schema drift."""
        if not isinstance(value, Mapping):
            raise PilotReviewError("Pilot result must be a JSON object.")
        expected = {
            "schema_name",
            "schema_version",
            "plan_id",
            "plan_sha256",
            "started_at",
            "finished_at",
            "status",
            "steps",
            "completed_step_cost_usd",
            "total_estimated_cost_usd",
            "stop_reason",
            "error_category",
        }
        if set(value) != expected:
            raise PilotReviewError(
                "Pilot result fields differ from the supported schema."
            )
        if (
            value.get("schema_name") != "ai-village-phase3-pilot-result"
            or value.get("schema_version") != "1.0.0"
        ):
            raise PilotReviewError("Unsupported pilot result schema.")
        raw_steps = value.get("steps")
        if not isinstance(raw_steps, list):
            raise PilotReviewError("Pilot result steps must be a list.")
        steps: list[PilotStepResult] = []
        step_fields = {
            "task_instance_id",
            "sequence_position",
            "run_id",
            "bundle_path",
            "runtime_termination",
            "inspection_status",
            "outcome_status",
            "estimated_cost_usd",
        }
        try:
            for field_name in ("plan_id", "started_at", "finished_at", "status"):
                if not isinstance(value[field_name], str) or not value[field_name].strip():
                    raise PilotReviewError(
                        f"Pilot result {field_name} must be a nonempty string."
                    )
            _require_uuid(value["plan_id"], "plan_id")
            _require_sha256(value["plan_sha256"], "plan_sha256")
            for field_name in ("started_at", "finished_at"):
                datetime.fromisoformat(value[field_name].replace("Z", "+00:00"))
            for field_name in ("completed_step_cost_usd", "total_estimated_cost_usd"):
                numeric = value[field_name]
                if numeric is None and field_name == "total_estimated_cost_usd":
                    continue
                if (
                    isinstance(numeric, bool)
                    or not isinstance(numeric, (int, float))
                    or not math.isfinite(float(numeric))
                    or numeric < 0
                ):
                    raise PilotReviewError(
                        f"Pilot result {field_name} must be finite and nonnegative."
                    )
            for field_name in ("stop_reason", "error_category"):
                optional = value[field_name]
                if optional is not None and (
                    not isinstance(optional, str) or not optional.strip()
                ):
                    raise PilotReviewError(
                        f"Pilot result {field_name} must be absent or nonempty."
                    )
            for raw_step in raw_steps:
                if not isinstance(raw_step, Mapping) or set(raw_step) != step_fields:
                    raise PilotReviewError("Pilot result step fields are invalid.")
                if (
                    not isinstance(raw_step["task_instance_id"], str)
                    or not raw_step["task_instance_id"].strip()
                    or isinstance(raw_step["sequence_position"], bool)
                    or not isinstance(raw_step["sequence_position"], int)
                    or raw_step["sequence_position"] < 1
                    or not isinstance(raw_step["bundle_path"], str)
                    or not raw_step["bundle_path"].strip()
                    or not Path(raw_step["bundle_path"]).is_absolute()
                ):
                    raise PilotReviewError("Pilot result step identity is invalid.")
                _require_uuid(raw_step["run_id"], "steps[].run_id")
                estimated_cost = raw_step["estimated_cost_usd"]
                if (
                    isinstance(estimated_cost, bool)
                    or not isinstance(estimated_cost, (int, float))
                    or not math.isfinite(float(estimated_cost))
                    or estimated_cost < 0
                ):
                    raise PilotReviewError("Pilot result step cost is invalid.")
                termination = raw_step["runtime_termination"]
                outcome = raw_step["outcome_status"]
                steps.append(
                    PilotStepResult(
                        task_instance_id=raw_step["task_instance_id"],
                        sequence_position=raw_step["sequence_position"],
                        run_id=raw_step["run_id"],
                        bundle_path=Path(raw_step["bundle_path"]),
                        runtime_termination=(
                            TerminationReason(termination)
                            if termination is not None
                            else None
                        ),
                        inspection_status=InspectionStatus(
                            raw_step["inspection_status"]
                        ),
                        outcome_status=(
                            EvaluationStatus(outcome) if outcome is not None else None
                        ),
                        estimated_cost_usd=raw_step["estimated_cost_usd"],
                    )
                )
            return cls(
                plan_id=value["plan_id"],
                plan_sha256=value["plan_sha256"],
                started_at=value["started_at"],
                finished_at=value["finished_at"],
                status=value["status"],
                steps=tuple(steps),
                completed_step_cost_usd=value["completed_step_cost_usd"],
                total_estimated_cost_usd=value["total_estimated_cost_usd"],
                stop_reason=value["stop_reason"],
                error_category=value["error_category"],
            )
        except (KeyError, TypeError, ValueError, PilotPlanError) as exc:
            raise PilotReviewError(f"Invalid pilot result: {exc}") from exc


@dataclass(frozen=True)
class ExecutedPilotPlan:
    """Return the immutable operator result and its publication path."""

    record: PilotExecutionRecord
    path: Path


@dataclass(frozen=True)
class CompletedPilotReview:
    """Hold exact post-run inputs needed for a human assessment."""

    plan: PilotPlanRecord
    plan_sha256: str
    result: PilotExecutionRecord
    result_path: Path
    result_sha256: str
    fixtures: LoadedFixtureSplit
    final_bundle: Path
    final_artifact_id: str
    final_artifact_sha256: str
    final_artifact_path: Path
    subject_artifact_id: str
    subject_artifact_sha256: str
    subject_artifact_path: Path


@dataclass(frozen=True)
class PreparedHumanReview:
    """Return one editable assessment template and its initial digest."""

    path: Path
    sha256: str
    context: CompletedPilotReview


@dataclass(frozen=True)
class FinalizedHumanReview:
    """Return the immutable operator summary of a completed review."""

    path: Path
    outcome: OutcomeRecord
    human_result: GraderResult


def _require_uuid(value: str, field_name: str) -> None:
    """Require one valid UUID string for an operator identity."""
    try:
        UUID(value)
    except (AttributeError, TypeError, ValueError) as exc:
        raise PilotPlanError(f"{field_name} must be a valid UUID.") from exc


def _require_sha256(value: str, field_name: str) -> None:
    """Require a lowercase 64-character SHA-256 digest."""
    if not isinstance(value, str) or len(value) != 64 or any(
        character not in "0123456789abcdef" for character in value
    ):
        raise PilotPlanError(f"{field_name} must be a lowercase SHA-256 digest.")


def _canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Encode one deterministic JSON record with a trailing newline."""
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        + "\n"
    ).encode("utf-8")


def _editable_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Encode reviewer input as stable, readable JSON with a trailing newline."""
    return (
        json.dumps(
            value,
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    ).encode("utf-8")


def _git_bytes(*args: str) -> bytes:
    """Read one Git result as bytes or fail closed outside a usable worktree."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise PilotPlanError("Cannot establish the current Git source state.") from exc
    return result.stdout


def read_source_state() -> tuple[str, bool, str]:
    """Return commit, dirtiness, and a non-secret hash of current source bytes.

    Returns:
        The current commit, whether tracked or untracked source differs, and a
        digest covering the commit, tracked diff, status, and untracked bytes.

    Why:
        Development pilots may use a dirty worktree. Hashing its evidence lets a
        later execution reject drift without storing diff content or file names.
        Gitignored credentials and runtime outputs are excluded by Git itself.
    """
    commit = _git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    status = _git_bytes("status", "--porcelain=v1", "-z", "--untracked-files=all")
    tracked_diff = _git_bytes("diff", "--binary", "HEAD", "--")
    untracked = _git_bytes("ls-files", "--others", "--exclude-standard", "-z")
    digest = hashlib.sha256()
    for label, content in (
        (b"commit", commit.encode("ascii")),
        (b"status", status),
        (b"tracked-diff", tracked_diff),
    ):
        digest.update(label + b"\0" + content + b"\0")
    for raw_path in sorted(item for item in untracked.split(b"\0") if item):
        path = PROJECT_ROOT / os.fsdecode(raw_path)
        digest.update(b"untracked\0" + raw_path + b"\0")
        if path.is_symlink():
            digest.update(b"symlink\0" + os.fsencode(os.readlink(path)))
        elif path.is_file():
            digest.update(b"file\0" + path.read_bytes())
        else:
            raise PilotPlanError("Untracked source path is not a file or symlink.")
        digest.update(b"\0")
    return commit, bool(status), digest.hexdigest()


def _pilot_runtime_config(config: Config) -> Config:
    """Derive provider-free prompt modes for the controlled pilot plan."""
    return replace(
        config,
        cost_controls=replace(
            config.cost_controls,
            thinking_enabled=False,
            user_input_enabled=False,
            memory_history_window=PILOT_MEMORY_HISTORY_WINDOW,
            web_search_enabled=False,
        ),
    )


def build_development_plan(
    config: Config,
    fixtures: LoadedFixtureSplit,
    *,
    agent_id: str,
    experiment_id: str,
    trial_id: str,
) -> SequencePlan:
    """Build the one-agent development condition without constructing providers."""
    try:
        main_module.memory_module.resolve_memory_policy(
            config.experiment.memory_policy_name, config.experiment.memory_policy_version,
        )
    except main_module.memory_module.MemoryContextError as exc:
        raise PilotPlanError("Unsupported memory policy configuration.") from exc
    try:
        agent = config.agents[agent_id]
        sequence = fixtures.sequences[SEQUENCE_ID]
        first_instance = fixtures.task_instances[sequence.task_instance_ids[0]]
        definition = fixtures.task_definitions[first_instance.task_definition_id]
    except KeyError as exc:
        raise PilotPlanError(
            "The requested agent or development fixture is unavailable."
        ) from exc
    pilot_config = _pilot_runtime_config(config)
    condition = ConditionSpec(
        condition_id=f"phase3-development-{agent_id}-structured-memory",
        memory_policy_name=config.experiment.memory_policy_name,
        memory_policy_version=config.experiment.memory_policy_version,
        memory_parameters={"history_window": PILOT_MEMORY_HISTORY_WINDOW},
        agent_ids=(agent_id,),
        model_ids={agent_id: agent.model},
        persona_hashes={agent_id: content_sha256(agent.persona)},
        prompt_template_version=config.experiment.prompt_template_version,
        prompt_template_hash=get_prompt_template_hash(),
        generation_settings=main_module._generation_settings(
            pilot_config,
            [agent],
        ),
        context_rules={"memory_precedence": "after_task_contract"},
        tools=(),
        budget=definition.default_budget,
    )
    return plan_fixture_sequence(
        fixtures,
        SEQUENCE_ID,
        experiment_id=experiment_id,
        trial_id=trial_id,
        condition=condition,
    )


def _default_output_root() -> Path:
    """Return a unique gitignored root for one operator plan and its evidence."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return PROJECT_ROOT / "data" / "runs" / "phase3-pilots" / (
        f"{timestamp}-{uuid4().hex[:8]}"
    )


def prepare_pilot_plan(
    *,
    agent_id: str,
    max_total_cost_usd: float,
    output_root: str | Path | None = None,
    config_path: str | Path = PROJECT_ROOT / "config.yaml",
    fixture_root: str | Path = FIXTURE_ROOT,
) -> PreparedPilotPlan:
    """Validate and persist one immutable provider-free development plan.

    Args:
        agent_id: Explicit single agent selected from the current configuration.
        max_total_cost_usd: Reviewed ceiling for the complete five-run batch.
        output_root: Fresh parent for the plan and all later isolated evidence.
        config_path: Configuration whose exact bytes and runtime fields are frozen.
        fixture_root: Repository containing all three Phase 3 fixture splits.

    Returns:
        The validated record, its path, and the hash later used for live consent.

    Why:
        Planning must finish without credentials or providers so an operator can
        review exact identities, controls, paths, and maximum cost first.
    """
    if not isinstance(agent_id, str) or not agent_id.strip():
        raise PilotPlanError("agent_id must be a nonempty string.")
    if (
        isinstance(max_total_cost_usd, bool)
        or not isinstance(max_total_cost_usd, (int, float))
        or not math.isfinite(float(max_total_cost_usd))
        or max_total_cost_usd < 0
    ):
        raise PilotPlanError("max_total_cost_usd must be finite and nonnegative.")
    resolved_output = Path(output_root or _default_output_root()).expanduser().resolve()
    if resolved_output.exists():
        raise PilotPlanError("output_root must not already exist.")
    project_run_root = (PROJECT_ROOT / "data" / "runs").resolve()
    in_project = (
        resolved_output == PROJECT_ROOT or PROJECT_ROOT in resolved_output.parents
    )
    if in_project and not (
        resolved_output == project_run_root
        or project_run_root in resolved_output.parents
    ):
        raise PilotPlanError(
            "An in-project output_root must be inside the gitignored data/runs root."
        )
    resolved_config = Path(config_path).expanduser().resolve()
    resolved_fixtures = Path(fixture_root).expanduser().resolve()
    try:
        config_bytes = resolved_config.read_bytes()
        config = load_config(resolved_config)
        validate_fixture_repository(resolved_fixtures)
        fixtures = load_fixture_split(resolved_fixtures, TaskSplit.DEVELOPMENT)
    except (OSError, ValueError) as exc:
        raise PilotPlanError(f"Pilot preflight failed: {exc}") from exc

    plan_id = str(uuid4())
    plan = build_development_plan(
        config,
        fixtures,
        agent_id=agent_id,
        experiment_id=f"phase3-development-pilot-{plan_id}",
        trial_id=f"phase3-development-trial-{uuid4()}",
    )
    declared_cost = planned_cost_ceiling(plan)
    if float(max_total_cost_usd) < declared_cost:
        raise PilotPlanError(
            "max_total_cost_usd is below the sequence's declared maximum "
            f"of ${declared_cost:.2f}."
        )
    commit, dirty, source_hash = read_source_state()
    selected = config.agents[agent_id]
    record = PilotPlanRecord(
        plan_id=plan_id,
        created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        project_root=str(PROJECT_ROOT),
        config_path=str(resolved_config),
        config_sha256=hashlib.sha256(config_bytes).hexdigest(),
        git_commit=commit,
        dirty_worktree=dirty,
        source_state_hash=source_hash,
        fixture_root=str(resolved_fixtures),
        fixture_index_sha256=fixtures.index_sha256,
        sequence_id=SEQUENCE_ID,
        experiment_id=plan.experiment_id,
        trial_id=plan.trial_id,
        run_ids=tuple(str(uuid4()) for _ in range(PILOT_STEP_COUNT)),
        agent_id=agent_id,
        provider=selected.provider,
        model_id=selected.model,
        condition=plan.condition,
        output_root=str(resolved_output),
        run_root=str(resolved_output / "runs"),
        memory_root=str(resolved_output / "memory"),
        log_root=str(resolved_output / "logs"),
        protected_roots=(
            str(PROJECT_ROOT / "data" / "memory"),
            str(resolved_config),
            str(resolved_fixtures),
            str(PROJECT_ROOT / "main.py"),
            str(PROJECT_ROOT / "village"),
            str(PROJECT_ROOT / "experiment"),
            str(Path(__file__).resolve()),
        ),
        max_steps=PILOT_STEP_COUNT,
        planned_cost_ceiling_usd=declared_cost,
        max_total_cost_usd=float(max_total_cost_usd),
    )
    content = _canonical_json_bytes(record.to_dict())
    resolved_output.mkdir(parents=True)
    plan_path = resolved_output / "pilot-plan.json"
    try:
        with plan_path.open("xb") as stream:
            stream.write(content)
    except OSError as exc:
        raise PilotPlanError(f"Cannot write immutable pilot plan: {exc}") from exc
    return PreparedPilotPlan(
        record=record,
        path=plan_path,
        sha256=hashlib.sha256(content).hexdigest(),
    )


def _strict_json_object(content: bytes) -> Mapping[str, Any]:
    """Decode canonical JSON while rejecting duplicate object keys."""
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise PilotPlanError(f"Duplicate pilot plan key: {key}.")
            result[key] = value
        return result

    try:
        value = json.loads(content.decode("utf-8"), object_pairs_hook=unique_pairs)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PilotPlanError("Pilot plan must be valid UTF-8 JSON.") from exc
    if not isinstance(value, Mapping):
        raise PilotPlanError("Pilot plan must be a JSON object.")
    return value


def _require_fresh_execution_roots(record: PilotPlanRecord) -> None:
    """Reject result reuse or populated run, memory, and transcript roots."""
    result_path = Path(record.output_root) / "pilot-result.json"
    if result_path.exists():
        raise PilotLaunchError("pilot-result.json already exists for this plan.")
    for field_name in ("run_root", "memory_root", "log_root"):
        path = Path(getattr(record, field_name))
        if path.exists() and (not path.is_dir() or next(path.iterdir(), None) is not None):
            raise PilotLaunchError(f"{field_name} must be absent or empty.")


def review_pilot_plan(
    plan_path: str | Path,
    *,
    confirmed_sha256: str,
) -> ReviewedPilotPlan:
    """Verify reviewed plan bytes and reconstruct every provider-free input.

    Args:
        plan_path: Immutable JSON plan produced by ``prepare_pilot_plan``.
        confirmed_sha256: Exact digest explicitly supplied by the operator.

    Returns:
        The record plus freshly reconstructed configuration, fixtures, and plan.

    Why:
        A live command must fail before credentials or providers when reviewed
        bytes, source, configuration, fixtures, identities, or roots have drifted.
    """
    _require_sha256(confirmed_sha256, "confirmed_sha256")
    resolved_path = Path(plan_path).expanduser().resolve()
    try:
        content = resolved_path.read_bytes()
    except OSError as exc:
        raise PilotPlanError(f"Cannot read pilot plan: {exc}") from exc
    actual_sha256 = hashlib.sha256(content).hexdigest()
    if actual_sha256 != confirmed_sha256:
        raise PilotLaunchError("Confirmed SHA-256 does not match the pilot plan bytes.")
    payload = _strict_json_object(content)
    if _canonical_json_bytes(payload) != content:
        raise PilotPlanError("Pilot plan must retain its canonical JSON bytes.")
    record = PilotPlanRecord.from_dict(payload)
    if Path(record.project_root) != PROJECT_ROOT:
        raise PilotLaunchError("Pilot plan belongs to a different project root.")
    if resolved_path != Path(record.output_root) / "pilot-plan.json":
        raise PilotLaunchError("Pilot plan path differs from its declared output root.")
    _require_fresh_execution_roots(record)

    config_path = Path(record.config_path)
    fixture_root = Path(record.fixture_root)
    try:
        config_bytes = config_path.read_bytes()
        config = load_config(config_path)
        validate_fixture_repository(fixture_root)
        fixtures = load_fixture_split(fixture_root, TaskSplit.DEVELOPMENT)
    except (OSError, ValueError) as exc:
        raise PilotLaunchError(f"Cannot reconstruct reviewed pilot inputs: {exc}") from exc
    if hashlib.sha256(config_bytes).hexdigest() != record.config_sha256:
        raise PilotLaunchError("Configuration bytes changed after pilot planning.")
    if fixtures.index_sha256 != record.fixture_index_sha256:
        raise PilotLaunchError("Development fixture index changed after pilot planning.")
    commit, dirty, source_hash = read_source_state()
    if (
        commit != record.git_commit
        or dirty != record.dirty_worktree
        or source_hash != record.source_state_hash
    ):
        raise PilotLaunchError("Project source state changed after pilot planning.")
    sequence_plan = build_development_plan(
        config,
        fixtures,
        agent_id=record.agent_id,
        experiment_id=record.experiment_id,
        trial_id=record.trial_id,
    )
    if sequence_plan.condition != record.condition:
        raise PilotLaunchError("Reconstructed condition differs from the reviewed plan.")
    selected = config.agents.get(record.agent_id)
    if (
        selected is None
        or selected.provider != record.provider
        or selected.model != record.model_id
    ):
        raise PilotLaunchError("Selected provider or model changed after planning.")
    if planned_cost_ceiling(sequence_plan) != record.planned_cost_ceiling_usd:
        raise PilotLaunchError("Declared sequence cost changed after planning.")
    return ReviewedPilotPlan(
        record=record,
        path=resolved_path,
        sha256=actual_sha256,
        config=config,
        fixtures=fixtures,
        sequence_plan=sequence_plan,
    )


def _write_execution_record(
    output_root: Path,
    record: PilotExecutionRecord,
) -> Path:
    """Exclusively publish one canonical operator result beside its plan."""
    path = output_root / "pilot-result.json"
    content = _canonical_json_bytes(record.to_dict())
    try:
        with path.open("xb") as stream:
            stream.write(content)
    except OSError as exc:
        raise PilotLaunchError(f"Cannot write pilot execution result: {exc}") from exc
    return path


def execute_pilot_plan(
    plan_path: str | Path,
    *,
    confirmed_sha256: str,
    environment_loader=load_dotenv,
    controller=run_pilot_sequence,
    session_runner=main_module.run_session,
) -> ExecutedPilotPlan:
    """Execute one reviewed plan after every deterministic launch gate.

    Args:
        plan_path: Exact plan selected for live execution.
        confirmed_sha256: Operator confirmation bound to the plan bytes.
        environment_loader: Injectable dotenv loader used only after preflight.
        controller: Injectable sequence controller for provider-free tests.
        session_runner: Single-session runtime, normally ``main.run_session``.

    Returns:
        The immutable operator result and its file path.

    Why:
        Separating review from launch makes paid execution an explicit action and
        guarantees that credentials are unavailable during the dry-run path.
    """
    reviewed = review_pilot_plan(
        plan_path,
        confirmed_sha256=confirmed_sha256,
    )
    record = reviewed.record
    environment_loader(PROJECT_ROOT / ".env", override=False)
    required_keys = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "google": "GOOGLE_API_KEY",
    }
    try:
        required_key = required_keys[record.provider]
    except KeyError as exc:
        raise PilotLaunchError("Selected provider has no credential contract.") from exc
    if not os.environ.get(required_key):
        raise PilotLaunchError(
            f"Missing required environment variable for {record.provider}: {required_key}."
        )

    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    completed_steps: list[PilotStepResult] = []
    result: PilotSequenceResult | None = None
    error_category: str | None = None
    interrupted = False
    try:
        result = controller(
            reviewed.sequence_plan,
            reviewed.fixtures,
            reviewed.config,
            run_ids=record.run_ids,
            run_root=record.run_root,
            memory_root=record.memory_root,
            log_root=record.log_root,
            protected_roots=record.protected_roots,
            max_steps=record.max_steps,
            max_total_cost_usd=record.max_total_cost_usd,
            session_runner=session_runner,
            step_callback=completed_steps.append,
        )
    except KeyboardInterrupt:
        interrupted = True
        error_category = "KeyboardInterrupt"
    except Exception as exc:
        error_category = type(exc).__name__

    try:
        _, _, final_source_hash = read_source_state()
    except PilotPlanError:
        final_source_hash = None
    source_changed = final_source_hash != record.source_state_hash
    if source_changed:
        error_category = "SourceStateChanged"
    if result is not None:
        status = "stopped" if source_changed else result.status.value
        total_cost: float | None = result.total_estimated_cost_usd
        stop_reason = (
            "Project source state changed during pilot execution."
            if source_changed
            else result.stop_reason
        )
        steps = result.steps
    else:
        status = "interrupted" if interrupted and not source_changed else "stopped"
        total_cost = None
        stop_reason = (
            "Project source state changed during pilot execution."
            if source_changed
            else "Pilot execution stopped. Inspect the recorded run bundles."
        )
        steps = tuple(completed_steps)
    execution_record = PilotExecutionRecord(
        plan_id=record.plan_id,
        plan_sha256=reviewed.sha256,
        started_at=started_at,
        finished_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        status=status,
        steps=tuple(steps),
        completed_step_cost_usd=sum(
            step.estimated_cost_usd for step in completed_steps
        ),
        total_estimated_cost_usd=total_cost,
        stop_reason=stop_reason,
        error_category=error_category,
    )
    result_path = _write_execution_record(Path(record.output_root), execution_record)
    return ExecutedPilotPlan(record=execution_record, path=result_path)


def _read_operator_json(path: Path, label: str) -> tuple[Mapping[str, Any], bytes]:
    """Read one strict JSON operator record without accepting duplicate keys."""
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise PilotReviewError(f"Cannot read {label}: {exc}") from exc
    try:
        payload = _strict_json_object(content)
    except PilotPlanError as exc:
        raise PilotReviewError(f"Invalid {label}: {exc}") from exc
    return payload, content


def _load_completed_pilot(result_path: str | Path) -> CompletedPilotReview:
    """Validate an awaiting-review pilot and resolve its two review artifacts.

    Args:
        result_path: Immutable ``pilot-result.json`` emitted by live execution.

    Returns:
        Exact plan, fixture, bundle, report, and subject-artifact evidence.

    Why:
        Human scoring should begin only after the operator result, all five run
        bundles, and the evaluator inputs independently join to the same plan.
    """
    resolved_result = Path(result_path).expanduser().resolve()
    if resolved_result.name != "pilot-result.json":
        raise PilotReviewError("Review input must be named pilot-result.json.")
    result_payload, result_content = _read_operator_json(
        resolved_result, "pilot result"
    )
    if _canonical_json_bytes(result_payload) != result_content:
        raise PilotReviewError("Pilot result must retain its canonical JSON bytes.")
    result = PilotExecutionRecord.from_dict(result_payload)
    plan_path = resolved_result.parent / "pilot-plan.json"
    plan_payload, plan_content = _read_operator_json(plan_path, "pilot plan")
    if _canonical_json_bytes(plan_payload) != plan_content:
        raise PilotReviewError("Pilot plan must retain its canonical JSON bytes.")
    try:
        plan = PilotPlanRecord.from_dict(plan_payload)
    except PilotPlanError as exc:
        raise PilotReviewError(str(exc)) from exc
    plan_sha256 = hashlib.sha256(plan_content).hexdigest()
    result_sha256 = hashlib.sha256(result_content).hexdigest()
    if resolved_result.parent != Path(plan.output_root):
        raise PilotReviewError("Pilot result path differs from the plan output root.")
    if result.plan_id != plan.plan_id or result.plan_sha256 != plan_sha256:
        raise PilotReviewError("Pilot result does not identify the exact pilot plan.")
    if result.status != PilotStatus.AWAITING_HUMAN_REVIEW.value:
        raise PilotReviewError("Pilot is not awaiting human review.")
    if result.error_category is not None or len(result.steps) != PILOT_STEP_COUNT:
        raise PilotReviewError("Pilot result does not contain five clean steps.")
    if not isinstance(result.total_estimated_cost_usd, (int, float)):
        raise PilotReviewError("Completed pilot result must contain total cost evidence.")
    if result.total_estimated_cost_usd > plan.max_total_cost_usd:
        raise PilotReviewError("Pilot result exceeds its approved cost ceiling.")

    try:
        validate_fixture_repository(plan.fixture_root)
        fixtures = load_fixture_split(plan.fixture_root, TaskSplit.DEVELOPMENT)
    except ValueError as exc:
        raise PilotReviewError(f"Cannot load reviewed development fixtures: {exc}") from exc
    if fixtures.index_sha256 != plan.fixture_index_sha256:
        raise PilotReviewError("Development fixture index differs from the pilot plan.")
    try:
        sequence_plan = plan_fixture_sequence(
            fixtures,
            plan.sequence_id,
            experiment_id=plan.experiment_id,
            trial_id=plan.trial_id,
            condition=plan.condition,
        )
    except (KeyError, ProtocolValidationError, SequencePlanningError) as exc:
        raise PilotReviewError(f"Cannot reconstruct the pilot sequence: {exc}") from exc
    expected_instance_ids = tuple(
        step.task_instance.task_instance_id for step in sequence_plan.steps
    )
    observed_instance_ids = tuple(step.task_instance_id for step in result.steps)
    if observed_instance_ids != expected_instance_ids:
        raise PilotReviewError("Pilot steps differ from the planned task sequence.")

    completed_bundles: dict[str, Path] = {}
    for position, (step, expected_run_id) in enumerate(
        zip(result.steps, plan.run_ids, strict=True), start=1
    ):
        expected_bundle = Path(plan.run_root).resolve() / expected_run_id
        if (
            step.sequence_position != position
            or step.run_id != expected_run_id
            or step.bundle_path.resolve() != expected_bundle
            or step.inspection_status is not InspectionStatus.VALID
        ):
            raise PilotReviewError("Pilot step evidence differs from the reviewed plan.")
        expected_outcome = EvaluationStatus.SUCCESS if position < 5 else None
        if step.outcome_status is not expected_outcome:
            raise PilotReviewError("Pilot step outcome states are not review-ready.")
        completed_bundles[step.task_instance_id] = expected_bundle
    try:
        preflight = preflight_sequence(
            sequence_plan,
            completed_bundles=completed_bundles,
        )
    except SequencePlanningError as exc:
        raise PilotReviewError(f"Pilot bundle chain is invalid: {exc}") from exc
    if any(item.readiness is not StepReadiness.COMPLETED for item in preflight.steps):
        raise PilotReviewError("Pilot bundle chain is incomplete.")

    final_bundle = result.steps[-1].bundle_path.resolve()
    try:
        evaluated = load_evaluation_bundle(final_bundle)
    except EvaluationError as exc:
        raise PilotReviewError(str(exc)) from exc
    verification_artifacts = tuple(
        artifact
        for artifact in evaluated.artifacts
        if artifact.role.value == "verification_report"
    )
    bindings = tuple(evaluated.manifest.task.prior_artifact_bindings or ())
    if len(verification_artifacts) != 1 or len(bindings) != 1:
        raise PilotReviewError(
            "Final review requires one verification report and one subject binding."
        )
    report = verification_artifacts[0]
    binding = bindings[0]
    source_step = next(
        (step for step in result.steps if step.run_id == binding.source_run_id),
        None,
    )
    if source_step is None:
        raise PilotReviewError("Subject artifact run is absent from the pilot result.")
    try:
        source_bundle = load_evaluation_bundle(source_step.bundle_path)
    except EvaluationError as exc:
        raise PilotReviewError(str(exc)) from exc
    subject_matches = tuple(
        artifact
        for artifact in source_bundle.artifacts
        if artifact.artifact_id == binding.source_artifact_id
        and artifact.sha256 == binding.sha256
    )
    if len(subject_matches) != 1:
        raise PilotReviewError("Bound subject artifact is absent or has changed.")
    subject = subject_matches[0]
    report_path = evaluated.path / report.relative_path
    subject_path = source_bundle.path / subject.relative_path
    try:
        report_hash = hashlib.sha256(report_path.read_bytes()).hexdigest()
        subject_hash = hashlib.sha256(subject_path.read_bytes()).hexdigest()
    except OSError as exc:
        raise PilotReviewError(f"Review artifact is unreadable: {exc}") from exc
    if report_hash != report.sha256 or subject_hash != subject.sha256:
        raise PilotReviewError("Review artifact bytes differ from recorded hashes.")
    return CompletedPilotReview(
        plan=plan,
        plan_sha256=plan_sha256,
        result=result,
        result_path=resolved_result,
        result_sha256=result_sha256,
        fixtures=fixtures,
        final_bundle=final_bundle,
        final_artifact_id=report.artifact_id,
        final_artifact_sha256=report.sha256,
        final_artifact_path=report_path,
        subject_artifact_id=subject.artifact_id,
        subject_artifact_sha256=subject.sha256,
        subject_artifact_path=subject_path,
    )


def _review_contract(context: CompletedPilotReview) -> dict[str, Any]:
    """Build the immutable assessment fields from exact pilot evidence."""
    task_instance_id = context.result.steps[-1].task_instance_id
    instance = context.fixtures.task_instances[task_instance_id]
    definition = context.fixtures.task_definitions[instance.task_definition_id]
    if definition.rubric_id is None:
        raise PilotReviewError("Final task does not declare a human rubric.")
    rubric = context.fixtures.rubrics[definition.rubric_id]
    report_reference = f"artifact:{context.final_artifact_id}"
    subject_reference = f"source-artifact:{context.subject_artifact_id}"
    return {
        "schema_name": ASSESSMENT_SCHEMA_NAME,
        "schema_version": ASSESSMENT_SCHEMA_VERSION,
        "plan_id": context.plan.plan_id,
        "plan_sha256": context.plan_sha256,
        "pilot_result_sha256": context.result_sha256,
        "task_instance_id": task_instance_id,
        "run_id": context.result.steps[-1].run_id,
        "bundle_path": str(context.final_bundle),
        "rubric": rubric.to_dict(),
        "review_artifacts": [
            {
                "role": "verification_report",
                "artifact_id": context.final_artifact_id,
                "sha256": context.final_artifact_sha256,
                "path": str(context.final_artifact_path),
            },
            {
                "role": "subject_specification",
                "artifact_id": context.subject_artifact_id,
                "sha256": context.subject_artifact_sha256,
                "path": str(context.subject_artifact_path),
            },
        ],
        "allowed_evidence_references": [report_reference, subject_reference],
    }


def _assessment_template(context: CompletedPilotReview) -> dict[str, Any]:
    """Return an editable assessment with no oracle values or inferred scores."""
    contract = _review_contract(context)
    criteria = {
        criterion["criterion_id"]: {
            "score": None,
            "evidence_references": list(contract["allowed_evidence_references"]),
            "missing_evidence": None,
            "notes": None,
        }
        for criterion in contract["rubric"]["criteria"]
    }
    return {
        **contract,
        "assessor_id": "",
        "condition_blinding": ConditionBlindingStatus.UNBLINDED.value,
        "latency_ms": 0.0,
        "criteria": criteria,
    }


def prepare_human_review(
    result_path: str | Path,
    *,
    assessment_path: str | Path | None = None,
) -> PreparedHumanReview:
    """Write one editable, provider-free human assessment template.

    Args:
        result_path: Exact completed pilot operator result.
        assessment_path: Optional publication path, normally beside the result.

    Returns:
        Template path, initial digest, and validated review context.

    Why:
        Reviewers need exact subject evidence and rubric anchors before making
        the separate immutable decision to publish their completed assessment.
    """
    context = _load_completed_pilot(result_path)
    if (context.final_bundle / "outcome.json").exists():
        raise PilotReviewError("Final bundle already contains an outcome.")
    try:
        graders = load_persisted_grader_results(context.final_bundle)
    except EvaluationError as exc:
        raise PilotReviewError(str(exc)) from exc
    if (
        len(graders) != 1
        or graders[0].grader_type is not GraderType.DETERMINISTIC
    ):
        raise PilotReviewError(
            "Review preparation requires exactly one deterministic grader result."
        )
    target = Path(
        assessment_path
        or (context.result_path.parent / "human-review-assessment.json")
    ).expanduser().resolve()
    if target.parent != context.result_path.parent:
        raise PilotReviewError("Assessment must remain beside the pilot operator files.")
    if target.name != "human-review-assessment.json":
        raise PilotReviewError("Assessment must be named human-review-assessment.json.")
    content = _editable_json_bytes(_assessment_template(context))
    try:
        with target.open("xb") as stream:
            stream.write(content)
    except FileExistsError as exc:
        raise PilotReviewError("Human assessment file already exists.") from exc
    except OSError as exc:
        raise PilotReviewError(f"Cannot write human assessment: {exc}") from exc
    return PreparedHumanReview(
        path=target,
        sha256=hashlib.sha256(content).hexdigest(),
        context=context,
    )


def _human_scores_from_assessment(
    assessment: Mapping[str, Any],
    context: CompletedPilotReview,
) -> tuple[dict[str, HumanCriterionScore], str, float]:
    """Validate editable assessment fields and build evaluator score inputs."""
    expected_fields = set(_assessment_template(context))
    if set(assessment) != expected_fields:
        raise PilotReviewError("Human assessment fields differ from its schema.")
    expected_contract = _review_contract(context)
    for field_name, expected_value in expected_contract.items():
        if assessment.get(field_name) != expected_value:
            raise PilotReviewError(
                f"Human assessment changed immutable field {field_name}."
            )
    assessor_id = assessment.get("assessor_id")
    if not isinstance(assessor_id, str) or not assessor_id.strip():
        raise PilotReviewError("Human assessment requires a stable assessor ID.")
    if assessment.get("condition_blinding") != "unblinded":
        raise PilotReviewError(
            "Initial development review must honestly record unblinded status."
        )
    latency_ms = assessment.get("latency_ms")
    if (
        isinstance(latency_ms, bool)
        or not isinstance(latency_ms, (int, float))
        or not math.isfinite(float(latency_ms))
        or latency_ms < 0
    ):
        raise PilotReviewError("Human assessment latency_ms must be nonnegative.")
    raw_scores = assessment.get("criteria")
    rubric_ids = {
        item["criterion_id"] for item in expected_contract["rubric"]["criteria"]
    }
    if not isinstance(raw_scores, Mapping) or set(raw_scores) != rubric_ids:
        raise PilotReviewError("Human assessment must cover every criterion exactly.")
    allowed_bases = set(expected_contract["allowed_evidence_references"])
    scores: dict[str, HumanCriterionScore] = {}
    for criterion_id, raw_score in raw_scores.items():
        if not isinstance(raw_score, Mapping) or set(raw_score) != {
            "score",
            "evidence_references",
            "missing_evidence",
            "notes",
        }:
            raise PilotReviewError(f"Criterion {criterion_id} fields are invalid.")
        score = raw_score["score"]
        if score is not None and (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(float(score))
        ):
            raise PilotReviewError(f"Criterion {criterion_id} score is invalid.")
        references = raw_score["evidence_references"]
        if not isinstance(references, list) or not all(
            isinstance(item, str) and item.strip() for item in references
        ):
            raise PilotReviewError(
                f"Criterion {criterion_id} evidence references are invalid."
            )
        for reference in references:
            if not any(
                reference == base or reference.startswith(base + "#")
                for base in allowed_bases
            ):
                raise PilotReviewError(
                    f"Criterion {criterion_id} cites evidence outside the review set."
                )
        missing = raw_score["missing_evidence"]
        notes = raw_score["notes"]
        if missing is not None and (
            not isinstance(missing, str) or not missing.strip()
        ):
            raise PilotReviewError(
                f"Criterion {criterion_id} missing_evidence is invalid."
            )
        if notes is not None and (not isinstance(notes, str) or not notes.strip()):
            raise PilotReviewError(f"Criterion {criterion_id} notes are invalid.")
        if score is None and missing is None:
            raise PilotReviewError(
                f"Criterion {criterion_id} needs a score or explicit missing evidence."
            )
        scores[criterion_id] = HumanCriterionScore(
            score=score,
            evidence_references=tuple(references),
            missing_evidence=missing,
            notes=notes,
        )
    return scores, assessor_id, float(latency_ms)


def _require_matching_human_result(
    stored: GraderResult,
    proposed: GraderResult,
    assessment_sha256: str,
) -> None:
    """Accept an interrupted prior write only when its assessment is identical."""
    expected_metrics = {
        **proposed.metrics,
        "assessment_sha256": assessment_sha256,
    }
    if (
        stored.metrics != expected_metrics
        or stored.status is not proposed.status
        or stored.artifact_ids != proposed.artifact_ids
        or stored.criteria != proposed.criteria
        or stored.evidence_event_indices != proposed.evidence_event_indices
        or stored.missing_evidence != proposed.missing_evidence
        or stored.invalid_evidence != proposed.invalid_evidence
        or stored.usage != proposed.usage
        or stored.condition_blinding is not proposed.condition_blinding
    ):
        raise PilotReviewError(
            "Stored human grader does not match the confirmed assessment."
        )


def finalize_human_review(
    result_path: str | Path,
    assessment_path: str | Path,
    *,
    confirmed_sha256: str,
) -> FinalizedHumanReview:
    """Publish one confirmed human grader and aggregate final pilot outcome.

    Args:
        result_path: Exact completed pilot operator result.
        assessment_path: Completed editable assessment JSON.
        confirmed_sha256: Operator-confirmed hash of those assessment bytes.

    Returns:
        Immutable review summary, human grader, and final outcome.

    Why:
        Hash confirmation prevents accidental scoring publication and safe
        reuse of a matching stored grader closes the only two-write interruption
        window without weakening bundle immutability.
    """
    _require_sha256(confirmed_sha256, "confirmed_sha256")
    context = _load_completed_pilot(result_path)
    target = Path(assessment_path).expanduser().resolve()
    if (
        target.parent != context.result_path.parent
        or target.name != "human-review-assessment.json"
    ):
        raise PilotReviewError("Assessment path differs from the pilot review path.")
    assessment, assessment_content = _read_operator_json(target, "human assessment")
    actual_sha256 = hashlib.sha256(assessment_content).hexdigest()
    if actual_sha256 != confirmed_sha256:
        raise PilotReviewError(
            "Confirmed SHA-256 does not match the human assessment bytes."
        )
    scores, assessor_id, latency_ms = _human_scores_from_assessment(
        assessment, context
    )
    review_result_path = context.result_path.parent / "human-review-result.json"
    if review_result_path.exists():
        raise PilotReviewError("Human review result already exists.")

    task_instance_id = context.result.steps[-1].task_instance_id
    instance = context.fixtures.task_instances[task_instance_id]
    definition = context.fixtures.task_definitions[instance.task_definition_id]
    oracle = context.fixtures.task_oracles[task_instance_id]
    if definition.rubric_id is None:
        raise PilotReviewError("Final task does not declare a human rubric.")
    rubric = context.fixtures.rubrics[definition.rubric_id]
    try:
        proposed = build_human_rubric_result(
            context.final_bundle,
            definition,
            oracle,
            rubric,
            scores,
            assessor_id=assessor_id,
            condition_blinding=ConditionBlindingStatus.UNBLINDED,
            latency_ms=latency_ms,
        )
        stored_results = load_persisted_grader_results(context.final_bundle)
    except EvaluationError as exc:
        raise PilotReviewError(str(exc)) from exc
    deterministic = tuple(
        item for item in stored_results if item.grader_type is GraderType.DETERMINISTIC
    )
    human = tuple(
        item for item in stored_results if item.grader_type is GraderType.HUMAN_RUBRIC
    )
    if len(deterministic) != 1 or (
        deterministic[0].evaluator.evaluator_id
        not in definition.deterministic_grader_ids
    ):
        raise PilotReviewError(
            "Final bundle does not contain its one declared deterministic grader."
        )
    if len(human) > 1:
        raise PilotReviewError("Final bundle contains multiple human graders.")
    if human:
        human_result = human[0]
        _require_matching_human_result(
            human_result, proposed, actual_sha256
        )
    else:
        human_result = replace(
            proposed,
            metrics={
                **proposed.metrics,
                "assessment_sha256": actual_sha256,
            },
        )
        try:
            write_grader_result(context.final_bundle, human_result)
        except RecorderError as exc:
            raise PilotReviewError(str(exc)) from exc

    outcome_path = context.final_bundle / "outcome.json"
    if outcome_path.exists():
        try:
            outcome = OutcomeRecord.from_json(outcome_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PilotReviewError("Existing final outcome is unreadable.") from exc
    else:
        try:
            persisted = load_persisted_grader_results(context.final_bundle)
            outcome = aggregate_outcome(
                context.final_bundle,
                definition,
                oracle,
                persisted,
                rubric=rubric,
            )
            write_outcome(context.final_bundle, outcome)
        except (EvaluationError, RecorderError) as exc:
            raise PilotReviewError(str(exc)) from exc
    inspection = inspect_run_bundle(context.final_bundle)
    if inspection.status is not InspectionStatus.VALID:
        raise PilotReviewError("Finalized human-review bundle failed inspection.")
    try:
        human_path = next(
            path
            for path in (context.final_bundle / "evaluation" / "grader-results").iterdir()
            if path.name == f"{human_result.result_id}.json"
        )
        human_sha256 = hashlib.sha256(human_path.read_bytes()).hexdigest()
        outcome_sha256 = hashlib.sha256(outcome_path.read_bytes()).hexdigest()
    except (OSError, StopIteration) as exc:
        raise PilotReviewError("Final review evidence is unreadable.") from exc
    review_record = {
        "schema_name": REVIEW_RESULT_SCHEMA_NAME,
        "schema_version": REVIEW_RESULT_SCHEMA_VERSION,
        "completed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "plan_id": context.plan.plan_id,
        "plan_sha256": context.plan_sha256,
        "pilot_result_sha256": context.result_sha256,
        "assessment_sha256": actual_sha256,
        "assessor_id": assessor_id,
        "condition_blinding": ConditionBlindingStatus.UNBLINDED.value,
        "bundle_path": str(context.final_bundle),
        "human_grader_result_id": human_result.result_id,
        "human_grader_path": str(human_path),
        "human_grader_sha256": human_sha256,
        "outcome_path": str(outcome_path),
        "outcome_sha256": outcome_sha256,
        "outcome_status": outcome.status.value,
    }
    try:
        with review_result_path.open("xb") as stream:
            stream.write(_canonical_json_bytes(review_record))
    except FileExistsError as exc:
        raise PilotReviewError("Human review result already exists.") from exc
    except OSError as exc:
        raise PilotReviewError(f"Cannot write human review result: {exc}") from exc
    return FinalizedHumanReview(
        path=review_result_path,
        outcome=outcome,
        human_result=human_result,
    )


def _build_parser() -> argparse.ArgumentParser:
    """Build the operator CLI without performing planning side effects."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan", help="write a provider-free pilot plan")
    plan.add_argument("--agent-id", required=True)
    plan.add_argument("--max-total-cost-usd", required=True, type=float)
    plan.add_argument("--output-root", type=Path, default=None)
    plan.add_argument("--config", type=Path, default=PROJECT_ROOT / "config.yaml")
    execute = commands.add_parser(
        "execute",
        help="execute one exact reviewed plan",
    )
    execute.add_argument("--plan", required=True, type=Path)
    execute.add_argument("--confirm-plan-sha256", required=True)
    prepare_review = commands.add_parser(
        "prepare-review",
        help="write a provider-free editable human assessment",
    )
    prepare_review.add_argument("--result", required=True, type=Path)
    finalize_review = commands.add_parser(
        "finalize-review",
        help="publish one exact reviewed assessment and final outcome",
    )
    finalize_review.add_argument("--result", required=True, type=Path)
    finalize_review.add_argument("--assessment", required=True, type=Path)
    finalize_review.add_argument("--confirm-assessment-sha256", required=True)
    return parser


def main() -> int:
    """Prepare, explicitly execute, or review one bounded development pilot."""
    args = _build_parser().parse_args()
    try:
        if args.command == "plan":
            prepared = prepare_pilot_plan(
                agent_id=args.agent_id,
                max_total_cost_usd=args.max_total_cost_usd,
                output_root=args.output_root,
                config_path=args.config,
            )
            record = prepared.record
            print(f"Pilot plan: {prepared.path}")
            print(f"Plan SHA-256: {prepared.sha256}")
            print(f"Agent: {record.agent_id} ({record.provider}, {record.model_id})")
            print(f"Runs: {record.max_steps}")
            print(f"Declared maximum: ${record.planned_cost_ceiling_usd:.2f}")
            print(f"Approved ceiling: ${record.max_total_cost_usd:.2f}")
            print("Provider clients were not constructed.")
            print(
                "Live execution requires a separate command with "
                "--confirm-plan-sha256 set to the digest above."
            )
            return 0
        if args.command == "execute":
            executed = execute_pilot_plan(
                args.plan,
                confirmed_sha256=args.confirm_plan_sha256,
            )
            print(f"Pilot result: {executed.path}")
            print(f"Status: {executed.record.status}")
            if executed.record.total_estimated_cost_usd is None:
                print("Total estimated cost: unavailable after interrupted execution")
                print(
                    "Completed-step estimated cost: "
                    f"${executed.record.completed_step_cost_usd:.6f}"
                )
            else:
                print(
                    "Total estimated cost: "
                    f"${executed.record.total_estimated_cost_usd:.6f}"
                )
            if executed.record.stop_reason:
                print(f"Stop reason: {executed.record.stop_reason}")
            if executed.record.status in {
                PilotStatus.COMPLETE.value,
                PilotStatus.AWAITING_HUMAN_REVIEW.value,
            }:
                return 0
            return 130 if executed.record.status == "interrupted" else 2
        if args.command == "prepare-review":
            prepared = prepare_human_review(args.result)
            print(f"Human assessment: {prepared.path}")
            print(f"Initial assessment SHA-256: {prepared.sha256}")
            print(f"Verification report: {prepared.context.final_artifact_path}")
            print(f"Subject specification: {prepared.context.subject_artifact_path}")
            print("Provider clients were not constructed.")
            print(
                "Complete the assessor ID and every criterion, then calculate the "
                "edited file's SHA-256 before finalization."
            )
            return 0
        if args.command == "finalize-review":
            finalized = finalize_human_review(
                args.result,
                args.assessment,
                confirmed_sha256=args.confirm_assessment_sha256,
            )
            print(f"Human review result: {finalized.path}")
            print(f"Outcome: {finalized.outcome.status.value}")
            print(f"Human grader: {finalized.human_result.status.value}")
            return 0
        raise PilotPlanError("Unsupported pilot command.")
    except (PilotPlanError, PilotLaunchError, PilotReviewError) as exc:
        print(f"Pilot refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
