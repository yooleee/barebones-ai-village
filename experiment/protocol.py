"""Define the Phase 3 task protocol without changing runtime behavior.

This module owns immutable task, sequence, condition, budget, oracle, and run-plan
records. It validates relationships needed before controlled runs can be scheduled.
It does not build prompts, call providers, capture artifacts, or grade outcomes.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping, TypeVar
from uuid import UUID

from experiment.schema import (
    ArtifactRole,
    JsonValue,
    ResolvedArtifactBinding,
    TaskSemantic,
)


TASK_PROTOCOL_SCHEMA_NAME = "ai-village-task-protocol"
TASK_PROTOCOL_SCHEMA_VERSION = "1.1.0"
SUPPORTED_TASK_PROTOCOL_SCHEMA_VERSIONS = frozenset({"1.0.0", "1.1.0"})
RecordType = TypeVar("RecordType", bound="ProtocolRecord")


class ProtocolValidationError(ValueError):
    """Report an invalid Phase 3 protocol record or cross-record relationship."""


class TaskSplit(str, Enum):
    """Identify how a scenario may be used during protocol development."""

    DEVELOPMENT = "development"
    CALIBRATION = "calibration"
    HELD_OUT = "held_out"


def _require_string(value: Any, field_path: str) -> None:
    """Require a nonempty string without normalizing its recorded content."""
    if not isinstance(value, str) or not value.strip():
        raise ProtocolValidationError(f"{field_path} must be a nonempty string.")


def _require_optional_string(value: Any, field_path: str) -> None:
    """Validate an optional string while preserving absence as a distinct state."""
    if value is not None:
        _require_string(value, field_path)


def _require_uuid(value: Any, field_path: str) -> None:
    """Require a UUID string for identities that must be globally unique."""
    _require_string(value, field_path)
    try:
        UUID(value)
    except (AttributeError, ValueError) as exc:
        raise ProtocolValidationError(
            f"{field_path} must be a valid UUID string."
        ) from exc


def _require_sha256(value: Any, field_path: str) -> None:
    """Require a hexadecimal SHA-256 content digest."""
    _require_string(value, field_path)
    valid = len(value) == 64 and all(
        character in "0123456789abcdefABCDEF" for character in value
    )
    if not valid:
        raise ProtocolValidationError(
            f"{field_path} must be a 64-character SHA-256 hash."
        )


def _require_int(value: Any, field_path: str, *, minimum: int) -> None:
    """Require an exact integer at or above an inclusive lower bound."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProtocolValidationError(f"{field_path} must be an integer.")
    if value < minimum:
        raise ProtocolValidationError(
            f"{field_path} must be at least {minimum}, got {value}."
        )


def _require_optional_int(value: Any, field_path: str, *, minimum: int) -> None:
    """Validate an optional bounded integer without inventing a seed."""
    if value is not None:
        _require_int(value, field_path, minimum=minimum)


