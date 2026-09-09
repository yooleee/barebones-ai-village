"""Capture exact task artifacts and record operation-derived provenance.

This module owns the strict canonical-JSON submission envelope, artifact
lineage construction, and verified self-contained reuse. The recorder remains
responsible for durable writes, while evaluation remains a later phase boundary.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse
from uuid import UUID, uuid4

from experiment.recorder import RunBundleRecorder
from experiment.schema import (
    ArtifactCaptureFailureKind,
    ArtifactDisposition,
    ArtifactLineage,
    ArtifactLineageRelation,
    ArtifactRecord,
    ArtifactRole,
    ArtifactValidationStatus,
    EventRecord,
    EventType,
    JsonValue,
    RunManifest,
    RunState,
    SchemaValidationError,
    TaskSemantic,
)


ARTIFACT_SUBMISSION_BEGIN = "[ARTIFACT_SUBMISSION]"
ARTIFACT_SUBMISSION_END = "[/ARTIFACT_SUBMISSION]"
COMPLETION_MARKER = "[COMPLETE]"


class ArtifactSubmissionError(ValueError):
    """Report a deterministic artifact-envelope or lineage validation failure."""


@dataclass(frozen=True)
class ArtifactSource:
    """Identify one declared source artifact without loading its source bundle."""

    run_id: str
    artifact_id: str
    sha256: str

    def __post_init__(self) -> None:
        """Validate source identity using the durable lineage schema contract."""
        try:
            ArtifactLineage(
                relation=ArtifactLineageRelation.REFERENCES,
                source_run_id=self.run_id,
                source_artifact_id=self.artifact_id,
                source_sha256=self.sha256,
            )
        except SchemaValidationError as exc:
            raise ArtifactSubmissionError(str(exc)) from exc


@dataclass(frozen=True)
class ParsedArtifactSubmission:
    """Hold exact canonical bytes produced by the strict submission parser."""

    content: dict[str, JsonValue]
    canonical_bytes: bytes


def _utc_now() -> str:
    """Return a timezone-aware ISO 8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def artifact_reference(source: ArtifactSource | ArtifactRecord) -> str:
    """Return the canonical manifest reference for a durable artifact identity.

    Args:
        source: Source identity or full captured artifact record.

    Returns:
        An ``artifact://`` URI containing the source run and artifact UUIDs.

    Why:
        A controlled locator lets task manifests name identity separately from
        the independently recorded content hash.
    """
    return f"artifact://{source.run_id}/{source.artifact_id}"


