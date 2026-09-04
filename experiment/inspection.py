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
from typing import Any, Iterable
from urllib.parse import unquote, urlparse

from experiment.recorder import RecorderStateError, validate_outcome_for_bundle
from experiment.schema import (
    EventRecord,
    EventType,
    OutcomeRecord,
    RunManifest,
    RunState,
    SchemaValidationError,
    ShutdownStageStatus,
    TerminationReason,
)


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


def inspect_run_bundle(path: str | Path) -> RunInspection:
    """Inspect one run bundle and return a non-mutating integrity report.

    Args:
        path: Bundle directory or path to its manifest or event stream.

    Returns:
        A bounded report classified as valid, incomplete, or invalid.

    Why:
        Schema validation proves individual records are shaped correctly. This
        function adds the cross-record checks needed before research comparison,
        evaluation, or downstream data curation.
    """
    bundle = _bundle_directory(path)
    issues: list[InspectionIssue] = []
    manifest: RunManifest | None = None
    outcome: OutcomeRecord | None = None
    events: list[EventRecord] = []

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
    _validate_turn_provenance(events, successful_models, issues)
    _validate_operation_references(events, issues)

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
            _validate_artifacts(bundle, outcome, issues)

    record_values: list[tuple[str, Any]] = []
    if manifest is not None:
        record_values.append(("manifest", manifest.to_dict()))
    record_values.extend(
        (f"events[{event.event_index}]", event.to_dict()) for event in events
    )
    if outcome is not None:
        record_values.append(("outcome", outcome.to_dict()))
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
        outcome_status=outcome.status.value if outcome is not None else None,
        issues=tuple(issues),
    )


def _format_report(report: RunInspection) -> str:
    """Render a bounded human-readable report without recorded model content."""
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