def _require_optional_number(value: Any, field_path: str) -> None:
    """Validate an optional finite nonnegative numeric budget."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProtocolValidationError(f"{field_path} must be a number.")
    if not math.isfinite(float(value)):
        raise ProtocolValidationError(f"{field_path} must be finite.")
    if value < 0:
        raise ProtocolValidationError(f"{field_path} cannot be negative.")


def _require_string_tuple(values: Any, field_path: str) -> None:
    """Require a tuple of distinct nonempty strings."""
    if not isinstance(values, tuple):
        raise ProtocolValidationError(f"{field_path} must be a tuple.")
    for index, value in enumerate(values):
        _require_string(value, f"{field_path}[{index}]")
    if len(values) != len(set(values)):
        raise ProtocolValidationError(f"{field_path} must not contain duplicates.")


def _require_task_semantics(values: Any, field_path: str) -> None:
    """Require a nonempty tuple of distinct controlled task semantics."""
    if not isinstance(values, tuple) or not values:
        raise ProtocolValidationError(f"{field_path} must be a nonempty tuple.")
    if not all(isinstance(value, TaskSemantic) for value in values):
        allowed = ", ".join(item.value for item in TaskSemantic)
        raise ProtocolValidationError(f"{field_path} must contain only: {allowed}.")
    if len(values) != len(set(values)):
        raise ProtocolValidationError(f"{field_path} must not contain duplicates.")


def _require_json_value(value: Any, field_path: str) -> None:
    """Reject values that canonical JSON cannot represent safely."""
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ProtocolValidationError(
                f"{field_path} must contain finite JSON numbers."
            )
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _require_json_value(item, f"{field_path}[{index}]")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProtocolValidationError(f"{field_path} keys must be strings.")
            _require_json_value(item, f"{field_path}.{key}")
        return
    raise ProtocolValidationError(
        f"{field_path} contains unsupported value type {type(value).__name__}."
    )


def _freeze_json_value(value: Any, field_path: str) -> Any:
    """Copy JSON-compatible input into immutable tuples and mapping proxies."""
    _require_json_value(value, field_path)
    if isinstance(value, Mapping):
        return MappingProxyType(
            {
                key: _freeze_json_value(item, f"{field_path}.{key}")
                for key, item in value.items()
            }
        )
    if isinstance(value, (list, tuple)):
        return tuple(
            _freeze_json_value(item, f"{field_path}[{index}]")
            for index, item in enumerate(value)
        )
    return value


def _require_mapping(value: Any, field_path: str) -> Mapping[str, Any]:
    """Return a mapping or identify the malformed record location."""
    if not isinstance(value, Mapping):
        raise ProtocolValidationError(f"{field_path} must be an object.")
    return value


def _parse_split(value: Any, field_path: str) -> TaskSplit:
    """Restore a split enum from JSON with a field-specific error."""
    try:
        return TaskSplit(value)
    except (TypeError, ValueError) as exc:
        allowed = ", ".join(item.value for item in TaskSplit)
        raise ProtocolValidationError(f"{field_path} must be one of: {allowed}.") from exc


def _parse_semantic(value: Any, field_path: str) -> TaskSemantic:
    """Restore a task semantic from JSON with a field-specific error."""
    try:
        return TaskSemantic(value)
    except (TypeError, ValueError) as exc:
        allowed = ", ".join(item.value for item in TaskSemantic)
        raise ProtocolValidationError(f"{field_path} must be one of: {allowed}.") from exc


def _to_json_value(value: Any) -> JsonValue:
    """Recursively encode protocol dataclasses, tuples, and enums as JSON values."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _to_json_value(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, (list, tuple)):
        return [_to_json_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    return value


def canonical_json_sha256(value: ProtocolRecord | JsonValue) -> str:
    """Hash a protocol record or JSON value using one canonical serialization.

    Args:
        value: Validated protocol record or JSON-compatible value to identify.

    Returns:
        Lowercase SHA-256 digest of canonical UTF-8 JSON bytes.

    Why:
        Stable component hashes make task, condition, and run-plan drift visible
        without depending on dictionary insertion order or whitespace formatting.
    """
    source = value.to_dict() if isinstance(value, ProtocolRecord) else value
    encoded = _to_json_value(source)
    _require_json_value(encoded, "hash_input")
    canonical = json.dumps(
        encoded,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class ProtocolRecord:
    """Provide canonical JSON encoding for validated Phase 3 protocol records."""

    def to_dict(self) -> dict[str, JsonValue]:
        """Return this record as a recursively JSON-compatible dictionary."""
        encoded = _to_json_value(self)
        if not isinstance(encoded, dict):
            raise TypeError("A protocol record must encode to an object.")
        return encoded

    def to_json(self) -> str:
        """Serialize this record deterministically for storage and hashing."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls: type[RecordType], raw: str) -> RecordType:
        """Parse JSON and delegate nested reconstruction to the record class."""
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ProtocolValidationError(f"Invalid {cls.__name__} JSON: {exc}") from exc
        _require_mapping(value, cls.__name__)
        return cls.from_dict(value)


@dataclass(frozen=True)
class PriorArtifactSlot(ProtocolRecord):
    """Declare one condition-neutral predecessor artifact required by a task.

    Why:
        Concrete source run and artifact UUIDs differ by condition. A stable slot
        keeps the model-visible task identical while naming which predecessor and
        role every condition must resolve before execution.
    """

    logical_reference: str
    source_task_instance_id: str
    artifact_role: ArtifactRole
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate the logical name, predecessor identity, and artifact role."""
        _require_string(
            self.logical_reference, "prior_artifact_slot.logical_reference"
        )
        _require_string(
            self.source_task_instance_id,
            "prior_artifact_slot.source_task_instance_id",
        )
        if not isinstance(self.artifact_role, ArtifactRole):
            raise ProtocolValidationError(
                "prior_artifact_slot.artifact_role must be an ArtifactRole."
            )
        _validate_schema_identity(self.schema_name, self.schema_version)
        if self.schema_version != "1.1.0":
            raise ProtocolValidationError(
                "PriorArtifactSlot records require protocol version 1.1.0."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PriorArtifactSlot:
        """Rebuild one stable predecessor slot from canonical JSON."""
        values = dict(_require_mapping(data, "PriorArtifactSlot"))
        try:
            values["artifact_role"] = ArtifactRole(values["artifact_role"])
            return cls(**values)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolValidationError(
                f"Invalid PriorArtifactSlot record: {exc}"
            ) from exc


@dataclass(frozen=True)
class BudgetPlan(ProtocolRecord):
    """Declare separate observable limits for every Phase 3 resource category.

    Why:
        Conversation must not consume evidence-preservation or evaluation budgets,
        and component context limits need deterministic provider-neutral units.
    """

    context_max_bytes_per_call: int
    memory_max_bytes_per_call: int
    memory_state_max_bytes: int | None
    inference_max_calls: int
    inference_max_tokens: int
    inference_max_cost_usd: float | None
    shutdown_max_calls: int
    shutdown_max_tokens: int
    shutdown_max_cost_usd: float | None
    evaluation_max_calls: int
    evaluation_max_tokens: int
    evaluation_max_cost_usd: float | None
    tool_max_calls: int
    tool_max_result_bytes: int
    tool_max_cost_usd: float | None = None
    evaluation_max_latency_seconds: float | None = None
    protocol_repair_max_rounds: int = 2
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate counts, optional costs, and enclosing context relationships."""
        _require_int(
            self.context_max_bytes_per_call,
            "budget.context_max_bytes_per_call",
            minimum=1,
        )
        count_fields = {
            "memory_max_bytes_per_call": self.memory_max_bytes_per_call,
            "inference_max_calls": self.inference_max_calls,
            "inference_max_tokens": self.inference_max_tokens,
            "shutdown_max_calls": self.shutdown_max_calls,
            "shutdown_max_tokens": self.shutdown_max_tokens,
            "evaluation_max_calls": self.evaluation_max_calls,
            "evaluation_max_tokens": self.evaluation_max_tokens,
            "tool_max_calls": self.tool_max_calls,
            "tool_max_result_bytes": self.tool_max_result_bytes,
        }
        for name, value in count_fields.items():
            _require_int(value, f"budget.{name}", minimum=0)
        _require_optional_int(
            self.memory_state_max_bytes,
            "budget.memory_state_max_bytes",
            minimum=0,
        )
        _require_int(
            self.protocol_repair_max_rounds,
            "budget.protocol_repair_max_rounds",
            minimum=1,
        )
        for name, value in {
            "inference_max_cost_usd": self.inference_max_cost_usd,
            "shutdown_max_cost_usd": self.shutdown_max_cost_usd,
            "evaluation_max_cost_usd": self.evaluation_max_cost_usd,
            "evaluation_max_latency_seconds": self.evaluation_max_latency_seconds,
            "tool_max_cost_usd": self.tool_max_cost_usd,
        }.items():
            _require_optional_number(value, f"budget.{name}")
        if self.memory_max_bytes_per_call > self.context_max_bytes_per_call:
            raise ProtocolValidationError(
                "budget.memory_max_bytes_per_call cannot exceed "
                "budget.context_max_bytes_per_call."
            )
        for purpose, max_calls, max_tokens in (
            ("inference", self.inference_max_calls, self.inference_max_tokens),
            ("shutdown", self.shutdown_max_calls, self.shutdown_max_tokens),
            ("evaluation", self.evaluation_max_calls, self.evaluation_max_tokens),
        ):
            if (max_calls == 0) != (max_tokens == 0):
                raise ProtocolValidationError(
                    f"budget.{purpose}_max_calls and {purpose}_max_tokens must "
                    "both be zero or both be positive."
                )
        if (self.tool_max_calls == 0) != (self.tool_max_result_bytes == 0):
            raise ProtocolValidationError(
                "budget.tool_max_calls and tool_max_result_bytes must both be "
                "zero or both be positive."
            )
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> BudgetPlan:
        """Rebuild a budget plan from its canonical JSON object."""
        try:
            return cls(**dict(_require_mapping(data, "BudgetPlan")))
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid BudgetPlan record: {exc}") from exc


@dataclass(frozen=True)
class TaskDefinition(ProtocolRecord):
    """Define one stable task template, artifact contract, and grading plan."""

    task_definition_id: str
    version: str
    task_family: str
    description: str
    prompt_template: str
    allowed_semantics: tuple[TaskSemantic, ...]
    input_schema: Mapping[str, JsonValue]
    artifact_roles: tuple[str, ...]
    primary_artifact_role: str | None
    artifact_media_type: str | None
    artifact_serialization_version: str | None
    deterministic_grader_ids: tuple[str, ...]
    deterministic_grader_versions: Mapping[str, str]
    rubric_id: str | None
    rubric_version: str | None
    critical_criteria: tuple[str, ...]
    noncritical_criteria: tuple[str, ...]
    default_budget: BudgetPlan
    required_tools: tuple[str, ...]
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate task vocabulary and keep artifact and rubric fields coherent."""
        for name, value in {
            "task_definition_id": self.task_definition_id,
            "version": self.version,
            "task_family": self.task_family,
            "description": self.description,
            "prompt_template": self.prompt_template,
        }.items():
            _require_string(value, f"task_definition.{name}")
        _require_task_semantics(
            self.allowed_semantics, "task_definition.allowed_semantics"
        )
        if not isinstance(self.input_schema, Mapping):
            raise ProtocolValidationError("task_definition.input_schema must be an object.")
        object.__setattr__(
            self,
            "input_schema",
            _freeze_json_value(self.input_schema, "task_definition.input_schema"),
        )
        for name, values in {
            "artifact_roles": self.artifact_roles,
            "deterministic_grader_ids": self.deterministic_grader_ids,
            "critical_criteria": self.critical_criteria,
            "noncritical_criteria": self.noncritical_criteria,
            "required_tools": self.required_tools,
        }.items():
            _require_string_tuple(values, f"task_definition.{name}")
        if not isinstance(self.deterministic_grader_versions, Mapping):
            raise ProtocolValidationError(
                "task_definition.deterministic_grader_versions must be an object."
            )
        if set(self.deterministic_grader_versions) != set(
            self.deterministic_grader_ids
        ):
            raise ProtocolValidationError(
                "task_definition.deterministic_grader_versions must cover exactly "
                "task_definition.deterministic_grader_ids."
            )
        for grader_id, version in self.deterministic_grader_versions.items():
            _require_string(
                version,
                f"task_definition.deterministic_grader_versions.{grader_id}",
            )
        object.__setattr__(
            self,
            "deterministic_grader_versions",
            MappingProxyType(dict(self.deterministic_grader_versions)),
        )
        if set(self.critical_criteria) & set(self.noncritical_criteria):
            raise ProtocolValidationError(
                "task_definition critical and noncritical criteria must be distinct."
            )
        _require_optional_string(
            self.primary_artifact_role,
            "task_definition.primary_artifact_role",
        )
        _require_optional_string(
            self.artifact_media_type,
            "task_definition.artifact_media_type",
        )
        _require_optional_string(
            self.artifact_serialization_version,
            "task_definition.artifact_serialization_version",
        )
        if self.primary_artifact_role is not None:
            if self.primary_artifact_role not in self.artifact_roles:
                raise ProtocolValidationError(
                    "task_definition.primary_artifact_role must be declared in "
                    "task_definition.artifact_roles."
                )
            if self.artifact_media_type is None or self.artifact_serialization_version is None:
                raise ProtocolValidationError(
                    "An artifact-producing task definition requires media type and "
                    "serialization version."
                )
        elif self.artifact_media_type is not None or self.artifact_serialization_version is not None:
            raise ProtocolValidationError(
                "A task definition without a primary artifact cannot declare primary "
                "artifact media or serialization fields."
            )
        _require_optional_string(self.rubric_id, "task_definition.rubric_id")
        _require_optional_string(self.rubric_version, "task_definition.rubric_version")
        if (self.rubric_id is None) != (self.rubric_version is None):
            raise ProtocolValidationError(
                "task_definition.rubric_id and rubric_version must be provided together."
            )
        if not isinstance(self.default_budget, BudgetPlan):
            raise ProtocolValidationError(
                "task_definition.default_budget must be a BudgetPlan."
            )
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskDefinition:
        """Rebuild a definition and restore nested enums, tuples, and budget."""
        values = dict(_require_mapping(data, "TaskDefinition"))
        try:
            values["allowed_semantics"] = tuple(
                _parse_semantic(value, "task_definition.allowed_semantics[]")
                for value in values["allowed_semantics"]
            )
            for name in (
                "artifact_roles",
                "deterministic_grader_ids",
                "critical_criteria",
                "noncritical_criteria",
                "required_tools",
            ):
                values[name] = tuple(values[name])
            values["default_budget"] = BudgetPlan.from_dict(values["default_budget"])
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid TaskDefinition record: {exc}") from exc


@dataclass(frozen=True)
class TaskInstance(ProtocolRecord):
    """Record one concrete model-visible request within a scenario sequence."""

    task_instance_id: str
    task_definition_id: str
    task_definition_version: str
    scenario_id: str
    split: TaskSplit
    inputs: Mapping[str, JsonValue]
    prompt: str
    semantic: TaskSemantic
    prior_artifact_references: tuple[str, ...]
    sequence_id: str
    sequence_position: int
    predecessor_task_instance_ids: tuple[str, ...]
    expected_artifact_roles: tuple[str, ...]
    instance_seed: int | None
    source_fixture_hash: str
    prior_artifact_slots: tuple[PriorArtifactSlot, ...] = ()
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate concrete identity, sequence position, and prior-work requirements."""
        for name, value in {
            "task_instance_id": self.task_instance_id,
            "task_definition_id": self.task_definition_id,
            "task_definition_version": self.task_definition_version,
            "scenario_id": self.scenario_id,
            "prompt": self.prompt,
            "sequence_id": self.sequence_id,
        }.items():
            _require_string(value, f"task_instance.{name}")
        if self.task_instance_id == self.task_definition_id:
            raise ProtocolValidationError(
                "task_instance_id and task_definition_id must be distinct."
            )
        if self.task_instance_id == self.sequence_id:
            raise ProtocolValidationError(
                "task_instance_id and sequence_id must be distinct."
            )
        if not isinstance(self.split, TaskSplit):
            raise ProtocolValidationError("task_instance.split must be a TaskSplit.")
        if not isinstance(self.inputs, Mapping):
            raise ProtocolValidationError("task_instance.inputs must be an object.")
        object.__setattr__(
            self,
            "inputs",
            _freeze_json_value(self.inputs, "task_instance.inputs"),
        )
        if not isinstance(self.semantic, TaskSemantic):
            raise ProtocolValidationError(
                "task_instance.semantic must be a TaskSemantic."
            )
        for name, values in {
            "prior_artifact_references": self.prior_artifact_references,
            "predecessor_task_instance_ids": self.predecessor_task_instance_ids,
            "expected_artifact_roles": self.expected_artifact_roles,
        }.items():
            _require_string_tuple(values, f"task_instance.{name}")
        if self.task_instance_id in self.predecessor_task_instance_ids:
            raise ProtocolValidationError(
                "task_instance cannot name itself as a predecessor."
            )
        _require_int(
            self.sequence_position, "task_instance.sequence_position", minimum=1
        )
        _require_optional_int(
            self.instance_seed, "task_instance.instance_seed", minimum=0
        )
        _require_sha256(
            self.source_fixture_hash, "task_instance.source_fixture_hash"
        )
        if not isinstance(self.prior_artifact_slots, tuple) or not all(
            isinstance(item, PriorArtifactSlot) for item in self.prior_artifact_slots
        ):
            raise ProtocolValidationError(
                "task_instance.prior_artifact_slots must contain "
                "PriorArtifactSlot records."
            )
        slot_references = [
            item.logical_reference for item in self.prior_artifact_slots
        ]
        if len(slot_references) != len(set(slot_references)):
            raise ProtocolValidationError(
                "task_instance.prior_artifact_slots must not repeat a logical reference."
            )
        if self.semantic is not TaskSemantic.PRODUCE_NEW:
            if not self.prior_artifact_references:
                raise ProtocolValidationError(
                    "task_instance.prior_artifact_references is required for "
                    f"semantic '{self.semantic.value}'."
                )
            if not self.predecessor_task_instance_ids:
                raise ProtocolValidationError(
                    "task_instance.predecessor_task_instance_ids is required for "
                    f"semantic '{self.semantic.value}'."
                )
        _validate_schema_identity(self.schema_name, self.schema_version)
        if self.schema_version == "1.1.0":
            if set(slot_references) != set(self.prior_artifact_references):
                raise ProtocolValidationError(
                    "task_instance.prior_artifact_slots must cover exactly "
                    "task_instance.prior_artifact_references."
                )
            invalid_slot_sources = {
                item.source_task_instance_id
                for item in self.prior_artifact_slots
                if item.source_task_instance_id
                not in self.predecessor_task_instance_ids
            }
            if invalid_slot_sources:
                raise ProtocolValidationError(
                    "Every prior artifact slot must name a declared predecessor "
                    "task instance."
                )
        elif self.prior_artifact_slots:
            raise ProtocolValidationError(
                "Prior artifact slots require protocol version 1.1.0."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskInstance:
        """Rebuild a model-visible instance from canonical JSON."""
        values = dict(_require_mapping(data, "TaskInstance"))
        try:
            values["split"] = _parse_split(values["split"], "task_instance.split")
            values["semantic"] = _parse_semantic(
                values["semantic"], "task_instance.semantic"
            )
            for name in (
                "prior_artifact_references",
                "predecessor_task_instance_ids",
                "expected_artifact_roles",
            ):
                values[name] = tuple(values[name])
            values["prior_artifact_slots"] = tuple(
                PriorArtifactSlot.from_dict(item)
                for item in values.get("prior_artifact_slots", [])
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid TaskInstance record: {exc}") from exc


@dataclass(frozen=True)
class TaskOracle(ProtocolRecord):
    """Store evaluator-only expected values apart from model-visible instances."""

    task_instance_id: str
    task_definition_id: str
    scenario_id: str
    split: TaskSplit
    expected_values: Mapping[str, JsonValue]
    expected_artifact_roles: tuple[str, ...]
    oracle_version: str
    source_fixture_hash: str
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate evaluator identity fields and JSON-compatible expected values."""
        for name, value in {
            "task_instance_id": self.task_instance_id,
            "task_definition_id": self.task_definition_id,
            "scenario_id": self.scenario_id,
            "oracle_version": self.oracle_version,
        }.items():
            _require_string(value, f"task_oracle.{name}")
        if self.task_instance_id == self.task_definition_id:
            raise ProtocolValidationError(
                "task_oracle task-instance and definition identities must be distinct."
            )
        if not isinstance(self.split, TaskSplit):
            raise ProtocolValidationError("task_oracle.split must be a TaskSplit.")
        if not isinstance(self.expected_values, Mapping):
            raise ProtocolValidationError("task_oracle.expected_values must be an object.")
        object.__setattr__(
            self,
            "expected_values",
            _freeze_json_value(self.expected_values, "task_oracle.expected_values"),
        )
        _require_string_tuple(
            self.expected_artifact_roles,
            "task_oracle.expected_artifact_roles",
        )
        _require_sha256(
            self.source_fixture_hash, "task_oracle.source_fixture_hash"
        )
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskOracle:
        """Rebuild evaluator-only expected values from canonical JSON."""
        values = dict(_require_mapping(data, "TaskOracle"))
        try:
            values["split"] = _parse_split(values["split"], "task_oracle.split")
            values["expected_artifact_roles"] = tuple(
                values["expected_artifact_roles"]
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid TaskOracle record: {exc}") from exc


@dataclass(frozen=True)
class SequenceSpec(ProtocolRecord):
    """Declare ordered task instances, reset boundaries, and allowed prior state."""

    sequence_id: str
    scenario_id: str
    split: TaskSplit
    task_instance_ids: tuple[str, ...]
    reset_before: bool
    artifact_availability: Mapping[str, tuple[str, ...]]
    memory_only_fact_ids: tuple[str, ...]
    restart_policy: str
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate sequence-local vocabulary before joining concrete instances."""
        _require_string(self.sequence_id, "sequence.sequence_id")
        _require_string(self.scenario_id, "sequence.scenario_id")
        if self.sequence_id == self.scenario_id:
            raise ProtocolValidationError(
                "sequence_id and scenario_id must be distinct."
            )
        if not isinstance(self.split, TaskSplit):
            raise ProtocolValidationError("sequence.split must be a TaskSplit.")
        _require_string_tuple(self.task_instance_ids, "sequence.task_instance_ids")
        if not self.task_instance_ids:
            raise ProtocolValidationError(
                "sequence.task_instance_ids must not be empty."
            )
        if not isinstance(self.reset_before, bool):
            raise ProtocolValidationError("sequence.reset_before must be a boolean.")
        if not isinstance(self.artifact_availability, Mapping):
            raise ProtocolValidationError(
                "sequence.artifact_availability must be an object."
            )
        if set(self.artifact_availability) != set(self.task_instance_ids):
            raise ProtocolValidationError(
                "sequence.artifact_availability must cover exactly the task instances."
            )
        for task_id, source_ids in self.artifact_availability.items():
            _require_string(task_id, "sequence.artifact_availability key")
            _require_string_tuple(
                source_ids, f"sequence.artifact_availability.{task_id}"
            )
        object.__setattr__(
            self,
            "artifact_availability",
            MappingProxyType(dict(self.artifact_availability)),
        )
        _require_string_tuple(
            self.memory_only_fact_ids, "sequence.memory_only_fact_ids"
        )
        _require_string(self.restart_policy, "sequence.restart_policy")
        if self.restart_policy != "new_run_only":
            raise ProtocolValidationError(
                "sequence.restart_policy must be 'new_run_only' in protocol version 1.0.0."
            )
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SequenceSpec:
        """Rebuild a sequence and restore ordered tuple fields."""
        values = dict(_require_mapping(data, "SequenceSpec"))
        try:
            values["split"] = _parse_split(values["split"], "sequence.split")
            values["task_instance_ids"] = tuple(values["task_instance_ids"])
            values["artifact_availability"] = {
                key: tuple(source_ids)
                for key, source_ids in values["artifact_availability"].items()
            }
            values["memory_only_fact_ids"] = tuple(
                values["memory_only_fact_ids"]
            )
            return cls(**values)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ProtocolValidationError(f"Invalid SequenceSpec record: {exc}") from exc


@dataclass(frozen=True)
class ConditionSpec(ProtocolRecord):
    """Declare one experimental arm without constructing a memory policy."""

    condition_id: str
    memory_policy_name: str
    memory_policy_version: str
    memory_parameters: Mapping[str, JsonValue]
    agent_ids: tuple[str, ...]
    model_ids: Mapping[str, str]
    persona_hashes: Mapping[str, str]
    prompt_template_version: str
    prompt_template_hash: str
    generation_settings: Mapping[str, JsonValue]
    context_rules: Mapping[str, JsonValue]
    tools: tuple[str, ...]
    budget: BudgetPlan
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate one fully declared roster, prompt, memory label, and budget."""
        for name, value in {
            "condition_id": self.condition_id,
            "memory_policy_name": self.memory_policy_name,
            "memory_policy_version": self.memory_policy_version,
            "prompt_template_version": self.prompt_template_version,
        }.items():
            _require_string(value, f"condition.{name}")
        if not isinstance(self.memory_parameters, Mapping):
            raise ProtocolValidationError(
                "condition.memory_parameters must be an object."
            )
        object.__setattr__(
            self,
            "memory_parameters",
            _freeze_json_value(
                self.memory_parameters, "condition.memory_parameters"
            ),
        )
        _require_string_tuple(self.agent_ids, "condition.agent_ids")
        if not self.agent_ids:
            raise ProtocolValidationError("condition.agent_ids must not be empty.")
        roster = set(self.agent_ids)
        for name, values in {
            "model_ids": self.model_ids,
            "persona_hashes": self.persona_hashes,
            "generation_settings": self.generation_settings,
        }.items():
            if not isinstance(values, Mapping) or set(values) != roster:
                raise ProtocolValidationError(
                    f"condition.{name} must cover exactly condition.agent_ids."
                )
        for agent_id, model_id in self.model_ids.items():
            _require_string(model_id, f"condition.model_ids.{agent_id}")
        for agent_id, digest in self.persona_hashes.items():
            _require_sha256(digest, f"condition.persona_hashes.{agent_id}")
        _require_sha256(
            self.prompt_template_hash, "condition.prompt_template_hash"
        )
        _require_json_value(
            self.generation_settings, "condition.generation_settings"
        )
        if not isinstance(self.context_rules, Mapping):
            raise ProtocolValidationError("condition.context_rules must be an object.")
        object.__setattr__(
            self,
            "model_ids",
            MappingProxyType(dict(self.model_ids)),
        )
        object.__setattr__(
            self,
            "persona_hashes",
            MappingProxyType(dict(self.persona_hashes)),
        )
        object.__setattr__(
            self,
            "generation_settings",
            _freeze_json_value(
                self.generation_settings, "condition.generation_settings"
            ),
        )
        object.__setattr__(
            self,
            "context_rules",
            _freeze_json_value(self.context_rules, "condition.context_rules"),
        )
        _require_string_tuple(self.tools, "condition.tools")
        if not isinstance(self.budget, BudgetPlan):
            raise ProtocolValidationError("condition.budget must be a BudgetPlan.")
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ConditionSpec:
        """Rebuild a condition and its nested budget from canonical JSON."""
        values = dict(_require_mapping(data, "ConditionSpec"))
        try:
            values["agent_ids"] = tuple(values["agent_ids"])
            values["tools"] = tuple(values["tools"])
            values["budget"] = BudgetPlan.from_dict(values["budget"])
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid ConditionSpec record: {exc}") from exc


@dataclass(frozen=True)
class RunPlan(ProtocolRecord):
    """Join one task instance, matched trial, and condition before execution."""

    experiment_id: str
    run_id: str
    trial_id: str
    task_definition: TaskDefinition
    task_instance: TaskInstance
    condition: ConditionSpec
    prior_artifact_bindings: tuple[ResolvedArtifactBinding, ...] = ()
    task_definition_hash: str | None = None
    task_instance_hash: str | None = None
    condition_hash: str | None = None
    schema_name: str = TASK_PROTOCOL_SCHEMA_NAME
    schema_version: str = TASK_PROTOCOL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate the resolved join and freeze hashes for all plan components."""
        _require_string(self.experiment_id, "run_plan.experiment_id")
        _require_uuid(self.run_id, "run_plan.run_id")
        _require_string(self.trial_id, "run_plan.trial_id")
        if not isinstance(self.task_definition, TaskDefinition):
            raise ProtocolValidationError(
                "run_plan.task_definition must be a TaskDefinition."
            )
        if not isinstance(self.task_instance, TaskInstance):
            raise ProtocolValidationError(
                "run_plan.task_instance must be a TaskInstance."
            )
        if not isinstance(self.condition, ConditionSpec):
            raise ProtocolValidationError(
                "run_plan.condition must be a ConditionSpec."
            )
        if not isinstance(self.prior_artifact_bindings, tuple) or not all(
            isinstance(item, ResolvedArtifactBinding)
            for item in self.prior_artifact_bindings
        ):
            raise ProtocolValidationError(
                "run_plan.prior_artifact_bindings must contain "
                "ResolvedArtifactBinding records."
            )
        validate_task_instance(self.task_definition, self.task_instance)
        if self.trial_id == self.task_instance.sequence_id:
            raise ProtocolValidationError(
                "run_plan trial_id and sequence_id must be distinct."
            )
        missing_tools = set(self.task_definition.required_tools) - set(
            self.condition.tools
        )
        if missing_tools:
            tool_names = ", ".join(sorted(missing_tools))
            raise ProtocolValidationError(
                f"run_plan condition is missing required tool(s): {tool_names}."
            )
        binding_references = [
            item.logical_reference for item in self.prior_artifact_bindings
        ]
        if len(binding_references) != len(set(binding_references)):
            raise ProtocolValidationError(
                "run_plan.prior_artifact_bindings must not repeat a logical reference."
            )
        if self.schema_version == "1.1.0":
            slots = {
                item.logical_reference: item
                for item in self.task_instance.prior_artifact_slots
            }
            if set(binding_references) != set(slots):
                raise ProtocolValidationError(
                    "run_plan.prior_artifact_bindings must cover exactly the task "
                    "instance's prior artifact slots."
                )
            for binding in self.prior_artifact_bindings:
                slot = slots[binding.logical_reference]
                if (
                    binding.source_task_instance_id
                    != slot.source_task_instance_id
                    or binding.artifact_role is not slot.artifact_role
                ):
                    raise ProtocolValidationError(
                        "A resolved prior artifact binding does not match its task slot."
                    )
        elif self.prior_artifact_bindings:
            raise ProtocolValidationError(
                "Resolved prior artifact bindings require protocol version 1.1.0."
            )
        expected_hashes = {
            "task_definition_hash": canonical_json_sha256(self.task_definition),
            "task_instance_hash": canonical_json_sha256(self.task_instance),
            "condition_hash": canonical_json_sha256(self.condition),
        }
        for name, expected in expected_hashes.items():
            supplied = getattr(self, name)
            if supplied is not None and supplied != expected:
                raise ProtocolValidationError(
                    f"run_plan.{name} does not match its resolved component."
                )
            object.__setattr__(self, name, expected)
        _validate_schema_identity(self.schema_name, self.schema_version)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RunPlan:
        """Rebuild a resolved plan and revalidate all stored component hashes."""
        values = dict(_require_mapping(data, "RunPlan"))
        try:
            values["task_definition"] = TaskDefinition.from_dict(
                values["task_definition"]
            )
            values["task_instance"] = TaskInstance.from_dict(values["task_instance"])
            values["condition"] = ConditionSpec.from_dict(values["condition"])
            values["prior_artifact_bindings"] = tuple(
                ResolvedArtifactBinding.from_dict(item)
                for item in values.get("prior_artifact_bindings", [])
            )
            return cls(**values)
        except (KeyError, TypeError) as exc:
            raise ProtocolValidationError(f"Invalid RunPlan record: {exc}") from exc


def _validate_schema_identity(schema_name: Any, schema_version: Any) -> None:
    """Require a task-protocol schema version supported by this reader."""
    if schema_name != TASK_PROTOCOL_SCHEMA_NAME:
        raise ProtocolValidationError(
            f"schema_name must be '{TASK_PROTOCOL_SCHEMA_NAME}'."
        )
    if schema_version not in SUPPORTED_TASK_PROTOCOL_SCHEMA_VERSIONS:
        supported = ", ".join(sorted(SUPPORTED_TASK_PROTOCOL_SCHEMA_VERSIONS))
        raise ProtocolValidationError(
            f"schema_version must be one of: {supported}."
        )


def validate_task_instance(
    definition: TaskDefinition,
    instance: TaskInstance,
    oracle: TaskOracle | None = None,
) -> None:
    """Validate one instance and optional evaluator oracle against its definition.

    Args:
        definition: Stable task contract governing the instance.
        instance: Concrete model-visible task request.
        oracle: Optional evaluator-only expected values for the same request.

    Returns:
        None when every identity, semantic, artifact-role, and split join is valid.

    Why:
        Cross-record checks do not belong in individual constructors because each
        record must remain independently serializable and model-visible task data
        must not embed evaluator-only answers.
    """
    if not isinstance(definition, TaskDefinition):
        raise ProtocolValidationError("definition must be a TaskDefinition.")
    if not isinstance(instance, TaskInstance):
        raise ProtocolValidationError("instance must be a TaskInstance.")
    if instance.task_definition_id != definition.task_definition_id:
        raise ProtocolValidationError(
            "task_instance.task_definition_id does not match the definition."
        )
    if instance.task_definition_version != definition.version:
        raise ProtocolValidationError(
            "task_instance.task_definition_version does not match the definition."
        )
    if instance.semantic not in definition.allowed_semantics:
        raise ProtocolValidationError(
            "task_instance.semantic is absent from task_definition.allowed_semantics."
        )
    undeclared_roles = set(instance.expected_artifact_roles) - set(
        definition.artifact_roles
    )
    if undeclared_roles:
        roles = ", ".join(sorted(undeclared_roles))
        raise ProtocolValidationError(
            f"Task instance requests undeclared artifact role(s): {roles}."
        )
    if oracle is None:
        return
    if not isinstance(oracle, TaskOracle):
        raise ProtocolValidationError("oracle must be a TaskOracle.")
    if oracle.task_instance_id != instance.task_instance_id:
        raise ProtocolValidationError(
            "task oracle task_instance_id does not match the visible instance."
        )
    if oracle.task_definition_id != definition.task_definition_id:
        raise ProtocolValidationError(
            "task oracle task_definition_id does not match the definition."
        )
    if oracle.scenario_id != instance.scenario_id:
        raise ProtocolValidationError(
            "task oracle scenario_id does not match the visible instance."
        )
    if oracle.split is not instance.split:
        raise ProtocolValidationError(
            "task oracle split does not match the visible instance split."
        )
    if oracle.expected_artifact_roles != instance.expected_artifact_roles:
        raise ProtocolValidationError(
            "task oracle artifact roles do not match the visible instance."
        )


def validate_sequence(
    sequence: SequenceSpec,
    instances: list[TaskInstance],
) -> None:
    """Validate ordered instances, splits, dependencies, and artifact availability.

    Args:
        sequence: Declared scenario sequence and reset boundary.
        instances: Concrete instances intended to occupy every declared position.

    Returns:
        None when the sequence is complete and every dependency points backward.

    Why:
        Sequence leakage and forward dependencies can make a memory condition see
        information unavailable to another condition. Validating the entire join
        before execution makes those errors deterministic and cost-free.
    """
    if not isinstance(sequence, SequenceSpec):
        raise ProtocolValidationError("sequence must be a SequenceSpec.")
    if not isinstance(instances, list) or not all(
        isinstance(instance, TaskInstance) for instance in instances
    ):
        raise ProtocolValidationError("instances must contain TaskInstance records.")
    actual_ids = [instance.task_instance_id for instance in instances]
    if actual_ids != list(sequence.task_instance_ids):
        raise ProtocolValidationError(
            "instances must match sequence.task_instance_ids in exact order."
        )
    earlier_ids: set[str] = set()
    for expected_position, instance in enumerate(instances, start=1):
        if instance.sequence_id != sequence.sequence_id:
            raise ProtocolValidationError(
                "task_instance.sequence_id does not match the sequence."
            )
        if instance.scenario_id != sequence.scenario_id:
            raise ProtocolValidationError(
                "task_instance.scenario_id does not match the sequence."
            )
        if instance.split is not sequence.split:
            raise ProtocolValidationError(
                "task instance split does not match the sequence split."
            )
        if instance.sequence_position != expected_position:
            raise ProtocolValidationError(
                "task_instance.sequence_position must be contiguous and match order."
            )
        invalid_predecessors = set(instance.predecessor_task_instance_ids) - earlier_ids
        if invalid_predecessors:
            raise ProtocolValidationError(
                "Every predecessor task instance must appear earlier in the sequence."
            )
        available_sources = sequence.artifact_availability[instance.task_instance_id]
        invalid_sources = set(available_sources) - earlier_ids
        if invalid_sources:
            raise ProtocolValidationError(
                "Every available artifact source must appear earlier in the sequence."
            )
        earlier_ids.add(instance.task_instance_id)


def validate_matched_run_plans(plans: list[RunPlan]) -> None:
    """Validate a matched cross-condition set before any run is executed.

    Args:
        plans: Resolved plans for the same task instance and stochastic trial.

    Returns:
        None when task content and trial identity match while runs and conditions
        remain unique.

    Why:
        A policy comparison is invalid if conditions receive different concrete
        tasks or share one execution identity. This collection-level check catches
        both errors before provider construction.
    """
    if not isinstance(plans, list) or not plans:
        raise ProtocolValidationError("plans must be a nonempty list.")
    if not all(isinstance(plan, RunPlan) for plan in plans):
        raise ProtocolValidationError("plans must contain RunPlan records.")
    run_ids = [plan.run_id for plan in plans]
    if len(run_ids) != len(set(run_ids)):
        raise ProtocolValidationError("Matched plans must have unique run_id values.")
    condition_ids = [plan.condition.condition_id for plan in plans]
    if len(condition_ids) != len(set(condition_ids)):
        raise ProtocolValidationError(
            "Matched plans must have unique condition_id values."
        )
    memory_arm_hashes = [
        canonical_json_sha256(
            {
                "memory_policy_name": plan.condition.memory_policy_name,
                "memory_policy_version": plan.condition.memory_policy_version,
                "memory_parameters": plan.condition.memory_parameters,
            }
        )
        for plan in plans
    ]
    if len(memory_arm_hashes) != len(set(memory_arm_hashes)):
        raise ProtocolValidationError(
            "Matched plans cannot assign multiple condition IDs to the same memory arm."
        )
    first = plans[0]
    expected = {
        "experiment_id": first.experiment_id,
        "trial_id": first.trial_id,
        "task_definition_hash": first.task_definition_hash,
        "task_instance_hash": first.task_instance_hash,
        "sequence_id": first.task_instance.sequence_id,
        "sequence_position": first.task_instance.sequence_position,
    }
    for plan in plans[1:]:
        actual = {
            "experiment_id": plan.experiment_id,
            "trial_id": plan.trial_id,
            "task_definition_hash": plan.task_definition_hash,
            "task_instance_hash": plan.task_instance_hash,
            "sequence_id": plan.task_instance.sequence_id,
            "sequence_position": plan.task_instance.sequence_position,
        }
        for name, expected_value in expected.items():
            if actual[name] != expected_value:
                raise ProtocolValidationError(
                    f"Matched plans must share the same {name}."
                )
        fixed_condition_fields = (
            "agent_ids",
            "model_ids",
            "persona_hashes",
            "prompt_template_version",
            "prompt_template_hash",
            "generation_settings",
            "context_rules",
            "tools",
            "budget",
        )
        for name in fixed_condition_fields:
            if getattr(plan.condition, name) != getattr(first.condition, name):
                raise ProtocolValidationError(
                    f"Matched plans must share condition.{name}."
                )
