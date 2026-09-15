"""Expose legacy logs and run bundles through one read-only compatibility view.

The adapter reconstructs only observable fields. Unsupported historical facts
remain ``None`` rather than receiving inferred task, lifecycle, or outcome values.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiment.artifacts import artifact_records_from_events
from experiment.schema import (
    ArtifactDisposition,
    ArtifactRecord,
    EvaluationStatus,
    EventRecord,
    EventType,
    OutcomeRecord,
    RunManifest,
    SchemaValidationError,
    TaskSemantic,
    TerminationReason,
)


@dataclass(frozen=True)
class CompatibleTurn:
    """Represent the common observable turn fields used by the monitor."""

    timestamp: str
    round: int
    turn: int
    role: str
    agent: str | None
    model: str | None
    thinking: str | None
    content: str
    input_tokens: int
    output_tokens: int
    response_format: str | None = None
    raw_response: str | None = None


@dataclass(frozen=True)
class CompatibleRun:
    """Present known run facts while preserving unknown historical fields.

    ``None`` means the source did not record the fact. It never means false,
    empty, unsuccessful, or not applicable.
    """

    source_path: Path
    source_format: str
    session_id: str
    turns: tuple[CompatibleTurn, ...]
    timestamp_start: str | None = None
    timestamp_end: str | None = None
    run_id: str | None = None
    task_definition_id: str | None = None
    task_instance_id: str | None = None
    condition_id: str | None = None
    task_semantic: TaskSemantic | None = None
    run_mode: str | None = None
    termination_reason: TerminationReason | None = None
    evaluation_status: EvaluationStatus | None = None
    artifact_disposition: ArtifactDisposition | None = None
    artifacts: tuple[ArtifactRecord, ...] | None = None


def _legacy_turn(raw: dict[str, Any]) -> CompatibleTurn:
    """Map one historical JSONL object without adding unsupported facts."""
    return CompatibleTurn(
        timestamp=raw["timestamp"],
        round=raw["round"],
        turn=raw["turn"],
        role=raw["role"],
        agent=raw.get("agent"),
        model=raw.get("model"),
        thinking=raw.get("thinking"),
        content=raw["content"],
        input_tokens=raw.get("input_tokens", 0),
        output_tokens=raw.get("output_tokens", 0),
        response_format=raw.get("response_format"),
        raw_response=raw.get("raw_response"),
    )


def load_legacy_session(path: str | Path) -> CompatibleRun:
    """Load one immutable historical session log with unknown metadata.

    Args:
        path: Existing legacy JSONL session file.

    Returns:
        CompatibleRun whose unsupported experiment and outcome fields are None.

    Why:
        Historical logs contain successful turns but no task-instance, condition,
        termination, or evaluator contract. The adapter must not invent them.
    """
    source = Path(path)
    turns = tuple(
        _legacy_turn(json.loads(line))
        for line in source.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    return CompatibleRun(
        source_path=source,
        source_format="legacy_jsonl",
        session_id=source.stem,
        turns=turns,
        timestamp_start=turns[0].timestamp if turns else None,
        timestamp_end=turns[-1].timestamp if turns else None,
    )


def _bundle_turns(events: list[EventRecord]) -> tuple[CompatibleTurn, ...]:
    """Reconstruct committed turns and their producing model metadata."""
    model_by_operation: dict[str, str] = {}
    finish_by_operation: dict[str, EventRecord] = {}
    for event in events:
        if event.operation_id is None:
            continue
        if event.event_type is EventType.MODEL_OPERATION_STARTED:
            model_id = event.payload.get("model_id")
            if isinstance(model_id, str):
                model_by_operation[event.operation_id] = model_id
        elif event.event_type is EventType.MODEL_OPERATION_FINISHED:
            finish_by_operation[event.operation_id] = event

    turns: list[CompatibleTurn] = []
    for event in events:
        if event.event_type is not EventType.TURN_COMMITTED:
            continue
        payload = event.payload
        role = str(payload["role"])
        operation_id = payload.get("producing_model_operation_id")
        finish = (
            finish_by_operation.get(operation_id)
            if isinstance(operation_id, str)
            else None
        )
        response_format = payload.get("response_format")
        raw_response = None
        if finish is not None and response_format in {"recovered", "malformed"}:
            raw = finish.payload.get("raw_text")
            raw_response = raw if isinstance(raw, str) else None
        turns.append(
            CompatibleTurn(
                timestamp=event.timestamp,
                round=int(payload["round"]),
                turn=int(payload["turn"]),
                role=role,
                agent=(
                    str(payload["agent_id"])
                    if role == "assistant" and payload.get("agent_id") is not None
                    else None
                ),
                model=(
                    model_by_operation.get(operation_id)
                    if isinstance(operation_id, str)
                    else None
                ),
                thinking=(
                    str(payload["rationale"])
                    if payload.get("rationale") is not None
                    else None
                ),
                content=str(payload["content"]),
                input_tokens=int(payload.get("input_tokens", 0)),
                output_tokens=int(payload.get("output_tokens", 0)),
                response_format=(
                    str(response_format) if response_format is not None else None
                ),
                raw_response=raw_response,
            )
        )
    return tuple(turns)


def load_run_bundle(path: str | Path) -> CompatibleRun:
    """Load a current manifest, committed turns, and optional outcome read-only.

    Args:
        path: Run-bundle directory or its events.jsonl file.

    Returns:
        CompatibleRun populated from recorded manifest and evaluator facts.

    Why:
        The monitor should consume committed turns without learning the full
        event schema or mistaking provider attempts for visible conversation.
    """
    source = Path(path)
    bundle = source.parent if source.is_file() else source
    manifest = RunManifest.from_json(
        (bundle / "manifest.json").read_text(encoding="utf-8")
    )
    events = [
        EventRecord.from_json(line)
        for line in (bundle / "events.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]
    expected_indices = list(range(1, len(events) + 1))
    actual_indices = [event.event_index for event in events]
    if actual_indices != expected_indices:
        raise SchemaValidationError(
            "Run-bundle event indices must be contiguous and ordered from 1."
        )
    if any(event.run_id != manifest.run_id for event in events):
        raise SchemaValidationError(
            "Run-bundle event run_id must match the manifest run_id."
        )
    outcome_path = bundle / "outcome.json"
    outcome = (
        OutcomeRecord.from_json(outcome_path.read_text(encoding="utf-8"))
        if outcome_path.exists()
        else None
    )
    if outcome is not None and (
        outcome.run_id != manifest.run_id
        or outcome.task_instance_id != manifest.identity.task_instance_id
    ):
        raise SchemaValidationError(
            "Run-bundle outcome identity must match the manifest identity."
        )
    return CompatibleRun(
        source_path=bundle,
        source_format="run_bundle",
        session_id=manifest.run_id,
        turns=_bundle_turns(events),
        timestamp_start=manifest.lifecycle.started_at,
        timestamp_end=manifest.lifecycle.finished_at,
        run_id=manifest.run_id,
        task_definition_id=manifest.identity.task_definition_id,
        task_instance_id=manifest.identity.task_instance_id,
        condition_id=manifest.identity.condition_id,
        task_semantic=manifest.task.semantic,
        run_mode=manifest.execution.run_mode,
        termination_reason=manifest.lifecycle.termination_reason,
        evaluation_status=outcome.status if outcome is not None else None,
        artifact_disposition=(
            outcome.artifact_disposition if outcome is not None else None
        ),
        artifacts=(
            artifact_records_from_events(events)
            if manifest.schema_version
            in {"1.2.0", "1.3.0", "1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0", "1.9.0"}
            else None
        ),
    )


def load_compatible_run(path: str | Path) -> CompatibleRun:
    """Dispatch a legacy JSONL file or current run bundle to its adapter."""
    source = Path(path)
    if source.is_dir() or (
        source.name == "events.jsonl" and (source.parent / "manifest.json").exists()
    ):
        return load_run_bundle(source)
    return load_legacy_session(source)
