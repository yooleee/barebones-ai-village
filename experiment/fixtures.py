"""Load and validate immutable Phase 3 task fixtures without executing them.

The catalog keeps model-visible task instances separate from evaluator-only
oracles, verifies every referenced file by path and exact bytes, and rejects
scenario overlap across development, calibration, and held-out splits.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Callable, Mapping, TypeVar

from experiment.protocol import (
    ProtocolValidationError,
    SequenceSpec,
    TaskDefinition,
    TaskInstance,
    TaskOracle,
    TaskSplit,
    canonical_json_sha256,
    validate_sequence,
    validate_task_instance,
)
from experiment.schema import RubricDefinition, SchemaValidationError


FIXTURE_INDEX_SCHEMA_NAME = "ai-village-task-fixture-index"
FIXTURE_INDEX_SCHEMA_VERSION = "1.1.0"
SUPPORTED_FIXTURE_INDEX_SCHEMA_VERSIONS = frozenset({"1.0.0", "1.1.0"})
SCENARIO_SOURCE_SCHEMA_NAME = "ai-village-scenario-source"
SCENARIO_SOURCE_SCHEMA_VERSION = "1.0.0"

RecordType = TypeVar("RecordType")


class FixtureValidationError(ValueError):
    """Report an unsafe, malformed, inconsistent, or overlapping fixture catalog."""


class _DuplicateJsonKeyError(ValueError):
    """Identify a duplicate object key before normal JSON parsing discards it."""


def _require_object(value: Any, field_path: str) -> Mapping[str, Any]:
    """Return a JSON object or fail with its catalog location."""
    if not isinstance(value, Mapping):
        raise FixtureValidationError(f"{field_path} must be a JSON object.")
    return value


def _require_exact_keys(
    value: Mapping[str, Any], expected: set[str], field_path: str
) -> None:
    """Reject missing and unknown catalog fields so schema drift is visible."""
    actual = set(value)
    if actual == expected:
        return
    missing = sorted(expected - actual)
    unknown = sorted(actual - expected)
    details = []
    if missing:
        details.append(f"missing {missing}")
    if unknown:
        details.append(f"unknown {unknown}")
    raise FixtureValidationError(f"{field_path} has invalid fields: {', '.join(details)}.")


def _require_string(value: Any, field_path: str) -> str:
    """Return a nonempty string without changing its recorded bytes."""
    if not isinstance(value, str) or not value.strip():
        raise FixtureValidationError(f"{field_path} must be a nonempty string.")
    return value


def _require_sha256(value: Any, field_path: str) -> str:
    """Return one lowercase hexadecimal SHA-256 digest."""
    digest = _require_string(value, field_path)
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        raise FixtureValidationError(
            f"{field_path} must be a lowercase 64-character SHA-256 hash."
        )
    return digest


def _require_list(value: Any, field_path: str) -> list[Any]:
    """Return a JSON list or identify the invalid catalog field."""
    if not isinstance(value, list):
        raise FixtureValidationError(f"{field_path} must be a list.")
    return value


def _freeze_json(value: Any) -> Any:
    """Copy parsed JSON containers into immutable equivalents."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _canonical_json_bytes(value: Any) -> bytes:
    """Encode one JSON value using the fixture catalog byte contract."""
    try:
        rendered = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise FixtureValidationError(f"Value cannot be encoded as canonical JSON: {exc}") from exc
    return (rendered + "\n").encode("utf-8")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build one JSON object while preserving duplicate-key failures."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateJsonKeyError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str) -> None:
    """Reject nonstandard NaN and infinity tokens accepted by Python JSON."""
    raise FixtureValidationError(f"JSON contains non-finite number {value}.")


def _parse_json_bytes(content: bytes, field_path: str) -> Mapping[str, Any]:
    """Parse strict UTF-8 JSON without duplicate keys or non-finite numbers."""
    try:
        text = content.decode("utf-8")
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, _DuplicateJsonKeyError) as exc:
        raise FixtureValidationError(f"{field_path} is not strict UTF-8 JSON: {exc}") from exc
    return _require_object(value, field_path)


