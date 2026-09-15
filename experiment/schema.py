"""Define and validate durable records used by Phase 2 and Phase 3 experiments.

This module owns vocabulary and JSON serialization only. It does not choose
storage paths, observe runtime calls, or evaluate task outcomes.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime, timezone
from enum import Enum
from pathlib import PurePosixPath
from typing import Any, Mapping, TypeVar
from uuid import UUID


EXPERIMENT_SCHEMA_NAME = "ai-village-experiment"
EXPERIMENT_SCHEMA_VERSION = "1.9.0"
SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS = frozenset(
    {"1.0.0", "1.1.0", "1.2.0", "1.3.0", "1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
)

JsonValue = (
    None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]
)
EnumType = TypeVar("EnumType", bound=Enum)


class SchemaValidationError(ValueError):
    """Report a malformed experiment record with its field path."""


class TaskSemantic(str, Enum):
    """State how a task instance may relate to work from an earlier run."""

    PRODUCE_NEW = "produce_new"
    CONTINUE = "continue"
    REVISE = "revise"
    REUSE_IF_VALID = "reuse_if_valid"
    VERIFY = "verify"


TASK_SEMANTIC_REQUIREMENTS = {
    TaskSemantic.PRODUCE_NEW: (
        "Produce a new primary artifact for this task instance. An earlier "
        "completion claim does not fulfill this request, and prior work cannot be "
        "treated as the submitted artifact."
    ),
    TaskSemantic.CONTINUE: (
        "Produce a successor to the declared prior artifact. Preserve required "
        "prior state and make the continuation relationship explicit."
    ),
    TaskSemantic.REVISE: (
        "Produce a changed replacement for the declared prior artifact. Preserve "
        "unaffected requirements and make the revision relationship explicit."
    ),
    TaskSemantic.REUSE_IF_VALID: (
        "Verify the declared prior artifact against the current request. Reuse it "
        "only if it remains valid. Otherwise produce a corrected artifact."
    ),
    TaskSemantic.VERIFY: (
        "Inspect the declared prior artifact and report whether it satisfies the "
        "current request. Verification alone must not be described as new production."
    ),
}


CONVERSATION_SEMANTIC_REQUIREMENTS = {
    TaskSemantic.PRODUCE_NEW: "Address the current request. An earlier completion claim does not fulfill it.",
    TaskSemantic.CONTINUE: "Continue the declared prior work while preserving requirements that still apply.",
    TaskSemantic.REVISE: "Revise the declared prior work according to the current request, preserving unaffected requirements.",
    TaskSemantic.REUSE_IF_VALID: "Check the declared prior work against the current request. Reuse it if valid, otherwise correct it.",
    TaskSemantic.VERIFY: "Assess whether the declared prior work satisfies the current request. Distinguish verification from new work.",
}


class ArtifactDisposition(str, Enum):
    """Describe how the evaluated run relates to its expected artifact."""

    PRODUCED = "produced"
    REVISED = "revised"
    REUSED = "reused"
    RECONSTRUCTED = "reconstructed"
    REFERENCED = "referenced"
    MISSING = "missing"
    NOT_APPLICABLE = "not_applicable"


class ArtifactRole(str, Enum):
    """Name the initial task-defined roles of durable artifacts."""

    PRIMARY_DELIVERABLE = "primary_deliverable"
    SOURCE_ARTIFACT = "source_artifact"
    VERIFICATION_REPORT = "verification_report"
    SUPPORTING_ARTIFACT = "supporting_artifact"


class ArtifactLineageRelation(str, Enum):
    """Describe one observable relationship to a declared source artifact."""

    CONTINUES = "continues"
    REVISES = "revises"
    REUSES = "reuses"
    RECONSTRUCTS = "reconstructs"
    REFERENCES = "references"
    DERIVED_FROM = "derived_from"


class ArtifactValidationStatus(str, Enum):
    """Record deterministic validation performed before durable capture."""

    VALID = "valid"


class ArtifactCaptureFailureKind(str, Enum):
    """Classify artifact submission failures without guessing task success."""

    MALFORMED_SUBMISSION = "malformed_submission"
    MISSING_SUBMISSION = "missing_submission"
    INVALID_SOURCE = "invalid_source"
    WRITE_FAILURE = "write_failure"


class EvaluationStatus(str, Enum):
    """Represent an evaluator judgment without implying runtime completion."""

    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILURE = "failure"
    INDETERMINATE = "indeterminate"


class GraderType(str, Enum):
    """Identify the evidence source used by one grader result."""

    DETERMINISTIC = "deterministic"
    HUMAN_RUBRIC = "human_rubric"


class GraderStatus(str, Enum):
    """Summarize one grader without conflating it with the final outcome."""

    PASSED = "passed"
    FAILED = "failed"
    INDETERMINATE = "indeterminate"


class CriterionStatus(str, Enum):
    """Classify criterion evidence before final outcome aggregation."""

    PASSED = "passed"
    FAILED = "failed"
    MISSING_EVIDENCE = "missing_evidence"
    INVALID_EVIDENCE = "invalid_evidence"


class ConditionBlindingStatus(str, Enum):
    """Record whether a grader could observe the experimental condition."""

    BLINDED = "blinded"
    UNBLINDED = "unblinded"
    NOT_APPLICABLE = "not_applicable"


class MissingEvidenceBehavior(str, Enum):
    """Declare how a rubric treats absent observable evidence."""

    FAILURE = "failure"
    INDETERMINATE = "indeterminate"


class RunState(str, Enum):
    """Identify whether a manifest describes an active or finalized run."""

    RUNNING = "running"
    FINISHED = "finished"


class TerminationReason(str, Enum):
    """Classify why execution stopped at the orchestration boundary."""

    CONSENSUS = "consensus"
    TURN_LIMIT = "turn_limit"
    BUDGET_EXHAUSTED = "budget_exhausted"
    AGENT_FAILURES = "agent_failures"
    PROVIDER_FAILURE = "provider_failure"
    INTERRUPTED = "interrupted"
    RUNTIME_ERROR = "runtime_error"
    RECORDER_FAILURE = "recorder_failure"
    PROTOCOL_REPAIR_EXHAUSTED = "protocol_repair_exhausted"


class BudgetPurpose(str, Enum):
    """Separate provider usage by lifecycle responsibility."""

    INFERENCE = "inference"
    SHUTDOWN = "shutdown"
    EVALUATION = "evaluation"


class EventType(str, Enum):
    """Name the observable event kinds supported by the current schema reader."""

    RUN_STARTED = "run_started"
    MODEL_OPERATION_STARTED = "model_operation_started"
    MODEL_OPERATION_FINISHED = "model_operation_finished"
    MODEL_OPERATION_FAILED = "model_operation_failed"
    TOOL_OPERATION_STARTED = "tool_operation_started"
    TOOL_OPERATION_FINISHED = "tool_operation_finished"
    TOOL_OPERATION_FAILED = "tool_operation_failed"
    TURN_COMMITTED = "turn_committed"
    TASK_ACTION_RECORDED = "task_action_recorded"
    EVALUATION_TARGET_SELECTED = "evaluation_target_selected"
    ARTIFACT_CAPTURED = "artifact_captured"
    ARTIFACT_CAPTURE_FAILED = "artifact_capture_failed"
    ARTIFACT_CANDIDATE_SELECTED = "artifact_candidate_selected"
    CANDIDATE_APPROVAL_RECORDED = "candidate_approval_recorded"
    CANDIDATE_APPROVAL_WITHDRAWN = "candidate_approval_withdrawn"
    CANDIDATE_APPROVALS_INVALIDATED = "candidate_approvals_invalidated"
    BUDGET_GATE_REJECTED = "budget_gate_rejected"
    MEMORY_OPERATION = "memory_operation"
    SHUTDOWN_STAGE = "shutdown_stage"
    RUN_FINISHED = "run_finished"


class ModelOperationPurpose(str, Enum):
    """Identify why a provider call was made within the run lifecycle."""

    CONVERSATION = "conversation"
    PERSONAL_SUMMARY = "personal_summary"
    DECISION_EXTRACTION = "decision_extraction"
    CONSENSUS_MERGE = "consensus_merge"
    TOOL_FOLLOWUP = "tool_followup"


class ShutdownStage(str, Enum):
    """Name the independently observable current memory-shutdown operations."""

    PERSONAL_SUMMARY = "personal_summary"
    DECISION_EXTRACTION = "decision_extraction"
    CONSENSUS_MERGE = "consensus_merge"
    PERSONAL_MEMORY_WRITE = "personal_memory_write"
    SHARED_MEMORY_WRITE = "shared_memory_write"


class ShutdownStageStatus(str, Enum):
    """Classify the final result of a requested shutdown stage."""

    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


def _require_string(value: Any, field_path: str) -> None:
    """Require a nonempty string while preserving its exact value."""
    if not isinstance(value, str) or not value.strip():
        raise SchemaValidationError(f"{field_path} must be a nonempty string.")


def _require_optional_string(value: Any, field_path: str) -> None:
    """Validate an optional string without collapsing absence into emptiness."""
    if value is not None:
        _require_string(value, field_path)


def _require_uuid(value: Any, field_path: str) -> None:
    """Require a UUID string so run identities do not collide by timestamp."""
    _require_string(value, field_path)
    try:
        UUID(value)
    except (ValueError, AttributeError) as exc:
        raise SchemaValidationError(
            f"{field_path} must be a valid UUID string."
        ) from exc


def _parse_utc_timestamp(value: Any, field_path: str) -> datetime:
    """Parse a timezone-aware UTC timestamp and return its datetime value."""
    _require_string(value, field_path)
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise SchemaValidationError(
            f"{field_path} must be a valid ISO 8601 timestamp."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise SchemaValidationError(
            f"{field_path} must be timezone-aware and expressed in UTC."
        )
    return parsed


def _require_date(value: Any, field_path: str) -> None:
    """Require an ISO calendar date used for pricing provenance."""
    _require_string(value, field_path)
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise SchemaValidationError(f"{field_path} must be an ISO date.") from exc


def _require_int(value: Any, field_path: str, *, minimum: int) -> None:
    """Require an integer at or above an inclusive lower bound."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaValidationError(f"{field_path} must be an integer.")
    if value < minimum:
        raise SchemaValidationError(
            f"{field_path} must be at least {minimum}, got {value}."
        )


def _require_optional_int(value: Any, field_path: str, *, minimum: int) -> None:
    """Validate an optional bounded integer without inventing a default."""
    if value is not None:
        _require_int(value, field_path, minimum=minimum)


