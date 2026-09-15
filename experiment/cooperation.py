"""Define cooperative action syntax and independently replay candidate evidence.

The grammar is provider-free and shared by runtime and inspection. Discussion and
review bodies are opaque text. Artifact bytes remain owned by artifacts.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


COOPERATIVE_PROTOCOL_VERSION = "1.0"
UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
HASH_PATTERN = r"[0-9a-f]{64}"


@dataclass(frozen=True)
class TaskAction:
    """Hold one parsed action or a rejection without inferred intent."""

    kind: str
    artifact_id: str | None = None
    sha256: str | None = None
    logical_reference: str | None = None
    error: str | None = None


def parse_task_action(message: str) -> TaskAction:
    """Parse one complete formal response without extracting embedded controls.

    Args:
        message: Complete provider text, with only boundary whitespace ignored.
    Returns:
        An action, or an invalid action with an explicit error code.
    Why:
        Giving discussion precedence makes quoted artifacts and controls inert.
        Each participant chooses an action using the same grammar.
    """
    from experiment.artifacts import ArtifactSubmissionError, parse_artifact_submission

    text = message.strip()
    header, _, body = text.partition("\n")
    if header.strip() == "[DISCUSS]":
        return TaskAction("discuss") if body.strip() else TaskAction("invalid", error="empty_discussion")
    review = re.fullmatch(rf"\[REVIEW candidate=({UUID_PATTERN}) sha256=({HASH_PATTERN})\]", header.strip())
    if review:
        if not body.strip():
            return TaskAction("invalid", error="empty_review")
        return TaskAction("review", review[1], review[2])
    control = re.fullmatch(rf"\[(APPROVE|WITHDRAW) candidate=({UUID_PATTERN}) sha256=({HASH_PATTERN})\]", text)
    if control:
        return TaskAction(control[1].lower(), control[2], control[3])
    reuse = re.fullmatch(rf"\[REUSE_ARTIFACT reference=([^\s\[\]]+) artifact=({UUID_PATTERN}) sha256=({HASH_PATTERN})\]", text)
    if reuse:
        return TaskAction("reuse", reuse[2], reuse[3], reuse[1])
    try:
        submission = parse_artifact_submission(text)
    except ArtifactSubmissionError:
        return TaskAction("invalid", error="malformed_submission")
    if submission is not None:
        return TaskAction("submit")
    return TaskAction("invalid", error="malformed_action")


def validate_cooperative_evidence(manifest, events) -> str | None:
    """Replay formal turns and return the independently checked evaluation target.

    Args:
        manifest: Authoritative run contract, including evidence version and roster.
        events: Ordered durable events, including exact source turns and captures.
    Returns:
        Final candidate ID, or None when none exists or this is a historical run.
    Raises:
        ValueError: Recorded effects disagree with the source messages or target.
    Why:
        Runtime labels alone cannot establish attributed review, approval, or which
        revision should be graded. Historical bundles retain their original rules.
    """
    from hashlib import sha256
    from experiment.artifacts import parse_artifact_submission
    from experiment.schema import ArtifactRecord, EventType, RunState

    if manifest.schema_version != "1.9.0" or manifest.task.primary_artifact_role is None:
        return None
    roster = {agent.agent_id for agent in manifest.execution.agents}
    current = None
    approvals = set()
    expected_effects = []
    effect_types = {
        EventType.ARTIFACT_CANDIDATE_SELECTED,
        EventType.CANDIDATE_APPROVALS_INVALIDATED,
        EventType.CANDIDATE_APPROVAL_RECORDED,
        EventType.CANDIDATE_APPROVAL_WITHDRAWN,
        EventType.TASK_ACTION_RECORDED,
    }
    turns = [event for event in events if event.event_type is EventType.TURN_COMMITTED]
    operations = {event.operation_id: event for event in events
                  if event.event_type is EventType.MODEL_OPERATION_FINISHED}
    accounted_captures = set()
    for position, turn in enumerate(turns):
        if turn.payload.get("role") != "assistant":
            continue
        actor = turn.actor_id
        if actor not in roster or turn.payload.get("agent_id") != actor:
            raise ValueError("Cooperative turn actor differs from the roster or source.")
        text = turn.payload.get("content")
        if not isinstance(text, str):
            raise ValueError("Cooperative turn lacks complete text.")
        operation = operations.get(turn.payload.get("producing_model_operation_id"))
        if (operation is None or operation.event_index >= turn.event_index or operation.actor_id != actor
                or operation.payload.get("normalized_output") != text
                or not isinstance(operation.payload.get("raw_text"), str)
                or operation.payload["raw_text"].strip() != text):
            raise ValueError("Cooperative turn differs from whole provider output.")
        boundary = turns[position + 1].event_index if position + 1 < len(turns) else float("inf")
        segment = [event for event in events if turn.event_index < event.event_index < boundary]
        captures = [event for event in segment if event.event_type is EventType.ARTIFACT_CAPTURED]
        action = parse_task_action(text)
        reason = action.error
        if len(captures) > 1 or (captures and action.kind not in {"submit", "reuse"}):
            raise ValueError("Only a submission or reuse can capture one artifact.")
        if action.kind == "reuse" and current is not None:
            reason = "candidate_already_exists"
            if captures:
                raise ValueError("Reuse cannot replace an existing candidate.")
        elif action.kind in {"submit", "reuse"}:
            if not captures:
                reason = "capture_rejected"
                if not any(e.event_type is EventType.ARTIFACT_CAPTURE_FAILED for e in segment):
                    unfinished_last_turn = (
                        manifest.lifecycle.state is RunState.RUNNING
                        and position == len(turns) - 1
                        and not any(e.event_type in effect_types for e in segment)
                    )
                    if unfinished_last_turn:
                        break  # Capture has not yet become an observable success or failure.
                    raise ValueError("Rejected capture lacks failure evidence.")
            else:
                capture = captures[0]
                if any(e.event_type in effect_types and e.event_index < capture.event_index for e in segment):
                    raise ValueError("Candidate effects precede durable artifact capture.")
                artifact = ArtifactRecord.from_dict(capture.payload["artifact"])
                accounted_captures.add(capture.event_index)
                if (capture.actor_id != actor or artifact.producing_event_indices != [turn.event_index]
                        or artifact.producing_model_operation_id != operation.operation_id):
                    raise ValueError("Artifact capture lacks exact actor and turn provenance.")
                expected_role = manifest.task.primary_artifact_role
                if expected_role not in manifest.task.expected_artifact_roles and len(manifest.task.expected_artifact_roles) == 1:
                    expected_role = manifest.task.expected_artifact_roles[0]
                if artifact.role.value != expected_role:
                    raise ValueError("Captured role differs from the authoritative task contract.")
                if action.kind == "submit":
                    parsed = parse_artifact_submission(text)
                    if sha256(parsed.canonical_bytes).hexdigest() != artifact.sha256:
                        raise ValueError("Captured bytes differ from the submitted whole message.")
                else:
                    bindings = manifest.task.prior_artifact_bindings or []
                    binding = next((b for b in bindings if b.logical_reference == action.logical_reference), None)
                    if (binding is None or binding.source_artifact_id != action.artifact_id
                            or binding.sha256 != action.sha256 or artifact.sha256 != action.sha256
                            or artifact.disposition.value != "reused"
                            or not any(link.relation.value == "reuses"
                                       and link.source_run_id == binding.source_run_id
                                       and link.source_artifact_id == action.artifact_id
                                       and link.source_sha256 == action.sha256 for link in artifact.lineage)):
                        raise ValueError("Reuse capture differs from its authorized source control.")
                if current is None or current.sha256 != artifact.sha256:
                    if current is not None and approvals:
                        expected_effects.append((EventType.CANDIDATE_APPROVALS_INVALIDATED, None, {
                            "prior_artifact_id": current.artifact_id, "prior_sha256": current.sha256,
                            "replacement_artifact_id": artifact.artifact_id,
                            "replacement_sha256": artifact.sha256,
                            "invalidated_agent_ids": sorted(approvals),
                        }))
                    expected_effects.append((EventType.ARTIFACT_CANDIDATE_SELECTED, None, {
                        "artifact_id": artifact.artifact_id, "sha256": artifact.sha256,
                        "round": turn.payload["round"],
                        "replaced_artifact_id": current.artifact_id if current else None,
                    }))
                    current = artifact
                    approvals.clear()
        elif action.kind in {"review", "approve", "withdraw"}:
            if current is None:
                reason = "no_candidate"
            elif (action.artifact_id, action.sha256) != (current.artifact_id, current.sha256):
                reason = "stale_candidate"
            elif action.kind == "withdraw" and actor not in approvals:
                reason = "not_approved"
            elif action.kind == "approve" and actor not in approvals:
                approvals.add(actor)
                expected_effects.append((EventType.CANDIDATE_APPROVAL_RECORDED, actor, {
                    "artifact_id": current.artifact_id, "sha256": current.sha256,
                    "source_event_index": turn.event_index,
                }))
            elif action.kind == "withdraw":
                approvals.remove(actor)
                expected_effects.append((EventType.CANDIDATE_APPROVAL_WITHDRAWN, actor, {
                    "artifact_id": current.artifact_id, "sha256": current.sha256,
                    "source_event_index": turn.event_index,
                }))
        expected_effects.append((EventType.TASK_ACTION_RECORDED, actor, {
            "protocol_version": COOPERATIVE_PROTOCOL_VERSION,
            "source_event_index": turn.event_index,
            "kind": action.kind, "artifact_id": action.artifact_id, "sha256": action.sha256,
            "logical_reference": action.logical_reference,
            "status": "rejected" if reason else "accepted", "reason": reason,
        }))
    observed = [(e.event_type, e.actor_id, e.payload) for e in events if e.event_type in effect_types]
    # A crash can leave a valid prefix of effects after a durable source turn.
    comparison = expected_effects if manifest.lifecycle.state is RunState.FINISHED else expected_effects[:len(observed)]
    if observed != comparison:
        raise ValueError("Cooperative effects disagree with attributed source turns.")
    if accounted_captures != {e.event_index for e in events if e.event_type is EventType.ARTIFACT_CAPTURED}:
        raise ValueError("An artifact capture has no cooperative submission source.")
    targets = [e for e in events if e.event_type is EventType.EVALUATION_TARGET_SELECTED]
    started = any(e.event_type is EventType.RUN_STARTED for e in events)
    expected_target = {"protocol_version": COOPERATIVE_PROTOCOL_VERSION,
                       "artifact_id": current.artifact_id if current else None,
                       "sha256": current.sha256 if current else None}
    if manifest.lifecycle.state is RunState.FINISHED and started and len(targets) != 1:
        raise ValueError("Finished cooperative session lacks one evaluation target.")
    if targets:
        if not started or len(targets) != 1 or targets[0].payload != expected_target or targets[0].actor_id is not None:
            raise ValueError("Final evaluation target differs from the last selected candidate.")
        prior_indices = [e.event_index for e in events
                         if e.event_type in effect_types | {EventType.TURN_COMMITTED, EventType.ARTIFACT_CAPTURED}]
        if prior_indices and targets[0].event_index <= max(prior_indices):
            raise ValueError("Evaluation target precedes the final cooperative effects.")
        finishes = [e for e in events if e.event_type is EventType.RUN_FINISHED]
        if finishes and targets[0].event_index >= finishes[-1].event_index:
            raise ValueError("Evaluation target must precede run finalization.")
        if manifest.lifecycle.state is RunState.FINISHED and not finishes:
            raise ValueError("Finished cooperative session lacks finalization evidence.")
    return current.artifact_id if current else None