def _read_json_file(
    path: Path, field_path: str, *, canonical: bool
) -> tuple[Mapping[str, Any], bytes]:
    """Read one JSON object and optionally require its canonical byte form."""
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise FixtureValidationError(f"Cannot read {field_path}: {exc}") from exc
    value = _parse_json_bytes(content, field_path)
    if canonical and content != _canonical_json_bytes(value):
        raise FixtureValidationError(f"{field_path} must use canonical JSON bytes.")
    return value, content


@dataclass(frozen=True)
class FixtureFileReference:
    """Point to one exact JSON record beneath the fixture repository root."""

    record_id: str
    path: str
    sha256: str

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], field_path: str
    ) -> "FixtureFileReference":
        """Parse one exact file reference from an index entry."""
        values = _require_object(data, field_path)
        _require_exact_keys(values, {"record_id", "path", "sha256"}, field_path)
        return cls(
            record_id=_require_string(values["record_id"], f"{field_path}.record_id"),
            path=_require_string(values["path"], f"{field_path}.path"),
            sha256=_require_sha256(values["sha256"], f"{field_path}.sha256"),
        )


@dataclass(frozen=True)
class ScenarioCatalogEntry:
    """Join one source record to its sequence, visible instances, and oracles."""

    scenario_id: str
    template_provenance_id: str
    normalized_source_hash: str
    source: FixtureFileReference
    sequence: FixtureFileReference
    task_instances: tuple[FixtureFileReference, ...]
    task_oracles: tuple[FixtureFileReference, ...]

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], field_path: str
    ) -> "ScenarioCatalogEntry":
        """Parse one scenario's explicit catalog references."""
        values = _require_object(data, field_path)
        _require_exact_keys(
            values,
            {
                "scenario_id",
                "template_provenance_id",
                "normalized_source_hash",
                "source",
                "sequence",
                "task_instances",
                "task_oracles",
            },
            field_path,
        )
        instance_values = _require_list(
            values["task_instances"], f"{field_path}.task_instances"
        )
        oracle_values = _require_list(
            values["task_oracles"], f"{field_path}.task_oracles"
        )
        return cls(
            scenario_id=_require_string(
                values["scenario_id"], f"{field_path}.scenario_id"
            ),
            template_provenance_id=_require_string(
                values["template_provenance_id"],
                f"{field_path}.template_provenance_id",
            ),
            normalized_source_hash=_require_sha256(
                values["normalized_source_hash"],
                f"{field_path}.normalized_source_hash",
            ),
            source=FixtureFileReference.from_dict(
                values["source"], f"{field_path}.source"
            ),
            sequence=FixtureFileReference.from_dict(
                values["sequence"], f"{field_path}.sequence"
            ),
            task_instances=tuple(
                FixtureFileReference.from_dict(
                    item, f"{field_path}.task_instances[{index}]"
                )
                for index, item in enumerate(instance_values)
            ),
            task_oracles=tuple(
                FixtureFileReference.from_dict(
                    item, f"{field_path}.task_oracles[{index}]"
                )
                for index, item in enumerate(oracle_values)
            ),
        )


@dataclass(frozen=True)
class ScenarioSource:
    """Keep scenario provenance and normalization inputs outside agent context."""

    scenario_id: str
    split: TaskSplit
    template_provenance_id: str
    normalization_basis: Mapping[str, Any]
    source_data: Mapping[str, Any]
    schema_name: str = SCENARIO_SOURCE_SCHEMA_NAME
    schema_version: str = SCENARIO_SOURCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        """Validate source identity and freeze authoring-only JSON data."""
        _require_string(self.scenario_id, "scenario_source.scenario_id")
        if not isinstance(self.split, TaskSplit):
            raise FixtureValidationError("scenario_source.split must be a TaskSplit.")
        _require_string(
            self.template_provenance_id,
            "scenario_source.template_provenance_id",
        )
        if not isinstance(self.normalization_basis, Mapping):
            raise FixtureValidationError(
                "scenario_source.normalization_basis must be a JSON object."
            )
        if not isinstance(self.source_data, Mapping):
            raise FixtureValidationError("scenario_source.source_data must be a JSON object.")
        if self.schema_name != SCENARIO_SOURCE_SCHEMA_NAME:
            raise FixtureValidationError(
                f"scenario_source.schema_name must be '{SCENARIO_SOURCE_SCHEMA_NAME}'."
            )
        if self.schema_version != SCENARIO_SOURCE_SCHEMA_VERSION:
            raise FixtureValidationError(
                f"scenario_source.schema_version must be '{SCENARIO_SOURCE_SCHEMA_VERSION}'."
            )
        object.__setattr__(self, "normalization_basis", _freeze_json(self.normalization_basis))
        object.__setattr__(self, "source_data", _freeze_json(self.source_data))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ScenarioSource":
        """Rebuild one evaluator-side scenario source record."""
        values = _require_object(data, "scenario_source")
        _require_exact_keys(
            values,
            {
                "scenario_id",
                "split",
                "template_provenance_id",
                "normalization_basis",
                "source_data",
                "schema_name",
                "schema_version",
            },
            "scenario_source",
        )
        try:
            split = TaskSplit(values["split"])
        except (TypeError, ValueError) as exc:
            raise FixtureValidationError("scenario_source.split is invalid.") from exc
        return cls(
            scenario_id=values["scenario_id"],
            split=split,
            template_provenance_id=values["template_provenance_id"],
            normalization_basis=values["normalization_basis"],
            source_data=values["source_data"],
            schema_name=values["schema_name"],
            schema_version=values["schema_version"],
        )


