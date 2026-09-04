"""Define and validate the durable records used by Phase 2 experiments.

This module owns vocabulary and JSON serialization only. It does not choose
storage paths, observe runtime calls, or evaluate task outcomes.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Mapping, TypeVar
from uuid import UUID


EXPERIMENT_SCHEMA_NAME = "ai-village-experiment"
EXPERIMENT_SCHEMA_VERSION = "1.0.0"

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


class ArtifactDisposition(str, Enum):
    """Describe how the evaluated run relates to its expected artifact."""

    PRODUCED = "produced"
    REVISED = "revised"
    REUSED = "reused"
    REFERENCED = "referenced"
    MISSING = "missing"
    NOT_APPLICABLE = "not_applicable"


class EvaluationStatus(str, Enum):
    """Represent an evaluator judgment without implying runtime completion."""

    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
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


class EventType(str, Enum):
    """Name the observable event kinds supported by schema version 1.0.0."""

    RUN_STARTED = "run_started"
    MODEL_OPERATION_STARTED = "model_operation_started"
    MODEL_OPERATION_FINISHED = "model_operation_finished"
    MODEL_OPERATION_FAILED = "model_operation_failed"
    TOOL_OPERATION_STARTED = "tool_operation_started"
    TOOL_OPERATION_FINISHED = "tool_operation_finished"
    TOOL_OPERATION_FAILED = "tool_operation_failed"
    TURN_COMMITTED = "turn_committed"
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

    def __post_init__(self) -> None:
        """Keep conceptually distinct experimental identities explicit."""
        _require_optional_string(self.experiment_id, "identity.experiment_id")
        _require_string(self.task_definition_id, "identity.task_definition_id")
        _require_string(self.task_instance_id, "identity.task_instance_id")
        _require_string(self.condition_id, "identity.condition_id")
        _require_string(self.trial_id, "identity.trial_id")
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


@dataclass
class TaskContract:
    """Record the exact task request and its relationship to prior work."""

    prompt: str
    semantic: TaskSemantic
    prior_references: list[str] | None = None

    def __post_init__(self) -> None:
        """Require references for task semantics that depend on prior state."""
        _require_string(self.prompt, "task.prompt")
        _require_enum(self.semantic, TaskSemantic, "task.semantic")
        if self.prior_references is None:
            self.prior_references = []
        _require_string_list(self.prior_references, "task.prior_references")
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
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("TaskContract", exc) from exc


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

    def __post_init__(self) -> None:
        """Keep memory condition metadata explicit and JSON-compatible."""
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
        if self.schema_version != EXPERIMENT_SCHEMA_VERSION:
            raise SchemaValidationError(
                f"schema_version must be '{EXPERIMENT_SCHEMA_VERSION}'."
            )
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
        if self.schema_version != EXPERIMENT_SCHEMA_VERSION:
            raise SchemaValidationError(
                f"event.schema_version must be '{EXPERIMENT_SCHEMA_VERSION}'."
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
        _require_optional_string(self.evaluator_notes, "outcome.evaluator_notes")
        if self.schema_version != EXPERIMENT_SCHEMA_VERSION:
            raise SchemaValidationError(
                f"outcome.schema_version must be '{EXPERIMENT_SCHEMA_VERSION}'."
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
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise _construct_error("OutcomeRecord", exc) from exc
