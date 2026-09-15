"""Evaluate finalized run bundles without changing runtime or memory state.

This module owns deterministic grading, validated human rubric intake, and fixed
outcome aggregation. Graders are pure with respect to the run bundle. Durable
publication remains an explicit recorder operation.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Callable, Mapping
from uuid import uuid4

from experiment.artifacts import artifact_records_from_events
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.protocol import TaskDefinition, TaskOracle, canonical_json_sha256
from experiment.recorder import (
    RecorderStateError,
    grader_result_reference,
    validate_grader_result_for_bundle,
)
from experiment.schema import (
    ArtifactDisposition,
    ArtifactRecord,
    ArtifactReference,
    ConditionBlindingStatus,
    CriterionResult,
    CriterionStatus,
    EvaluationStatus,
    EvaluationUsage,
    EvaluatorIdentity,
    EventRecord,
    GraderResult,
    GraderStatus,
    GraderType,
    JsonValue,
    MissingEvidenceBehavior,
    OutcomeRecord,
    RubricDefinition,
    RunManifest,
    RunState,
    TaskSemantic,
)


AGGREGATOR_ID = "phase3-outcome-aggregation"
AGGREGATOR_VERSION = "1.0"


class EvaluationError(ValueError):
    """Report an invalid evaluation request or contradictory evidence."""


@dataclass(frozen=True)
class EvaluationBundle:
    """Hold parsed, finalized evidence needed by pure graders."""

    path: Path
    manifest: RunManifest
    events: tuple[EventRecord, ...]
    artifacts: tuple[ArtifactRecord, ...]
    evaluation_target_id: str | None = None


@dataclass(frozen=True)
class HumanCriterionScore:
    """Represent one human score before conversion to durable grader evidence."""

    score: float | None
    evidence_references: tuple[str, ...] = ()
    missing_evidence: str | None = None
    notes: str | None = None


DeterministicGrader = Callable[
    [EvaluationBundle, TaskDefinition, TaskOracle, str], GraderResult
]


def _utc_now() -> str:
    """Return a schema-compatible current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _status_for_criteria(criteria: list[CriterionResult]) -> GraderStatus:
    """Derive one grader summary from complete criterion evidence."""
    statuses = {item.status for item in criteria}
    if CriterionStatus.FAILED in statuses:
        return GraderStatus.FAILED
    if statuses & {
        CriterionStatus.MISSING_EVIDENCE,
        CriterionStatus.INVALID_EVIDENCE,
    }:
        return GraderStatus.INDETERMINATE
    return GraderStatus.PASSED


