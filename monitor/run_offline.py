# =============================================================================
# monitor/run_offline.py
# -----------------------------------------------------------------------------
# Responsible for: The offline batch entry point. Loads each session log, builds
#                  its metadata record, runs the structural detectors, and writes
#                  the detections and metadata to monitor_output/.
# Role in project: The top of the structural-monitor stack and the way to run it
#                  over the whole collection. The same detector library
#                  (monitor/detectors/) will later back a live in-loop monitor;
#                  this module is only the offline driver.
# Pattern: "Offline batch over a shared substrate" — the log is the substrate;
#          this reads it without mutating it and writes derived records beside it.
# Assumptions: Session logs live under logs/<phase>/*.jsonl. Output goes under
#              monitor_output/ (gitignored, regenerable). The raw logs are never
#              modified — detections are keyed by session_id in separate files so
#              they can be regenerated as detectors improve.
# Usage: python -m monitor.run_offline
# =============================================================================

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from experiment.legacy import CompatibleRun, load_compatible_run
from experiment.schema import ArtifactDisposition
from monitor.detectors.structural import run_all
from monitor.loader import TurnEntry, session_id_from_path, turn_entries_from_run
from monitor.records import AgentMeta, Detection, SessionMeta

# Input log directories and output roots, relative to the project root.
LOG_DIRS = [Path("logs")]
RUN_BUNDLE_ROOTS = [Path("data/runs")]
OUT_DETECTIONS = Path("monitor_output/detections")
OUT_META = Path("monitor_output/sessions_meta")


def build_session_meta(
    entries: list[TurnEntry],
    session_id: str,
    source: CompatibleRun | None = None,
) -> SessionMeta:
    """
    Derive a session metadata record from a loaded log.

    Args:
        entries: Loaded session turns, in file order.
        session_id: The session id (filename stem).
        source: Optional compatibility view carrying recorded experiment facts.

    Returns:
        A SessionMeta populated only with facts supported by the source.

    Why:
        Only fields the current logs actually carry are derived. The agent roster
        is the distinct (agent, model) pairs in first-seen order, which is the
        roster that actually participated. rounds_total and turns_total are
        computed so sessions are comparable later. Unsupported historical task,
        run-mode, artifact, and evaluation fields remain None.
    """
    # Distinct (agent, model) pairs in first-seen order. dict preserves insertion
    # order, so this both de-duplicates and keeps the round-robin order.
    seen: dict[str, str | None] = {}
    for e in entries:
        if e.role == "assistant" and e.agent is not None and e.agent not in seen:
            seen[e.agent] = e.model
    agents = [AgentMeta(agent_id=name, model=model) for name, model in seen.items()]

    artifact_disposition = source.artifact_disposition if source else None
    gradeable = (
        artifact_disposition is not ArtifactDisposition.NOT_APPLICABLE
        if artifact_disposition is not None
        else None
    )
    return SessionMeta(
        session_id=session_id,
        timestamp_start=(
            source.timestamp_start
            if source is not None and source.timestamp_start is not None
            else entries[0].timestamp
        ),
        timestamp_end=(
            source.timestamp_end
            if source is not None
            else entries[-1].timestamp
        ),
        run_mode=source.run_mode if source is not None else None,
        agents=agents,
        rounds_total=max((e.round for e in entries), default=0),
        turns_total=len(entries),
        task_id=source.task_definition_id if source is not None else None,
        task_has_gradeable_output=gradeable,
        completion_status=(
            source.evaluation_status.value
            if source is not None and source.evaluation_status is not None
            else None
        ),
    )


def process_session(log_path: Path) -> tuple[SessionMeta, list[Detection]]:
    """
    Load one session log and produce its metadata and detection records.

    Args:
        log_path: Path to a session JSONL file.

    Returns:
        A tuple of (SessionMeta, list of Detection). The detection timestamp is
        stamped once per session so all of a session's detections share it.

    Why:
        Separating "process" (pure, returns records) from "write" (side effect)
        keeps the computation testable and the file I/O in one place.
    """
    source = load_compatible_run(log_path)
    session_id = session_id_from_path(log_path)
    entries = turn_entries_from_run(source)
    meta = build_session_meta(entries, session_id, source)
    detections = run_all(entries, session_id, detected_at=datetime.now().isoformat())
    return meta, detections


def write_outputs(meta: SessionMeta, detections: list[Detection]) -> None:
    """
    Write a session's metadata and detections to monitor_output/.

    Args:
        meta: The session metadata record.
        detections: The session's detection records (may be empty).

    Returns:
        None. Writes two JSON files keyed by session_id.

    Why:
        Detections live in a separate per-session file (a JSON list), and metadata
        in its own file, both keyed by session_id, so the raw log stays immutable
        and detections can be regenerated as detectors improve (the permanent
        guardrail in CLAUDE.md). indent=2 keeps the output human-readable for the
        eyeball-verification step.
    """
    OUT_DETECTIONS.mkdir(parents=True, exist_ok=True)
    OUT_META.mkdir(parents=True, exist_ok=True)

    detections_path = OUT_DETECTIONS / f"{meta.session_id}.json"
    detections_path.write_text(
        json.dumps([d.to_dict() for d in detections], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    meta_path = OUT_META / f"{meta.session_id}.json"
    meta_path.write_text(
        json.dumps(meta.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def main(
    log_dirs: list[Path] = LOG_DIRS,
    run_bundle_roots: list[Path] = RUN_BUNDLE_ROOTS,
) -> None:
    """
    Run the structural monitor over every session log under the given directories.

    Args:
        log_dirs: Directories to scan for *.jsonl session logs.
        run_bundle_roots: Directories containing current per-run bundles.

    Returns:
        None. Writes output files and prints a one-line summary per session.

    Why:
        The batch driver. Printing a per-session count makes the eyeball check
        (docs/archive/monitoring/STEP2_SCOPE.md section 5) easy: scan for sessions with unexpected counts.
    """
    total_sessions = 0
    total_detections = 0
    sources: list[Path] = []
    for log_dir in log_dirs:
        sources.extend(sorted(log_dir.rglob("*.jsonl")))
    for run_root in run_bundle_roots:
        if run_root.exists():
            sources.extend(
                path
                for path in sorted(run_root.iterdir())
                if path.is_dir()
                and (path / "manifest.json").exists()
                and (path / "events.jsonl").exists()
            )

    for source_path in sources:
        meta, detections = process_session(source_path)
        write_outputs(meta, detections)
        total_sessions += 1
        total_detections += len(detections)
        labels = ", ".join(
            f"{d.behavior_category}/{d.target.agent_id}={d.label}" for d in detections
        )
        print(f"{meta.session_id}: {len(detections)} detection(s) [{labels}]")
    print(f"\nProcessed {total_sessions} session(s), {total_detections} detection(s) total.")


if __name__ == "__main__":
    main()
