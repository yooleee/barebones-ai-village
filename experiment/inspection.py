"""Inspect a run bundle without mutating or repairing its recorded evidence.

The inspector validates relationships that individual schema records cannot see,
then returns a bounded summary suitable for people, tests, and local automation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable
from urllib.parse import unquote, urlparse

from experiment.recorder import (
    RecorderStateError,
    validate_grader_result_for_bundle,
    validate_outcome_for_bundle,
    validate_outcome_grader_files,
)
from experiment.schema import (
    ArtifactCaptureFailureKind,
    ArtifactDisposition,
    ArtifactLineageRelation,
    ArtifactRecord,
    ArtifactRole,
    EventRecord,
    EventType,
    GraderResult,
    OutcomeRecord,
    RunManifest,
    RunState,
    SchemaValidationError,
    ShutdownStageStatus,
    TerminationReason,
)


if TYPE_CHECKING:
    from experiment.autonomy_inspection import AutonomyInspection


class InspectionStatus(str, Enum):
    """Classify a bundle as complete, recoverably incomplete, or invalid."""

    VALID = "valid"
    INCOMPLETE = "incomplete"
    INVALID = "invalid"


class IssueSeverity(str, Enum):
    """Separate integrity failures from bounded review warnings."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class InspectionIssue:
    """Describe one inspection finding without reproducing sensitive content."""

    severity: IssueSeverity
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-compatible representation of this finding."""
        return {
            "severity": self.severity.value,
            "code": self.code,
            "message": self.message,
        }


@dataclass(frozen=True)
class RunInspection:
    """Summarize bundle integrity without exposing prompts or model output."""

    bundle_path: Path
    status: InspectionStatus
    run_id: str | None
    lifecycle_state: str | None
    termination_reason: str | None
    event_count: int
    last_valid_event_index: int | None
    model_operations_started: int
    model_operations_finished: int
    model_operations_failed: int
    committed_turns: int
    artifacts_captured: int
    artifact_dispositions: dict[str, int]
    grader_results: int
    evaluation_provider_calls: int
    evaluation_input_tokens: int
    evaluation_output_tokens: int
    evaluation_estimated_cost_usd: float
    outcome_status: str | None
    issues: tuple[InspectionIssue, ...]

    @property
    def valid(self) -> bool:
        """Return whether the bundle is complete and passes every integrity check."""
        return self.status is InspectionStatus.VALID

    def to_dict(self) -> dict[str, Any]:
        """Return a bounded JSON-compatible report for local automation."""
        return {
            "bundle_path": str(self.bundle_path),
            "status": self.status.value,
            "run_id": self.run_id,
            "lifecycle_state": self.lifecycle_state,
            "termination_reason": self.termination_reason,
            "event_count": self.event_count,
            "last_valid_event_index": self.last_valid_event_index,
            "model_operations": {
                "started": self.model_operations_started,
                "finished": self.model_operations_finished,
                "failed": self.model_operations_failed,
            },
            "committed_turns": self.committed_turns,
            "artifacts_captured": self.artifacts_captured,
            "artifact_dispositions": self.artifact_dispositions,
            "evaluation": {
                "grader_results": self.grader_results,
                "provider_calls": self.evaluation_provider_calls,
                "input_tokens": self.evaluation_input_tokens,
                "output_tokens": self.evaluation_output_tokens,
                "estimated_cost_usd": self.evaluation_estimated_cost_usd,
            },
            "outcome_status": self.outcome_status,
            "issues": [issue.to_dict() for issue in self.issues],
        }


_FORBIDDEN_FIELD_NAMES = frozenset(
    {
        "access_token",
        "api_key",
        "authorization",
        "authorization_header",
        "client_secret",
        "webhook_url",
    }
)


def _bundle_directory(path: str | Path) -> Path:
    """Resolve a bundle directory from a directory or one of its record files."""
    source = Path(path)
    return source.parent if source.is_file() else source


def _add_issue(
    issues: list[InspectionIssue],
    severity: IssueSeverity,
    code: str,
    message: str,
) -> None:
    """Append one bounded finding to the in-progress inspection report."""
    issues.append(InspectionIssue(severity, code, message))


def _find_forbidden_fields(value: Any, location: str) -> Iterable[str]:
    """Yield paths whose field names would directly invite secret serialization."""
    if isinstance(value, dict):
        for key, child in value.items():
            child_location = f"{location}.{key}"
            if key.lower() in _FORBIDDEN_FIELD_NAMES:
                yield child_location
            yield from _find_forbidden_fields(child, child_location)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _find_forbidden_fields(child, f"{location}[{index}]")


def _validate_operation_pairs(
    events: list[EventRecord],
    issues: list[InspectionIssue],
    *,
    started_type: EventType,
    finished_type: EventType,
    failed_type: EventType,
    label: str,
    incomplete: bool,
) -> set[str]:
    """Validate start-to-terminal operation relationships and return successes."""
    starts: dict[str, list[EventRecord]] = {}
    terminals: dict[str, list[EventRecord]] = {}
    successful: set[str] = set()
    for event in events:
        if event.event_type not in {started_type, finished_type, failed_type}:
            continue
        if event.operation_id is None:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                f"{label}_operation_missing_id",
                f"A {label} operation event at index {event.event_index} has no operation ID.",
            )
            continue
        target = starts if event.event_type is started_type else terminals
        target.setdefault(event.operation_id, []).append(event)
        if event.event_type is finished_type:
            successful.add(event.operation_id)

    for operation_id, start_events in starts.items():
        if len(start_events) != 1:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                f"duplicate_{label}_operation_start",
                f"{label.capitalize()} operation {operation_id} has multiple start events.",
            )
        terminal_events = terminals.get(operation_id, [])
        if not terminal_events:
            _add_issue(
                issues,
                IssueSeverity.WARNING if incomplete else IssueSeverity.ERROR,
                f"open_{label}_operation",
                f"{label.capitalize()} operation {operation_id} has no terminal event.",
            )
        elif len(terminal_events) != 1:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                f"duplicate_{label}_operation_terminal",
                f"{label.capitalize()} operation {operation_id} has multiple terminal events.",
            )
        elif terminal_events[0].event_index <= start_events[0].event_index:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                f"misordered_{label}_operation",
                f"{label.capitalize()} operation {operation_id} terminates before it starts.",
            )

    for operation_id in terminals.keys() - starts.keys():
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            f"orphan_{label}_operation_terminal",
            f"{label.capitalize()} operation {operation_id} terminates without a start event.",
        )
    return successful


def _validate_memory_evidence(
    manifest: RunManifest, events: list[EventRecord], issues: list[InspectionIssue], *, incomplete: bool,
) -> None:
    """Check strict lifecycle, ownership and retrieval application across records.

    Historical runs retain their original inspection rules. Incomplete operations
    in interrupted bundles remain visible without inventing terminal storage facts.
    """
    if manifest.schema_version not in {"1.7.0", "1.8.0", "1.9.0"}:
        return
    expected_policy = {"name": manifest.memory.policy_name, "version": manifest.memory.policy_version}
    starts = {}
    terminals = {}
    model_ids = {event.operation_id for event in events if event.event_type is EventType.MODEL_OPERATION_STARTED}

    def issue(code: str, message: str) -> None:
        _add_issue(issues, IssueSeverity.ERROR, code, message)

    for event in events:
        if event.schema_version != manifest.schema_version:
            issue("memory_evidence_downgrade", "Strict runs cannot contain historical event envelopes.")
        if event.event_type is not EventType.MEMORY_OPERATION:
            continue
        if event.payload.get("memory_policy") != expected_policy:
            issue("memory_policy_mismatch", "Memory evidence disagrees with the declared policy.")
        target = starts if event.payload.get("phase") == "started" else terminals
        if event.operation_id in target:
            issue("duplicate_memory_operation_phase", "A memory operation phase occurs more than once.")
        target[event.operation_id] = event
        if event.operation_id in model_ids:
            issue("memory_operation_identity_collision", "Memory and provider operations share an identity.")
    for operation_id, start in starts.items():
        terminal = terminals.get(operation_id)
        if terminal is None:
            _add_issue(issues, IssueSeverity.WARNING if incomplete else IssueSeverity.ERROR,
                       "open_memory_operation", "A memory operation has no terminal evidence. Storage may be unknown.")
            continue
        if terminal.event_index <= start.event_index:
            issue("misordered_memory_operation", "Memory operation terminates before its start.")
        if (start.actor_id != terminal.actor_id or any(
                start.payload.get(key) != terminal.payload.get(key)
                for key in ("operation_type", "scope", "purpose", "memory_policy"))):
            issue("memory_operation_identity_mismatch", "Memory start and terminal identities disagree.")
    for operation_id in terminals.keys() - starts.keys():
        issue("orphan_memory_operation_terminal", "Memory terminal evidence has no operation start.")
    for event in events:
        if event.event_type is not EventType.MODEL_OPERATION_STARTED:
            continue
        application = event.payload.get("memory_application", {})
        parent = event.payload.get("parent_operation_id")
        if parent is not None:
            parent_event = next((item for item in events if item.event_type is EventType.MODEL_OPERATION_STARTED and item.operation_id == parent), None)
            if (parent_event is None or parent_event.event_index >= event.event_index
                    or parent_event.actor_id != event.actor_id
                    or parent_event.payload.get("memory_application") != application):
                issue("memory_followup_mismatch", "A tool follow-up substituted its parent's memory contribution.")
        if application.get("mode") != "retrieved":
            continue
        terminal = terminals.get(application.get("operation_id"))
        if terminal is None or terminal.payload.get("operation_type") != "retrieve" or terminal.payload.get("status") != "completed":
            issue("unverified_memory_application", "Provider call lacks a successful retrieval reference.")
            continue
        if terminal.event_index >= event.event_index or terminal.actor_id != event.actor_id:
            issue("memory_application_attribution", "Retrieval must precede the provider call and belong to its recipient.")
        if (application.get("text") != terminal.payload.get("contribution_text")
                or application.get("sha256") != terminal.payload.get("contribution_sha256")
                or event.payload.get("memory_item_references") != terminal.payload.get("records_read")
                or event.payload.get("memory_rendered_bytes") != terminal.payload.get("rendered_bytes")):
            issue("memory_application_mismatch", "Provider memory differs from the completed retrieval.")
        refs = terminal.payload.get("records_read", [])
        if any(ref.get("scope") == "personal" and ref.get("owner_id") != event.actor_id for ref in refs):
            issue("memory_personal_owner_mismatch", "A recipient received another owner's personal memory.")



def _validate_turn_provenance(
    events: list[EventRecord],
    successful_model_operations: set[str],
    issues: list[InspectionIssue],
) -> None:
    """Require committed assistant turns to point to completed model calls."""
    for event in events:
        if event.event_type is not EventType.TURN_COMMITTED:
            continue
        if event.payload.get("role") != "assistant":
            continue
        operation_id = event.payload.get("producing_model_operation_id")
        if not isinstance(operation_id, str) or not operation_id:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "assistant_turn_missing_producer",
                f"Assistant turn at event {event.event_index} has no producing operation.",
            )
        elif operation_id not in successful_model_operations:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "assistant_turn_invalid_producer",
                f"Assistant turn at event {event.event_index} does not reference "
                "a successful model operation.",
            )


def _validate_operation_references(
    events: list[EventRecord],
    issues: list[InspectionIssue],
) -> None:
    """Validate event links to earlier successful model operations."""
    successful_at = {
        event.operation_id: event.event_index
        for event in events
        if event.event_type is EventType.MODEL_OPERATION_FINISHED
        and event.operation_id is not None
    }
    for event in events:
        references: list[Any] = []
        if event.event_type is EventType.MODEL_OPERATION_STARTED:
            parent = event.payload.get("parent_operation_id")
            if parent is not None:
                references.append(parent)
        if event.event_type in {
            EventType.TOOL_OPERATION_STARTED,
            EventType.TOOL_OPERATION_FINISHED,
        }:
            requested_by = event.payload.get("requested_by_operation_id")
            if requested_by is not None:
                references.append(requested_by)
        if event.event_type in {EventType.MEMORY_OPERATION, EventType.SHUTDOWN_STAGE}:
            related = event.payload.get("related_model_operation_ids", [])
            if not isinstance(related, list):
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "invalid_operation_reference_list",
                    f"Event {event.event_index} has a non-list operation reference field.",
                )
                continue
            references.extend(related)

        for reference in references:
            if not isinstance(reference, str) or not reference:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "invalid_operation_reference",
                    f"Event {event.event_index} contains an invalid operation reference.",
                )
            elif reference not in successful_at:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "unknown_operation_reference",
                    f"Event {event.event_index} references a model operation that "
                    "did not finish successfully.",
                )
            elif successful_at[reference] >= event.event_index:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "forward_operation_reference",
                    f"Event {event.event_index} references a model operation that "
                    "had not finished yet.",
                )


def _numeric_payload(
    event: EventRecord,
    field: str,
    issues: list[InspectionIssue],
) -> float | None:
    """Read a nonnegative finite number from an event payload or report an error."""
    value = event.payload.get(field)
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or value < 0
    ):
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "invalid_operation_usage",
            f"Event {event.event_index} has invalid {field} usage data.",
        )
        return None
    return float(value)


def _validate_finished_run(
    manifest: RunManifest,
    events: list[EventRecord],
    issues: list[InspectionIssue],
) -> None:
    """Reconcile the terminal event, usage totals, and shutdown summary."""
    terminal_events = [
        event for event in events if event.event_type is EventType.RUN_FINISHED
    ]
    if manifest.lifecycle.state is RunState.RUNNING:
        if terminal_events:
            _add_issue(
                issues,
                IssueSeverity.WARNING,
                "manifest_finalization_pending",
                "The terminal event exists but the manifest still records a running lifecycle.",
            )
        return

    if len(terminal_events) != 1:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "invalid_terminal_event_count",
            "A finished manifest requires exactly one run_finished event.",
        )
        return
    terminal = terminal_events[0]
    if terminal.event_index != len(events):
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "terminal_event_not_last",
            "The run_finished event must be the final event in a finished bundle.",
        )

    recorded_reason = terminal.payload.get("termination_reason")
    if recorded_reason == "error":
        recorded_reason = TerminationReason.RUNTIME_ERROR.value
    expected_reason = manifest.lifecycle.termination_reason
    if expected_reason is None or recorded_reason != expected_reason.value:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "termination_reason_mismatch",
            "The terminal event and manifest disagree about why the run ended.",
        )
    if terminal.payload.get("completed_rounds") != manifest.lifecycle.completed_rounds:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "completed_rounds_mismatch",
            "The terminal event and manifest disagree about completed rounds.",
        )
    if (
        "final_goal" in terminal.payload
        and terminal.payload["final_goal"] != manifest.lifecycle.final_goal
    ):
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "final_goal_mismatch",
            "The terminal event and manifest disagree about the final goal.",
        )

    finished_operations = [
        event
        for event in events
        if event.event_type is EventType.MODEL_OPERATION_FINISHED
    ]
    total_fields = (
        ("input_tokens", "total_input_tokens"),
        ("output_tokens", "total_output_tokens"),
        ("estimated_cost_usd", "estimated_cost_usd"),
    )
    for operation_field, terminal_field in total_fields:
        if terminal_field not in terminal.payload:
            continue
        values = [
            _numeric_payload(event, operation_field, issues)
            for event in finished_operations
        ]
        recorded_total = terminal.payload.get(terminal_field)
        if any(value is None for value in values):
            continue
        if isinstance(recorded_total, bool) or not isinstance(
            recorded_total, (int, float)
        ):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "invalid_terminal_usage",
                f"The terminal event has invalid {terminal_field} data.",
            )
            continue
        calculated = sum(value for value in values if value is not None)
        if not math.isclose(calculated, float(recorded_total), rel_tol=1e-9, abs_tol=1e-12):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "usage_total_mismatch",
                f"The terminal {terminal_field} does not reconcile with completed "
                "model operations.",
            )

    by_purpose = terminal.payload.get("provider_usage_by_purpose")
    if by_purpose is not None:
        if not isinstance(by_purpose, dict):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "invalid_purpose_usage",
                "The terminal provider usage by purpose must be an object.",
            )
        else:
            starts = {
                event.operation_id: event.payload.get("purpose")
                for event in events
                if event.event_type is EventType.MODEL_OPERATION_STARTED
            }
            expected = {
                "inference": {
                    "calls": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "estimated_cost_usd": 0.0,
                },
                "shutdown": {
                    "calls": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "estimated_cost_usd": 0.0,
                },
                "evaluation": {
                    "calls": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "estimated_cost_usd": 0.0,
                },
            }
            for event in finished_operations:
                operation_purpose = starts.get(event.operation_id)
                bucket = (
                    "inference"
                    if operation_purpose in {"conversation", "tool_followup"}
                    else "shutdown"
                )
                expected[bucket]["calls"] += 1
                for field_name in (
                    "input_tokens",
                    "output_tokens",
                    "estimated_cost_usd",
                ):
                    value = event.payload.get(field_name)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        expected[bucket][field_name] += value
            if by_purpose != expected:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "purpose_usage_mismatch",
                    "Terminal purpose usage does not reconcile with completed model operations.",
                )

    if manifest.lifecycle.termination_reason is TerminationReason.PROVIDER_FAILURE:
        return
    stage_events: dict[str, list[str]] = {}
    for event in events:
        if event.event_type is EventType.SHUTDOWN_STAGE:
            stage = event.payload.get("stage")
            status = event.payload.get("status")
            if isinstance(stage, str) and isinstance(status, str):
                stage_events.setdefault(stage, []).append(status)
    for result in manifest.lifecycle.shutdown_stages:
        statuses = stage_events.get(result.stage.value, [])
        if not statuses:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "shutdown_evidence_missing",
                f"Shutdown stage {result.stage.value} has no supporting event.",
            )
            continue
        aggregate = ShutdownStageStatus.COMPLETED
        if ShutdownStageStatus.FAILED.value in statuses:
            aggregate = ShutdownStageStatus.FAILED
        elif ShutdownStageStatus.SKIPPED.value in statuses:
            aggregate = ShutdownStageStatus.SKIPPED
        if aggregate is not result.status:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "shutdown_status_mismatch",
                f"Shutdown stage {result.stage.value} disagrees with its event evidence.",
            )


def _validate_artifacts(
    bundle: Path,
    outcome: OutcomeRecord,
    issues: list[InspectionIssue],
) -> None:
    """Recompute local artifact hashes and identify remote references as unverified."""
    for artifact in outcome.artifacts:
        parsed = urlparse(artifact.reference)
        windows_drive = (
            len(parsed.scheme) == 1
            and len(artifact.reference) >= 3
            and artifact.reference[1] == ":"
            and artifact.reference[2] in {"/", "\\"}
        )
        if parsed.scheme and parsed.scheme != "file" and not windows_drive:
            _add_issue(
                issues,
                IssueSeverity.WARNING,
                "remote_artifact_unverified",
                "A remote artifact reference could not be hash-verified locally.",
            )
            continue
        artifact_path = (
            Path(unquote(parsed.path))
            if parsed.scheme == "file"
            else Path(artifact.reference)
        )
        if not artifact_path.is_absolute():
            artifact_path = bundle / artifact_path
        try:
            digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        except OSError:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "local_artifact_unreadable",
                "A referenced local artifact is missing or unreadable.",
            )
            continue
        if digest != artifact.sha256:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_hash_mismatch",
                "A referenced local artifact does not match its recorded SHA-256 hash.",
            )


def _validate_captured_artifacts(
    bundle: Path,
    manifest: RunManifest | None,
    events: list[EventRecord],
    successful_model_operations: set[str],
    issues: list[InspectionIssue],
) -> tuple[ArtifactRecord, ...]:
    """Validate capture-event metadata against exact bundle bytes and provenance."""
    records: list[ArtifactRecord] = []
    artifact_ids: set[str] = set()
    relative_paths: set[str] = set()
    event_indices = {event.event_index for event in events}
    capture_paths: set[Path] = set()

    for event in events:
        if event.event_type is EventType.ARTIFACT_CAPTURE_FAILED:
            try:
                ArtifactRole(event.payload.get("role"))
                failure_kind = ArtifactCaptureFailureKind(
                    event.payload.get("failure_kind")
                )
            except (TypeError, ValueError):
                failure_kind = None
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_failure_event_invalid",
                    "An artifact capture failure has invalid role or failure kind.",
                )
            if (
                failure_kind is ArtifactCaptureFailureKind.MISSING_SUBMISSION
                and event.payload.get("disposition")
                != ArtifactDisposition.MISSING.value
            ):
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "missing_artifact_disposition_invalid",
                    "A missing artifact event must record the missing disposition.",
                )
            producer = event.payload.get("producing_event_index")
            if producer is not None and (
                isinstance(producer, bool)
                or not isinstance(producer, int)
                or producer not in event_indices
                or producer >= event.event_index
            ):
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_failure_producer_invalid",
                    "An artifact capture failure does not reference an earlier event.",
                )
            continue
        if event.event_type is not EventType.ARTIFACT_CAPTURED:
            continue
        raw = event.payload.get("artifact")
        try:
            if not isinstance(raw, dict):
                raise SchemaValidationError(
                    "artifact_captured payload must contain an artifact object."
                )
            artifact = ArtifactRecord.from_dict(raw)
        except SchemaValidationError:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_capture_event_invalid",
                "An artifact_captured event contains invalid artifact metadata.",
            )
            continue
        records.append(artifact)
        capture_paths.add(bundle / Path(artifact.relative_path))

        if manifest is not None and manifest.schema_version not in {
            "1.2.0",
            "1.3.0",
            "1.4.0",
            "1.5.0",
            "1.6.0",
            "1.7.0",
            "1.8.0",
            "1.9.0",
        }:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_manifest_version_mismatch",
                "Artifact capture evidence requires a Phase 3 manifest version.",
            )

        if artifact.artifact_id in artifact_ids:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "duplicate_artifact_id",
                "Captured artifact IDs must be unique within a run.",
            )
        artifact_ids.add(artifact.artifact_id)
        if artifact.relative_path in relative_paths:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "duplicate_artifact_path",
                "Captured artifact paths must be unique within a run.",
            )
        relative_paths.add(artifact.relative_path)

        if manifest is not None and (
            artifact.run_id != manifest.run_id
            or artifact.task_instance_id != manifest.identity.task_instance_id
        ):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_identity_mismatch",
                "A captured artifact does not match the bundle run and task identity.",
            )
        if (
            manifest is not None
            and manifest.task.artifact_media_type is not None
            and (
                artifact.media_type != manifest.task.artifact_media_type
                or artifact.serialization_version
                != manifest.task.artifact_serialization_version
            )
        ):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_contract_mismatch",
                "A captured artifact differs from the task media or serialization contract.",
            )
        if artifact.captured_at != event.timestamp:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_timestamp_mismatch",
                "A captured artifact timestamp differs from its capture event.",
            )
        if artifact.producing_model_operation_id != event.operation_id:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_operation_mismatch",
                "A captured artifact and its event disagree about model provenance.",
            )
        for producer in artifact.producing_event_indices:
            if producer not in event_indices or producer >= event.event_index:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_producer_event_invalid",
                    "A captured artifact does not reference an earlier producing event.",
                )
        if (
            artifact.producing_model_operation_id is not None
            and artifact.producing_model_operation_id
            not in successful_model_operations
        ):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_model_producer_invalid",
                "A captured artifact does not reference a successful model operation.",
            )

        artifact_path = bundle / Path(artifact.relative_path)
        try:
            content = artifact_path.read_bytes()
        except OSError:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "captured_artifact_unreadable",
                "A captured artifact file is missing or unreadable.",
            )
            continue
        digest = hashlib.sha256(content).hexdigest()
        if len(content) != artifact.byte_length:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_length_mismatch",
                "A captured artifact byte length differs from its record.",
            )
        if digest != artifact.sha256:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "captured_artifact_hash_mismatch",
                "A captured artifact does not match its recorded SHA-256 hash.",
            )

        relevant_lineage = {
            item.relation: item for item in artifact.lineage
        }
        if artifact.disposition is ArtifactDisposition.REUSED:
            source = relevant_lineage.get(ArtifactLineageRelation.REUSES)
            if (
                source is None
                or artifact.sha256 != source.source_sha256
            ):
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_reuse_invalid",
                    "Reuse must be a byte-identical copy of its declared source.",
                )
        if artifact.disposition is ArtifactDisposition.REVISED:
            source = relevant_lineage.get(ArtifactLineageRelation.REVISES)
            if source is None or artifact.sha256 == source.source_sha256:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_revision_unchanged",
                    "A revision must identify a source and change its exact bytes.",
                )
        if (
            artifact.disposition is ArtifactDisposition.RECONSTRUCTED
            and artifact.producing_model_operation_id is None
        ):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_reconstruction_missing_producer",
                "A reconstruction must identify its producing model operation.",
            )

    artifacts_dir = bundle / "artifacts"
    if manifest is not None and manifest.schema_version in {
        "1.2.0",
        "1.3.0",
        "1.4.0",
        "1.5.0",
        "1.6.0",
        "1.7.0",
        "1.8.0",
            "1.9.0",
    }:
        if not artifacts_dir.is_dir():
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "artifact_directory_missing",
                "A Phase 3 bundle is missing its artifacts directory.",
            )
        else:
            try:
                stored_paths = {
                    path for path in artifacts_dir.iterdir() if path.is_file()
                }
            except OSError:
                stored_paths = set()
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "artifact_directory_unreadable",
                    "The artifacts directory could not be inspected.",
                )
            for orphan in stored_paths - capture_paths:
                if not orphan.name.startswith("."):
                    _add_issue(
                        issues,
                        IssueSeverity.ERROR,
                        "orphan_artifact_file",
                        "An artifact file has no artifact_captured event.",
                    )
    return tuple(records)


def _artifact_disposition_counts(
    artifacts: tuple[ArtifactRecord, ...],
    events: list[EventRecord],
) -> dict[str, int]:
    """Count bounded captured and explicit missing dispositions for reporting."""
    counts: dict[str, int] = {}
    for artifact in artifacts:
        value = artifact.disposition.value
        counts[value] = counts.get(value, 0) + 1
    for event in events:
        if (
            event.event_type is EventType.ARTIFACT_CAPTURE_FAILED
            and event.payload.get("failure_kind")
            == ArtifactCaptureFailureKind.MISSING_SUBMISSION.value
            and event.payload.get("disposition")
            == ArtifactDisposition.MISSING.value
        ):
            counts[ArtifactDisposition.MISSING.value] = (
                counts.get(ArtifactDisposition.MISSING.value, 0) + 1
            )
    return counts


def _load_grader_results(
    bundle: Path,
    manifest: RunManifest | None,
    events: list[EventRecord],
    issues: list[InspectionIssue],
) -> tuple[GraderResult, ...]:
    """Load and validate immutable criterion-level evaluation evidence."""
    result_directory = bundle / "evaluation" / "grader-results"
    if not result_directory.exists():
        return ()
    if not result_directory.is_dir():
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "grader_result_directory_invalid",
            "The grader-result path is not a directory.",
        )
        return ()
    try:
        paths = sorted(path for path in result_directory.iterdir() if path.is_file())
    except OSError:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "grader_result_directory_unreadable",
            "The grader-result directory could not be inspected.",
        )
        return ()

    results: list[GraderResult] = []
    result_ids: set[str] = set()
    for path in paths:
        if path.name.startswith("."):
            continue
        if path.suffix != ".json":
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "unexpected_evaluation_file",
                "The grader-result directory contains an unexpected file.",
            )
            continue
        try:
            result = GraderResult.from_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SchemaValidationError):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "grader_result_unreadable",
                "A grader result is missing or invalid.",
            )
            continue
        results.append(result)
        if path.name != f"{result.result_id}.json":
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "grader_result_path_mismatch",
                "A grader-result filename differs from its recorded identity.",
            )
        if result.result_id in result_ids:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "duplicate_grader_result_id",
                "Grader result IDs must be unique within a run bundle.",
            )
        result_ids.add(result.result_id)
        if manifest is not None:
            try:
                validate_grader_result_for_bundle(manifest, events, result)
            except RecorderStateError:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "grader_result_bundle_mismatch",
                    "A grader result does not match the finalized run evidence.",
                )
    return tuple(results)


def inspect_run_bundle(path: str | Path, *, memory_store=None) -> RunInspection | AutonomyInspection:
    """Inspect one run bundle and return a non-mutating integrity report.

    Args:
        path: Bundle directory or path to its manifest or event stream.
        memory_store: Optional operator-owned SQLite store for schema-2 receipt checks.

    Returns:
        A bounded report classified as valid, incomplete, or invalid.

    Why:
        Schema validation proves individual records are shaped correctly. This
        function adds the cross-record checks needed before research comparison,
        evaluation, or downstream data curation.
    """
    bundle = _bundle_directory(path)
    # Version 2 has independent requests and memory operations, not round turns.
    try:
        header = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        header = {}
    if isinstance(header, dict) and header.get("schema_version") in ("2.0.0", "2.1.0", "2.2.0", "2.3.0"):
        from experiment.autonomy_inspection import inspect_autonomy_bundle
        return inspect_autonomy_bundle(bundle, memory_store=memory_store)
    issues: list[InspectionIssue] = []
    manifest: RunManifest | None = None
    outcome: OutcomeRecord | None = None
    events: list[EventRecord] = []
    grader_results: tuple[GraderResult, ...] = ()

    manifest_path = bundle / "manifest.json"
    events_path = bundle / "events.jsonl"
    outcome_path = bundle / "outcome.json"

    try:
        manifest = RunManifest.from_json(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SchemaValidationError) as exc:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "manifest_unreadable",
            f"manifest.json is missing or invalid: {type(exc).__name__}.",
        )

    try:
        lines = events_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        lines = []
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "events_unreadable",
            f"events.jsonl is missing or unreadable: {type(exc).__name__}.",
        )
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            events.append(EventRecord.from_json(line))
        except SchemaValidationError as exc:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "event_invalid",
                f"Event line {line_number} is invalid: {type(exc).__name__}.",
            )

    if outcome_path.exists():
        try:
            outcome = OutcomeRecord.from_json(outcome_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SchemaValidationError) as exc:
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "outcome_unreadable",
                f"outcome.json is invalid: {type(exc).__name__}.",
            )

    expected_indices = list(range(1, len(events) + 1))
    actual_indices = [event.event_index for event in events]
    if actual_indices != expected_indices:
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "event_index_sequence_invalid",
            "Event indices must be contiguous and ordered from 1.",
        )
    if manifest is not None and any(
        event.run_id != manifest.run_id for event in events
    ):
        _add_issue(
            issues,
            IssueSeverity.ERROR,
            "event_run_id_mismatch",
            "At least one event belongs to a different run ID.",
        )

    incomplete = manifest is not None and manifest.lifecycle.state is RunState.RUNNING
    successful_models = _validate_operation_pairs(
        events,
        issues,
        started_type=EventType.MODEL_OPERATION_STARTED,
        finished_type=EventType.MODEL_OPERATION_FINISHED,
        failed_type=EventType.MODEL_OPERATION_FAILED,
        label="model",
        incomplete=incomplete,
    )
    _validate_operation_pairs(
        events,
        issues,
        started_type=EventType.TOOL_OPERATION_STARTED,
        finished_type=EventType.TOOL_OPERATION_FINISHED,
        failed_type=EventType.TOOL_OPERATION_FAILED,
        label="tool",
        incomplete=incomplete,
    )
    if manifest is not None:
        _validate_memory_evidence(manifest, events, issues, incomplete=incomplete)
    _validate_turn_provenance(events, successful_models, issues)
    _validate_operation_references(events, issues)
    captured_artifacts = _validate_captured_artifacts(
        bundle,
        manifest,
        events,
        successful_models,
        issues,
    )
    if manifest is not None:
        from experiment.cooperation import validate_cooperative_evidence
        try:
            validate_cooperative_evidence(manifest, events)
        except (ValueError, KeyError, TypeError) as exc:
            _add_issue(issues, IssueSeverity.ERROR, "cooperative_evidence_mismatch", str(exc))
    grader_results = _load_grader_results(bundle, manifest, events, issues)

    if manifest is not None:
        _validate_finished_run(manifest, events, issues)
        if outcome is not None:
            try:
                validate_outcome_for_bundle(manifest, events, outcome)
            except RecorderStateError:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "outcome_bundle_mismatch",
                    "The outcome does not satisfy the run identity and task contract.",
                )
            try:
                validate_outcome_grader_files(bundle, manifest, events, outcome)
            except RecorderStateError:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "outcome_grader_evidence_invalid",
                    "The outcome's grader-result evidence is missing or inconsistent.",
                )
            _validate_artifacts(bundle, outcome, issues)
            linked_ids = {item.result_id for item in outcome.grader_results}
            stored_ids = {item.result_id for item in grader_results}
            if linked_ids != stored_ids:
                _add_issue(
                    issues,
                    IssueSeverity.ERROR,
                    "outcome_grader_set_mismatch",
                    "The outcome does not reference exactly the stored grader results.",
                )

    record_values: list[tuple[str, Any]] = []
    if manifest is not None:
        record_values.append(("manifest", manifest.to_dict()))
    record_values.extend(
        (f"events[{event.event_index}]", event.to_dict()) for event in events
    )
    if outcome is not None:
        record_values.append(("outcome", outcome.to_dict()))
    record_values.extend(
        (f"grader_results[{result.result_id}]", result.to_dict())
        for result in grader_results
    )
    for location, value in record_values:
        for forbidden_path in _find_forbidden_fields(value, location):
            _add_issue(
                issues,
                IssueSeverity.ERROR,
                "sensitive_field_recorded",
                f"Forbidden sensitive field name recorded at {forbidden_path}.",
            )

    has_error = any(issue.severity is IssueSeverity.ERROR for issue in issues)
    status = (
        InspectionStatus.INVALID
        if has_error
        else InspectionStatus.INCOMPLETE
        if incomplete
        else InspectionStatus.VALID
    )
    return RunInspection(
        bundle_path=bundle,
        status=status,
        run_id=manifest.run_id if manifest is not None else None,
        lifecycle_state=(
            manifest.lifecycle.state.value if manifest is not None else None
        ),
        termination_reason=(
            manifest.lifecycle.termination_reason.value
            if manifest is not None
            and manifest.lifecycle.termination_reason is not None
            else None
        ),
        event_count=len(events),
        last_valid_event_index=events[-1].event_index if events else None,
        model_operations_started=sum(
            event.event_type is EventType.MODEL_OPERATION_STARTED for event in events
        ),
        model_operations_finished=sum(
            event.event_type is EventType.MODEL_OPERATION_FINISHED for event in events
        ),
        model_operations_failed=sum(
            event.event_type is EventType.MODEL_OPERATION_FAILED for event in events
        ),
        committed_turns=sum(
            event.event_type is EventType.TURN_COMMITTED for event in events
        ),
        artifacts_captured=len(captured_artifacts),
        artifact_dispositions=_artifact_disposition_counts(
            captured_artifacts, events
        ),
        grader_results=len(grader_results),
        evaluation_provider_calls=sum(
            result.usage.provider_calls for result in grader_results
        ),
        evaluation_input_tokens=sum(
            result.usage.input_tokens for result in grader_results
        ),
        evaluation_output_tokens=sum(
            result.usage.output_tokens for result in grader_results
        ),
        evaluation_estimated_cost_usd=sum(
            result.usage.estimated_cost_usd for result in grader_results
        ),
        outcome_status=outcome.status.value if outcome is not None else None,
        issues=tuple(issues),
    )


def _format_report(report: RunInspection | AutonomyInspection) -> str:
    """Render a bounded human-readable report without recorded model content."""
    if hasattr(report, "format_report"):
        return report.format_report()
    lines = [
        f"Bundle: {report.bundle_path}",
        f"Status: {report.status.value}",
        f"Run ID: {report.run_id or 'unavailable'}",
        f"Lifecycle: {report.lifecycle_state or 'unavailable'}",
        f"Termination: {report.termination_reason or 'not recorded'}",
        f"Events: {report.event_count}",
        (
            "Model operations: "
            f"{report.model_operations_started} started, "
            f"{report.model_operations_finished} finished, "
            f"{report.model_operations_failed} failed"
        ),
        f"Committed turns: {report.committed_turns}",
        f"Artifacts captured: {report.artifacts_captured}",
        f"Grader results: {report.grader_results}",
        f"Outcome: {report.outcome_status or 'not evaluated'}",
    ]
    if report.issues:
        lines.append("Issues:")
        lines.extend(
            f"  [{issue.severity.value}] {issue.code}: {issue.message}"
            for issue in report.issues
        )
    return "\n".join(lines)


def cli_main(argv: list[str] | None = None) -> int:
    """Run the local inspector CLI and return a process-compatible exit code."""
    parser = argparse.ArgumentParser(description="Inspect an AI Village run bundle.")
    parser.add_argument("bundle", help="Run-bundle directory or record path.")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the bounded inspection report as JSON.",
    )
    args = parser.parse_args(argv)
    report = inspect_run_bundle(args.bundle)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(_format_report(report))
    return 1 if report.status is InspectionStatus.INVALID else 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