def _require_number(value: Any, field_path: str, *, minimum: float = 0.0) -> None:
    """Require a finite numeric value at or above an inclusive lower bound."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaValidationError(f"{field_path} must be a number.")
    if not math.isfinite(float(value)):
        raise SchemaValidationError(f"{field_path} must be finite.")
    if value < minimum:
        raise SchemaValidationError(
            f"{field_path} must be at least {minimum}, got {value}."
        )


def _require_optional_number(value: Any, field_path: str) -> None:
    """Validate an optional finite nonnegative number."""
    if value is not None:
        _require_number(value, field_path)


def _require_enum(value: Any, enum_type: type[EnumType], field_path: str) -> None:
    """Require a declared enum instead of an unchecked free-form string."""
    if not isinstance(value, enum_type):
        allowed = ", ".join(member.value for member in enum_type)
        raise SchemaValidationError(f"{field_path} must be one of: {allowed}.")


def _parse_enum(
    value: Any, enum_type: type[EnumType], field_path: str
) -> EnumType:
    """Convert a JSON enum value into its member with a clear error."""
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        allowed = ", ".join(member.value for member in enum_type)
        raise SchemaValidationError(f"{field_path} must be one of: {allowed}.") from exc


def _require_sha256(value: Any, field_path: str) -> None:
    """Require a 64-character hexadecimal SHA-256 digest."""
    _require_string(value, field_path)
    valid = len(value) == 64 and all(
        character in "0123456789abcdefABCDEF" for character in value
    )
    if not valid:
        raise SchemaValidationError(
            f"{field_path} must be a 64-character SHA-256 hash."
        )


def _require_supported_schema_version(value: Any, field_path: str) -> None:
    """Accept current records and the immutable Phase 2 bundle version."""
    if value not in SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS))
        raise SchemaValidationError(
            f"{field_path} must be one of the supported versions: {supported}."
        )


def _require_string_list(values: Any, field_path: str) -> None:
    """Require a list of distinct nonempty strings."""
    if not isinstance(values, list):
        raise SchemaValidationError(f"{field_path} must be a list.")
    for index, value in enumerate(values):
        _require_string(value, f"{field_path}[{index}]")
    if len(values) != len(set(values)):
        raise SchemaValidationError(f"{field_path} must not contain duplicates.")


def _validate_json_value(value: Any, field_path: str) -> None:
    """Reject values that cannot be represented safely in JSON."""
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SchemaValidationError(
                f"{field_path} must contain finite JSON numbers."
            )
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{field_path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise SchemaValidationError(f"{field_path} keys must be strings.")
            _validate_json_value(item, f"{field_path}.{key}")
        return
    raise SchemaValidationError(
        f"{field_path} contains unsupported value type {type(value).__name__}."
    )


def _to_json_value(value: Any) -> JsonValue:
    """Recursively convert dataclasses and enums into JSON values."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _to_json_value(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, list):
        return [_to_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    return value


def _require_mapping(value: Any, field_path: str) -> Mapping[str, Any]:
    """Return a mapping or identify the malformed record location."""
    if not isinstance(value, Mapping):
        raise SchemaValidationError(f"{field_path} must be an object.")
    return value


def _construct_error(record_name: str, exc: Exception) -> SchemaValidationError:
    """Wrap missing or unexpected fields in the schema's public error type."""
    return SchemaValidationError(f"Invalid {record_name} record: {exc}")


class JsonRecord:
    """Provide shared JSON encoding for validated top-level records."""

    def to_dict(self) -> dict[str, JsonValue]:
        """Return a recursively JSON-compatible dictionary for this record."""
        encoded = _to_json_value(self)
        if not isinstance(encoded, dict):
            raise TypeError("A JSON record must encode to an object.")
        return encoded

    def to_json(self) -> str:
        """Serialize the record deterministically for storage or comparison."""
        return json.dumps(
            self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )

    @classmethod
    def from_json(cls, raw: str):
        """Parse JSON and delegate nested reconstruction to from_dict."""
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise SchemaValidationError(f"Invalid {cls.__name__} JSON: {exc}") from exc
        _require_mapping(value, cls.__name__)
        return cls.from_dict(value)


@dataclass
class ExperimentalIdentity:
    """Identify the study, task, condition, and matched trial for one run."""

    experiment_id: str | None
    task_definition_id: str
    task_instance_id: str
    condition_id: str
    trial_id: str
    task_definition_version: str | None = None
    sequence_id: str | None = None
    sequence_position: int | None = None

    def __post_init__(self) -> None:
        """Keep conceptually distinct experimental identities explicit."""
        _require_optional_string(self.experiment_id, "identity.experiment_id")
        _require_string(self.task_definition_id, "identity.task_definition_id")
        _require_string(self.task_instance_id, "identity.task_instance_id")
        _require_string(self.condition_id, "identity.condition_id")
        _require_string(self.trial_id, "identity.trial_id")
        _require_optional_string(
            self.task_definition_version, "identity.task_definition_version"
        )
        _require_optional_string(self.sequence_id, "identity.sequence_id")
        _require_optional_int(
            self.sequence_position, "identity.sequence_position", minimum=1
        )
        if (self.sequence_id is None) != (self.sequence_position is None):
            raise SchemaValidationError(
                "identity.sequence_id and identity.sequence_position must be "
                "provided together."
            )
        if self.task_definition_id == self.task_instance_id:
            raise SchemaValidationError(
                "identity.task_definition_id and identity.task_instance_id "
                "must be distinct."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExperimentalIdentity":
        """Rebuild identity fields from their JSON representation."""
        try:
            return cls(**dict(_require_mapping(data, "identity")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("ExperimentalIdentity", exc) from exc


@dataclass(frozen=True)
class ResolvedArtifactBinding:
    """Bind one condition-neutral task slot to an exact prior artifact.

    Why:
        A matched task instance must keep the same logical prior-work request across
        conditions, while each condition produces different run and artifact IDs.
        Recording both identities before execution preserves fairness and lineage.
    """

    logical_reference: str
    source_run_id: str
    source_task_instance_id: str
    source_artifact_id: str
    artifact_role: ArtifactRole
    sha256: str
    media_type: str
    serialization_version: str

    def __post_init__(self) -> None:
        """Validate stable slot identity and exact source artifact provenance."""
        _require_string(self.logical_reference, "artifact_binding.logical_reference")
        _require_uuid(self.source_run_id, "artifact_binding.source_run_id")
        _require_string(
            self.source_task_instance_id,
            "artifact_binding.source_task_instance_id",
        )
        _require_uuid(self.source_artifact_id, "artifact_binding.source_artifact_id")
        _require_enum(
            self.artifact_role, ArtifactRole, "artifact_binding.artifact_role"
        )
        _require_sha256(self.sha256, "artifact_binding.sha256")
        _require_string(self.media_type, "artifact_binding.media_type")
        _require_string(
            self.serialization_version,
            "artifact_binding.serialization_version",
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResolvedArtifactBinding":
        """Rebuild one resolved source binding from its manifest representation."""
        values = dict(_require_mapping(data, "artifact_binding"))
        try:
            values["artifact_role"] = _parse_enum(
                values["artifact_role"],
                ArtifactRole,
                "artifact_binding.artifact_role",
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("ResolvedArtifactBinding", exc) from exc


@dataclass
class TaskContract:
    """Record the exact task request and its relationship to prior work."""

    prompt: str
    semantic: TaskSemantic
    prior_references: list[str] | None = None
    primary_artifact_role: str | None = None
    prior_reference_hashes: dict[str, str] | None = None
    resolved_prior_artifacts: dict[str, str] | None = None
    context_hash: str | None = None
    expected_artifact_roles: list[str] | None = None
    artifact_media_type: str | None = None
    artifact_serialization_version: str | None = None
    prior_artifact_bindings: list[ResolvedArtifactBinding] | None = None
    inputs: dict[str, JsonValue] | None = None
    # None preserves the original renderer and context hashes for historical runs.
    context_format: str | None = None

    def __post_init__(self) -> None:
        """Require references for task semantics that depend on prior state."""
        if self.context_format not in (None, "conversation-v1"):
            raise SchemaValidationError("Unknown task.context_format.")
        if self.context_format == "conversation-v1" and (
            self.primary_artifact_role is not None or self.expected_artifact_roles
            or self.artifact_media_type is not None or self.artifact_serialization_version is not None
            or self.inputs is not None or self.prior_artifact_bindings
        ):
            raise SchemaValidationError("Conversation context cannot replace a declared artifact contract.")
        _require_string(self.prompt, "task.prompt")
        _require_enum(self.semantic, TaskSemantic, "task.semantic")
        if self.inputs is not None:
            if not isinstance(self.inputs, dict):
                raise SchemaValidationError("task.inputs must be an object.")
            _validate_json_value(self.inputs, "task.inputs")
            normalized_inputs = _to_json_value(self.inputs)
            if not isinstance(normalized_inputs, dict):
                raise SchemaValidationError("task.inputs must remain an object.")
            self.inputs = normalized_inputs
        if self.prior_references is None:
            self.prior_references = []
        _require_string_list(self.prior_references, "task.prior_references")
        _require_optional_string(
            self.primary_artifact_role, "task.primary_artifact_role"
        )
        if self.expected_artifact_roles is None:
            self.expected_artifact_roles = []
        _require_string_list(
            self.expected_artifact_roles, "task.expected_artifact_roles"
        )
        _require_optional_string(
            self.artifact_media_type, "task.artifact_media_type"
        )
        _require_optional_string(
            self.artifact_serialization_version,
            "task.artifact_serialization_version",
        )
        serialization_fields = (
            self.artifact_media_type,
            self.artifact_serialization_version,
        )
        if any(value is not None for value in serialization_fields) and (
            self.primary_artifact_role is None
            or not self.expected_artifact_roles
            or not all(value is not None for value in serialization_fields)
        ):
            raise SchemaValidationError(
                "task expected roles, primary artifact role, media type, and "
                "serialization version must be provided together."
            )
        if self.prior_reference_hashes is not None:
            if not isinstance(self.prior_reference_hashes, dict):
                raise SchemaValidationError(
                    "task.prior_reference_hashes must be an object."
                )
            if set(self.prior_reference_hashes) != set(self.prior_references):
                raise SchemaValidationError(
                    "task.prior_reference_hashes must cover exactly "
                    "task.prior_references."
                )
            for reference, digest in self.prior_reference_hashes.items():
                _require_sha256(
                    digest, f"task.prior_reference_hashes.{reference}"
                )
        if self.prior_artifact_bindings is not None:
            if not isinstance(self.prior_artifact_bindings, list) or not all(
                isinstance(item, ResolvedArtifactBinding)
                for item in self.prior_artifact_bindings
            ):
                raise SchemaValidationError(
                    "task.prior_artifact_bindings must contain "
                    "ResolvedArtifactBinding records."
                )
            binding_references = [
                item.logical_reference for item in self.prior_artifact_bindings
            ]
            if len(binding_references) != len(set(binding_references)):
                raise SchemaValidationError(
                    "task.prior_artifact_bindings must not repeat a logical reference."
                )
            if set(binding_references) != set(self.prior_references):
                raise SchemaValidationError(
                    "task.prior_artifact_bindings must cover exactly "
                    "task.prior_references."
                )
            if self.prior_reference_hashes is None:
                raise SchemaValidationError(
                    "task.prior_reference_hashes is required with prior artifact "
                    "bindings."
                )
            for binding in self.prior_artifact_bindings:
                if self.prior_reference_hashes[binding.logical_reference] != binding.sha256:
                    raise SchemaValidationError(
                        "A prior artifact binding hash does not match "
                        "task.prior_reference_hashes."
                    )
        if (self.resolved_prior_artifacts is None) != (self.context_hash is None):
            raise SchemaValidationError(
                "task.resolved_prior_artifacts and task.context_hash must be "
                "provided together."
            )
        if self.resolved_prior_artifacts is not None:
            if not isinstance(self.resolved_prior_artifacts, dict):
                raise SchemaValidationError(
                    "task.resolved_prior_artifacts must be an object."
                )
            if set(self.resolved_prior_artifacts) != set(self.prior_references):
                raise SchemaValidationError(
                    "task.resolved_prior_artifacts must cover exactly "
                    "task.prior_references."
                )
            if self.prior_reference_hashes is None:
                raise SchemaValidationError(
                    "task.prior_reference_hashes is required with resolved prior "
                    "artifacts."
                )
            for reference, content in self.resolved_prior_artifacts.items():
                _require_string(
                    content, f"task.resolved_prior_artifacts.{reference}"
                )
                if task_context_sha256(content) != self.prior_reference_hashes[reference]:
                    raise SchemaValidationError(
                        f"Resolved prior reference '{reference}' does not match its hash."
                    )
            _require_sha256(self.context_hash, "task.context_hash")
        if self.semantic is not TaskSemantic.PRODUCE_NEW and not self.prior_references:
            raise SchemaValidationError(
                "task.prior_references is required for semantic "
                f"'{self.semantic.value}'."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TaskContract":
        """Rebuild a task contract and restore its semantic enum."""
        values = dict(_require_mapping(data, "task"))
        try:
            values["semantic"] = _parse_enum(
                values["semantic"], TaskSemantic, "task.semantic"
            )
            if values.get("prior_artifact_bindings") is not None:
                values["prior_artifact_bindings"] = [
                    ResolvedArtifactBinding.from_dict(item)
                    for item in values["prior_artifact_bindings"]
                ]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("TaskContract", exc) from exc


def task_context_sha256(rendered_context: str) -> str:
    """Hash the exact UTF-8 task context supplied to every task-facing agent.

    Args:
        rendered_context: Fully resolved authoritative task-context text.

    Returns:
        Lowercase SHA-256 digest of the exact encoded text.

    Why:
        The hash makes task prompting drift observable without relying only on a
        human-maintained template version.
    """
    _require_string(rendered_context, "rendered_context")
    return hashlib.sha256(rendered_context.encode("utf-8")).hexdigest()


def render_task_context(
    identity: ExperimentalIdentity,
    task: TaskContract,
    resolved_prior_artifacts: Mapping[str, str] | None = None,
) -> str:
    """Render one authoritative task contract and exact declared prior artifacts.

    Args:
        identity: Experimental identities and optional sequence position for the run.
        task: Exact objective, semantic, artifact role, declared references, and context format.
        resolved_prior_artifacts: Exact text keyed by every declared prior reference.

    Returns:
        Deterministic task-context text shared by all task-facing agents.

    Why:
        A recorded format keeps ordinary wording separate without changing historical
        context hashes or explicit artifact contracts. Exact-key
        validation also stops missing or undeclared prior content before any model
        provider is constructed.
    """
    if not isinstance(identity, ExperimentalIdentity):
        raise SchemaValidationError("identity must be an ExperimentalIdentity.")
    if not isinstance(task, TaskContract):
        raise SchemaValidationError("task must be a TaskContract.")
    source = (
        task.resolved_prior_artifacts
        if resolved_prior_artifacts is None
        and task.resolved_prior_artifacts is not None
        else resolved_prior_artifacts
    )
    resolved = (
        {}
        if source is None
        else dict(_require_mapping(source, "resolved_prior_artifacts"))
    )
    declared = set(task.prior_references)
    missing = declared - set(resolved)
    if missing:
        references = ", ".join(sorted(missing))
        raise SchemaValidationError(
            f"Task has unresolved prior reference(s): {references}."
        )
    extra = set(resolved) - declared
    if extra:
        references = ", ".join(sorted(extra))
        raise SchemaValidationError(
            f"Task received undeclared prior reference(s): {references}."
        )

    sequence = (
        f"{identity.sequence_id} at position {identity.sequence_position}"
        if identity.sequence_id is not None
        else "not declared"
    )
    definition = identity.task_definition_id
    if identity.task_definition_version is not None:
        definition = f"{definition} version {identity.task_definition_version}"
    conversation = task.context_format == "conversation-v1"
    lines = [
        "SESSION CONTEXT (AUTHORITATIVE)" if conversation else "TASK CONTRACT (AUTHORITATIVE)",
        f"TASK INSTANCE ID: {identity.task_instance_id}",
        f"TASK DEFINITION: {definition}",
        f"SEQUENCE: {sequence}",
        "OBJECTIVE:",
        task.prompt,
    ]
    if task.inputs is not None:
        lines.extend(
            [
                "STRUCTURED INPUTS (AUTHORITATIVE JSON):",
                json.dumps(
                    task.inputs,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                ),
            ]
        )
    requirements = CONVERSATION_SEMANTIC_REQUIREMENTS if conversation else TASK_SEMANTIC_REQUIREMENTS
    lines.extend([
        f"SEMANTIC: {task.semantic.value}",
        "SEMANTIC REQUIREMENT:",
        requirements[task.semantic],
    ])
    if not conversation:
        lines.extend([
            f"PRIMARY ARTIFACT ROLE: {task.primary_artifact_role or 'not declared'}",
            f"ARTIFACT MEDIA TYPE: {task.artifact_media_type or 'not declared'}",
            f"ARTIFACT SERIALIZATION VERSION: {task.artifact_serialization_version or 'not declared'}",
        ])
    lines.append("PRIOR WORK:" if conversation else "PRIOR ARTIFACTS:")
    if not task.prior_references:
        lines.append("none")
    for reference in task.prior_references:
        content = resolved[reference]
        _require_string(content, f"resolved_prior_artifacts.{reference}")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if task.prior_reference_hashes is not None:
            expected = task.prior_reference_hashes[reference]
            if digest != expected:
                raise SchemaValidationError(
                    f"Resolved prior reference '{reference}' does not match its hash."
                )
        binding = next(
            (
                item
                for item in task.prior_artifact_bindings or []
                if item.logical_reference == reference
            ),
            None,
        )
        lines.append(f"REFERENCE: {reference}")
        if binding is not None:
            lines.extend(
                [
                    (
                        "SOURCE ARTIFACT: "
                        f"artifact://{binding.source_run_id}/{binding.source_artifact_id}"
                    ),
                    f"SOURCE TASK INSTANCE: {binding.source_task_instance_id}",
                    f"SOURCE ROLE: {binding.artifact_role.value}",
                ]
            )
        lines.extend(
            [
                f"SHA256: {digest}",
                "CONTENT BEGIN",
                content,
                "CONTENT END",
            ]
        )
        if task.semantic is TaskSemantic.REUSE_IF_VALID and binding is not None:
            lines.extend(
                [
                    "VERIFIED REUSE REQUEST:",
                    "If this source remains valid, make your entire message exactly:",
                    (
                        f"[REUSE_ARTIFACT reference={reference} "
                        f"artifact={binding.source_artifact_id} "
                        f"sha256={binding.sha256}]"
                    ),
                    (
                        "If it is not valid, submit a corrected artifact through the "
                        "artifact submission envelope."
                    ),
                ]
            )
    if conversation:
        lines.extend([
            "PRECEDENCE:",
            "The current request takes precedence over conflicting memory claims about the objective or prior completion.",
        ])
        return "\n".join(lines)

    artifact_instruction = (
        "When an artifact is required, make the entire message exactly the "
        "[ARTIFACT_SUBMISSION] line, the artifact content, and the "
        "[/ARTIFACT_SUBMISSION] line. Do not put prose, Markdown fences, or labels "
        "before or after the envelope. The only permitted text after the closing "
        "line is an optional [COMPLETE] marker."
        if task.inputs is not None
        else (
            "When an artifact is required, submit it only between a line "
            "containing [ARTIFACT_SUBMISSION] and a line containing "
            "[/ARTIFACT_SUBMISSION]."
        )
    )
    lines.extend(
        [
            "ARTIFACT SUBMISSION:",
            artifact_instruction,
            (
                "For application/json, the enclosed value must be one JSON object. "
                "The runtime stores canonical UTF-8 JSON with sorted keys and one "
                "trailing newline."
            ),
            (
                "An optional [COMPLETE] marker may follow the closing artifact line."
            ),
            "PRECEDENCE:",
            "This task contract supersedes any conflicting memory claim about "
            "the objective, semantic, prior completion, or permission to reuse work.",
        ]
    )
    return "\n".join(lines)


@dataclass
class AgentSpec:
    """Capture the provider, exact model, and persona for one participant."""

    agent_id: str
    provider: str
    model_id: str
    persona_text: str | None = None
    persona_reference: str | None = None

    def __post_init__(self) -> None:
        """Require exactly one reproducible representation of the persona."""
        _require_string(self.agent_id, "execution.agents[].agent_id")
        _require_string(self.provider, "execution.agents[].provider")
        _require_string(self.model_id, "execution.agents[].model_id")
        _require_optional_string(self.persona_text, "execution.agents[].persona_text")
        _require_optional_string(
            self.persona_reference, "execution.agents[].persona_reference"
        )
        if (self.persona_text is None) == (self.persona_reference is None):
            raise SchemaValidationError(
                "Each execution agent requires exactly one of persona_text or "
                "persona_reference."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AgentSpec":
        """Rebuild one agent specification from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "execution.agent")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("AgentSpec", exc) from exc


@dataclass
class ExecutionConfig:
    """Capture the ordered roster, prompts, tools, settings, and limits."""

    run_mode: str
    agents: list[AgentSpec]
    prompt_template_version: str
    prompt_template_hash: str
    generation_settings: dict[str, JsonValue]
    tools: list[str]
    context_token_limit: int | None
    per_agent_token_cap: int
    max_rounds: int
    max_cost_usd: float | None
    budget_plan: dict[str, JsonValue] | None = None
    memory_token_budgets: dict[str, int] | None = None

    def __post_init__(self) -> None:
        """Validate reproducibility fields and reject ambiguous controls."""
        _require_string(self.run_mode, "execution.run_mode")
        if not isinstance(self.agents, list) or not self.agents:
            raise SchemaValidationError("execution.agents must be a nonempty list.")
        if not all(isinstance(agent, AgentSpec) for agent in self.agents):
            raise SchemaValidationError(
                "execution.agents must contain AgentSpec records."
            )
        agent_ids = [agent.agent_id for agent in self.agents]
        if len(agent_ids) != len(set(agent_ids)):
            raise SchemaValidationError("execution.agents must have unique agent IDs.")
        _require_string(
            self.prompt_template_version, "execution.prompt_template_version"
        )
        _require_sha256(self.prompt_template_hash, "execution.prompt_template_hash")
        if not isinstance(self.generation_settings, dict):
            raise SchemaValidationError(
                "execution.generation_settings must be an object."
            )
        _validate_json_value(
            self.generation_settings, "execution.generation_settings"
        )
        _require_string_list(self.tools, "execution.tools")
        _require_optional_int(
            self.context_token_limit, "execution.context_token_limit", minimum=1
        )
        _require_int(
            self.per_agent_token_cap, "execution.per_agent_token_cap", minimum=1
        )
        _require_int(self.max_rounds, "execution.max_rounds", minimum=1)
        _require_optional_number(self.max_cost_usd, "execution.max_cost_usd")
        if self.memory_token_budgets is not None:
            expected = {"personal_summary", "decision_extraction", "consensus_merge"}
            if not isinstance(self.memory_token_budgets, dict) or set(self.memory_token_budgets) != expected:
                raise SchemaValidationError("execution.memory_token_budgets requires all maintenance stages.")
            if self.budget_plan is not None:
                raise SchemaValidationError("Formal budgets cannot also declare ordinary memory reserves.")
            for name, value in self.memory_token_budgets.items():
                _require_int(value, f"execution.memory_token_budgets.{name}", minimum=0)
        if self.budget_plan is not None:
            if not isinstance(self.budget_plan, dict):
                raise SchemaValidationError("execution.budget_plan must be an object.")
            _validate_json_value(self.budget_plan, "execution.budget_plan")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExecutionConfig":
        """Rebuild execution configuration and its ordered agents."""
        values = dict(_require_mapping(data, "execution"))
        try:
            values["agents"] = [
                AgentSpec.from_dict(agent) for agent in values["agents"]
            ]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("ExecutionConfig", exc) from exc


@dataclass
class MemoryCondition:
    """Record the memory policy identity, parameters, and requested sources."""

    policy_name: str
    policy_version: str
    parameters: dict[str, JsonValue]
    requested_sources: list[str]
    evidence_version: str | None = None

    def __post_init__(self) -> None:
        """Keep memory condition metadata explicit and JSON-compatible."""
        if self.evidence_version not in {None, "1.0", "1.1"}:
            raise SchemaValidationError("Unsupported memory evidence version.")
        _require_string(self.policy_name, "memory.policy_name")
        _require_string(self.policy_version, "memory.policy_version")
        if not isinstance(self.parameters, dict):
            raise SchemaValidationError("memory.parameters must be an object.")
        _validate_json_value(self.parameters, "memory.parameters")
        _require_string_list(self.requested_sources, "memory.requested_sources")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MemoryCondition":
        """Rebuild a memory condition from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "memory")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("MemoryCondition", exc) from exc


@dataclass
class ModelPrice:
    """Record per-million-token rates for one exact provider model."""

    provider: str
    model_id: str
    input_usd_per_million: float
    output_usd_per_million: float

    def __post_init__(self) -> None:
        """Reject missing identities and invalid rates."""
        _require_string(self.provider, "pricing.prices[].provider")
        _require_string(self.model_id, "pricing.prices[].model_id")
        _require_number(
            self.input_usd_per_million, "pricing.prices[].input_usd_per_million"
        )
        _require_number(
            self.output_usd_per_million, "pricing.prices[].output_usd_per_million"
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ModelPrice":
        """Rebuild a model price from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "pricing.price")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("ModelPrice", exc) from exc


@dataclass
class PricingSnapshot:
    """Capture all rates and provenance used for cost estimates."""

    prices: list[ModelPrice]
    verification_date: str | None
    source_version: str | None
    limitations: list[str]

    def __post_init__(self) -> None:
        """Require useful rates and at least one form of provenance."""
        if not isinstance(self.prices, list) or not self.prices:
            raise SchemaValidationError("pricing.prices must be a nonempty list.")
        if not all(isinstance(price, ModelPrice) for price in self.prices):
            raise SchemaValidationError(
                "pricing.prices must contain ModelPrice records."
            )
        keys = [(price.provider, price.model_id) for price in self.prices]
        if len(keys) != len(set(keys)):
            raise SchemaValidationError(
                "pricing.prices must not repeat a provider model."
            )
        if self.verification_date is not None:
            _require_date(self.verification_date, "pricing.verification_date")
        _require_optional_string(self.source_version, "pricing.source_version")
        if self.verification_date is None and self.source_version is None:
            raise SchemaValidationError(
                "Pricing requires verification_date or source_version."
            )
        _require_string_list(self.limitations, "pricing.limitations")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PricingSnapshot":
        """Rebuild a pricing snapshot and its model rates."""
        values = dict(_require_mapping(data, "pricing"))
        try:
            values["prices"] = [ModelPrice.from_dict(item) for item in values["prices"]]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("PricingSnapshot", exc) from exc


@dataclass
class CodeState:
    """Identify the source revision and uncommitted-change state."""

    git_commit: str | None
    dirty_worktree: bool
    source_state_hash: str | None

    def __post_init__(self) -> None:
        """Keep missing revision data explicit and validate supplied hashes."""
        _require_optional_string(self.git_commit, "code_state.git_commit")
        if not isinstance(self.dirty_worktree, bool):
            raise SchemaValidationError("code_state.dirty_worktree must be a boolean.")
        if self.source_state_hash is not None:
            _require_sha256(self.source_state_hash, "code_state.source_state_hash")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CodeState":
        """Rebuild code-state provenance from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "code_state")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("CodeState", exc) from exc


@dataclass
class ShutdownStageResult:
    """Record the final result of one requested shutdown stage."""

    stage: ShutdownStage
    status: ShutdownStageStatus
    reason: str | None = None

    def __post_init__(self) -> None:
        """Require explanations for skipped and failed maintenance work."""
        _require_enum(self.stage, ShutdownStage, "lifecycle.shutdown_stages[].stage")
        _require_enum(
            self.status, ShutdownStageStatus, "lifecycle.shutdown_stages[].status"
        )
        _require_optional_string(self.reason, "lifecycle.shutdown_stages[].reason")
        if self.status is not ShutdownStageStatus.COMPLETED and self.reason is None:
            raise SchemaValidationError(
                "Skipped or failed shutdown stages require a reason."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ShutdownStageResult":
        """Rebuild a shutdown result and restore both enum members."""
        values = dict(_require_mapping(data, "lifecycle.shutdown_stage"))
        try:
            values["stage"] = _parse_enum(
                values["stage"], ShutdownStage, "lifecycle.shutdown_stages[].stage"
            )
            values["status"] = _parse_enum(
                values["status"],
                ShutdownStageStatus,
                "lifecycle.shutdown_stages[].status",
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("ShutdownStageResult", exc) from exc


@dataclass
class LifecycleSummary:
    """Record runtime progress independently from evaluated success."""

    state: RunState
    started_at: str
    finished_at: str | None
    completed_rounds: int
    final_goal: str
    termination_reason: TerminationReason | None
    requested_shutdown_stages: list[ShutdownStage]
    shutdown_stages: list[ShutdownStageResult]
    error_summary: str | None = None

    def __post_init__(self) -> None:
        """Enforce honest running and finalized lifecycle combinations."""
        _require_enum(self.state, RunState, "lifecycle.state")
        started = _parse_utc_timestamp(self.started_at, "lifecycle.started_at")
        _require_optional_string(self.finished_at, "lifecycle.finished_at")
        finished = (
            _parse_utc_timestamp(self.finished_at, "lifecycle.finished_at")
            if self.finished_at is not None
            else None
        )
        if finished is not None and finished < started:
            raise SchemaValidationError(
                "lifecycle.finished_at cannot be earlier than lifecycle.started_at."
            )
        _require_int(self.completed_rounds, "lifecycle.completed_rounds", minimum=0)
        _require_string(self.final_goal, "lifecycle.final_goal")
        if self.termination_reason is not None:
            _require_enum(
                self.termination_reason,
                TerminationReason,
                "lifecycle.termination_reason",
            )
        if not isinstance(self.requested_shutdown_stages, list):
            raise SchemaValidationError(
                "lifecycle.requested_shutdown_stages must be a list."
            )
        if not all(
            isinstance(stage, ShutdownStage) for stage in self.requested_shutdown_stages
        ):
            raise SchemaValidationError(
                "lifecycle.requested_shutdown_stages must contain ShutdownStage values."
            )
        if len(self.requested_shutdown_stages) != len(
            set(self.requested_shutdown_stages)
        ):
            raise SchemaValidationError(
                "lifecycle.requested_shutdown_stages must not contain duplicates."
            )
        if not isinstance(self.shutdown_stages, list) or not all(
            isinstance(result, ShutdownStageResult) for result in self.shutdown_stages
        ):
            raise SchemaValidationError(
                "lifecycle.shutdown_stages must contain ShutdownStageResult records."
            )
        result_stages = [result.stage for result in self.shutdown_stages]
        if len(result_stages) != len(set(result_stages)):
            raise SchemaValidationError(
                "lifecycle.shutdown_stages must not repeat a stage."
            )
        if not set(result_stages).issubset(self.requested_shutdown_stages):
            raise SchemaValidationError(
                "lifecycle.shutdown_stages cannot contain an unrequested stage."
            )
        _require_optional_string(self.error_summary, "lifecycle.error_summary")

        if self.state is RunState.RUNNING:
            if self.finished_at is not None or self.termination_reason is not None:
                raise SchemaValidationError(
                    "A running lifecycle cannot have finished_at or termination_reason."
                )
        else:
            if self.finished_at is None:
                raise SchemaValidationError(
                    "lifecycle.finished_at is required for a finished run."
                )
            if self.termination_reason is None:
                raise SchemaValidationError(
                    "lifecycle.termination_reason is required for a finished run."
                )
            if set(result_stages) != set(self.requested_shutdown_stages):
                raise SchemaValidationError(
                    "Every requested shutdown stage needs a result for a finished run."
                )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LifecycleSummary":
        """Rebuild lifecycle state, termination, and shutdown results."""
        values = dict(_require_mapping(data, "lifecycle"))
        try:
            values["state"] = _parse_enum(values["state"], RunState, "lifecycle.state")
            termination = values.get("termination_reason")
            values["termination_reason"] = (
                _parse_enum(
                    termination, TerminationReason, "lifecycle.termination_reason"
                )
                if termination is not None
                else None
            )
            values["requested_shutdown_stages"] = [
                _parse_enum(
                    item,
                    ShutdownStage,
                    "lifecycle.requested_shutdown_stages[]",
                )
                for item in values["requested_shutdown_stages"]
            ]
            values["shutdown_stages"] = [
                ShutdownStageResult.from_dict(item)
                for item in values["shutdown_stages"]
            ]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("LifecycleSummary", exc) from exc


@dataclass
class RunManifest(JsonRecord):
    """Describe intended run configuration and authoritative lifecycle facts."""

    run_id: str
    created_at: str
    identity: ExperimentalIdentity
    task: TaskContract
    execution: ExecutionConfig
    memory: MemoryCondition
    pricing: PricingSnapshot
    code_state: CodeState
    lifecycle: LifecycleSummary
    run_plan_hash: str | None = None
    schema_name: str = EXPERIMENT_SCHEMA_NAME
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate identity, schema version, and nested record boundaries."""
        _require_uuid(self.run_id, "run_id")
        created = _parse_utc_timestamp(self.created_at, "created_at")
        if self.schema_name != EXPERIMENT_SCHEMA_NAME:
            raise SchemaValidationError(
                f"schema_name must be '{EXPERIMENT_SCHEMA_NAME}'."
            )
        _require_supported_schema_version(self.schema_version, "schema_version")
        if self.run_plan_hash is not None:
            _require_sha256(self.run_plan_hash, "run_plan_hash")
        nested = {
            "identity": (self.identity, ExperimentalIdentity),
            "task": (self.task, TaskContract),
            "execution": (self.execution, ExecutionConfig),
            "memory": (self.memory, MemoryCondition),
            "pricing": (self.pricing, PricingSnapshot),
            "code_state": (self.code_state, CodeState),
            "lifecycle": (self.lifecycle, LifecycleSummary),
        }
        for field_path, (value, expected_type) in nested.items():
            if not isinstance(value, expected_type):
                raise SchemaValidationError(
                    f"{field_path} must be a {expected_type.__name__} record."
                )
        required_evidence = {"1.7.0": "1.0", "1.8.0": "1.1", "1.9.0": "1.1"}.get(self.schema_version)
        if self.memory.evidence_version != required_evidence:
            raise SchemaValidationError("Memory evidence version disagrees with experiment schema.")
        if (self.schema_version in {"1.8.0", "1.9.0"} and self.memory.policy_name == "no-persistence"
                and (self.memory.policy_version != "1.0" or self.memory.requested_sources)):
            raise SchemaValidationError("No persistence requires version 1.0 and no source files.")
        if self.schema_version not in {
            "1.2.0",
            "1.3.0",
            "1.4.0",
            "1.5.0",
            "1.6.0",
            "1.7.0",
            "1.8.0",
            "1.9.0",
        } and (
            self.task.expected_artifact_roles
            or self.task.artifact_media_type is not None
            or self.task.artifact_serialization_version is not None
        ):
            raise SchemaValidationError(
                "Artifact capture task fields require schema version 1.2.0 or later."
            )
        if (
            self.schema_version not in {"1.3.0", "1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
            and self.execution.budget_plan is not None
        ):
            raise SchemaValidationError(
                "Purpose-aware budget plans require schema version 1.3.0."
            )
        if (
            self.task.prior_artifact_bindings is not None
            and self.schema_version not in {"1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
        ):
            raise SchemaValidationError(
                "Resolved prior artifact bindings require schema version 1.5.0 "
                "or later."
            )
        if (
            self.schema_version in {"1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
            and self.run_plan_hash is not None
            and self.task.prior_artifact_bindings is None
        ):
            raise SchemaValidationError(
                "A planned 1.5.0 or later run requires explicit prior artifact "
                "bindings."
            )
        if self.task.inputs is not None and self.schema_version not in {"1.6.0", "1.7.0", "1.8.0", "1.9.0"}:
            raise SchemaValidationError(
                "Structured task inputs require schema version 1.6.0 or later."
            )
        if (
            self.schema_version in {"1.6.0", "1.7.0", "1.8.0", "1.9.0"}
            and self.run_plan_hash is not None
            and self.task.inputs is None
        ):
            raise SchemaValidationError(
                "A planned 1.6.0 run requires explicit structured task inputs."
            )
        if self.task.context_hash is not None:
            rendered_context = render_task_context(
                self.identity,
                self.task,
                self.task.resolved_prior_artifacts,
            )
            if task_context_sha256(rendered_context) != self.task.context_hash:
                raise SchemaValidationError(
                    "task.context_hash does not match the structured task context."
                )
        started = _parse_utc_timestamp(
            self.lifecycle.started_at, "lifecycle.started_at"
        )
        if created > started:
            raise SchemaValidationError(
                "created_at cannot be later than lifecycle.started_at."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RunManifest":
        """Rebuild a complete manifest and all nested record types."""
        values = dict(_require_mapping(data, "manifest"))
        try:
            values["identity"] = ExperimentalIdentity.from_dict(values["identity"])
            values["task"] = TaskContract.from_dict(values["task"])
            values["execution"] = ExecutionConfig.from_dict(values["execution"])
            values["memory"] = MemoryCondition.from_dict(values["memory"])
            values["pricing"] = PricingSnapshot.from_dict(values["pricing"])
            values["code_state"] = CodeState.from_dict(values["code_state"])
            values["lifecycle"] = LifecycleSummary.from_dict(values["lifecycle"])
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("RunManifest", exc) from exc


@dataclass
class EventRecord(JsonRecord):
    """Represent one append-only observable event inside a run."""

    run_id: str
    event_index: int
    timestamp: str
    event_type: EventType
    payload: dict[str, JsonValue]
    actor_id: str | None = None
    operation_id: str | None = None
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate event identity while leaving ordering to the recorder."""
        _require_uuid(self.run_id, "event.run_id")
        _require_int(self.event_index, "event.event_index", minimum=1)
        _parse_utc_timestamp(self.timestamp, "event.timestamp")
        _require_enum(self.event_type, EventType, "event.event_type")
        _require_optional_string(self.actor_id, "event.actor_id")
        _require_optional_string(self.operation_id, "event.operation_id")
        if not isinstance(self.payload, dict):
            raise SchemaValidationError("event.payload must be an object.")
        _validate_json_value(self.payload, "event.payload")
        _require_supported_schema_version(
            self.schema_version, "event.schema_version"
        )
        if self.event_type in {EventType.TASK_ACTION_RECORDED, EventType.EVALUATION_TARGET_SELECTED} and self.schema_version != "1.9.0":
            raise SchemaValidationError("Cooperative events require schema 1.9.0.")
        if self.event_type in {EventType.TASK_ACTION_RECORDED, EventType.EVALUATION_TARGET_SELECTED}:
            if self.payload.get("protocol_version") != "1.0":
                raise SchemaValidationError("Unsupported cooperative protocol version.")
            for name, validator in (("artifact_id", _require_uuid), ("sha256", _require_sha256)):
                if self.payload.get(name) is not None:
                    validator(self.payload[name], f"event.payload.{name}")
            if self.event_type is EventType.TASK_ACTION_RECORDED:
                _require_int(self.payload.get("source_event_index"), "event.payload.source_event_index", minimum=0)
                if self.payload.get("kind") not in {"discuss", "review", "submit", "reuse", "approve", "withdraw", "invalid"}:
                    raise SchemaValidationError("Unknown cooperative action.")
                if self.payload.get("status") not in {"accepted", "rejected"}:
                    raise SchemaValidationError("Unknown cooperative action status.")
        if self.schema_version in {"1.7.0", "1.8.0", "1.9.0"}:
            if self.event_type is EventType.MEMORY_OPERATION:
                validate_memory_payload(self.payload, self.operation_id, self.actor_id,
                                        evidence_version="1.1" if self.schema_version in {"1.8.0", "1.9.0"} else "1.0")
            elif self.event_type is EventType.MODEL_OPERATION_STARTED:
                validate_memory_application(self.payload)
        if (
            self.event_type
            in {EventType.ARTIFACT_CAPTURED, EventType.ARTIFACT_CAPTURE_FAILED}
            and self.schema_version
            not in {"1.2.0", "1.3.0", "1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
        ):
            raise SchemaValidationError(
                "Artifact events require event schema version 1.2.0 or later."
            )
        if (
            self.event_type
            in {
                EventType.ARTIFACT_CANDIDATE_SELECTED,
                EventType.CANDIDATE_APPROVAL_RECORDED,
                EventType.CANDIDATE_APPROVAL_WITHDRAWN,
                EventType.CANDIDATE_APPROVALS_INVALIDATED,
                EventType.BUDGET_GATE_REJECTED,
            }
            and self.schema_version
            not in {"1.3.0", "1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
        ):
            raise SchemaValidationError(
                "Candidate and budget events require event schema version 1.3.0."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EventRecord":
        """Rebuild an event and restore its controlled event type."""
        values = dict(_require_mapping(data, "event"))
        try:
            values["event_type"] = _parse_enum(
                values["event_type"], EventType, "event.event_type"
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("EventRecord", exc) from exc


@dataclass
class ArtifactLineage:
    """Identify one declared source and the current artifact's relation to it."""

    relation: ArtifactLineageRelation
    source_run_id: str
    source_artifact_id: str
    source_sha256: str

    def __post_init__(self) -> None:
        """Require durable source identities and exact source content identity."""
        _require_enum(
            self.relation,
            ArtifactLineageRelation,
            "artifact.lineage[].relation",
        )
        _require_uuid(self.source_run_id, "artifact.lineage[].source_run_id")
        _require_uuid(
            self.source_artifact_id, "artifact.lineage[].source_artifact_id"
        )
        _require_sha256(self.source_sha256, "artifact.lineage[].source_sha256")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactLineage":
        """Rebuild one lineage edge from its JSON fields."""
        values = dict(_require_mapping(data, "artifact.lineage[]"))
        try:
            values["relation"] = _parse_enum(
                values["relation"],
                ArtifactLineageRelation,
                "artifact.lineage[].relation",
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("ArtifactLineage", exc) from exc


@dataclass
class ArtifactRecord(JsonRecord):
    """Describe one validated artifact file captured inside a run bundle."""

    artifact_id: str
    role: ArtifactRole
    run_id: str
    task_instance_id: str
    relative_path: str
    media_type: str
    serialization_version: str
    byte_length: int
    sha256: str
    captured_at: str
    producing_event_indices: list[int]
    producing_model_operation_id: str | None
    validation_status: ArtifactValidationStatus
    disposition: ArtifactDisposition
    lineage: list[ArtifactLineage]
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate artifact identity, local storage metadata, and lineage shape."""
        _require_uuid(self.artifact_id, "artifact.artifact_id")
        _require_enum(self.role, ArtifactRole, "artifact.role")
        _require_uuid(self.run_id, "artifact.run_id")
        _require_string(self.task_instance_id, "artifact.task_instance_id")
        _require_string(self.relative_path, "artifact.relative_path")
        relative = PurePosixPath(self.relative_path)
        if (
            relative.is_absolute()
            or len(relative.parts) != 2
            or relative.parts[0] != "artifacts"
            or relative.name in {".", ".."}
            or not relative.suffix
            or relative.stem != self.artifact_id
        ):
            raise SchemaValidationError(
                "artifact.relative_path must be artifacts/<artifact-id>.<extension>."
            )
        _require_string(self.media_type, "artifact.media_type")
        _require_string(
            self.serialization_version, "artifact.serialization_version"
        )
        _require_int(self.byte_length, "artifact.byte_length", minimum=0)
        _require_sha256(self.sha256, "artifact.sha256")
        _parse_utc_timestamp(self.captured_at, "artifact.captured_at")
        if not isinstance(self.producing_event_indices, list):
            raise SchemaValidationError(
                "artifact.producing_event_indices must be a list."
            )
        for index, event_index in enumerate(self.producing_event_indices):
            _require_int(
                event_index,
                f"artifact.producing_event_indices[{index}]",
                minimum=1,
            )
        if len(self.producing_event_indices) != len(
            set(self.producing_event_indices)
        ):
            raise SchemaValidationError(
                "artifact.producing_event_indices must not contain duplicates."
            )
        _require_optional_string(
            self.producing_model_operation_id,
            "artifact.producing_model_operation_id",
        )
        _require_enum(
            self.validation_status,
            ArtifactValidationStatus,
            "artifact.validation_status",
        )
        _require_enum(
            self.disposition, ArtifactDisposition, "artifact.disposition"
        )
        if self.disposition in {
            ArtifactDisposition.MISSING,
            ArtifactDisposition.NOT_APPLICABLE,
        }:
            raise SchemaValidationError(
                "A captured artifact cannot have an absent disposition."
            )
        if not isinstance(self.lineage, list) or not all(
            isinstance(item, ArtifactLineage) for item in self.lineage
        ):
            raise SchemaValidationError(
                "artifact.lineage must contain ArtifactLineage records."
            )
        source_keys = [
            (item.source_run_id, item.source_artifact_id) for item in self.lineage
        ]
        if len(source_keys) != len(set(source_keys)):
            raise SchemaValidationError(
                "artifact.lineage must not repeat a source artifact."
            )
        expected_relation = {
            ArtifactDisposition.REVISED: ArtifactLineageRelation.REVISES,
            ArtifactDisposition.REUSED: ArtifactLineageRelation.REUSES,
            ArtifactDisposition.RECONSTRUCTED: (
                ArtifactLineageRelation.RECONSTRUCTS
            ),
            ArtifactDisposition.REFERENCED: ArtifactLineageRelation.REFERENCES,
        }.get(self.disposition)
        relations = {item.relation for item in self.lineage}
        if expected_relation is not None and expected_relation not in relations:
            raise SchemaValidationError(
                f"Artifact disposition '{self.disposition.value}' requires "
                f"'{expected_relation.value}' lineage."
            )
        if self.disposition is ArtifactDisposition.PRODUCED and relations & {
            ArtifactLineageRelation.REVISES,
            ArtifactLineageRelation.REUSES,
            ArtifactLineageRelation.RECONSTRUCTS,
        }:
            raise SchemaValidationError(
                "A produced artifact cannot carry revision, reuse, or "
                "reconstruction lineage."
            )
        _require_supported_schema_version(
            self.schema_version, "artifact.schema_version"
        )
        if self.schema_version not in {
            "1.2.0",
            "1.3.0",
            "1.4.0",
            "1.5.0",
            "1.6.0",
            "1.7.0",
            "1.8.0",
            "1.9.0",
        }:
            raise SchemaValidationError(
                "Captured artifact records require schema version 1.2.0 or later."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactRecord":
        """Rebuild a captured artifact and its controlled provenance values."""
        values = dict(_require_mapping(data, "artifact"))
        try:
            values["role"] = _parse_enum(
                values["role"], ArtifactRole, "artifact.role"
            )
            values["validation_status"] = _parse_enum(
                values["validation_status"],
                ArtifactValidationStatus,
                "artifact.validation_status",
            )
            values["disposition"] = _parse_enum(
                values["disposition"],
                ArtifactDisposition,
                "artifact.disposition",
            )
            values["lineage"] = [
                ArtifactLineage.from_dict(item)
                for item in values.get("lineage", [])
            ]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("ArtifactRecord", exc) from exc


@dataclass
class EvaluationUsage:
    """Record provider resources used only by post-run evaluation."""

    provider_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0

    def __post_init__(self) -> None:
        """Require finite nonnegative evaluation accounting fields."""
        _require_int(self.provider_calls, "evaluation_usage.provider_calls", minimum=0)
        _require_int(self.input_tokens, "evaluation_usage.input_tokens", minimum=0)
        _require_int(self.output_tokens, "evaluation_usage.output_tokens", minimum=0)
        _require_number(
            self.estimated_cost_usd,
            "evaluation_usage.estimated_cost_usd",
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EvaluationUsage":
        """Rebuild separately accounted evaluation usage."""
        try:
            return cls(**dict(_require_mapping(data, "evaluation_usage")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("EvaluationUsage", exc) from exc


@dataclass
class CriterionResult:
    """Record one criterion judgment and its observable evidence."""

    criterion_id: str
    critical: bool
    status: CriterionStatus
    evidence_references: list[str] | None = None
    evidence_issues: list[str] | None = None
    score: float | None = None
    metric_values: dict[str, JsonValue] | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        """Keep determinate judgments and evidence gaps explicit."""
        _require_string(self.criterion_id, "criterion_result.criterion_id")
        if not isinstance(self.critical, bool):
            raise SchemaValidationError("criterion_result.critical must be a boolean.")
        _require_enum(self.status, CriterionStatus, "criterion_result.status")
        if self.evidence_references is None:
            self.evidence_references = []
        if self.evidence_issues is None:
            self.evidence_issues = []
        if self.metric_values is None:
            self.metric_values = {}
        _require_string_list(
            self.evidence_references,
            "criterion_result.evidence_references",
        )
        _require_string_list(
            self.evidence_issues,
            "criterion_result.evidence_issues",
        )
        _require_optional_number(self.score, "criterion_result.score")
        if not isinstance(self.metric_values, dict):
            raise SchemaValidationError("criterion_result.metric_values must be an object.")
        _validate_json_value(self.metric_values, "criterion_result.metric_values")
        _require_optional_string(self.notes, "criterion_result.notes")

        determinate = {CriterionStatus.PASSED, CriterionStatus.FAILED}
        if self.status in determinate and not self.evidence_references:
            raise SchemaValidationError(
                "A passed or failed criterion requires an evidence reference."
            )
        if self.status not in determinate and not self.evidence_issues:
            raise SchemaValidationError(
                "A missing or invalid criterion requires an evidence issue."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CriterionResult":
        """Rebuild one criterion result from durable JSON."""
        values = dict(_require_mapping(data, "criterion_result"))
        try:
            values["status"] = _parse_enum(
                values["status"], CriterionStatus, "criterion_result.status"
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("CriterionResult", exc) from exc


@dataclass
class RubricCriterion:
    """Define one human-scored criterion with observable anchors."""

    criterion_id: str
    purpose: str
    min_score: float
    max_score: float
    passing_score: float
    observable_evidence: list[str]
    anchors: dict[str, str]
    critical: bool
    weight: float
    missing_evidence_behavior: MissingEvidenceBehavior

    def __post_init__(self) -> None:
        """Validate score bounds, anchors, evidence guidance, and policy."""
        _require_string(self.criterion_id, "rubric.criteria[].criterion_id")
        _require_string(self.purpose, "rubric.criteria[].purpose")
        for name, value in {
            "min_score": self.min_score,
            "max_score": self.max_score,
            "passing_score": self.passing_score,
            "weight": self.weight,
        }.items():
            _require_number(value, f"rubric.criteria[].{name}")
        if self.max_score <= self.min_score:
            raise SchemaValidationError(
                "rubric criterion max_score must be greater than min_score."
            )
        if not self.min_score <= self.passing_score <= self.max_score:
            raise SchemaValidationError(
                "rubric criterion passing_score must fall inside its score range."
            )
        if self.weight <= 0:
            raise SchemaValidationError("rubric criterion weight must be positive.")
        _require_string_list(
            self.observable_evidence,
            "rubric.criteria[].observable_evidence",
        )
        if not self.observable_evidence:
            raise SchemaValidationError(
                "rubric criterion observable_evidence must not be empty."
            )
        if not isinstance(self.anchors, dict) or not self.anchors:
            raise SchemaValidationError("rubric criterion anchors must be an object.")
        for score, description in self.anchors.items():
            _require_string(score, "rubric.criteria[].anchors key")
            _require_string(description, f"rubric.criteria[].anchors.{score}")
            try:
                numeric_score = float(score)
            except ValueError as exc:
                raise SchemaValidationError(
                    "rubric criterion anchor keys must be numeric scores."
                ) from exc
            if not self.min_score <= numeric_score <= self.max_score:
                raise SchemaValidationError(
                    "rubric criterion anchor score falls outside its score range."
                )
        if not isinstance(self.critical, bool):
            raise SchemaValidationError("rubric criterion critical must be a boolean.")
        _require_enum(
            self.missing_evidence_behavior,
            MissingEvidenceBehavior,
            "rubric.criteria[].missing_evidence_behavior",
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RubricCriterion":
        """Rebuild one rubric criterion and its missing-evidence policy."""
        values = dict(_require_mapping(data, "rubric.criteria[]"))
        try:
            values["missing_evidence_behavior"] = _parse_enum(
                values["missing_evidence_behavior"],
                MissingEvidenceBehavior,
                "rubric.criteria[].missing_evidence_behavior",
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("RubricCriterion", exc) from exc


@dataclass
class RubricDefinition(JsonRecord):
    """Store a versioned human-scoring contract separately from scores."""

    rubric_id: str
    version: str
    criteria: list[RubricCriterion]
    overall_passing_score: float | None = None
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Require unique criteria and a feasible optional aggregate threshold."""
        _require_string(self.rubric_id, "rubric.rubric_id")
        _require_string(self.version, "rubric.version")
        if not isinstance(self.criteria, list) or not self.criteria or not all(
            isinstance(item, RubricCriterion) for item in self.criteria
        ):
            raise SchemaValidationError(
                "rubric.criteria must contain RubricCriterion records."
            )
        criterion_ids = [item.criterion_id for item in self.criteria]
        if len(criterion_ids) != len(set(criterion_ids)):
            raise SchemaValidationError("rubric.criteria must have unique IDs.")
        _require_optional_number(
            self.overall_passing_score,
            "rubric.overall_passing_score",
        )
        if self.overall_passing_score is not None:
            minimum = sum(item.min_score * item.weight for item in self.criteria)
            maximum = sum(item.max_score * item.weight for item in self.criteria)
            if not minimum <= self.overall_passing_score <= maximum:
                raise SchemaValidationError(
                    "rubric.overall_passing_score falls outside the weighted range."
                )
        _require_supported_schema_version(self.schema_version, "rubric.schema_version")
        if self.schema_version not in {"1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}:
            raise SchemaValidationError("Rubric records require schema version 1.4.0 or later.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RubricDefinition":
        """Rebuild a complete versioned rubric definition."""
        values = dict(_require_mapping(data, "rubric"))
        try:
            values["criteria"] = [
                RubricCriterion.from_dict(item) for item in values["criteria"]
            ]
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("RubricDefinition", exc) from exc


@dataclass
class EvaluatorIdentity:
    """Identify the evaluator implementation that assigned an outcome."""

    evaluator_id: str
    evaluator_type: str
    version: str

    def __post_init__(self) -> None:
        """Require enough provenance to reproduce or interpret a score."""
        _require_string(self.evaluator_id, "outcome.evaluator.evaluator_id")
        _require_string(self.evaluator_type, "outcome.evaluator.evaluator_type")
        _require_string(self.version, "outcome.evaluator.version")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EvaluatorIdentity":
        """Rebuild evaluator identity from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "outcome.evaluator")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("EvaluatorIdentity", exc) from exc


@dataclass
class GraderResult(JsonRecord):
    """Store one immutable versioned grader result before aggregation."""

    result_id: str
    run_id: str
    task_definition_id: str
    task_definition_version: str
    task_instance_id: str
    oracle_version: str
    oracle_source_fixture_hash: str
    evaluator: EvaluatorIdentity
    grader_type: GraderType
    evaluated_at: str
    status: GraderStatus
    artifact_ids: list[str]
    criteria: list[CriterionResult]
    metrics: dict[str, JsonValue]
    evidence_event_indices: list[int]
    missing_evidence: list[str]
    invalid_evidence: list[str]
    latency_ms: float
    usage: EvaluationUsage
    condition_blinding: ConditionBlindingStatus
    grader_notes: str | None = None
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate identity, evidence completeness, and summary consistency."""
        _require_uuid(self.result_id, "grader_result.result_id")
        _require_uuid(self.run_id, "grader_result.run_id")
        for name, value in {
            "task_definition_id": self.task_definition_id,
            "task_definition_version": self.task_definition_version,
            "task_instance_id": self.task_instance_id,
            "oracle_version": self.oracle_version,
        }.items():
            _require_string(value, f"grader_result.{name}")
        _require_sha256(
            self.oracle_source_fixture_hash,
            "grader_result.oracle_source_fixture_hash",
        )
        if not isinstance(self.evaluator, EvaluatorIdentity):
            raise SchemaValidationError(
                "grader_result.evaluator must be an EvaluatorIdentity record."
            )
        _require_enum(self.grader_type, GraderType, "grader_result.grader_type")
        _parse_utc_timestamp(self.evaluated_at, "grader_result.evaluated_at")
        _require_enum(self.status, GraderStatus, "grader_result.status")
        _require_string_list(self.artifact_ids, "grader_result.artifact_ids")
        for artifact_id in self.artifact_ids:
            _require_uuid(artifact_id, "grader_result.artifact_ids[]")
        if not isinstance(self.criteria, list) or not self.criteria or not all(
            isinstance(item, CriterionResult) for item in self.criteria
        ):
            raise SchemaValidationError(
                "grader_result.criteria must contain CriterionResult records."
            )
        criterion_ids = [item.criterion_id for item in self.criteria]
        if len(criterion_ids) != len(set(criterion_ids)):
            raise SchemaValidationError(
                "grader_result.criteria must have unique criterion IDs."
            )
        if not isinstance(self.metrics, dict):
            raise SchemaValidationError("grader_result.metrics must be an object.")
        _validate_json_value(self.metrics, "grader_result.metrics")
        if not isinstance(self.evidence_event_indices, list):
            raise SchemaValidationError(
                "grader_result.evidence_event_indices must be a list."
            )
        for index, event_index in enumerate(self.evidence_event_indices):
            _require_int(
                event_index,
                f"grader_result.evidence_event_indices[{index}]",
                minimum=1,
            )
        if len(self.evidence_event_indices) != len(set(self.evidence_event_indices)):
            raise SchemaValidationError(
                "grader_result.evidence_event_indices must not contain duplicates."
            )
        _require_string_list(self.missing_evidence, "grader_result.missing_evidence")
        _require_string_list(self.invalid_evidence, "grader_result.invalid_evidence")
        _require_number(self.latency_ms, "grader_result.latency_ms")
        if not isinstance(self.usage, EvaluationUsage):
            raise SchemaValidationError(
                "grader_result.usage must be an EvaluationUsage record."
            )
        _require_enum(
            self.condition_blinding,
            ConditionBlindingStatus,
            "grader_result.condition_blinding",
        )
        _require_optional_string(self.grader_notes, "grader_result.grader_notes")
        _require_supported_schema_version(
            self.schema_version, "grader_result.schema_version"
        )
        if self.schema_version not in {"1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}:
            raise SchemaValidationError(
                "Grader result records require schema version 1.4.0 or later."
            )

        statuses = {item.status for item in self.criteria}
        if CriterionStatus.FAILED in statuses:
            expected = GraderStatus.FAILED
        elif (
            statuses
            & {CriterionStatus.MISSING_EVIDENCE, CriterionStatus.INVALID_EVIDENCE}
            or self.missing_evidence
            or self.invalid_evidence
        ):
            expected = GraderStatus.INDETERMINATE
        else:
            expected = GraderStatus.PASSED
        if self.status is not expected:
            raise SchemaValidationError(
                "grader_result.status does not match its criterion evidence."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GraderResult":
        """Rebuild one complete grader result and all nested records."""
        values = dict(_require_mapping(data, "grader_result"))
        try:
            values["evaluator"] = EvaluatorIdentity.from_dict(values["evaluator"])
            values["grader_type"] = _parse_enum(
                values["grader_type"], GraderType, "grader_result.grader_type"
            )
            values["status"] = _parse_enum(
                values["status"], GraderStatus, "grader_result.status"
            )
            values["criteria"] = [
                CriterionResult.from_dict(item) for item in values["criteria"]
            ]
            values["usage"] = EvaluationUsage.from_dict(values["usage"])
            values["condition_blinding"] = _parse_enum(
                values["condition_blinding"],
                ConditionBlindingStatus,
                "grader_result.condition_blinding",
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("GraderResult", exc) from exc


@dataclass
class GraderResultReference:
    """Link an aggregate outcome to exact immutable grader-result bytes."""

    result_id: str
    reference: str
    sha256: str

    def __post_init__(self) -> None:
        """Require a bundle-local result path and content digest."""
        _require_uuid(self.result_id, "outcome.grader_results[].result_id")
        _require_string(self.reference, "outcome.grader_results[].reference")
        relative = PurePosixPath(self.reference)
        if (
            relative.is_absolute()
            or len(relative.parts) != 3
            or relative.parts[:2] != ("evaluation", "grader-results")
            or relative.name != f"{self.result_id}.json"
        ):
            raise SchemaValidationError(
                "outcome grader result references must be "
                "evaluation/grader-results/<result-id>.json."
            )
        _require_sha256(self.sha256, "outcome.grader_results[].sha256")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GraderResultReference":
        """Rebuild an immutable grader-result reference."""
        try:
            return cls(**dict(_require_mapping(data, "outcome.grader_result")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("GraderResultReference", exc) from exc


@dataclass
class ArtifactReference:
    """Identify and integrity-check one evaluated artifact."""

    reference: str
    media_type: str
    sha256: str
    producing_event_indices: list[int]

    def __post_init__(self) -> None:
        """Require a locatable, typed artifact with event provenance."""
        _require_string(self.reference, "outcome.artifacts[].reference")
        _require_string(self.media_type, "outcome.artifacts[].media_type")
        _require_sha256(self.sha256, "outcome.artifacts[].sha256")
        if not isinstance(self.producing_event_indices, list):
            raise SchemaValidationError(
                "outcome.artifacts[].producing_event_indices must be a list."
            )
        for index, event_index in enumerate(self.producing_event_indices):
            _require_int(
                event_index,
                f"outcome.artifacts[].producing_event_indices[{index}]",
                minimum=1,
            )
        if len(self.producing_event_indices) != len(
            set(self.producing_event_indices)
        ):
            raise SchemaValidationError(
                "outcome.artifacts[].producing_event_indices must not contain "
                "duplicates."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactReference":
        """Rebuild artifact provenance from JSON fields."""
        try:
            return cls(**dict(_require_mapping(data, "outcome.artifact")))
        except (KeyError, TypeError) as exc:
            raise _construct_error("ArtifactReference", exc) from exc


@dataclass
class OutcomeRecord(JsonRecord):
    """Store an evaluator result separately from the lifecycle manifest."""

    run_id: str
    task_instance_id: str
    evaluator: EvaluatorIdentity
    evaluated_at: str
    status: EvaluationStatus
    artifact_disposition: ArtifactDisposition
    artifacts: list[ArtifactReference] | None = None
    metrics: dict[str, JsonValue] | None = None
    failure_categories: list[str] | None = None
    evidence_event_indices: list[int] | None = None
    grader_results: list[GraderResultReference] | None = None
    evaluation_usage: EvaluationUsage | None = None
    evaluator_notes: str | None = None
    schema_version: str = EXPERIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate outcome evidence without inferring from termination."""
        _require_uuid(self.run_id, "outcome.run_id")
        _require_string(self.task_instance_id, "outcome.task_instance_id")
        if not isinstance(self.evaluator, EvaluatorIdentity):
            raise SchemaValidationError(
                "outcome.evaluator must be an EvaluatorIdentity record."
            )
        _parse_utc_timestamp(self.evaluated_at, "outcome.evaluated_at")
        _require_enum(self.status, EvaluationStatus, "outcome.status")
        _require_enum(
            self.artifact_disposition,
            ArtifactDisposition,
            "outcome.artifact_disposition",
        )
        if self.artifacts is None:
            self.artifacts = []
        if self.metrics is None:
            self.metrics = {}
        if self.failure_categories is None:
            self.failure_categories = []
        if self.evidence_event_indices is None:
            self.evidence_event_indices = []
        if self.grader_results is None:
            self.grader_results = []
        if not isinstance(self.artifacts, list) or not all(
            isinstance(item, ArtifactReference) for item in self.artifacts
        ):
            raise SchemaValidationError(
                "outcome.artifacts must contain ArtifactReference records."
            )
        if not isinstance(self.metrics, dict):
            raise SchemaValidationError("outcome.metrics must be an object.")
        _validate_json_value(self.metrics, "outcome.metrics")
        _require_string_list(self.failure_categories, "outcome.failure_categories")
        if not isinstance(self.evidence_event_indices, list):
            raise SchemaValidationError(
                "outcome.evidence_event_indices must be a list."
            )
        for index, event_index in enumerate(self.evidence_event_indices):
            _require_int(
                event_index,
                f"outcome.evidence_event_indices[{index}]",
                minimum=1,
            )
        if len(self.evidence_event_indices) != len(
            set(self.evidence_event_indices)
        ):
            raise SchemaValidationError(
                "outcome.evidence_event_indices must not contain duplicates."
            )
        if not isinstance(self.grader_results, list) or not all(
            isinstance(item, GraderResultReference) for item in self.grader_results
        ):
            raise SchemaValidationError(
                "outcome.grader_results must contain GraderResultReference records."
            )
        result_ids = [item.result_id for item in self.grader_results]
        if len(result_ids) != len(set(result_ids)):
            raise SchemaValidationError(
                "outcome.grader_results must not repeat a grader result."
            )
        if self.evaluation_usage is not None and not isinstance(
            self.evaluation_usage, EvaluationUsage
        ):
            raise SchemaValidationError(
                "outcome.evaluation_usage must be an EvaluationUsage record."
            )
        _require_optional_string(self.evaluator_notes, "outcome.evaluator_notes")
        _require_supported_schema_version(
            self.schema_version, "outcome.schema_version"
        )

        absent = {ArtifactDisposition.MISSING, ArtifactDisposition.NOT_APPLICABLE}
        if self.artifact_disposition in absent and self.artifacts:
            raise SchemaValidationError(
                f"Artifact disposition '{self.artifact_disposition.value}' cannot "
                "include artifact references."
            )
        if self.artifact_disposition not in absent and not self.artifacts:
            raise SchemaValidationError(
                f"Artifact disposition '{self.artifact_disposition.value}' requires at "
                "least one artifact reference."
            )
        if self.grader_results and self.schema_version not in {
            "1.4.0",
            "1.5.0",
            "1.6.0",
            "1.7.0",
            "1.8.0",
            "1.9.0",
        }:
            raise SchemaValidationError(
                "Grader-linked outcomes require schema version 1.4.0 or later."
            )
        if self.grader_results and self.evaluation_usage is None:
            raise SchemaValidationError(
                "A grader-linked outcome requires evaluation_usage."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OutcomeRecord":
        """Rebuild an outcome and all nested provenance records."""
        values = dict(_require_mapping(data, "outcome"))
        try:
            values["evaluator"] = EvaluatorIdentity.from_dict(values["evaluator"])
            values["status"] = _parse_enum(
                values["status"], EvaluationStatus, "outcome.status"
            )
            values["artifact_disposition"] = _parse_enum(
                values["artifact_disposition"],
                ArtifactDisposition,
                "outcome.artifact_disposition",
            )
            values["artifacts"] = [
                ArtifactReference.from_dict(item)
                for item in values.get("artifacts", [])
            ]
            values["grader_results"] = [
                GraderResultReference.from_dict(item)
                for item in values.get("grader_results", [])
            ]
            if values.get("evaluation_usage") is not None:
                values["evaluation_usage"] = EvaluationUsage.from_dict(
                    values["evaluation_usage"]
                )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("OutcomeRecord", exc) from exc


def _memory_json_hash(value: Any) -> str:
    """Hash canonical JSON, normalizing serialization errors at the schema boundary."""
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, RecursionError) as exc:
        raise SchemaValidationError("Invalid memory JSON value.") from exc
    return hashlib.sha256(encoded).hexdigest()


def _memory_json_loads(value: str) -> Any:
    """Decode nested evidence without accepting duplicate keys or nonfinite values."""
    def unique_object(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise SchemaValidationError("Duplicate memory evidence key.")
            result[key] = item
        return result

    def reject_constant(_value):
        raise SchemaValidationError("Nonfinite memory evidence value.")

    try:
        return json.loads(value, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, TypeError, RecursionError) as exc:
        raise SchemaValidationError("Invalid nested memory JSON.") from exc


def _validate_memory_references(references: Any) -> None:
    """Validate ordered item provenance without interpreting a policy's storage format."""
    if not isinstance(references, list):
        raise SchemaValidationError("Memory references must be a list.")
    for reference in references:
        _require_mapping(reference, "memory.reference")
        for name in ("scope", "path", "json_pointer"):
            _require_string(reference.get(name), f"memory.reference.{name}")
        if reference["scope"] not in {"personal", "shared"}:
            raise SchemaValidationError("Invalid memory reference scope.")
        if reference["scope"] == "personal":
            _require_string(reference.get("owner_id"), "memory.reference.owner_id")
        elif reference.get("owner_id") is not None:
            raise SchemaValidationError("Shared memory cannot have a personal owner.")
        if reference.get("source_run_id") is not None:
            _require_uuid(reference["source_run_id"], "memory.reference.source_run_id")
        if "content" not in reference or reference.get("item_sha256") != _memory_json_hash(reference["content"]):
            raise SchemaValidationError("Memory reference content hash mismatch.")


def _validate_disabled_retention(payload: Mapping[str, Any], operation: str, status: str) -> bool:
    """Validate policy-specific empty outcomes without reinterpreting missing storage.

    Returns True for complete load/write/inspect validation. Retrieval and controls
    still pass through their shared validators after these policy constraints.
    """
    if status == "failed":
        if any(key in payload for key in ("load_outcome", "write_outcome", "inspection_outcome",
                                         "selection", "selection_reason", "contribution_text",
                                         "contribution_sha256", "memory_bytes", "rendered_bytes")):
            raise SchemaValidationError("Failed no-persistence operations cannot claim successful outcomes.")
        if payload.get("records_read", []) != [] or payload.get("records_written", []) != []:
            raise SchemaValidationError("Failed no-persistence operations cannot contain retained records.")
    if operation == "retrieve":
        if status == "completed" and (
            payload.get("selection_reason") != "retention_disabled"
            or payload.get("contribution_text") != "No prior sessions."
            or payload.get("records_read") != []
        ):
            raise SchemaValidationError("No-persistence retrieval must explicitly select no retained content.")
        return False
    if operation not in {"load", "write", "inspect"}:
        return False
    if status == "failed":
        _require_string(payload.get("failure_stage"), "memory.failure_stage")
    if operation == "load":
        if status not in {"completed", "failed"}:
            raise SchemaValidationError("Invalid no-persistence load status.")
        if status == "completed" and payload.get("load_outcome") != "retention_disabled":
            raise SchemaValidationError("No-persistence load must declare disabled retention.")
        if payload.get("scope") != "session" or payload.get("records_read") != []:
            raise SchemaValidationError("No-persistence loading has no source records.")
        for key in ("state_hash_before", "state_hash_after"):
            if key not in payload or payload[key] is not None:
                raise SchemaValidationError("No-persistence load cannot claim inherited state.")
    elif operation == "write":
        if status not in {"skipped", "failed"} or payload.get("scope") not in {"personal", "shared"}:
            raise SchemaValidationError("Invalid no-persistence write status or scope.")
        if status == "skipped" and payload.get("write_outcome") != "policy_declined":
            raise SchemaValidationError("Declined retention is a policy outcome.")
        expected = {"persistence": "unchanged", "growth_bytes": 0, "proposed_growth_bytes": None,
                    "accounting_status": "not_applied", "state_hash_before": None,
                    "state_hash_after": None, "records_written": []}
        if any(key not in payload or payload[key] != value for key, value in expected.items()):
            raise SchemaValidationError("Declined retention cannot claim storage, a proposal, or accounting.")
        _require_int(payload["growth_bytes"], "memory.growth_bytes", minimum=0)
    else:
        if status not in {"completed", "failed"} or payload.get("sources") != []:
            raise SchemaValidationError("No-persistence inspection cannot claim source observations.")
        if status == "completed" and payload.get("inspection_outcome") != "retention_disabled":
            raise SchemaValidationError("Inspection must describe policy non-retention.")
    return True


def validate_memory_payload(payload: Mapping[str, Any], operation_id: str | None, actor_id: str | None, *, evidence_version: str = "1.0") -> None:
    """Validate version-1 memory evidence independently of cross-event ordering.

    Args:
        payload: The proposed memory event body.
        operation_id: Event-envelope identity shared by start and terminal records.
        actor_id: Personal owner or retrieval recipient from the envelope.
        evidence_version: Version required by the event envelope.

    Why:
        Strict run evidence must not silently accept historical or contradictory fields.
    """
    _require_uuid(operation_id, "memory.operation_id")
    if payload.get("payload_version") != evidence_version or payload.get("phase") not in {"started", "finished"}:
        raise SchemaValidationError("Missing or unsupported memory evidence version/phase.")
    operation = payload.get("operation_type")
    if operation not in {"load", "retrieve", "write", "inspect", "reset", "consolidate"}:
        raise SchemaValidationError("Unknown memory operation.")
    policy = _require_mapping(payload.get("memory_policy"), "memory.policy")
    _require_string(policy.get("name"), "memory.policy.name")
    _require_string(policy.get("version"), "memory.policy.version")
    disabled_retention = evidence_version == "1.1" and policy["name"] == "no-persistence"
    if disabled_retention and policy["version"] != "1.0":
        raise SchemaValidationError("No-persistence operations require evidence 1.1 and policy 1.0.")
    if evidence_version == "1.1" and not disabled_retention and (payload.get("write_outcome") == "policy_declined"
            or any(payload.get(key) == "retention_disabled" for key in
                   ("load_outcome", "inspection_outcome", "selection_reason"))):
        raise SchemaValidationError("Disabled-retention outcomes require the no-persistence policy.")
    _require_string(payload.get("purpose"), "memory.purpose")
    if payload.get("scope") not in {"personal", "shared", "session", "root"}:
        raise SchemaValidationError("Invalid memory operation scope.")
    if payload["scope"] == "personal" or operation == "retrieve":
        _require_string(actor_id, "memory.actor_id")
    if payload["phase"] == "started":
        if "status" in payload:
            raise SchemaValidationError("A memory start cannot claim a terminal status.")
        return
    status = payload.get("status")
    if status not in {"completed", "failed", "missing", "skipped", "unsupported", "rejected"}:
        raise SchemaValidationError("Invalid memory terminal status.")
    related = payload.get("related_model_operation_ids")
    _require_string_list(related, "memory.related_model_operation_ids")
    if disabled_retention and _validate_disabled_retention(payload, operation, status):
        return
    if operation == "retrieve" and status not in {"completed", "failed"}:
        raise SchemaValidationError("Invalid retrieval outcome.")
    if operation == "retrieve" and status == "completed":
        text = payload.get("contribution_text")
        if not isinstance(text, str):
            raise SchemaValidationError("Retrieval requires exact contribution text.")
        if payload.get("contribution_sha256") != hashlib.sha256(text.encode("utf-8")).hexdigest():
            raise SchemaValidationError("Memory contribution hash mismatch.")
        refs = payload.get("records_read")
        _validate_memory_references(refs)
        expected_bytes = len(json.dumps(refs, ensure_ascii=False, sort_keys=True,
                                        separators=(",", ":")).encode("utf-8")) if refs else 0
        _require_int(payload.get("memory_bytes"), "memory.memory_bytes", minimum=0)
        _require_int(payload.get("rendered_bytes"), "memory.rendered_bytes", minimum=0)
        if payload.get("memory_bytes") != expected_bytes or payload.get("rendered_bytes") != len(text.encode("utf-8")):
            raise SchemaValidationError("Memory contribution byte measurements disagree.")
        if payload.get("selection") != ("content" if refs else "empty"):
            raise SchemaValidationError("Memory selection outcome disagrees with references.")
    if operation == "load":
        if status not in {"completed", "missing", "failed"}:
            raise SchemaValidationError("Invalid load outcome.")
        _validate_memory_references(payload.get("records_read"))
        for name in ("state_hash_before", "state_hash_after"):
            if name not in payload:
                raise SchemaValidationError("Load requires explicit state identities.")
            if payload[name] is not None:
                _require_sha256(payload[name], f"memory.{name}")
        if status == "missing" and (payload["state_hash_after"] is not None or payload["records_read"]):
            raise SchemaValidationError("A missing source cannot have loaded state.")
        if status == "completed" and payload["state_hash_after"] is None:
            raise SchemaValidationError("Completed load requires a state identity.")
    if operation == "write":
        for name in ("state_hash_before", "state_hash_after", "proposed_growth_bytes"):
            if name not in payload:
                raise SchemaValidationError("Write requires explicit state and proposed growth.")
        if payload["state_hash_before"] is not None:
            _require_sha256(payload["state_hash_before"], "memory.state_hash_before")
        if payload["proposed_growth_bytes"] is not None:
            _require_int(payload["proposed_growth_bytes"], "memory.proposed_growth_bytes", minimum=0)
        elif payload.get("write_outcome") != "preparation_failed":
            raise SchemaValidationError("Prepared writes require proposed growth.")
        persistence = payload.get("persistence")
        outcome = payload.get("write_outcome")
        if persistence not in {"unchanged", "persisted", "unknown"} or outcome not in {
            "completed", "budget_rejected", "stale_state", "preparation_failed",
            "authorization_failed", "storage_failed", "accounting_failed",
        }:
            raise SchemaValidationError("Invalid write outcome or persistence.")
        _validate_memory_references(payload.get("records_written"))
        growth = payload.get("growth_bytes")
        if persistence == "unknown":
            if growth is not None:
                raise SchemaValidationError("Unknown persistence requires unknown growth.")
        else:
            _require_int(growth, "memory.growth_bytes", minimum=0)
        if payload.get("accounting_status") not in {"not_applied", "completed", "failed"}:
            raise SchemaValidationError("Invalid write accounting status.")
        if persistence != "persisted" and payload["accounting_status"] != "not_applied":
            raise SchemaValidationError("Unconfirmed writes cannot claim accounting.")
        if persistence == "unchanged" and growth != 0:
            raise SchemaValidationError("Unchanged storage has no actual growth.")
        if outcome == "accounting_failed" and (persistence != "persisted" or payload["accounting_status"] != "failed"):
            raise SchemaValidationError("Accounting failure requires confirmed persistence.")
        if persistence == "unknown" and outcome != "storage_failed":
            raise SchemaValidationError("Only storage failure can leave persistence unknown.")
        if persistence == "persisted":
            if growth != payload["proposed_growth_bytes"]:
                raise SchemaValidationError("Persisted growth differs from prepared growth.")
            _require_sha256(payload.get("state_hash_after"), "memory.state_hash_after")
            if payload["accounting_status"] == "not_applied":
                raise SchemaValidationError("Persisted state requires an accounting attempt.")
        elif payload.get("state_hash_after") is not None or payload["records_written"]:
            raise SchemaValidationError("Unconfirmed persistence cannot claim new records.")
        expected_status = "completed" if outcome == "completed" else ("skipped" if outcome == "budget_rejected" else "failed")
        if status != expected_status or (outcome == "completed" and (persistence != "persisted" or payload["accounting_status"] != "completed")):
            raise SchemaValidationError("Write status contradicts its outcome.")
        if outcome in {"budget_rejected", "stale_state", "preparation_failed", "authorization_failed"} and persistence != "unchanged":
            raise SchemaValidationError("Rejected writes cannot persist.")
    if operation == "inspect" and status not in {"completed", "failed"}:
        raise SchemaValidationError("Invalid inspection outcome.")
    if operation == "inspect" and status == "completed":
        sources = payload.get("sources")
        if not isinstance(sources, list):
            raise SchemaValidationError("Inspection requires source reports.")
        for source in sources:
            if not isinstance(source, dict) or source.get("status") not in {"missing", "empty", "structured", "legacy", "invalid", "unreadable"}:
                raise SchemaValidationError("Invalid inspection source outcome.")
            _require_string(source.get("path"), "memory.source.path")
            if source.get("scope") not in {"personal", "shared"}:
                raise SchemaValidationError("Invalid inspection source scope.")
            if source["scope"] == "personal":
                _require_string(source.get("owner_id"), "memory.source.owner_id")
            elif source.get("owner_id") is not None:
                raise SchemaValidationError("Shared source cannot have a personal owner.")
            for name in ("bytes_sha256", "state_sha256", "state_json", "references_json"):
                if name not in source:
                    raise SchemaValidationError("Inspection requires explicit source identities.")
            available = source["status"] in {"empty", "structured", "legacy"}
            if source["status"] in {"missing", "unreadable"}:
                if source["bytes_sha256"] is not None:
                    raise SchemaValidationError("Unread source cannot claim bytes.")
            else:
                _require_sha256(source["bytes_sha256"], "memory.source.bytes_sha256")
            try:
                references = _memory_json_loads(source["references_json"])
                state = _memory_json_loads(source["state_json"]) if available else None
            except (ValueError, TypeError) as exc:
                raise SchemaValidationError("Invalid inspection state serialization.") from exc
            _validate_memory_references(references)
            if available:
                if not isinstance(state, dict) or source["state_sha256"] != _memory_json_hash(state):
                    raise SchemaValidationError("Inspection state hash mismatch.")
                if (source["status"] == "structured") != bool(references):
                    raise SchemaValidationError("Inspection classification disagrees with records.")
                if any(ref["scope"] != source["scope"] or ref["path"] != source["path"]
                       or ref.get("owner_id") != source.get("owner_id") for ref in references):
                    raise SchemaValidationError("Inspection reference belongs to another source.")
            elif source["state_sha256"] is not None or source["state_json"] is not None or references:
                raise SchemaValidationError("Unavailable source cannot claim parsed state.")
    if operation == "reset" and status != "failed":
        if status != ("rejected" if payload.get("reset_outcome") == "rejected" else "completed"):
            raise SchemaValidationError("Reset status contradicts its outcome.")
        if payload.get("reset_outcome") not in {"created", "already_empty", "rejected"}:
            raise SchemaValidationError("Invalid root initialization outcome.")
    if operation == "consolidate" and status not in {"unsupported", "failed"}:
        raise SchemaValidationError("Initial policies do not support consolidation.")


def validate_memory_application(payload: Mapping[str, Any]) -> None:
    """Validate the exact memory application recorded before a provider call."""
    if payload.get("purpose") == "tool_followup":
        _require_string(payload.get("parent_operation_id"), "provider.parent_operation_id")
    application = _require_mapping(payload.get("memory_application"), "provider.memory_application")
    text = application.get("text")
    if not isinstance(text, str) or application.get("sha256") != hashlib.sha256(text.encode("utf-8")).hexdigest():
        raise SchemaValidationError("Invalid provider memory text/hash.")
    if text not in payload.get("system_prompt", ""):
        raise SchemaValidationError("Recorded memory contribution is absent from the provider prompt.")
    if payload.get("memory_rendered_bytes") != len(text.encode("utf-8")):
        raise SchemaValidationError("Provider memory byte count disagrees with its text.")
    _validate_memory_references(payload.get("memory_item_references"))
    if application.get("mode") == "retrieved":
        _require_uuid(application.get("operation_id"), "provider.memory_operation_id")
    elif application.get("mode") == "lifecycle_skip":
        if text != "No prior sessions." or application.get("operation_id") is not None or payload["memory_item_references"] or payload.get("purpose") not in {"personal_summary", "decision_extraction", "consensus_merge", "tool_followup"}:
            raise SchemaValidationError("Invalid lifecycle memory omission.")
    else:
        raise SchemaValidationError("Unknown provider memory application mode.")