@dataclass(frozen=True)
class LoadedFixtureSplit:
    """Expose one fully joined split as immutable read-only record mappings."""

    split: TaskSplit
    schema_version: str
    index_sha256: str
    task_definitions: Mapping[str, TaskDefinition]
    rubrics: Mapping[str, RubricDefinition]
    scenarios: Mapping[str, ScenarioSource]
    sequences: Mapping[str, SequenceSpec]
    task_instances: Mapping[str, TaskInstance]
    task_oracles: Mapping[str, TaskOracle]
    file_hashes: Mapping[str, str]


def _parse_split(value: Any, field_path: str) -> TaskSplit:
    """Parse one controlled split value with a catalog-specific error."""
    try:
        return TaskSplit(value)
    except (TypeError, ValueError) as exc:
        allowed = ", ".join(item.value for item in TaskSplit)
        raise FixtureValidationError(f"{field_path} must be one of: {allowed}.") from exc


def _safe_referenced_path(root: Path, relative_path: str) -> Path:
    """Resolve a canonical POSIX JSON path while preventing root escape."""
    if "\\" in relative_path or relative_path.startswith("./") or "//" in relative_path:
        raise FixtureValidationError(
            f"Fixture path {relative_path!r} must be a safe relative JSON path."
        )
    pure = PurePosixPath(relative_path)
    if (
        pure.is_absolute()
        or not pure.parts
        or any(part in {".", ".."} for part in pure.parts)
        or pure.suffix != ".json"
        or pure.as_posix() != relative_path
    ):
        raise FixtureValidationError(
            f"Fixture path {relative_path!r} must be a safe relative JSON path."
        )
    candidate = root.joinpath(*pure.parts)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise FixtureValidationError(
            f"Referenced fixture file does not exist: {relative_path}."
        ) from exc
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise FixtureValidationError(
            f"Fixture path {relative_path!r} must be a safe relative JSON path."
        ) from exc
    if not resolved.is_file():
        raise FixtureValidationError(f"Referenced fixture path is not a file: {relative_path}.")
    return resolved


def _load_reference(
    root: Path,
    reference: FixtureFileReference,
    used_paths: set[str],
    file_hashes: dict[str, str],
) -> Mapping[str, Any]:
    """Load one unique, contained, canonical file and verify its exact digest."""
    if reference.path in used_paths:
        raise FixtureValidationError(
            f"Fixture index repeats referenced path {reference.path!r}."
        )
    used_paths.add(reference.path)
    path = _safe_referenced_path(root, reference.path)
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise FixtureValidationError(
            f"Cannot read referenced fixture {reference.path!r}: {exc}"
        ) from exc
    digest = hashlib.sha256(content).hexdigest()
    if digest != reference.sha256:
        raise FixtureValidationError(
            f"Referenced fixture {reference.path!r} has SHA-256 {digest}, "
            f"expected {reference.sha256}."
        )
    value = _parse_json_bytes(content, reference.path)
    if content != _canonical_json_bytes(value):
        raise FixtureValidationError(
            f"{reference.path} must use canonical JSON bytes."
        )
    file_hashes[reference.path] = digest
    return value


