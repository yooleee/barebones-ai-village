"""Persist Phase 2 manifests and append-only event streams as run bundles.

The recorder owns filesystem durability and indexing. It does not decide which
events occur or interpret their meaning. Runtime integration belongs to Phase 2
Unit 3.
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
    ArtifactDisposition,
    EvaluationStatus,
    EventRecord,
    EventType,
    JsonValue,
    LifecycleSummary,
    OutcomeRecord,
    RunManifest,
    RunState,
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


def _exclusive_write_text(path: Path, content: str) -> None:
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
        raise OutcomeExistsError(f"Outcome already exists at {path}.") from exc
    except OSError as exc:
        raise RecorderWriteError(f"Failed to write {path.name}: {exc}") from exc
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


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

    validate_outcome_for_bundle(manifest, events, outcome)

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
        prior_references = set(manifest.task.prior_references or [])
        undeclared_references = {
            artifact.reference
            for artifact in outcome.artifacts
            if artifact.reference not in prior_references
        }
        if undeclared_references:
            undeclared = ", ".join(sorted(undeclared_references))
            raise RecorderStateError(
                "Every reused artifact must match a declared prior reference. "
                f"Undeclared: {undeclared}."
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
        self._event_file: TextIO

        root = Path(run_root)
        self.bundle_path = root / manifest.run_id
        self.manifest_path = self.bundle_path / "manifest.json"
        self.events_path = self.bundle_path / "events.jsonl"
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
        event = EventRecord(
            run_id=self._manifest.run_id,
            event_index=self._next_event_index,
            timestamp=timestamp or _utc_now(),
            event_type=event_type,
            payload=payload,
            actor_id=actor_id,
            operation_id=operation_id,
        )
        try:
            self._event_file.write(event.to_json() + "\n")
            self._event_file.flush()
            os.fsync(self._event_file.fileno())
        except OSError as exc:
            self._mark_failed()
            raise RecorderWriteError(
                f"Failed to append {self.events_path.name}: {exc}"
            ) from exc
        self._next_event_index += 1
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