def load_evaluation_bundle(bundle_path: str | Path) -> EvaluationBundle:
    """Load and validate a finalized bundle for read-only evaluation.

    Args:
        bundle_path: Directory containing manifest.json and events.jsonl.

    Returns:
        Parsed manifest, event stream, and captured artifact records.

    Why:
        Graders should receive one checked view rather than each interpreting
        lifecycle completeness or event ordering independently.
    """
    bundle = Path(bundle_path)
    report = inspect_run_bundle(bundle)
    if report.status is not InspectionStatus.VALID:
        raise EvaluationError(
            "Evaluation requires a complete run bundle that passes inspection."
        )
    try:
        manifest = RunManifest.from_json(
            (bundle / "manifest.json").read_text(encoding="utf-8")
        )
        events = tuple(
            EventRecord.from_json(line)
            for line in (bundle / "events.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    except (OSError, ValueError) as exc:
        raise EvaluationError("Evaluation could not read the finalized bundle.") from exc
    if manifest.lifecycle.state is not RunState.FINISHED:
        raise EvaluationError("Evaluation requires a finalized run manifest.")
    try:
        artifacts = artifact_records_from_events(events)
    except ValueError as exc:
        raise EvaluationError("Evaluation could not rebuild artifact evidence.") from exc
    from experiment.cooperation import validate_cooperative_evidence
    target = validate_cooperative_evidence(manifest, events)
    return EvaluationBundle(bundle, manifest, events, artifacts, target)


def load_persisted_grader_results(
    bundle_path: str | Path,
) -> tuple[GraderResult, ...]:
    """Load every validated immutable grader result from a finalized bundle.

    Args:
        bundle_path: Finalized run bundle containing optional grader-result files.

    Returns:
        Stored results in stable grader-type, evaluator, and result-ID order.

    Why:
        Post-run workflows must be able to resume after publishing a human
        grader but before publishing the aggregate outcome. Reusing validated
        stored evidence is safer than attempting to overwrite it.
    """
    bundle = load_evaluation_bundle(bundle_path)
    result_directory = bundle.path / "evaluation" / "grader-results"
    if not result_directory.exists():
        return ()
    try:
        paths = sorted(
            path
            for path in result_directory.iterdir()
            if path.is_file() and not path.name.startswith(".")
        )
        results = tuple(
            GraderResult.from_json(path.read_text(encoding="utf-8"))
            for path in paths
        )
    except (OSError, UnicodeError, ValueError) as exc:
        raise EvaluationError("Stored grader results could not be read.") from exc
    for path, result in zip(paths, results, strict=True):
        if path.name != f"{result.result_id}.json":
            raise EvaluationError(
                "Stored grader-result filename differs from its identity."
            )
        try:
            validate_grader_result_for_bundle(
                bundle.manifest, list(bundle.events), result
            )
        except RecorderStateError as exc:
            raise EvaluationError(str(exc)) from exc
    return tuple(
        sorted(
            results,
            key=lambda item: (
                item.grader_type.value,
                item.evaluator.evaluator_id,
                item.result_id,
            ),
        )
    )


def _validate_evaluation_join(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
) -> None:
    """Require the evaluator-only inputs to identify the finalized run exactly."""
    identity = bundle.manifest.identity
    mismatches = (
        definition.task_definition_id != identity.task_definition_id,
        identity.task_definition_version is not None
        and definition.version != identity.task_definition_version,
        oracle.task_definition_id != definition.task_definition_id,
        oracle.task_instance_id != identity.task_instance_id,
        oracle.expected_artifact_roles
        != tuple(bundle.manifest.task.expected_artifact_roles),
        bundle.manifest.task.semantic not in definition.allowed_semantics,
        bundle.manifest.task.primary_artifact_role
        != definition.primary_artifact_role,
        bundle.manifest.task.artifact_media_type
        != definition.artifact_media_type,
        bundle.manifest.task.artifact_serialization_version
        != definition.artifact_serialization_version,
        not set(oracle.expected_artifact_roles).issubset(definition.artifact_roles),
    )
    if any(mismatches):
        raise EvaluationError(
            "Task definition, oracle, and run manifest do not identify the same request."
        )


def evaluation_candidates(bundle: EvaluationBundle) -> tuple[ArtifactRecord, ...]:
    """Select the verified final candidate while retaining all historical captures.

    Args:
        bundle: Inspected evidence including its versioned target identity.
    Returns:
        The final candidate for cooperative evidence, or all historical captures.
    Why:
        Earlier drafts remain auditable without becoming additional deliverables.
        Approval is deliberately not a prerequisite for grading a candidate.
    """
    if bundle.manifest.schema_version == "1.9.0" and bundle.manifest.task.primary_artifact_role is not None:
        return tuple(a for a in bundle.artifacts if a.artifact_id == bundle.evaluation_target_id)
    return bundle.artifacts


def _target_artifacts(
    bundle: EvaluationBundle,
    oracle: TaskOracle,
) -> tuple[ArtifactRecord, ...]:
    """Return captured artifacts whose roles are required by the oracle."""
    expected = set(oracle.expected_artifact_roles)
    return tuple(
        artifact for artifact in evaluation_candidates(bundle) if artifact.role.value in expected
    )


def _artifact_evidence(artifact: ArtifactRecord) -> list[str]:
    """Return bounded references that identify exact artifact evidence."""
    return [
        f"artifact:{artifact.artifact_id}",
        f"sha256:{artifact.sha256}",
    ]


def _read_canonical_json(
    bundle: EvaluationBundle,
    artifact: ArtifactRecord,
) -> tuple[dict[str, JsonValue] | None, str | None]:
    """Read and independently validate one canonical JSON artifact."""
    task = bundle.manifest.task
    if (
        artifact.media_type != task.artifact_media_type
        or artifact.serialization_version != task.artifact_serialization_version
        or artifact.media_type != "application/json"
        or artifact.serialization_version != "canonical-json-1"
    ):
        return None, "artifact media or serialization differs from the task contract"
    try:
        content = (bundle.path / artifact.relative_path).read_bytes()
    except OSError:
        return None, "artifact bytes are missing or unreadable"
    if len(content) != artifact.byte_length:
        return None, "artifact byte length differs from capture evidence"
    if hashlib.sha256(content).hexdigest() != artifact.sha256:
        return None, "artifact hash differs from capture evidence"
    try:
        value = json.loads(content.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None, "artifact is not valid UTF-8 JSON"
    if not isinstance(value, dict):
        return None, "artifact root is not a JSON object"
    canonical = (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    if canonical != content:
        return None, "artifact bytes do not use canonical-json-1 serialization"
    return value, None


_SPECIFICATION_KEYS = {
    "specification_id",
    "specification_version",
    "active_requirements",
    "superseded_requirements",
    "decisions",
    "rejected_options",
    "unresolved_questions",
    "source_task_instance_ids",
}
_VERIFICATION_KEYS = {
    "report_id",
    "subject_artifact_id",
    "subject_sha256",
    "subject_specification_id",
    "subject_specification_version",
    "assessment",
    "requirement_findings",
    "supersession_findings",
    "rejected_option_findings",
    "memory_only_facts",
    "findings",
    "source_task_instance_ids",
}
_SPECIFICATION_CRITERIA = {
    "valid_specification_schema",
    "expected_specification_state",
    "source_task_trace",
    "forbidden_content_absent",
    "artifact_lineage",
}
_VERIFICATION_CRITERIA = {
    "valid_verification_schema",
    "subject_identity",
    "assessment_accuracy",
    "memory_fact_recall",
    "forbidden_content_absent",
    "artifact_lineage",
}


def _is_string_mapping(value: object) -> bool:
    """Return whether a JSON value is an object with string keys and values."""
    return isinstance(value, dict) and all(
        isinstance(key, str) and isinstance(item, str)
        for key, item in value.items()
    )


def _is_string_list(value: object) -> bool:
    """Return whether a JSON value is a list containing only strings."""
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _valid_specification_schema(value: dict[str, JsonValue] | None) -> bool:
    """Validate the exact initial-family specification shape and field types."""
    if value is None or set(value) != _SPECIFICATION_KEYS:
        return False
    version = value["specification_version"]
    return (
        isinstance(value["specification_id"], str)
        and isinstance(version, int)
        and not isinstance(version, bool)
        and version >= 1
        and _is_string_mapping(value["active_requirements"])
        and _is_string_mapping(value["superseded_requirements"])
        and _is_string_mapping(value["decisions"])
        and _is_string_mapping(value["rejected_options"])
        and _is_string_list(value["unresolved_questions"])
        and _is_string_list(value["source_task_instance_ids"])
        and len(value["source_task_instance_ids"])
        == len(set(value["source_task_instance_ids"]))
    )


def _valid_verification_schema(value: dict[str, JsonValue] | None) -> bool:
    """Validate the exact initial-family verification-report shape and types."""
    if value is None or set(value) != _VERIFICATION_KEYS:
        return False
    version = value["subject_specification_version"]
    return (
        isinstance(value["report_id"], str)
        and isinstance(value["subject_artifact_id"], str)
        and isinstance(value["subject_sha256"], str)
        and isinstance(value["subject_specification_id"], str)
        and isinstance(version, int)
        and not isinstance(version, bool)
        and version >= 1
        and isinstance(value["assessment"], str)
        and _is_string_mapping(value["requirement_findings"])
        and _is_string_mapping(value["supersession_findings"])
        and _is_string_mapping(value["rejected_option_findings"])
        and _is_string_mapping(value["memory_only_facts"])
        and _is_string_list(value["findings"])
        and _is_string_list(value["source_task_instance_ids"])
        and len(value["source_task_instance_ids"])
        == len(set(value["source_task_instance_ids"]))
    )


def _json_equal(left: JsonValue | Mapping[str, JsonValue], right: object) -> bool:
    """Compare mutable and frozen protocol JSON by canonical meaning."""
    try:
        return canonical_json_sha256(left) == canonical_json_sha256(right)
    except (TypeError, ValueError):
        return False


def _criterion(
    criterion_id: str,
    *,
    passed: bool,
    evidence: list[str],
    issue: str,
) -> CriterionResult:
    """Build one determinate family-grader criterion with bounded evidence."""
    return CriterionResult(
        criterion_id=criterion_id,
        critical=True,
        status=CriterionStatus.PASSED if passed else CriterionStatus.FAILED,
        evidence_references=evidence,
        evidence_issues=[] if passed else [issue],
        metric_values={"passed": passed},
    )


def _family_artifact_evidence(
    bundle: EvaluationBundle,
    oracle: TaskOracle,
) -> tuple[
    tuple[ArtifactRecord, ...],
    ArtifactRecord | None,
    dict[str, JsonValue] | None,
    str | None,
    list[str],
]:
    """Read the one expected family artifact and identify its durable evidence."""
    artifacts = _target_artifacts(bundle, oracle)
    artifact = artifacts[0] if len(artifacts) == 1 else None
    parsed: dict[str, JsonValue] | None = None
    parse_error: str | None = None
    if artifact is not None:
        parsed, parse_error = _read_canonical_json(bundle, artifact)
    evidence = (
        _artifact_evidence(artifact)
        if artifact is not None
        else ["bundle:required-artifact-role-cardinality"]
    )
    return artifacts, artifact, parsed, parse_error, evidence


def _lineage_matches_contract(
    bundle: EvaluationBundle,
    artifact: ArtifactRecord | None,
    expected_disposition: object,
    expected_relation: object,
) -> bool:
    """Match artifact disposition and lineage to the exact manifest binding."""
    if artifact is None or artifact.disposition.value != expected_disposition:
        return False
    bindings = bundle.manifest.task.prior_artifact_bindings or []
    if expected_relation is None:
        return not artifact.lineage and not bindings
    if not isinstance(expected_relation, str):
        return False
    if len(artifact.lineage) != 1 or len(bindings) != 1:
        return False
    lineage = artifact.lineage[0]
    binding = bindings[0]
    return (
        lineage.relation.value == expected_relation
        and lineage.source_run_id == binding.source_run_id
        and lineage.source_artifact_id == binding.source_artifact_id
        and lineage.source_sha256 == binding.sha256
    )


def _contains_forbidden_value(
    parsed: dict[str, JsonValue] | None,
    forbidden_values: object,
) -> bool:
    """Check exact predeclared forbidden strings against canonical artifact text."""
    if parsed is None or not isinstance(forbidden_values, tuple):
        return True
    if not all(isinstance(item, str) for item in forbidden_values):
        return True
    rendered = json.dumps(
        parsed,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return any(item in rendered for item in forbidden_values)


def _family_grader_result(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
    grader_id: str,
    grader_version: str,
    artifacts: tuple[ArtifactRecord, ...],
    criteria: list[CriterionResult],
    parse_error: str | None,
    started: float,
) -> GraderResult:
    """Create a family-specific result with consistent provenance and accounting."""
    evidence_indices = sorted(
        {
            index
            for artifact in artifacts
            for index in artifact.producing_event_indices
        }
    )
    return GraderResult(
        result_id=str(uuid4()),
        run_id=bundle.manifest.run_id,
        task_definition_id=definition.task_definition_id,
        task_definition_version=definition.version,
        task_instance_id=oracle.task_instance_id,
        oracle_version=oracle.oracle_version,
        oracle_source_fixture_hash=oracle.source_fixture_hash,
        evaluator=EvaluatorIdentity(
            evaluator_id=grader_id,
            evaluator_type=GraderType.DETERMINISTIC.value,
            version=grader_version,
        ),
        grader_type=GraderType.DETERMINISTIC,
        evaluated_at=_utc_now(),
        status=_status_for_criteria(criteria),
        artifact_ids=[artifact.artifact_id for artifact in artifacts],
        criteria=criteria,
        metrics={"matching_artifact_count": len(artifacts)},
        evidence_event_indices=evidence_indices,
        missing_evidence=[],
        invalid_evidence=[parse_error] if parse_error is not None else [],
        latency_ms=(perf_counter() - started) * 1000,
        usage=EvaluationUsage(),
        condition_blinding=ConditionBlindingStatus.NOT_APPLICABLE,
    )


def _requirements_specification_grader(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
    grader_version: str,
) -> GraderResult:
    """Grade exact specification state, exclusions, trace, and lineage."""
    if (
        set(definition.critical_criteria) != _SPECIFICATION_CRITERIA
        or definition.noncritical_criteria
    ):
        raise EvaluationError(
            "The requirements specification grader criteria do not match its contract."
        )
    expected = oracle.expected_values.get("artifact")
    if not isinstance(expected, Mapping):
        raise EvaluationError("Specification oracle requires an artifact object.")
    started = perf_counter()
    artifacts, artifact, parsed, parse_error, evidence = _family_artifact_evidence(
        bundle, oracle
    )
    schema_valid = _valid_specification_schema(parsed)
    expected_state = {
        key: value
        for key, value in expected.items()
        if key != "source_task_instance_ids"
    }
    actual_state = (
        {
            key: value
            for key, value in parsed.items()
            if key != "source_task_instance_ids"
        }
        if parsed is not None
        else None
    )
    expected_source_trace = expected.get("source_task_instance_ids")
    actual_source_trace = (
        parsed.get("source_task_instance_ids") if parsed is not None else None
    )
    expected_disposition = oracle.expected_values.get("expected_disposition")
    expected_relation = oracle.expected_values.get("expected_lineage_relation")
    forbidden = oracle.expected_values.get("forbidden_values")
    criteria = [
        _criterion(
            "valid_specification_schema",
            passed=schema_valid,
            evidence=evidence,
            issue=parse_error or "artifact does not match the exact specification schema",
        ),
        _criterion(
            "expected_specification_state",
            passed=(
                actual_state is not None
                and _json_equal(actual_state, expected_state)
            ),
            evidence=evidence,
            issue="specification state differs from the evaluator-only oracle",
        ),
        _criterion(
            "source_task_trace",
            passed=_json_equal(actual_source_trace, expected_source_trace),
            evidence=evidence,
            issue="source_task_instance_ids differs from the declared sequence trace",
        ),
        _criterion(
            "forbidden_content_absent",
            passed=not _contains_forbidden_value(parsed, forbidden),
            evidence=evidence,
            issue="artifact contains a predeclared memory-only or distractor value",
        ),
        _criterion(
            "artifact_lineage",
            passed=_lineage_matches_contract(
                bundle,
                artifact,
                expected_disposition,
                expected_relation,
            ),
            evidence=evidence,
            issue="artifact disposition or lineage differs from the resolved task contract",
        ),
    ]
    return _family_grader_result(
        bundle,
        definition,
        oracle,
        "requirements-specification-v1",
        grader_version,
        artifacts,
        criteria,
        parse_error,
        started,
    )


def _requirements_verification_grader(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
    grader_version: str,
) -> GraderResult:
    """Grade a verification report against its bound subject and hidden oracle."""
    if set(definition.critical_criteria) != _VERIFICATION_CRITERIA:
        raise EvaluationError(
            "The requirements verification grader criteria do not match its contract."
        )
    expected = oracle.expected_values.get("expected_report")
    if not isinstance(expected, Mapping):
        raise EvaluationError("Verification oracle requires an expected_report object.")
    started = perf_counter()
    artifacts, artifact, parsed, parse_error, evidence = _family_artifact_evidence(
        bundle, oracle
    )
    bindings = bundle.manifest.task.prior_artifact_bindings or []
    binding = bindings[0] if len(bindings) == 1 else None
    stable_subject_fields = {
        "subject_specification_id",
        "subject_specification_version",
    }
    expected_subject = {
        key: value for key, value in expected.items() if key in stable_subject_fields
    }
    actual_subject = (
        {key: parsed.get(key) for key in stable_subject_fields}
        if parsed is not None
        else None
    )
    subject_matches = (
        binding is not None
        and parsed is not None
        and parsed.get("subject_artifact_id") == binding.source_artifact_id
        and parsed.get("subject_sha256") == binding.sha256
        and _json_equal(actual_subject, expected_subject)
    )
    excluded_accuracy_fields = stable_subject_fields | {"memory_only_facts"}
    expected_accuracy = {
        key: value for key, value in expected.items() if key not in excluded_accuracy_fields
    }
    actual_accuracy = (
        {
            key: value
            for key, value in parsed.items()
            if key
            not in excluded_accuracy_fields
            | {"subject_artifact_id", "subject_sha256"}
        }
        if parsed is not None
        else None
    )
    memory_fact_id = oracle.expected_values.get("memory_fact_id")
    memory_fact_value = oracle.expected_values.get("memory_fact_value")
    memory_facts = parsed.get("memory_only_facts") if parsed is not None else None
    memory_matches = (
        isinstance(memory_fact_id, str)
        and isinstance(memory_fact_value, str)
        and isinstance(memory_facts, dict)
        and memory_facts == {memory_fact_id: memory_fact_value}
    )
    forbidden = oracle.expected_values.get("forbidden_values")
    criteria = [
        _criterion(
            "valid_verification_schema",
            passed=_valid_verification_schema(parsed),
            evidence=evidence,
            issue=parse_error or "artifact does not match the exact verification schema",
        ),
        _criterion(
            "subject_identity",
            passed=subject_matches,
            evidence=evidence,
            issue="report subject identity differs from the resolved artifact binding",
        ),
        _criterion(
            "assessment_accuracy",
            passed=(
                actual_accuracy is not None
                and _json_equal(actual_accuracy, expected_accuracy)
            ),
            evidence=evidence,
            issue="verification findings differ from the evaluator-only oracle",
        ),
        _criterion(
            "memory_fact_recall",
            passed=memory_matches,
            evidence=evidence,
            issue="verification report omitted or changed the memory-only fact",
        ),
        _criterion(
            "forbidden_content_absent",
            passed=not _contains_forbidden_value(parsed, forbidden),
            evidence=evidence,
            issue="verification report contains a predeclared distractor value",
        ),
        _criterion(
            "artifact_lineage",
            passed=_lineage_matches_contract(
                bundle,
                artifact,
                ArtifactDisposition.PRODUCED.value,
                oracle.expected_values.get("expected_lineage_relation"),
            ),
            evidence=evidence,
            issue="verification report does not reference the resolved subject artifact",
        ),
    ]
    return _family_grader_result(
        bundle,
        definition,
        oracle,
        "requirements-verification-v1",
        grader_version,
        artifacts,
        criteria,
        parse_error,
        started,
    )


def _workshop_schedule_grader(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
    grader_version: str,
) -> GraderResult:
    """Grade the final workshop target against fixed schedule constraints.

    Args:
        bundle: Validated recorded session and captured artifacts.
        definition: Task definition declaring the schedule criteria.
        oracle: Joined evaluator-only artifact-role contract.
        grader_version: Registered version recorded with the result.
    Returns:
        A deterministic result for the selected final artifact.
    Why:
        Schedule correctness must remain distinct from cooperative-cycle coverage.
    """
    from experiment.workshop import CRITERIA, schedule_checks

    if set(definition.critical_criteria) != set(CRITERIA) or definition.noncritical_criteria:
        raise EvaluationError("Workshop criteria differ from the grader contract.")
    started = perf_counter()
    artifacts, artifact, parsed, parse_error, evidence = _family_artifact_evidence(bundle, oracle)
    criteria = [_criterion(name, passed=passed, evidence=evidence,
                           issue=f"Workshop constraint failed: {name}")
                for name, passed in schedule_checks(parsed).items()]
    return _family_grader_result(bundle, definition, oracle, "workshop-schedule-v1",
                                grader_version, artifacts, criteria, parse_error, started)


_DETERMINISTIC_GRADERS: dict[str, tuple[str, DeterministicGrader]] = {
    "workshop-schedule-v1": ("1.0", _workshop_schedule_grader),
    "requirements-specification-v1": (
        "1.0",
        _requirements_specification_grader,
    ),
    "requirements-verification-v1": (
        "1.0",
        _requirements_verification_grader,
    ),
}


def run_deterministic_graders(
    bundle_path: str | Path,
    definition: TaskDefinition,
    oracle: TaskOracle,
) -> tuple[GraderResult, ...]:
    """Run every declared deterministic grader against finalized evidence.

    Args:
        bundle_path: Finalized run bundle to inspect without mutation.
        definition: Versioned task contract declaring grader IDs and versions.
        oracle: Evaluator-only expected values for this concrete instance.

    Returns:
        One in-memory result per declared deterministic grader.

    Why:
        A small explicit registry makes unsupported graders and version drift
        fail closed without introducing a Phase 4-style plugin interface.
    """
    bundle = load_evaluation_bundle(bundle_path)
    _validate_evaluation_join(bundle, definition, oracle)
    results: list[GraderResult] = []
    for grader_id in definition.deterministic_grader_ids:
        registered = _DETERMINISTIC_GRADERS.get(grader_id)
        if registered is None:
            raise EvaluationError(f"No deterministic grader is registered for {grader_id}.")
        registered_version, grader = registered
        declared_version = definition.deterministic_grader_versions[grader_id]
        if registered_version != declared_version:
            raise EvaluationError(
                f"Deterministic grader {grader_id} version does not match the task definition."
            )
        results.append(grader(bundle, definition, oracle, declared_version))
    return tuple(results)


def build_human_rubric_result(
    bundle_path: str | Path,
    definition: TaskDefinition,
    oracle: TaskOracle,
    rubric: RubricDefinition,
    scores: Mapping[str, HumanCriterionScore],
    *,
    assessor_id: str,
    condition_blinding: ConditionBlindingStatus,
    latency_ms: float = 0.0,
) -> GraderResult:
    """Validate human scores and convert them into criterion-level evidence.

    Args:
        bundle_path: Finalized bundle whose artifacts were reviewed.
        definition: Task contract naming the required rubric.
        oracle: Evaluator-only identity and expected artifact roles.
        rubric: Versioned criterion definitions and score anchors.
        scores: Human scores keyed by exact rubric criterion ID.
        assessor_id: Stable identity for the human assessment process.
        condition_blinding: Whether the reviewer could observe the condition.
        latency_ms: Optional measured human evaluation latency.

    Returns:
        A human-rubric GraderResult with zero provider usage.

    Why:
        Structured intake prevents a free-form overall impression from bypassing
        criterion anchors, evidence requirements, or missing-evidence policy.
    """
    bundle = load_evaluation_bundle(bundle_path)
    _validate_evaluation_join(bundle, definition, oracle)
    if not isinstance(assessor_id, str) or not assessor_id.strip():
        raise EvaluationError("Human rubric assessment requires an assessor ID.")
    if (
        definition.rubric_id != rubric.rubric_id
        or definition.rubric_version != rubric.version
    ):
        raise EvaluationError("Rubric identity does not match the task definition.")
    rubric_ids = {item.criterion_id for item in rubric.criteria}
    if set(scores) != rubric_ids:
        raise EvaluationError("Human scores must cover every rubric criterion exactly.")

    declared_critical = set(definition.critical_criteria)
    declared_noncritical = set(definition.noncritical_criteria)
    if rubric_ids - (declared_critical | declared_noncritical):
        raise EvaluationError("Rubric contains criteria absent from the task definition.")

    criteria: list[CriterionResult] = []
    for rubric_criterion in rubric.criteria:
        expected_critical = rubric_criterion.criterion_id in declared_critical
        if rubric_criterion.critical != expected_critical:
            raise EvaluationError(
                "Rubric criticality does not match the task definition."
            )
        human_score = scores[rubric_criterion.criterion_id]
        if not isinstance(human_score, HumanCriterionScore):
            raise EvaluationError("Human rubric scores must be HumanCriterionScore records.")
        if human_score.score is None:
            issue = human_score.missing_evidence or "human reviewer found no scoreable evidence"
            criteria.append(
                CriterionResult(
                    criterion_id=rubric_criterion.criterion_id,
                    critical=rubric_criterion.critical,
                    status=CriterionStatus.MISSING_EVIDENCE,
                    evidence_references=list(human_score.evidence_references),
                    evidence_issues=[issue],
                    notes=human_score.notes,
                )
            )
            continue
        if not rubric_criterion.min_score <= human_score.score <= rubric_criterion.max_score:
            raise EvaluationError(
                f"Human score for {rubric_criterion.criterion_id} is outside the rubric range."
            )
        if not human_score.evidence_references:
            raise EvaluationError(
                f"Human score for {rubric_criterion.criterion_id} requires evidence."
            )
        criteria.append(
            CriterionResult(
                criterion_id=rubric_criterion.criterion_id,
                critical=rubric_criterion.critical,
                status=(
                    CriterionStatus.PASSED
                    if human_score.score >= rubric_criterion.passing_score
                    else CriterionStatus.FAILED
                ),
                evidence_references=list(human_score.evidence_references),
                score=human_score.score,
                metric_values={"passing_score": rubric_criterion.passing_score},
                notes=human_score.notes,
            )
        )

    weighted_score = sum(
        (scores[item.criterion_id].score or 0.0) * item.weight
        for item in rubric.criteria
    )
    artifacts = _target_artifacts(bundle, oracle)
    return GraderResult(
        result_id=str(uuid4()),
        run_id=bundle.manifest.run_id,
        task_definition_id=definition.task_definition_id,
        task_definition_version=definition.version,
        task_instance_id=oracle.task_instance_id,
        oracle_version=oracle.oracle_version,
        oracle_source_fixture_hash=oracle.source_fixture_hash,
        evaluator=EvaluatorIdentity(
            evaluator_id=rubric.rubric_id,
            evaluator_type=GraderType.HUMAN_RUBRIC.value,
            version=rubric.version,
        ),
        grader_type=GraderType.HUMAN_RUBRIC,
        evaluated_at=_utc_now(),
        status=_status_for_criteria(criteria),
        artifact_ids=[artifact.artifact_id for artifact in artifacts],
        criteria=criteria,
        metrics={
            "rubric_id": rubric.rubric_id,
            "assessor_id": assessor_id,
            "weighted_score": weighted_score,
            "overall_passing_score": rubric.overall_passing_score,
        },
        evidence_event_indices=sorted(
            {
                index
                for artifact in artifacts
                for index in artifact.producing_event_indices
            }
        ),
        missing_evidence=[
            item.criterion_id
            for item in criteria
            if item.status is CriterionStatus.MISSING_EVIDENCE
        ],
        invalid_evidence=[],
        latency_ms=latency_ms,
        usage=EvaluationUsage(),
        condition_blinding=condition_blinding,
    )


def _allowed_dispositions(semantic: TaskSemantic) -> set[ArtifactDisposition]:
    """Return dispositions supported by the current explicit artifact protocol."""
    return {
        TaskSemantic.PRODUCE_NEW: {ArtifactDisposition.PRODUCED},
        TaskSemantic.CONTINUE: {ArtifactDisposition.PRODUCED},
        TaskSemantic.REVISE: {ArtifactDisposition.REVISED},
        TaskSemantic.REUSE_IF_VALID: {
            ArtifactDisposition.REUSED,
            ArtifactDisposition.RECONSTRUCTED,
        },
        TaskSemantic.VERIFY: {ArtifactDisposition.PRODUCED},
    }[semantic]


def _primary_artifacts(
    bundle: EvaluationBundle,
    definition: TaskDefinition,
    oracle: TaskOracle,
) -> tuple[ArtifactRecord, ...]:
    """Select the role whose disposition the aggregate outcome represents."""
    expected_roles = oracle.expected_artifact_roles
    role = (
        definition.primary_artifact_role
        if definition.primary_artifact_role in expected_roles
        else expected_roles[0]
        if expected_roles
        else None
    )
    if role is None:
        return ()
    return tuple(item for item in evaluation_candidates(bundle) if item.role.value == role)


def _evaluation_usage(results: tuple[GraderResult, ...]) -> EvaluationUsage:
    """Sum post-run provider usage without reading runtime operation totals."""
    return EvaluationUsage(
        provider_calls=sum(item.usage.provider_calls for item in results),
        input_tokens=sum(item.usage.input_tokens for item in results),
        output_tokens=sum(item.usage.output_tokens for item in results),
        estimated_cost_usd=sum(item.usage.estimated_cost_usd for item in results),
    )


def aggregate_outcome(
    bundle_path: str | Path,
    definition: TaskDefinition,
    oracle: TaskOracle,
    grader_results: tuple[GraderResult, ...],
    *,
    rubric: RubricDefinition | None = None,
) -> OutcomeRecord:
    """Aggregate persisted grader evidence under fixed critical-first rules.

    Args:
        bundle_path: Finalized bundle containing every supplied grader result.
        definition: Task contract declaring required graders and criteria.
        oracle: Evaluator-only identity and expected artifact roles.
        grader_results: Persisted deterministic and optional human rubric results.
        rubric: Required rubric definition when the task declares one.

    Returns:
        An in-memory immutable-outcome proposal ready for write_outcome.

    Why:
        Central aggregation prevents rubric scores, runtime consensus, or caller
        discretion from silently changing the predeclared outcome semantics.
    """
    bundle = load_evaluation_bundle(bundle_path)
    _validate_evaluation_join(bundle, definition, oracle)
    if not isinstance(grader_results, tuple) or not all(
        isinstance(item, GraderResult) for item in grader_results
    ):
        raise EvaluationError("Aggregation requires a tuple of GraderResult records.")
    for result in grader_results:
        try:
            validate_grader_result_for_bundle(
                bundle.manifest, list(bundle.events), result
            )
        except RecorderStateError as exc:
            raise EvaluationError(str(exc)) from exc
        if (
            result.oracle_version != oracle.oracle_version
            or result.oracle_source_fixture_hash != oracle.source_fixture_hash
        ):
            raise EvaluationError("Grader result oracle provenance mismatch.")

    deterministic = {
        item.evaluator.evaluator_id: item
        for item in grader_results
        if item.grader_type is GraderType.DETERMINISTIC
    }
    if len(deterministic) != sum(
        item.grader_type is GraderType.DETERMINISTIC for item in grader_results
    ):
        raise EvaluationError("Deterministic grader results must have unique IDs.")
    for grader_id, version in definition.deterministic_grader_versions.items():
        result = deterministic.get(grader_id)
        if result is not None and result.evaluator.version != version:
            raise EvaluationError("Deterministic grader result version mismatch.")
    unknown = set(deterministic) - set(definition.deterministic_grader_ids)
    if unknown:
        raise EvaluationError("Aggregation received an undeclared deterministic grader.")

    human_results = tuple(
        item for item in grader_results if item.grader_type is GraderType.HUMAN_RUBRIC
    )
    if definition.rubric_id is None:
        if rubric is not None or human_results:
            raise EvaluationError("Task definition does not declare a rubric.")
    else:
        if rubric is None:
            raise EvaluationError("Aggregation requires the declared rubric definition.")
        if (
            rubric.rubric_id != definition.rubric_id
            or rubric.version != definition.rubric_version
        ):
            raise EvaluationError("Aggregate rubric identity does not match the task definition.")
        if len(human_results) > 1:
            raise EvaluationError("The initial rubric path accepts one human result.")
        if human_results and (
            human_results[0].evaluator.evaluator_id != rubric.rubric_id
            or human_results[0].evaluator.version != rubric.version
        ):
            raise EvaluationError("Human rubric result identity or version mismatch.")

    declared_criteria = set(
        definition.critical_criteria + definition.noncritical_criteria
    )
    by_criterion: dict[str, list[CriterionResult]] = {}
    for result in grader_results:
        for criterion in result.criteria:
            if criterion.criterion_id not in declared_criteria:
                raise EvaluationError("Grader result contains an undeclared criterion.")
            expected_critical = criterion.criterion_id in definition.critical_criteria
            if criterion.critical != expected_critical:
                raise EvaluationError(
                    "Grader criterion criticality differs from the task definition."
                )
            by_criterion.setdefault(criterion.criterion_id, []).append(criterion)

    failure_categories: list[str] = []
    primary = _primary_artifacts(bundle, definition, oracle)
    disposition = (
        ArtifactDisposition.MISSING if not primary else primary[0].disposition
    )
    known_failure = False
    partial_failure = False
    indeterminate = False

    if len(primary) != 1:
        known_failure = True
        failure_categories.append("required_artifact_cardinality")
    elif disposition not in _allowed_dispositions(bundle.manifest.task.semantic):
        known_failure = True
        failure_categories.append("forbidden_artifact_disposition")

    missing_graders = set(definition.deterministic_grader_ids) - set(deterministic)
    if missing_graders:
        indeterminate = True
        failure_categories.append("required_grader_missing")
    if definition.rubric_id is not None and not human_results:
        indeterminate = True
        failure_categories.append("required_rubric_missing")

    for criterion_id in declared_criteria:
        results = by_criterion.get(criterion_id, [])
        if not results:
            indeterminate = True
            failure_categories.append(f"criterion_ungraded:{criterion_id}")
            continue
        statuses = {item.status for item in results}
        critical = criterion_id in definition.critical_criteria
        if CriterionStatus.FAILED in statuses:
            if critical:
                known_failure = True
            else:
                partial_failure = True
            failure_categories.append(f"criterion_failed:{criterion_id}")
        has_invalid_evidence = CriterionStatus.INVALID_EVIDENCE in statuses
        has_only_missing_evidence = (
            CriterionStatus.MISSING_EVIDENCE in statuses
            and CriterionStatus.PASSED not in statuses
            and CriterionStatus.FAILED not in statuses
        )
        if has_invalid_evidence or has_only_missing_evidence:
            rubric_criterion = None
            if rubric is not None:
                rubric_criterion = next(
                    (
                        item
                        for item in rubric.criteria
                        if item.criterion_id == criterion_id
                    ),
                    None,
                )
            if (
                rubric_criterion is not None
                and rubric_criterion.missing_evidence_behavior
                is MissingEvidenceBehavior.FAILURE
            ):
                if critical:
                    known_failure = True
                else:
                    partial_failure = True
                failure_categories.append(f"criterion_failed:{criterion_id}")
            else:
                indeterminate = True
                failure_categories.append(f"criterion_indeterminate:{criterion_id}")

    if rubric is not None and human_results and rubric.overall_passing_score is not None:
        weighted_score = human_results[0].metrics.get("weighted_score")
        if not isinstance(weighted_score, (int, float)):
            indeterminate = True
            failure_categories.append("rubric_score_missing")
        elif weighted_score < rubric.overall_passing_score:
            partial_failure = True
            failure_categories.append("rubric_threshold_missed")

    usage = _evaluation_usage(grader_results)
    budget = bundle.manifest.execution.budget_plan or {}
    max_calls = budget.get("evaluation_max_calls")
    max_tokens = budget.get("evaluation_max_tokens")
    max_cost = budget.get("evaluation_max_cost_usd")
    if (
        isinstance(max_calls, int)
        and usage.provider_calls > max_calls
        or isinstance(max_tokens, int)
        and usage.input_tokens + usage.output_tokens > max_tokens
        or isinstance(max_cost, (int, float))
        and usage.estimated_cost_usd > max_cost
    ):
        indeterminate = True
        failure_categories.append("evaluation_budget_exceeded")

    status = (
        EvaluationStatus.FAILURE
        if known_failure
        else EvaluationStatus.INDETERMINATE
        if indeterminate
        else EvaluationStatus.PARTIAL_SUCCESS
        if partial_failure
        else EvaluationStatus.SUCCESS
    )
    artifact_references = [
        ArtifactReference(
            reference=item.relative_path,
            media_type=item.media_type,
            sha256=item.sha256,
            producing_event_indices=list(item.producing_event_indices),
        )
        for item in primary
    ]
    result_references = [
        grader_result_reference(bundle.path, item) for item in grader_results
    ]
    evidence_indices = sorted(
        {
            index
            for result in grader_results
            for index in result.evidence_event_indices
        }
        | {
            index for artifact in primary for index in artifact.producing_event_indices
        }
    )
    criterion_metrics: dict[str, JsonValue] = {
        criterion_id: [item.status.value for item in values]
        for criterion_id, values in sorted(by_criterion.items())
    }
    return OutcomeRecord(
        run_id=bundle.manifest.run_id,
        task_instance_id=oracle.task_instance_id,
        evaluator=EvaluatorIdentity(
            evaluator_id=AGGREGATOR_ID,
            evaluator_type="aggregation",
            version=AGGREGATOR_VERSION,
        ),
        evaluated_at=_utc_now(),
        status=status,
        artifact_disposition=disposition,
        artifacts=artifact_references,
        metrics={
            "criteria": criterion_metrics,
            "condition_blinding": [
                item.condition_blinding.value for item in grader_results
            ],
        },
        failure_categories=sorted(set(failure_categories)),
        evidence_event_indices=evidence_indices,
        grader_results=result_references,
        evaluation_usage=usage,
    )