def _construct_record(
    parser: Callable[[Mapping[str, Any]], RecordType],
    value: Mapping[str, Any],
    reference: FixtureFileReference,
) -> RecordType:
    """Build a typed record while preserving its file location in failures."""
    try:
        return parser(value)
    except (ProtocolValidationError, SchemaValidationError, FixtureValidationError) as exc:
        raise FixtureValidationError(
            f"Invalid fixture record {reference.path!r}: {exc}"
        ) from exc


def _require_reference_identity(
    reference: FixtureFileReference, actual_id: str
) -> None:
    """Require the index identity to match the parsed record identity."""
    if reference.record_id != actual_id:
        raise FixtureValidationError(
            f"Reference {reference.path!r} record_id {reference.record_id!r} "
            f"does not match record identity {actual_id!r}."
        )


def _empty_loaded_split(
    split: TaskSplit, schema_version: str, index_content: bytes
) -> LoadedFixtureSplit:
    """Represent a compatible legacy empty split without inventing records."""
    empty: Mapping[str, Any] = MappingProxyType({})
    return LoadedFixtureSplit(
        split=split,
        schema_version=schema_version,
        index_sha256=hashlib.sha256(index_content).hexdigest(),
        task_definitions=empty,
        rubrics=empty,
        scenarios=empty,
        sequences=empty,
        task_instances=empty,
        task_oracles=empty,
        file_hashes=empty,
    )


def _load_index(root: Path, split: TaskSplit) -> tuple[Mapping[str, Any], bytes]:
    """Load a split index and apply version-specific byte requirements."""
    index_path = root / split.value / "index.json"
    value, content = _read_json_file(index_path, f"{split.value}/index.json", canonical=False)
    schema_version = value.get("schema_version")
    if schema_version not in SUPPORTED_FIXTURE_INDEX_SCHEMA_VERSIONS:
        supported = ", ".join(sorted(SUPPORTED_FIXTURE_INDEX_SCHEMA_VERSIONS))
        raise FixtureValidationError(
            f"index.schema_version must be one of: {supported}."
        )
    if schema_version == FIXTURE_INDEX_SCHEMA_VERSION and content != _canonical_json_bytes(value):
        raise FixtureValidationError(
            f"{split.value}/index.json must use canonical JSON bytes."
        )
    return value, content


