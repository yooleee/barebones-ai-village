"""Persist runtime and post-run evaluation evidence as immutable run bundles.

The recorder owns filesystem durability and indexing. It does not decide which
events occur, run graders, or interpret their results.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO
from uuid import uuid4

from experiment.schema import (
    ArtifactCaptureFailureKind,
    ArtifactDisposition,
    ArtifactRecord,
    CriterionStatus,
    EvaluationStatus,
    EvaluationUsage,
    EventRecord,
    EventType,
    GraderResult,
    GraderResultReference,
    JsonValue,
    LifecycleSummary,
    OutcomeRecord,
    RunManifest,
    RunState,
    SchemaValidationError,
    TaskSemantic,
)


class RecorderError(RuntimeError):
    """Base class for run-bundle persistence failures."""


class RunExistsError(RecorderError):
    """Report an attempt to reuse an existing run directory."""


class RecorderWriteError(RecorderError):
    """Report a filesystem failure while preserving the original exception."""


class RecorderStateError(RecorderError):
    """Report an operation that is invalid for the recorder lifecycle."""


class OutcomeExistsError(RecorderError):
    """Report an attempt to replace an immutable evaluator outcome."""


class GraderResultExistsError(RecorderError):
    """Report an attempt to replace immutable criterion-level evidence."""


def content_sha256(value: JsonValue) -> str:
    """Return the SHA-256 digest of a canonical JSON representation.

    Args:
        value: JSON-compatible content whose identity should be stable.

    Returns:
        A lowercase hexadecimal SHA-256 digest.

    Why:
        Sorted compact JSON makes hashes independent of mapping insertion order,
        which allows later memory records to refer to content rather than object
        identity or incidental formatting.
    """
    canonical = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _utc_now() -> str:
    """Return the current time as a timezone-aware ISO 8601 UTC string."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write_text(path: Path, content: str) -> None:
    """Replace a text file atomically using a temporary sibling.

    Args:
        path: Final file path that readers should observe.
        content: Complete replacement content.

    Returns:
        None. The final path contains all content after a successful return.

    Why:
        A sibling temporary file and ``os.replace`` prevent a process interruption
        from exposing a partly rewritten manifest. The temporary file is flushed
        and synchronized before publication.
    """
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise RecorderWriteError(f"Failed to write {path.name}: {exc}") from exc