def artifact_source_from_reference(reference: str, sha256: str) -> ArtifactSource:
    """Parse one canonical manifest reference and attach its declared hash.

    Args:
        reference: Exact ``artifact://<run-id>/<artifact-id>`` locator.
        sha256: Declared source content digest from the task contract.

    Returns:
        A validated ArtifactSource.

    Why:
        Lineage cannot rely on path-shaped or human-readable references because
        those do not establish stable run and artifact identities.
    """
    parsed = urlparse(reference)
    path_parts = [part for part in parsed.path.split("/") if part]
    if (
        parsed.scheme != "artifact"
        or not parsed.netloc
        or len(path_parts) != 1
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise ArtifactSubmissionError(
            "Prior artifact references must use "
            "artifact://<run-id>/<artifact-id>."
        )
    try:
        UUID(parsed.netloc)
        UUID(path_parts[0])
    except ValueError as exc:
        raise ArtifactSubmissionError(
            "Prior artifact references must contain UUID run and artifact IDs."
        ) from exc
    return ArtifactSource(parsed.netloc, path_parts[0], sha256)


def _reject_duplicate_object_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object while rejecting ambiguous duplicate member names."""
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ArtifactSubmissionError(
                f"Artifact JSON repeats object key '{key}'."
            )
        value[key] = item
    return value


def _reject_json_constant(value: str) -> None:
    """Reject non-standard NaN and infinity tokens accepted by Python's parser."""
    raise ArtifactSubmissionError(
        f"Artifact JSON contains non-standard numeric constant '{value}'."
    )


def parse_artifact_submission(message: str) -> ParsedArtifactSubmission | None:
    """Parse a complete canonical-JSON artifact envelope without heuristics.

    Args:
        message: Exact normalized model message committed to shared history.

    Returns:
        Parsed canonical bytes, or None when the message contains no envelope.

    Why:
        Requiring marker lines at the message boundary prevents an evaluator from
        selecting a plausible JSON fragment out of discussion prose. A standalone
        completion marker remains temporarily compatible with the Phase 2 protocol.
    """
    if not isinstance(message, str):
        raise ArtifactSubmissionError("Artifact submission must be text.")
    contains_marker = (
        ARTIFACT_SUBMISSION_BEGIN in message or ARTIFACT_SUBMISSION_END in message
    )
    if not contains_marker:
        return None

    lines = message.strip().splitlines()
    if not lines or lines[0].strip() != ARTIFACT_SUBMISSION_BEGIN:
        raise ArtifactSubmissionError(
            "Artifact submission must begin with the opening marker on its own line."
        )
    closing_indices = [
        index
        for index, line in enumerate(lines)
        if line.strip() == ARTIFACT_SUBMISSION_END
    ]
    if len(closing_indices) != 1:
        raise ArtifactSubmissionError(
            "Artifact submission must have one closing marker at the message boundary."
        )
    closing_index = closing_indices[0]
    trailing_content = [
        line.strip() for line in lines[closing_index + 1 :] if line.strip()
    ]
    if trailing_content not in ([], [COMPLETION_MARKER]):
        raise ArtifactSubmissionError(
            "Only a standalone completion marker may follow an artifact submission."
        )
    payload = "\n".join(lines[1:closing_index]).strip()
    if not payload:
        raise ArtifactSubmissionError("Artifact submission contains no JSON value.")
    try:
        content = json.loads(
            payload,
            object_pairs_hook=_reject_duplicate_object_keys,
            parse_constant=_reject_json_constant,
        )
    except json.JSONDecodeError as exc:
        raise ArtifactSubmissionError(
            f"Artifact submission is not valid JSON: {exc.msg}."
        ) from exc
    if not isinstance(content, dict):
        raise ArtifactSubmissionError(
            "The initial canonical-JSON artifact must be one JSON object."
        )
    canonical = (
        json.dumps(
            content,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    return ParsedArtifactSubmission(content=content, canonical_bytes=canonical)


def _artifact_extension(media_type: str) -> str:
    """Map the initial supported media types to stable bundle extensions."""
    return {
        "application/json": "json",
        "text/plain": "txt",
    }.get(media_type, "bin")


def validate_capture_contract(media_type: str, serialization_version: str) -> None:
    """Require the single media and serialization pair implemented in Unit 3."""
    if (
        media_type != "application/json"
        or serialization_version != "canonical-json-1"
    ):
        raise ArtifactSubmissionError(
            "The initial artifact capture implementation supports application/json "
            "with canonical-json-1 serialization."
        )


def _lineage_for_model_capture(
    semantic: TaskSemantic,
    sources: tuple[ArtifactSource, ...],
) -> tuple[ArtifactDisposition, list[ArtifactLineage]]:
    """Derive lineage and disposition from the task semantic and capture operation."""
    if semantic is TaskSemantic.PRODUCE_NEW:
        if sources:
            raise ArtifactSubmissionError(
                "produce_new capture cannot use declared source artifacts."
            )
        return ArtifactDisposition.PRODUCED, []
    if len(sources) != 1:
        raise ArtifactSubmissionError(
            f"The initial '{semantic.value}' artifact protocol requires one source."
        )
    relation = {
        TaskSemantic.CONTINUE: ArtifactLineageRelation.CONTINUES,
        TaskSemantic.REVISE: ArtifactLineageRelation.REVISES,
        TaskSemantic.REUSE_IF_VALID: ArtifactLineageRelation.RECONSTRUCTS,
        TaskSemantic.VERIFY: ArtifactLineageRelation.REFERENCES,
    }[semantic]
    disposition = {
        TaskSemantic.CONTINUE: ArtifactDisposition.PRODUCED,
        TaskSemantic.REVISE: ArtifactDisposition.REVISED,
        TaskSemantic.REUSE_IF_VALID: ArtifactDisposition.RECONSTRUCTED,
        TaskSemantic.VERIFY: ArtifactDisposition.PRODUCED,
    }[semantic]
    source = sources[0]
    return disposition, [
        ArtifactLineage(
            relation=relation,
            source_run_id=source.run_id,
            source_artifact_id=source.artifact_id,
            source_sha256=source.sha256,
        )
    ]


def _record_submission_failure(
    recorder: RunBundleRecorder,
    *,
    role: ArtifactRole,
    kind: ArtifactCaptureFailureKind,
    producing_event_index: int | None,
    operation_id: str | None,
    actor_id: str | None,
) -> EventRecord:
    """Append a bounded artifact failure without copying invalid model output."""
    payload: dict[str, JsonValue] = {
        "role": role.value,
        "failure_kind": kind.value,
        "producing_event_index": producing_event_index,
    }
    if kind is ArtifactCaptureFailureKind.MISSING_SUBMISSION:
        payload["disposition"] = ArtifactDisposition.MISSING.value
    return recorder.record_event(
        EventType.ARTIFACT_CAPTURE_FAILED,
        payload,
        actor_id=actor_id,
        operation_id=operation_id,
    )


def capture_canonical_json_submission(
    recorder: RunBundleRecorder,
    message: str,
    *,
    role: ArtifactRole,
    semantic: TaskSemantic,
    media_type: str,
    serialization_version: str,
    sources: Iterable[ArtifactSource] = (),
    producing_event_index: int,
    operation_id: str | None,
    actor_id: str | None,
) -> ArtifactRecord | None:
    """Capture a valid model submission or record its malformed status.

    Args:
        recorder: Active run-bundle persistence boundary.
        message: Exact normalized model message.
        role: Task-defined role of the submitted artifact.
        semantic: Authoritative task semantic governing lineage.
        media_type: Declared artifact media type.
        serialization_version: Declared canonical serialization contract.
        sources: Declared source identities for non-new task semantics.
        producing_event_index: Earlier committed-turn event for this submission.
        operation_id: Successful model operation that produced the message.
        actor_id: Producing agent identity.

    Returns:
        Captured ArtifactRecord, or None for no envelope or a malformed envelope.

    Why:
        Model text is untrusted proposal data. Parsing, canonicalization, lineage,
        byte publication, and event publication occur in one explicit sequence.
    """
    validate_capture_contract(media_type, serialization_version)
    try:
        parsed = parse_artifact_submission(message)
        if parsed is None:
            return None
        source_tuple = tuple(sources)
        disposition, lineage = _lineage_for_model_capture(semantic, source_tuple)
        digest = hashlib.sha256(parsed.canonical_bytes).hexdigest()
        if (
            semantic is TaskSemantic.REVISE
            and source_tuple
            and digest == source_tuple[0].sha256
        ):
            raise ArtifactSubmissionError(
                "A revision must differ byte-for-byte from its declared source."
            )
    except ArtifactSubmissionError:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.MALFORMED_SUBMISSION,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        return None

    artifact_id = str(uuid4())
    captured_at = _utc_now()
    artifact = ArtifactRecord(
        artifact_id=artifact_id,
        role=role,
        run_id=recorder.manifest.run_id,
        task_instance_id=recorder.manifest.identity.task_instance_id,
        relative_path=(
            f"artifacts/{artifact_id}.{_artifact_extension(media_type)}"
        ),
        media_type=media_type,
        serialization_version=serialization_version,
        byte_length=len(parsed.canonical_bytes),
        sha256=digest,
        captured_at=captured_at,
        producing_event_indices=[producing_event_index],
        producing_model_operation_id=operation_id,
        validation_status=ArtifactValidationStatus.VALID,
        disposition=disposition,
        lineage=lineage,
    )
    recorder.capture_artifact(
        artifact,
        parsed.canonical_bytes,
        actor_id=actor_id,
    )
    return artifact


def record_missing_artifact(
    recorder: RunBundleRecorder,
    *,
    role: ArtifactRole,
) -> EventRecord:
    """Record that a required role had no valid capture before runtime shutdown."""
    return _record_submission_failure(
        recorder,
        role=role,
        kind=ArtifactCaptureFailureKind.MISSING_SUBMISSION,
        producing_event_index=None,
        operation_id=None,
        actor_id="runtime",
    )


def reuse_artifact(
    recorder: RunBundleRecorder,
    *,
    source_bundle: str | Path,
    source: ArtifactRecord,
    role: ArtifactRole,
    producing_event_indices: Iterable[int] = (),
    operation_id: str | None = None,
    actor_id: str | None = "runtime",
) -> ArtifactRecord:
    """Copy verified source bytes into a new self-contained run artifact.

    Args:
        recorder: Active destination run-bundle recorder.
        source_bundle: Immutable source bundle containing the recorded source path.
        source: Source artifact metadata to verify before copying.
        role: Destination role declared by the current task.
        producing_event_indices: Optional current-run events authorizing reuse.
        operation_id: Optional model operation that requested the copy.
        actor_id: Agent requesting reuse, or runtime for direct orchestration.

    Returns:
        New destination ArtifactRecord with a distinct artifact ID and equal hash.

    Why:
        Only a verified byte copy can establish reuse. Regenerating the same JSON
        through a model remains reconstruction even when its digest happens to match.
    """
    producing_indices = tuple(producing_event_indices)
    producing_event_index = (
        producing_indices[0] if len(producing_indices) == 1 else None
    )
    task = recorder.manifest.task
    expected_reference = artifact_reference(source)
    declared_hashes = task.prior_reference_hashes or {}
    resolved_bindings = task.prior_artifact_bindings
    if resolved_bindings is None:
        source_is_declared = (
            task.prior_references == [expected_reference]
            and declared_hashes.get(expected_reference) == source.sha256
        )
    else:
        source_is_declared = (
            len(resolved_bindings) == 1
            and task.prior_references
            == [resolved_bindings[0].logical_reference]
            and resolved_bindings[0].source_run_id == source.run_id
            and resolved_bindings[0].source_task_instance_id
            == source.task_instance_id
            and resolved_bindings[0].source_artifact_id == source.artifact_id
            and resolved_bindings[0].artifact_role is source.role
            and resolved_bindings[0].sha256 == source.sha256
            and declared_hashes.get(resolved_bindings[0].logical_reference)
            == source.sha256
        )
    contract_valid = (
        task.semantic is TaskSemantic.REUSE_IF_VALID
        and source_is_declared
        and (
            task.artifact_media_type is None
            or task.artifact_media_type == source.media_type
        )
        and (
            task.artifact_serialization_version is None
            or task.artifact_serialization_version == source.serialization_version
        )
    )
    if not contract_valid:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.INVALID_SOURCE,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        raise ArtifactSubmissionError(
            "Reuse source identity, hash, media type, or serialization does not "
            "match the current task contract."
        )

    source_path = Path(source_bundle) / Path(source.relative_path)
    try:
        content = source_path.read_bytes()
    except OSError as exc:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.INVALID_SOURCE,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        raise ArtifactSubmissionError(
            "The declared source artifact is missing or unreadable."
        ) from exc
    digest = hashlib.sha256(content).hexdigest()
    if digest != source.sha256 or len(content) != source.byte_length:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.INVALID_SOURCE,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        raise ArtifactSubmissionError(
            "The declared source artifact bytes do not match their record."
        )

    artifact_id = str(uuid4())
    artifact = ArtifactRecord(
        artifact_id=artifact_id,
        role=role,
        run_id=recorder.manifest.run_id,
        task_instance_id=recorder.manifest.identity.task_instance_id,
        relative_path=(
            f"artifacts/{artifact_id}.{_artifact_extension(source.media_type)}"
        ),
        media_type=source.media_type,
        serialization_version=source.serialization_version,
        byte_length=len(content),
        sha256=digest,
        captured_at=_utc_now(),
        producing_event_indices=list(producing_indices),
        producing_model_operation_id=operation_id,
        validation_status=ArtifactValidationStatus.VALID,
        disposition=ArtifactDisposition.REUSED,
        lineage=[
            ArtifactLineage(
                relation=ArtifactLineageRelation.REUSES,
                source_run_id=source.run_id,
                source_artifact_id=source.artifact_id,
                source_sha256=source.sha256,
            )
        ],
    )
    recorder.capture_artifact(artifact, content, actor_id=actor_id)
    return artifact


def _load_finalized_source_artifact(
    source_bundle: Path,
    source: ArtifactSource,
) -> ArtifactRecord:
    """Load one exact artifact record from a finalized predecessor bundle.

    Args:
        source_bundle: Expected bundle directory for the bound source run.
        source: Immutable source identity declared by the current manifest.

    Returns:
        The single matching captured artifact record.

    Why:
        Agent-controlled values must not select arbitrary files. The manifest
        binding determines the bundle first, then this reader requires a finalized
        matching run and an exact artifact UUID and hash before bytes are copied.
    """
    try:
        manifest = RunManifest.from_json(
            (source_bundle / "manifest.json").read_text(encoding="utf-8")
        )
        events = tuple(
            EventRecord.from_json(line)
            for line in (source_bundle / "events.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
        artifacts = artifact_records_from_events(events)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ArtifactSubmissionError(
            "The declared source bundle is missing, unreadable, or invalid."
        ) from exc
    if (
        manifest.run_id != source.run_id
        or manifest.lifecycle.state is not RunState.FINISHED
    ):
        raise ArtifactSubmissionError(
            "The declared source bundle is not the finalized bound run."
        )
    matches = [
        artifact
        for artifact in artifacts
        if artifact.run_id == source.run_id
        and artifact.artifact_id == source.artifact_id
        and artifact.sha256 == source.sha256
    ]
    if len(matches) != 1:
        raise ArtifactSubmissionError(
            "The declared source artifact is absent or ambiguous in its bundle."
        )
    return matches[0]


def fulfill_reuse_artifact_request(
    recorder: RunBundleRecorder,
    *,
    logical_reference: str,
    source_artifact_id: str,
    source_sha256: str,
    role: ArtifactRole,
    producing_event_index: int,
    operation_id: str | None,
    actor_id: str,
) -> ArtifactRecord | None:
    """Validate an attributed reuse request and copy its finalized source bytes.

    Args:
        recorder: Active destination bundle recorder.
        logical_reference: Condition-neutral source slot named by the agent.
        source_artifact_id: Immutable source artifact UUID named by the agent.
        source_sha256: Exact source content hash named by the agent.
        role: Destination artifact role declared by the current task.
        producing_event_index: Committed agent turn authorizing the reuse decision.
        operation_id: Model operation that produced the committed control.
        actor_id: Agent identity attributed to the control.

    Returns:
        A new bundle-local reused artifact, or None after recording invalid-source
        evidence for an unbound, unavailable, or unverifiable request.

    Why:
        Models cannot establish byte-for-byte reuse by regenerating content. This
        boundary accepts only the manifest-bound identity, loads it from the same
        isolated run root, and delegates the verified copy to reuse_artifact().
    """
    task = recorder.manifest.task
    bindings = task.prior_artifact_bindings or []
    binding = bindings[0] if len(bindings) == 1 else None
    request_is_bound = (
        task.semantic is TaskSemantic.REUSE_IF_VALID
        and binding is not None
        and binding.logical_reference == logical_reference
        and binding.source_artifact_id == source_artifact_id
        and binding.sha256 == source_sha256
    )
    if not request_is_bound:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.INVALID_SOURCE,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        return None

    source = ArtifactSource(
        run_id=binding.source_run_id,
        artifact_id=binding.source_artifact_id,
        sha256=binding.sha256,
    )
    source_bundle = recorder.bundle_path.parent / binding.source_run_id
    try:
        source_record = _load_finalized_source_artifact(source_bundle, source)
    except ArtifactSubmissionError:
        _record_submission_failure(
            recorder,
            role=role,
            kind=ArtifactCaptureFailureKind.INVALID_SOURCE,
            producing_event_index=producing_event_index,
            operation_id=operation_id,
            actor_id=actor_id,
        )
        return None
    try:
        return reuse_artifact(
            recorder,
            source_bundle=source_bundle,
            source=source_record,
            role=role,
            producing_event_indices=(producing_event_index,),
            operation_id=operation_id,
            actor_id=actor_id,
        )
    except ArtifactSubmissionError:
        return None


def artifact_records_from_events(events: Iterable[EventRecord]) -> tuple[ArtifactRecord, ...]:
    """Rebuild captured artifact records from append-only event payloads."""
    records: list[ArtifactRecord] = []
    for event in events:
        if event.event_type is not EventType.ARTIFACT_CAPTURED:
            continue
        raw = event.payload.get("artifact")
        if not isinstance(raw, dict):
            raise SchemaValidationError(
                "artifact_captured payload must contain an artifact object."
            )
        records.append(ArtifactRecord.from_dict(raw))
    return tuple(records)