def load_fixture_split(
    root: str | Path, split: TaskSplit | str
) -> LoadedFixtureSplit:
    """Load and fully validate one Phase 3 task-fixture split.

    Args:
        root: Fixture repository containing one directory per controlled split.
        split: Split to load without exposing its oracle records to runtime code.

    Returns:
        Immutable mappings of joined definitions, scenarios, instances, and oracles.

    Why:
        Resolving exact files and all joins before a run makes fixture drift,
        leakage, and malformed provenance deterministic preflight failures.
    """
    requested_split = split if isinstance(split, TaskSplit) else _parse_split(split, "split")
    fixture_root = Path(root)
    index, index_content = _load_index(fixture_root, requested_split)
    if index.get("schema_name") != FIXTURE_INDEX_SCHEMA_NAME:
        raise FixtureValidationError(
            f"index.schema_name must be '{FIXTURE_INDEX_SCHEMA_NAME}'."
        )
    index_split = _parse_split(index.get("split"), "index.split")
    if index_split is not requested_split:
        raise FixtureValidationError("index.split does not match the requested split.")
    schema_version = index["schema_version"]
    if schema_version == "1.0.0":
        _require_exact_keys(
            index,
            {"schema_name", "schema_version", "split", "task_definition_ids", "sequence_ids"},
            "index",
        )
        task_definition_ids = _require_list(
            index["task_definition_ids"], "index.task_definition_ids"
        )
        sequence_ids = _require_list(index["sequence_ids"], "index.sequence_ids")
        if task_definition_ids or sequence_ids:
            raise FixtureValidationError(
                "Fixture index version 1.0.0 supports compatibility with empty indexes only."
            )
        return _empty_loaded_split(requested_split, schema_version, index_content)

    _require_exact_keys(
        index,
        {"schema_name", "schema_version", "split", "task_definitions", "rubrics", "scenarios"},
        "index",
    )
    definition_refs = tuple(
        FixtureFileReference.from_dict(item, f"index.task_definitions[{position}]")
        for position, item in enumerate(
            _require_list(index["task_definitions"], "index.task_definitions")
        )
    )
    rubric_refs = tuple(
        FixtureFileReference.from_dict(item, f"index.rubrics[{position}]")
        for position, item in enumerate(_require_list(index["rubrics"], "index.rubrics"))
    )
    scenario_entries = tuple(
        ScenarioCatalogEntry.from_dict(item, f"index.scenarios[{position}]")
        for position, item in enumerate(_require_list(index["scenarios"], "index.scenarios"))
    )

    used_paths: set[str] = set()
    file_hashes: dict[str, str] = {}
    definitions: dict[str, TaskDefinition] = {}
    for reference in definition_refs:
        value = _load_reference(fixture_root, reference, used_paths, file_hashes)
        record = _construct_record(TaskDefinition.from_dict, value, reference)
        _require_reference_identity(reference, record.task_definition_id)
        if record.task_definition_id in definitions:
            raise FixtureValidationError(
                f"Duplicate task definition ID {record.task_definition_id!r}."
            )
        definitions[record.task_definition_id] = record

    rubrics: dict[str, RubricDefinition] = {}
    for reference in rubric_refs:
        value = _load_reference(fixture_root, reference, used_paths, file_hashes)
        record = _construct_record(RubricDefinition.from_dict, value, reference)
        _require_reference_identity(reference, record.rubric_id)
        if record.rubric_id in rubrics:
            raise FixtureValidationError(f"Duplicate rubric ID {record.rubric_id!r}.")
        rubrics[record.rubric_id] = record

    for definition in definitions.values():
        if definition.rubric_id is None:
            continue
        rubric = rubrics.get(definition.rubric_id)
        if rubric is None or rubric.version != definition.rubric_version:
            raise FixtureValidationError(
                f"Task definition {definition.task_definition_id!r} has no exact rubric match."
            )

    scenarios: dict[str, ScenarioSource] = {}
    sequences: dict[str, SequenceSpec] = {}
    instances: dict[str, TaskInstance] = {}
    oracles: dict[str, TaskOracle] = {}
    for entry in scenario_entries:
        if entry.scenario_id in scenarios:
            raise FixtureValidationError(f"Duplicate scenario ID {entry.scenario_id!r}.")
        source_value = _load_reference(fixture_root, entry.source, used_paths, file_hashes)
        source = _construct_record(ScenarioSource.from_dict, source_value, entry.source)
        _require_reference_identity(entry.source, source.scenario_id)
        if source.scenario_id != entry.scenario_id:
            raise FixtureValidationError(
                "Scenario source scenario_id does not match its index entry."
            )
        if source.split is not requested_split:
            raise FixtureValidationError("Scenario source split does not match its index.")
        if source.template_provenance_id != entry.template_provenance_id:
            raise FixtureValidationError(
                "Scenario source template_provenance_id does not match its index entry."
            )
        normalized_hash = canonical_json_sha256(source.normalization_basis)
        if normalized_hash != entry.normalized_source_hash:
            raise FixtureValidationError(
                "Scenario normalized_source_hash does not match normalization_basis."
            )

        sequence_value = _load_reference(fixture_root, entry.sequence, used_paths, file_hashes)
        sequence = _construct_record(SequenceSpec.from_dict, sequence_value, entry.sequence)
        _require_reference_identity(entry.sequence, sequence.sequence_id)
        if sequence.sequence_id in sequences:
            raise FixtureValidationError(f"Duplicate sequence ID {sequence.sequence_id!r}.")
        if sequence.scenario_id != entry.scenario_id or sequence.split is not requested_split:
            raise FixtureValidationError(
                "Sequence scenario_id or split does not match its index entry."
            )

        scenario_instances: list[TaskInstance] = []
        for reference in entry.task_instances:
            value = _load_reference(fixture_root, reference, used_paths, file_hashes)
            instance = _construct_record(TaskInstance.from_dict, value, reference)
            _require_reference_identity(reference, instance.task_instance_id)
            if instance.task_instance_id in instances:
                raise FixtureValidationError(
                    f"Duplicate task instance ID {instance.task_instance_id!r}."
                )
            if instance.scenario_id != entry.scenario_id or instance.split is not requested_split:
                raise FixtureValidationError(
                    "Task instance scenario_id or split does not match its index entry."
                )
            if instance.source_fixture_hash != entry.source.sha256:
                raise FixtureValidationError(
                    "Task instance source_fixture_hash does not match exact scenario source bytes."
                )
            instances[instance.task_instance_id] = instance
            scenario_instances.append(instance)

        scenario_oracles: dict[str, TaskOracle] = {}
        for reference in entry.task_oracles:
            value = _load_reference(fixture_root, reference, used_paths, file_hashes)
            oracle = _construct_record(TaskOracle.from_dict, value, reference)
            _require_reference_identity(reference, oracle.task_instance_id)
            if oracle.task_instance_id in oracles:
                raise FixtureValidationError(
                    f"Duplicate task oracle ID {oracle.task_instance_id!r}."
                )
            if oracle.scenario_id != entry.scenario_id or oracle.split is not requested_split:
                raise FixtureValidationError(
                    "Task oracle scenario_id or split does not match its index entry."
                )
            if oracle.source_fixture_hash != entry.source.sha256:
                raise FixtureValidationError(
                    "Task oracle source_fixture_hash does not match exact scenario source bytes."
                )
            oracles[oracle.task_instance_id] = oracle
            scenario_oracles[oracle.task_instance_id] = oracle

        instance_ids = [item.task_instance_id for item in scenario_instances]
        if instance_ids != list(sequence.task_instance_ids):
            raise FixtureValidationError(
                "Scenario task_instances must match sequence.task_instance_ids in exact order."
            )
        if set(scenario_oracles) != set(instance_ids):
            raise FixtureValidationError(
                "Scenario task_oracles must cover exactly its model-visible task instances."
            )
        try:
            validate_sequence(sequence, scenario_instances)
            for instance in scenario_instances:
                definition = definitions.get(instance.task_definition_id)
                if definition is None:
                    raise FixtureValidationError(
                        f"Task instance {instance.task_instance_id!r} has no indexed definition."
                    )
                validate_task_instance(
                    definition,
                    instance,
                    scenario_oracles[instance.task_instance_id],
                )
        except ProtocolValidationError as exc:
            raise FixtureValidationError(
                f"Scenario {entry.scenario_id!r} has invalid record joins: {exc}"
            ) from exc

        scenarios[entry.scenario_id] = source
        sequences[sequence.sequence_id] = sequence

    return LoadedFixtureSplit(
        split=requested_split,
        schema_version=schema_version,
        index_sha256=hashlib.sha256(index_content).hexdigest(),
        task_definitions=MappingProxyType(definitions),
        rubrics=MappingProxyType(rubrics),
        scenarios=MappingProxyType(scenarios),
        sequences=MappingProxyType(sequences),
        task_instances=MappingProxyType(instances),
        task_oracles=MappingProxyType(oracles),
        file_hashes=MappingProxyType(file_hashes),
    )