def _exclusive_write_text(
    path: Path,
    content: str,
    *,
    exists_error: type[RecorderError] = OutcomeExistsError,
    record_label: str = "Outcome",
) -> None:
    """Publish a new text file atomically without replacing an existing file.

    Args:
        path: Final path that must not already exist.
        content: Complete file content.

    Returns:
        None after an exclusive durable publication.

    Why:
        Evaluator outcomes are immutable evidence. A fully flushed temporary
        file plus an exclusive hard link prevents both partial publication and
        accidental replacement.
    """
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.link(temporary, path)
    except FileExistsError as exc:
        raise exists_error(f"{record_label} already exists at {path}.") from exc
    except OSError as exc:
        raise RecorderWriteError(f"Failed to write {path.name}: {exc}") from exc
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _read_bundle_evidence(
    bundle_path: str | Path,
) -> tuple[Path, RunManifest, list[EventRecord]]:
    """Load the manifest and complete event stream used by post-run writers.

    Args:
        bundle_path: Existing run-bundle directory.

    Returns:
        The normalized bundle path, parsed manifest, and ordered event records.

    Why:
        Grader and outcome writers must validate against exactly the same durable
        run evidence without maintaining a second interpretation of the files.
    """
    bundle = Path(bundle_path)
    manifest_path = bundle / "manifest.json"
    events_path = bundle / "events.jsonl"
    try:
        manifest = RunManifest.from_json(manifest_path.read_text(encoding="utf-8"))
        events = [
            EventRecord.from_json(line)
            for line in events_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except OSError as exc:
        raise RecorderWriteError(f"Failed to read run bundle {bundle}: {exc}") from exc
    return bundle, manifest, events


def _exclusive_write_bytes(path: Path, content: bytes) -> None:
    """Publish exact artifact bytes durably without replacing prior evidence.

    Args:
        path: Final artifact path that must not already exist.
        content: Exact bytes whose digest is recorded by the caller.

    Returns:
        None after an exclusive durable publication.

    Why:
        Artifact hashes identify stored bytes, so text decoding or newline
        conversion at this boundary would corrupt their experimental identity.
    """
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.link(temporary, path)
    except FileExistsError as exc:
        raise RecorderWriteError(f"Artifact already exists at {path}.") from exc
    except OSError as exc:
        raise RecorderWriteError(f"Failed to write artifact {path.name}: {exc}") from exc
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def validate_grader_result_for_bundle(
    manifest: RunManifest,
    events: list[EventRecord],
    result: GraderResult,
) -> None:
    """Validate one grader result against finalized runtime evidence.

    Args:
        manifest: Authoritative manifest for the evaluated run.
        events: Complete persisted event stream.
        result: Criterion-level evidence proposed for durable storage.

    Returns:
        None when identity, lifecycle, event, and artifact references agree.

    Why:
        Evaluation is intentionally outside runtime. This boundary permits new
        evidence only after finalization and prevents it from claiming artifacts
        or events that the run did not produce.
    """
    if not isinstance(manifest, RunManifest):
        raise RecorderStateError("Grader validation requires a RunManifest.")
    if not isinstance(result, GraderResult):
        raise RecorderStateError("Grader validation requires a GraderResult.")
    if not isinstance(events, list) or not all(
        isinstance(event, EventRecord) for event in events
    ):
        raise RecorderStateError("Grader validation requires EventRecord entries.")
    if manifest.lifecycle.state is not RunState.FINISHED:
        raise RecorderStateError(
            "A grader result can be recorded only after the run is finalized."
        )
    evaluated_at = datetime.fromisoformat(
        result.evaluated_at.replace("Z", "+00:00")
    )
    finished_at = datetime.fromisoformat(
        manifest.lifecycle.finished_at.replace("Z", "+00:00")
    )
    if evaluated_at < finished_at:
        raise RecorderStateError(
            "Grader result evaluated_at cannot precede run finalization."
        )
    if result.run_id != manifest.run_id:
        raise RecorderStateError("Grader result run_id does not match the manifest.")
    identity = manifest.identity
    if result.task_definition_id != identity.task_definition_id:
        raise RecorderStateError(
            "Grader result task_definition_id does not match the manifest."
        )
    if result.task_instance_id != identity.task_instance_id:
        raise RecorderStateError(
            "Grader result task_instance_id does not match the manifest."
        )
    if (
        identity.task_definition_version is not None
        and result.task_definition_version != identity.task_definition_version
    ):
        raise RecorderStateError(
            "Grader result task_definition_version does not match the manifest."
        )
    if result.evaluator.evaluator_type != result.grader_type.value:
        raise RecorderStateError(
            "Grader evaluator_type must match grader_type."
        )

    expected_indices = list(range(1, len(events) + 1))
    actual_indices = [event.event_index for event in events]
    if actual_indices != expected_indices or any(
        event.run_id != manifest.run_id for event in events
    ):
        raise RecorderStateError(
            "Grader result writing requires an ordered event stream for the manifest run."
        )
    event_indices = set(actual_indices)
    missing_indices = set(result.evidence_event_indices) - event_indices
    if missing_indices:
        missing = ", ".join(str(index) for index in sorted(missing_indices))
        raise RecorderStateError(
            f"Grader result references event indices absent from the bundle: {missing}."
        )

    captured_artifact_ids: set[str] = set()
    captured_artifact_hashes: set[str] = set()
    for event in events:
        if event.event_type is not EventType.ARTIFACT_CAPTURED:
            continue
        raw_artifact = event.payload.get("artifact")
        if isinstance(raw_artifact, dict):
            artifact = ArtifactRecord.from_dict(raw_artifact)
            captured_artifact_ids.add(artifact.artifact_id)
            captured_artifact_hashes.add(artifact.sha256)
    if manifest.schema_version == "1.9.0" and manifest.task.primary_artifact_role is not None:
        from experiment.cooperation import validate_cooperative_evidence
        try:
            target = validate_cooperative_evidence(manifest, events)
        except ValueError as exc:
            raise RecorderStateError("Invalid cooperative evaluation evidence.") from exc
        if result.artifact_ids != ([target] if target else []):
            raise RecorderStateError("Grader must evaluate the final cooperative candidate.")
    missing_artifacts = set(result.artifact_ids) - captured_artifact_ids
    if missing_artifacts:
        missing = ", ".join(sorted(missing_artifacts))
        raise RecorderStateError(
            f"Grader result references artifacts absent from the bundle: {missing}."
        )
    for criterion in result.criteria:
        for reference in criterion.evidence_references:
            if reference.startswith("artifact:"):
                artifact_id = reference.removeprefix("artifact:").split("#", 1)[0]
                if (
                    artifact_id not in captured_artifact_ids
                    or artifact_id not in result.artifact_ids
                ):
                    raise RecorderStateError(
                        "Criterion evidence references an unexamined or absent artifact."
                    )
            elif reference.startswith("sha256:"):
                digest = reference.removeprefix("sha256:")
                if digest not in captured_artifact_hashes:
                    raise RecorderStateError(
                        "Criterion evidence references an absent artifact hash."
                    )
            elif reference.startswith("event:"):
                raw_index = reference.removeprefix("event:")
                try:
                    referenced_index = int(raw_index)
                except ValueError as exc:
                    raise RecorderStateError(
                        "Criterion event evidence must contain an integer index."
                    ) from exc
                if referenced_index not in event_indices:
                    raise RecorderStateError(
                        "Criterion evidence references an absent event."
                    )
                if referenced_index not in result.evidence_event_indices:
                    raise RecorderStateError(
                        "Criterion event evidence is absent from the grader summary."
                    )


def write_grader_result(bundle_path: str | Path, result: GraderResult) -> Path:
    """Exclusively add one immutable grader result to a finalized bundle.

    Args:
        bundle_path: Existing run-bundle directory.
        result: Versioned criterion-level evaluation evidence.

    Returns:
        Path to the newly published grader-result JSON file.

    Why:
        Pure graders should not mutate runtime evidence. A separate writer makes
        persistence explicit and gives each result stable bytes for aggregation.
    """
    if not isinstance(result, GraderResult):
        raise RecorderStateError("Grader result writing requires a GraderResult.")
    bundle, manifest, events = _read_bundle_evidence(bundle_path)
    if (bundle / "outcome.json").exists():
        raise RecorderStateError(
            "Grader results cannot be added after the aggregate outcome exists."
        )
    validate_grader_result_for_bundle(manifest, events, result)
    result_directory = bundle / "evaluation" / "grader-results"
    try:
        result_directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RecorderWriteError(
            f"Failed to create grader result directory {result_directory}: {exc}"
        ) from exc
    result_path = result_directory / f"{result.result_id}.json"
    _exclusive_write_text(
        result_path,
        result.to_json() + "\n",
        exists_error=GraderResultExistsError,
        record_label="Grader result",
    )
    return result_path


def grader_result_reference(
    bundle_path: str | Path,
    result: GraderResult,
) -> GraderResultReference:
    """Build a hash-linked reference to an already persisted grader result.

    Args:
        bundle_path: Run bundle containing the result.
        result: Parsed result expected at its identity-derived path.

    Returns:
        A bundle-relative reference with the exact stored SHA-256 digest.

    Why:
        Aggregation must cite immutable stored evidence rather than only receiving
        equivalent in-memory objects that were never published.
    """
    bundle = Path(bundle_path)
    relative = Path("evaluation") / "grader-results" / f"{result.result_id}.json"
    path = bundle / relative
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise RecorderWriteError(f"Failed to read grader result {path}: {exc}") from exc
    stored = GraderResult.from_json(content.decode("utf-8"))
    if stored != result:
        raise RecorderStateError(
            "Stored grader result does not match the supplied result."
        )
    return GraderResultReference(
        result_id=result.result_id,
        reference=relative.as_posix(),
        sha256=hashlib.sha256(content).hexdigest(),
    )


def write_outcome(bundle_path: str | Path, outcome: OutcomeRecord) -> Path:
    """Validate and exclusively add an evaluator outcome to a run bundle.

    Args:
        bundle_path: Existing directory containing manifest.json and events.jsonl.
        outcome: Externally supplied or deterministic evaluator result.

    Returns:
        Path to the newly created outcome.json file.

    Why:
        Evaluation happens after runtime execution and may occur in another
        process. A standalone writer keeps success judgments outside ChatRoom
        while enforcing identity, evidence, and task-semantic integrity.
    """
    if not isinstance(outcome, OutcomeRecord):
        raise RecorderStateError("Outcome writing requires an OutcomeRecord.")
    bundle, manifest, events = _read_bundle_evidence(bundle_path)

    validate_outcome_for_bundle(manifest, events, outcome)
    validate_outcome_grader_files(bundle, manifest, events, outcome)

    outcome_path = bundle / "outcome.json"
    _exclusive_write_text(outcome_path, outcome.to_json() + "\n")
    return outcome_path


def validate_outcome_for_bundle(
    manifest: RunManifest,
    events: list[EventRecord],
    outcome: OutcomeRecord,
) -> None:
    """Validate an evaluator outcome against its complete run evidence.

    Args:
        manifest: Authoritative manifest for the target run.
        events: Parsed event stream in persisted order.
        outcome: Evaluator record proposed for that run.

    Returns:
        None when every identity, lifecycle, semantic, and reference check passes.

    Why:
        Outcome writing and read-only inspection need exactly the same integrity
        rules. Keeping them here prevents the two boundaries from drifting.
    """
    if not isinstance(manifest, RunManifest):
        raise RecorderStateError("Outcome validation requires a RunManifest.")
    if not isinstance(outcome, OutcomeRecord):
        raise RecorderStateError("Outcome validation requires an OutcomeRecord.")
    if not isinstance(events, list) or not all(
        isinstance(event, EventRecord) for event in events
    ):
        raise RecorderStateError("Outcome validation requires EventRecord entries.")
    if outcome.run_id != manifest.run_id:
        raise RecorderStateError("Outcome run_id does not match the run manifest.")
    if outcome.task_instance_id != manifest.identity.task_instance_id:
        raise RecorderStateError(
            "Outcome task_instance_id does not match the run manifest."
        )
    if manifest.lifecycle.state is not RunState.FINISHED:
        raise RecorderStateError(
            "An outcome can be recorded only after the run is finalized."
        )
    outcome_evaluated_at = datetime.fromisoformat(
        outcome.evaluated_at.replace("Z", "+00:00")
    )
    manifest_finished_at = datetime.fromisoformat(
        manifest.lifecycle.finished_at.replace("Z", "+00:00")
    )
    if outcome_evaluated_at < manifest_finished_at:
        raise RecorderStateError(
            "Outcome evaluated_at cannot precede run finalization."
        )
    expected_indices = list(range(1, len(events) + 1))
    actual_indices = [event.event_index for event in events]
    if actual_indices != expected_indices or any(
        event.run_id != manifest.run_id for event in events
    ):
        raise RecorderStateError(
            "Outcome writing requires an ordered event stream for the manifest run."
        )
    if (
        outcome.artifact_disposition is ArtifactDisposition.MISSING
        and outcome.status
        not in {EvaluationStatus.FAILURE, EvaluationStatus.INDETERMINATE}
    ):
        raise RecorderStateError(
            "A missing artifact outcome must be failure or indeterminate."
        )
    if outcome.artifact_disposition is ArtifactDisposition.REUSED:
        if manifest.task.semantic is not TaskSemantic.REUSE_IF_VALID:
            raise RecorderStateError(
                "Artifact reuse is valid only for reuse_if_valid task semantics."
            )
        captured_reuse = []
        for event in events:
            if event.event_type is not EventType.ARTIFACT_CAPTURED:
                continue
            raw_artifact = event.payload.get("artifact")
            if not isinstance(raw_artifact, dict):
                continue
            artifact = ArtifactRecord.from_dict(raw_artifact)
            if artifact.disposition is ArtifactDisposition.REUSED:
                captured_reuse.append(artifact)
        allowed_references = set(manifest.task.prior_references or [])
        allowed_references.update(
            artifact.relative_path for artifact in captured_reuse
        )
        undeclared_references = {
            artifact.reference
            for artifact in outcome.artifacts
            if artifact.reference not in allowed_references
        }
        if undeclared_references:
            undeclared = ", ".join(sorted(undeclared_references))
            raise RecorderStateError(
                "Every reused artifact must match a declared prior reference or "
                "captured reuse record. "
                f"Undeclared: {undeclared}."
            )
        reuse_by_path = {
            artifact.relative_path: artifact for artifact in captured_reuse
        }
        for reference in outcome.artifacts:
            captured = reuse_by_path.get(reference.reference)
            if captured is not None and captured.sha256 != reference.sha256:
                raise RecorderStateError(
                    "A reused outcome artifact hash differs from capture evidence."
                )

    bundle_artifacts: dict[str, ArtifactRecord] = {}
    for event in events:
        if event.event_type is not EventType.ARTIFACT_CAPTURED:
            continue
        raw_artifact = event.payload.get("artifact")
        if isinstance(raw_artifact, dict):
            artifact = ArtifactRecord.from_dict(raw_artifact)
            bundle_artifacts[artifact.relative_path] = artifact
    if manifest.schema_version == "1.9.0" and manifest.task.primary_artifact_role is not None:
        from experiment.cooperation import validate_cooperative_evidence
        try:
            target = validate_cooperative_evidence(manifest, events)
        except ValueError as exc:
            raise RecorderStateError("Invalid cooperative outcome evidence.") from exc
        selected = [a for a in bundle_artifacts.values() if a.artifact_id == target]
        expected = [(a.relative_path, a.sha256) for a in selected]
        if [(a.reference, a.sha256) for a in outcome.artifacts] != expected:
            raise RecorderStateError("Outcome must reference the final cooperative candidate.")
    if outcome.grader_results:
        # Outcome validation is also used by the inspector, which supplies only
        # parsed records. File and hash validation remains at the writer and
        # inspector boundaries where the bundle path is available.
        for artifact_reference in outcome.artifacts:
            captured = bundle_artifacts.get(artifact_reference.reference)
            if captured is None:
                raise RecorderStateError(
                    "A grader-linked outcome references an uncaptured artifact."
                )
            if (
                captured.sha256 != artifact_reference.sha256
                or captured.disposition is not outcome.artifact_disposition
            ):
                raise RecorderStateError(
                    "Outcome disposition or hash differs from artifact capture evidence."
                )
        if (
            outcome.artifact_disposition is ArtifactDisposition.MISSING
            and any(
                artifact.role.value in manifest.task.expected_artifact_roles
                for artifact in bundle_artifacts.values()
            )
        ):
            raise RecorderStateError(
                "A missing grader-linked outcome conflicts with captured artifacts."
            )

    event_indices = {event.event_index for event in events}
    referenced_indices = set(outcome.evidence_event_indices)
    for artifact in outcome.artifacts:
        referenced_indices.update(artifact.producing_event_indices)
    missing_indices = referenced_indices - event_indices
    if missing_indices:
        missing = ", ".join(str(index) for index in sorted(missing_indices))
        raise RecorderStateError(
            f"Outcome references event indices absent from the bundle: {missing}."
        )


def validate_outcome_grader_files(
    bundle_path: str | Path,
    manifest: RunManifest,
    events: list[EventRecord],
    outcome: OutcomeRecord,
) -> tuple[GraderResult, ...]:
    """Validate every hash-linked grader result used by an aggregate outcome.

    Args:
        bundle_path: Run bundle containing immutable evaluation evidence.
        manifest: Parsed authoritative run manifest.
        events: Complete parsed runtime event stream.
        outcome: Aggregate outcome whose result references should resolve.

    Returns:
        Parsed grader results in the outcome's declared order.

    Why:
        Schema validation cannot read referenced files. Writers and inspectors
        use this shared check so a modified or substituted grader result cannot
        remain attached to an otherwise valid outcome.
    """
    bundle = Path(bundle_path)
    results: list[GraderResult] = []
    result_directory = bundle / "evaluation" / "grader-results"
    stored_result_ids: set[str] = set()
    if result_directory.exists():
        try:
            stored_result_ids = {
                path.stem
                for path in result_directory.iterdir()
                if path.is_file()
                and path.suffix == ".json"
                and not path.name.startswith(".")
            }
        except OSError as exc:
            raise RecorderStateError(
                "The grader-result directory is unreadable."
            ) from exc
    referenced_result_ids = {
        reference.result_id for reference in outcome.grader_results
    }
    if stored_result_ids != referenced_result_ids:
        raise RecorderStateError(
            "Outcome must reference exactly the stored grader results."
        )
    for reference in outcome.grader_results:
        path = bundle / Path(reference.reference)
        try:
            content = path.read_bytes()
        except OSError as exc:
            raise RecorderStateError(
                f"Outcome grader result is missing or unreadable: {path}."
            ) from exc
        if hashlib.sha256(content).hexdigest() != reference.sha256:
            raise RecorderStateError(
                "Outcome grader result hash differs from stored evidence."
            )
        try:
            result = GraderResult.from_json(content.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise RecorderStateError("Outcome grader result is invalid.") from exc
        if result.result_id != reference.result_id:
            raise RecorderStateError(
                "Outcome grader result identity differs from its reference."
            )
        validate_grader_result_for_bundle(manifest, events, result)
        result_evaluated_at = datetime.fromisoformat(
            result.evaluated_at.replace("Z", "+00:00")
        )
        outcome_evaluated_at = datetime.fromisoformat(
            outcome.evaluated_at.replace("Z", "+00:00")
        )
        if result_evaluated_at > outcome_evaluated_at:
            raise RecorderStateError(
                "Outcome evaluated_at cannot precede a linked grader result."
            )
        results.append(result)

    if outcome.grader_results:
        expected_usage = EvaluationUsage(
            provider_calls=sum(item.usage.provider_calls for item in results),
            input_tokens=sum(item.usage.input_tokens for item in results),
            output_tokens=sum(item.usage.output_tokens for item in results),
            estimated_cost_usd=sum(
                item.usage.estimated_cost_usd for item in results
            ),
        )
        if outcome.evaluation_usage != expected_usage:
            raise RecorderStateError(
                "Outcome evaluation usage does not reconcile with grader results."
            )
        critical_failure = any(
            criterion.critical
            and criterion.status is CriterionStatus.FAILED
            for result in results
            for criterion in result.criteria
        )
        if (
            critical_failure
            and outcome.status is not EvaluationStatus.FAILURE
        ):
            raise RecorderStateError(
                "A critical grader failure requires a failed outcome."
            )
        criterion_statuses: dict[str, set[CriterionStatus]] = {}
        for result in results:
            for criterion in result.criteria:
                criterion_statuses.setdefault(criterion.criterion_id, set()).add(
                    criterion.status
                )
        unresolved = any(
            CriterionStatus.INVALID_EVIDENCE in statuses
            or (
                CriterionStatus.MISSING_EVIDENCE in statuses
                and CriterionStatus.PASSED not in statuses
                and CriterionStatus.FAILED not in statuses
            )
            for statuses in criterion_statuses.values()
        )
        any_failure = any(
            CriterionStatus.FAILED in statuses
            for statuses in criterion_statuses.values()
        )
        if outcome.status is EvaluationStatus.SUCCESS and (
            any_failure or unresolved
        ):
            raise RecorderStateError(
                "A successful outcome conflicts with grader criterion evidence."
            )
    elif (
        outcome.evaluation_usage is not None
        and outcome.evaluation_usage != EvaluationUsage()
    ):
        raise RecorderStateError(
            "Outcome evaluation usage requires linked grader results."
        )
    return tuple(results)


class RunBundleRecorder:
    """Create and safely update one self-contained experiment run bundle.

    Args:
        run_root: Parent directory under which run-ID directories are created.
        manifest: Valid initial manifest whose lifecycle is ``running``.

    Why:
        Exclusive creation prevents evidence from separate runs being combined.
        Immediate event flushes preserve the chronological prefix after a crash,
        while atomic manifest replacement keeps lifecycle summaries readable.
    """

    def __init__(self, run_root: str | Path, manifest: RunManifest) -> None:
        """Create the manifest and empty event stream before recording work."""
        if not isinstance(manifest, RunManifest):
            raise RecorderStateError("Recorder startup requires a RunManifest.")
        if manifest.lifecycle.state is not RunState.RUNNING:
            raise RecorderStateError(
                "Recorder startup requires a running lifecycle manifest."
            )

        self._manifest = manifest
        self._next_event_index = 1
        self._closed = False
        self._failed = False
        self._finalized = False
        self._captured_artifacts: list[ArtifactRecord] = []
        self._memory_starts: dict[str, EventRecord] = {}
        self._memory_terminals: dict[str, EventRecord] = {}
        self._provider_starts: dict[str, EventRecord] = {}
        self._event_file: TextIO

        root = Path(run_root)
        self.bundle_path = root / manifest.run_id
        self.manifest_path = self.bundle_path / "manifest.json"
        self.events_path = self.bundle_path / "events.jsonl"
        self.artifacts_path = self.bundle_path / "artifacts"
        self.outcome_path = self.bundle_path / "outcome.json"

        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise RecorderWriteError(
                f"Failed to create run root {root}: {exc}"
            ) from exc

        try:
            self.bundle_path.mkdir()
        except FileExistsError as exc:
            raise RunExistsError(
                f"Run bundle already exists for run ID {manifest.run_id}."
            ) from exc
        except OSError as exc:
            raise RecorderWriteError(
                f"Failed to create run bundle {self.bundle_path}: {exc}"
            ) from exc

        _atomic_write_text(self.manifest_path, manifest.to_json() + "\n")
        try:
            self.artifacts_path.mkdir()
        except OSError as exc:
            raise RecorderWriteError(
                f"Failed to create artifact directory {self.artifacts_path}: {exc}"
            ) from exc
        try:
            self._event_file = self.events_path.open(
                "x", encoding="utf-8", newline="\n"
            )
            self._event_file.flush()
            os.fsync(self._event_file.fileno())
        except OSError as exc:
            raise RecorderWriteError(
                f"Failed to create {self.events_path.name}: {exc}"
            ) from exc

    @property
    def manifest(self) -> RunManifest:
        """Return the current in-memory manifest without re-reading the file."""
        return self._manifest

    @property
    def next_event_index(self) -> int:
        """Return the index that the next successful append will receive."""
        return self._next_event_index

    @property
    def failed(self) -> bool:
        """Return whether a persistence error permanently stopped this recorder."""
        return self._failed

    @property
    def captured_artifacts(self) -> tuple[ArtifactRecord, ...]:
        """Return artifact records whose bytes and capture events both persisted."""
        return tuple(self._captured_artifacts)

    def _ensure_active(self) -> None:
        """Reject writes after failure, finalization, or explicit closure."""
        if self._failed:
            raise RecorderStateError("Recorder is failed and cannot accept events.")
        if self._finalized:
            raise RecorderStateError("Recorder is finalized and cannot accept events.")
        if self._closed:
            raise RecorderStateError("Recorder is closed and cannot accept events.")

    def _mark_failed(self) -> None:
        """Permanently stop the recorder after a persistence failure."""
        self._failed = True
        try:
            self._event_file.close()
        except OSError:
            pass
        self._closed = True

    def _validate_memory_links(self, event: EventRecord) -> None:
        """Reject inconsistent operation links before recording authorizes effects.

        Args:
            event: Locally validated event proposed for durable append.

        Why:
            Only previously synchronized records may authorize memory application.
            Offline inspection remains independent of these live registries.
        """
        if self._manifest.schema_version not in {"1.7.0", "1.8.0", "1.9.0"}:
            return
        payload = event.payload
        if event.event_type is EventType.MEMORY_OPERATION:
            expected = {"name": self._manifest.memory.policy_name,
                        "version": self._manifest.memory.policy_version}
            if payload["memory_policy"] != expected:
                raise SchemaValidationError("Memory policy differs from manifest.")
            if event.operation_id in self._provider_starts:
                raise SchemaValidationError("Memory/provider operation identity collision.")
            if payload["phase"] == "started":
                if event.operation_id in self._memory_starts:
                    raise SchemaValidationError("Duplicate memory start.")
            else:
                start = self._memory_starts.get(event.operation_id)
                if start is None or event.operation_id in self._memory_terminals:
                    raise SchemaValidationError("Missing start or duplicate memory terminal.")
                if start.actor_id != event.actor_id or any(
                    start.payload.get(key) != payload.get(key)
                    for key in ("operation_type", "scope", "purpose", "memory_policy")
                ):
                    raise SchemaValidationError("Memory operation identity changed.")
        if event.event_type is not EventType.MODEL_OPERATION_STARTED:
            return
        if event.operation_id in self._memory_starts or event.operation_id in self._provider_starts:
            raise SchemaValidationError("Duplicate provider operation identity.")
        application = payload["memory_application"]
        parent_id = payload.get("parent_operation_id")
        if parent_id is not None:
            parent = self._provider_starts.get(parent_id)
            if (parent is None or parent.actor_id != event.actor_id
                    or parent.payload.get("memory_application") != application):
                raise SchemaValidationError("Follow-up memory differs from its parent.")
        if application["mode"] != "retrieved":
            return
        retrieval = self._memory_terminals.get(application["operation_id"])
        if (retrieval is None or retrieval.actor_id != event.actor_id
                or retrieval.payload.get("operation_type") != "retrieve"
                or retrieval.payload.get("status") != "completed"):
            raise SchemaValidationError("Provider lacks completed recipient retrieval.")
        source = retrieval.payload
        if (application["text"] != source["contribution_text"]
                or application["sha256"] != source["contribution_sha256"]
                or payload["memory_item_references"] != source["records_read"]
                or payload["memory_rendered_bytes"] != source["rendered_bytes"]):
            raise SchemaValidationError("Provider memory differs from retrieval.")
        if any(ref["scope"] == "personal" and ref.get("owner_id") != event.actor_id
               for ref in source["records_read"]):
            raise SchemaValidationError("Personal memory belongs to another recipient.")

    def record_event(
        self,
        event_type: EventType,
        payload: dict[str, JsonValue],
        *,
        actor_id: str | None = None,
        operation_id: str | None = None,
        timestamp: str | None = None,
    ) -> EventRecord:
        """Validate, index, append, flush, and return one event.

        Args:
            event_type: Controlled event vocabulary member.
            payload: Event-specific JSON-compatible observable values.
            actor_id: Optional agent or runtime actor identity.
            operation_id: Optional identity linking related operation events.
            timestamp: Optional UTC timestamp, primarily for deterministic tests.

        Returns:
            The exact EventRecord written to ``events.jsonl``.

        Why:
            The recorder assigns indices at the persistence boundary so callers
            cannot create collisions or gaps between successful appends.
        """
        self._ensure_active()
        try:
            event = EventRecord(
                run_id=self._manifest.run_id,
                event_index=self._next_event_index,
                timestamp=timestamp or _utc_now(),
                event_type=event_type,
                payload=payload,
                actor_id=actor_id,
                operation_id=operation_id,
                schema_version=self._manifest.schema_version,
            )
            self._validate_memory_links(event)
        except SchemaValidationError as exc:
            self._mark_failed()
            raise RecorderStateError("Event validation failed. Recording stopped.") from exc
        try:
            self._event_file.write(event.to_json() + "\n")
            self._event_file.flush()
            os.fsync(self._event_file.fileno())
        except OSError as exc:
            self._mark_failed()
            raise RecorderWriteError(
                f"Failed to append {self.events_path.name}: {exc}"
            ) from exc
        if self._manifest.schema_version in {"1.7.0", "1.8.0", "1.9.0"}:
            if event.event_type is EventType.MEMORY_OPERATION:
                registry = self._memory_starts if payload["phase"] == "started" else self._memory_terminals
                registry[event.operation_id] = event
            elif event.event_type is EventType.MODEL_OPERATION_STARTED:
                self._provider_starts[event.operation_id] = event
        self._next_event_index += 1
        return event

    def capture_artifact(
        self,
        artifact: ArtifactRecord,
        content: bytes,
        *,
        actor_id: str | None = None,
    ) -> EventRecord:
        """Write validated bytes before appending their artifact-capture event.

        Args:
            artifact: Complete metadata for the artifact to publish.
            content: Exact bytes that must match the record length and SHA-256.
            actor_id: Optional producing agent or runtime identity.

        Returns:
            The artifact_captured event written after durable byte publication.

        Why:
            One recorder-owned boundary guarantees that no capture event can claim
            bytes that were never stored. A file-write failure is recorded when
            possible, then permanently blocks every later recorder operation.
        """
        self._ensure_active()
        if not isinstance(artifact, ArtifactRecord):
            raise RecorderStateError(
                "Artifact capture requires an ArtifactRecord."
            )
        if not isinstance(content, bytes):
            raise RecorderStateError("Artifact content must be exact bytes.")
        if artifact.run_id != self._manifest.run_id:
            raise RecorderStateError(
                "Artifact run_id does not match the recorder manifest."
            )
        if artifact.task_instance_id != self._manifest.identity.task_instance_id:
            raise RecorderStateError(
                "Artifact task_instance_id does not match the recorder manifest."
            )
        if artifact.byte_length != len(content):
            raise RecorderStateError(
                "Artifact byte_length does not match the supplied bytes."
            )
        if artifact.sha256 != hashlib.sha256(content).hexdigest():
            raise RecorderStateError(
                "Artifact sha256 does not match the supplied bytes."
            )
        artifact_path = self.bundle_path / Path(artifact.relative_path)
        try:
            _exclusive_write_bytes(artifact_path, content)
        except RecorderWriteError as write_error:
            try:
                self.record_event(
                    EventType.ARTIFACT_CAPTURE_FAILED,
                    {
                        "artifact_id": artifact.artifact_id,
                        "role": artifact.role.value,
                        "failure_kind": ArtifactCaptureFailureKind.WRITE_FAILURE.value,
                    },
                    actor_id=actor_id,
                    operation_id=artifact.producing_model_operation_id,
                    timestamp=artifact.captured_at,
                )
            except RecorderError:
                pass
            self._mark_failed()
            raise write_error
        event = self.record_event(
            EventType.ARTIFACT_CAPTURED,
            {"artifact": artifact.to_dict()},
            actor_id=actor_id,
            operation_id=artifact.producing_model_operation_id,
            timestamp=artifact.captured_at,
        )
        self._captured_artifacts.append(artifact)
        return event

    def finalize(self, lifecycle: LifecycleSummary) -> RunManifest:
        """Atomically publish a finished lifecycle and close the event stream.

        Args:
            lifecycle: Valid finished lifecycle containing termination facts.

        Returns:
            The finalized RunManifest written to disk.

        Why:
            Keeping finalization separate from event creation lets the runtime
            record its final observable event first, then publish one consistent
            lifecycle summary without rewriting the event history.
        """
        self._ensure_active()
        if not isinstance(lifecycle, LifecycleSummary):
            raise RecorderStateError(
                "Recorder finalization requires a LifecycleSummary."
            )
        if lifecycle.state is not RunState.FINISHED:
            raise RecorderStateError(
                "Recorder finalization requires a finished lifecycle."
            )
        initial_lifecycle = self._manifest.lifecycle
        if lifecycle.started_at != initial_lifecycle.started_at:
            raise RecorderStateError(
                "Final lifecycle started_at must match the initial manifest."
            )
        if (
            lifecycle.requested_shutdown_stages
            != initial_lifecycle.requested_shutdown_stages
        ):
            raise RecorderStateError(
                "Final requested shutdown stages must match the initial manifest."
            )

        finalized = replace(self._manifest, lifecycle=lifecycle)
        try:
            _atomic_write_text(self.manifest_path, finalized.to_json() + "\n")
        except RecorderWriteError:
            self._mark_failed()
            raise

        self._manifest = finalized
        self._finalized = True
        self.close()
        return finalized

    def close(self) -> None:
        """Close the event stream without changing lifecycle facts."""
        if self._closed:
            return
        try:
            self._event_file.close()
        except OSError as exc:
            self._mark_failed()
            raise RecorderWriteError(
                f"Failed to close {self.events_path.name}: {exc}"
            ) from exc
        self._closed = True

    def __enter__(self) -> "RunBundleRecorder":
        """Return this recorder for explicit context-managed use."""
        return self

    def __exit__(self, _exc_type, _exc, _traceback) -> None:
        """Close resources while preserving a running manifest on interruption."""
        self.close()