def validate_fixture_repository(
    root: str | Path,
) -> Mapping[TaskSplit, LoadedFixtureSplit]:
    """Validate all Phase 3 splits and reject cross-split scenario overlap.

    Args:
        root: Fixture repository containing all controlled split directories.

    Returns:
        An immutable mapping from split identity to each validated catalog.

    Why:
        Scenario identity, provenance, and normalized inputs must not cross the
        development, calibration, and held-out boundaries used for evaluation.
    """
    loaded = {split: load_fixture_split(root, split) for split in TaskSplit}
    seen: dict[str, dict[str, tuple[TaskSplit, str]]] = {
        "scenario ID": {},
        "template provenance": {},
        "normalized source hash": {},
    }
    for split, catalog in loaded.items():
        for scenario_id, source in catalog.scenarios.items():
            identities = {
                "scenario ID": scenario_id,
                "template provenance": source.template_provenance_id,
                "normalized source hash": canonical_json_sha256(
                    source.normalization_basis
                ),
            }
            for label, value in identities.items():
                previous = seen[label].get(value)
                if previous is not None:
                    previous_split, previous_scenario = previous
                    raise FixtureValidationError(
                        f"Cross-split duplicate {label} {value!r}: "
                        f"{previous_split.value}/{previous_scenario} and "
                        f"{split.value}/{scenario_id}."
                    )
                seen[label][value] = (split, scenario_id)
    return MappingProxyType(loaded)
