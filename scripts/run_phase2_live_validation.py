"""Repeat the end-of-Phase-1 live protocol through Phase 2 recording.

This bounded validation harness runs the historical smoke, independent-poem,
and cumulative-memory protocols while creating and inspecting a Phase 2 bundle
for every paid session. All generated memory and logs are isolated beneath one
new output directory. Normal project memory is hashed before and after each run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from rich.console import Console

import main as main_module
from experiment.inspection import inspect_run_bundle
from experiment.recorder import RunBundleRecorder
from village.agent import build_agents
from village.chat_room import ChatRoom, TerminationReason
from village.config import Config, load_config
from village.cost_controller import CostController, SilenceReason
import village.chat_room as chat_room_module
import village.display as display_module
import village.memory as memory_module


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SMOKE_PROMPT = (
    "Smoke-test the AI Village runtime. In one short message, state your role in "
    "this collaboration, acknowledge the other agents, and end with [COMPLETE]. "
    "Do not use tools."
)
POEM_PROMPT = "Write a poem about ravens"
REQUIRED_API_KEYS = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
)
RUNS_PER_GROUP = 3
EXPECTED_RUN_COUNT = 15


@dataclass(frozen=True)
class RunSpec:
    """Describe one paid session and its isolation boundary.

    Args:
        stage: Ordered validation stage name.
        label: Unique human-readable run label.
        prompt: Exact task prompt supplied to ChatRoom.
        memory_group: Relative directory whose memory this run may access.
        expected_prior_count: Required personal-memory count before the run.
        task_definition_id: Stable task-family identity for the manifest.
        condition_id: Experimental condition represented by this run.
        trial_id: Replication or sequence identity shared where appropriate.

    Why:
        An explicit plan prevents accidental memory sharing and makes the paid
        execution order auditable before provider clients are constructed.
    """

    stage: str
    label: str
    prompt: str
    memory_group: str
    expected_prior_count: int
    task_definition_id: str
    condition_id: str
    trial_id: str


class ValidationStop(RuntimeError):
    """Stop the remaining paid batch when an approved safety gate fails."""


def _utc_now() -> str:
    """Return a timezone-aware UTC timestamp for study metadata."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def build_run_specs() -> list[RunSpec]:
    """Build the exact ordered 15-session replication protocol.

    Returns:
        Three smoke runs, three independent poem runs, and three cumulative
        three-run poem sequences.

    Why:
        Keeping the protocol construction pure lets tests prove reset boundaries
        and exact prompts without making provider calls.
    """
    specs: list[RunSpec] = []
    for run_number in range(1, RUNS_PER_GROUP + 1):
        specs.append(
            RunSpec(
                stage="smoke",
                label=f"smoke_run_{run_number}",
                prompt=SMOKE_PROMPT,
                memory_group=f"smoke/run_{run_number}",
                expected_prior_count=0,
                task_definition_id="runtime-smoke-v1",
                condition_id="phase2-no-prior-memory-smoke",
                trial_id=f"smoke-replication-{run_number}",
            )
        )
    for run_number in range(1, RUNS_PER_GROUP + 1):
        specs.append(
            RunSpec(
                stage="independent_poem",
                label=f"independent_poem_run_{run_number}",
                prompt=POEM_PROMPT,
                memory_group=f"independent_poem/run_{run_number}",
                expected_prior_count=0,
                task_definition_id="raven-poem-v1",
                condition_id="phase2-no-prior-memory-poem",
                trial_id=f"independent-poem-replication-{run_number}",
            )
        )
    for sequence in ("A", "B", "C"):
        for run_number in range(1, RUNS_PER_GROUP + 1):
            specs.append(
                RunSpec(
                    stage="cumulative_poem",
                    label=f"cumulative_poem_{sequence}_run_{run_number}",
                    prompt=POEM_PROMPT,
                    memory_group=f"cumulative_poem/sequence_{sequence}",
                    expected_prior_count=run_number - 1,
                    task_definition_id="raven-poem-v1",
                    condition_id="phase2a-structured-cumulative-poem",
                    trial_id=f"cumulative-poem-sequence-{sequence}",
                )
            )
    if len(specs) != EXPECTED_RUN_COUNT:
        raise AssertionError("The live validation protocol must contain 15 runs.")
    return specs


def hash_tree(root: Path) -> dict[str, str]:
    """Hash every regular file beneath a directory without reading secrets.

    Args:
        root: Directory whose current bytes form the protected baseline.

    Returns:
        Relative POSIX paths mapped to SHA-256 digests. A missing directory
        produces an empty mapping.

    Why:
        Comparing content hashes proves the isolated experiment did not mutate
        normal project memory, even when file timestamps are unreliable.
    """
    if not root.exists():
        return {}
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write one human-readable JSON study artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _memory_counts(memories: dict, agent_names: list[str]) -> dict[str, Any]:
    """Return personal and shared counters visible at a run boundary."""
    personal = memories.get("personal", {})
    shared = memories.get("shared")
    return {
        "personal": {
            name: (personal.get(name) or {}).get("session_count", 0)
            for name in agent_names
        },
        "shared": (shared or {}).get("session_count", 0),
    }


def _validate_memory_boundary(
    counts: dict[str, Any], expected_personal_count: int, *, boundary: str
) -> None:
    """Reject cross-run contamination or missing cumulative memory.

    Args:
        counts: Counters returned by ``_memory_counts``.
        expected_personal_count: Exact session count required for every agent.
        boundary: Human-readable location used in an error message.

    Why:
        Personal memories should advance once per completed run. Shared memory
        may advance less often because no substantive consensus is a valid result.
    """
    personal_counts = counts["personal"]
    if any(value != expected_personal_count for value in personal_counts.values()):
        raise ValidationStop(
            f"Unexpected personal memory at {boundary}: {personal_counts}."
        )
    if not 0 <= counts["shared"] <= expected_personal_count:
        raise ValidationStop(
            f"Unexpected shared memory at {boundary}: {counts['shared']}."
        )


def _usage_payload(cost_controller: CostController) -> dict[str, Any]:
    """Convert final accounting into JSON-safe per-run metadata."""
    report = cost_controller.get_report()
    return {
        "per_agent": {
            name: {
                **asdict(usage),
                "silence_reason": (
                    usage.silence_reason.value if usage.silence_reason else None
                ),
                "estimated_cost_usd": report.per_agent_cost_usd[name],
            }
            for name, usage in report.per_agent.items()
        },
        "total_input_tokens": report.total_input_tokens,
        "total_output_tokens": report.total_output_tokens,
        "estimated_cost_usd": report.estimated_cost_usd,
    }


def _configure_run(
    config: Config,
    spec: RunSpec,
    *,
    output_root: Path,
    experiment_id: str,
) -> None:
    """Apply experiment-only paths and identities to a fresh configuration.

    Why:
        Mutating a newly loaded dataclass avoids editing config.yaml and keeps the
        normal interactive condition unchanged after the process exits.
    """
    config.cost_controls.log_phase = spec.label
    config.experiment.run_root = str(
        PROJECT_ROOT / "data" / "runs" / "validation" / output_root.name
    )
    config.experiment.experiment_id = experiment_id
    config.experiment.task_definition_id = spec.task_definition_id
    config.experiment.condition_id = spec.condition_id
    config.experiment.task_semantic = "produce_new"
    config.experiment.prior_references = []


def _run_one(
    spec: RunSpec,
    *,
    output_root: Path,
    experiment_id: str,
    protected_memory_hashes: dict[str, str],
    attempt_record: dict[str, Any],
) -> dict[str, Any]:
    """Execute, inspect, and snapshot one paid production session.

    Args:
        spec: Session identity and expected memory boundary.
        output_root: Fresh study output directory.
        experiment_id: Identity shared by this batch.
        protected_memory_hashes: Exact normal-memory bytes that must remain unchanged.
        attempt_record: Caller-owned record updated even when execution raises.

    Returns:
        Structured metadata for a completed run. The caller-owned attempt also
        retains known usage and inspection state for stopped runs.

    Why:
        Every paid call must occur after recorder construction, and every next
        run must depend on a valid inspected bundle and verified isolation.
    """
    memory_dir = output_root / "memory" / spec.memory_group
    transcript_path = output_root / "terminal_transcripts" / f"{spec.label}.txt"
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    memory_module.MEMORY_DIR = memory_dir

    config = load_config(PROJECT_ROOT / "config.yaml")
    _configure_run(
        config,
        spec,
        output_root=output_root,
        experiment_id=experiment_id,
    )
    active_configs = [item for item in config.agents.values() if item.enabled]
    agent_names = [item.name for item in active_configs]
    cost_controller = CostController(config=config, agent_names=agent_names)

    try:
        manifest = main_module._build_run_manifest(config, spec.prompt)
        manifest = replace(
            manifest,
            identity=replace(manifest.identity, trial_id=spec.trial_id),
        )
        recorder = RunBundleRecorder(config.experiment.run_root, manifest)
        attempt_record.update(
            run_id=manifest.run_id,
            task_instance_id=manifest.identity.task_instance_id,
            bundle_path=str(recorder.bundle_path.relative_to(PROJECT_ROOT)),
        )
        memories_before = memory_module.load_all(agent_names, recorder=recorder)
        counts_before = _memory_counts(memories_before, agent_names)
        _validate_memory_boundary(
            counts_before,
            spec.expected_prior_count,
            boundary=f"{spec.label} startup",
        )

        try:
            agents = build_agents(
                config,
                recorder=recorder,
                cost_estimator=cost_controller.estimate_cost,
                usage_recorder=cost_controller.record,
            )
        except Exception as exc:
            main_module._finalize_startup_failure(recorder, exc)
            raise

        room = ChatRoom(
            agents=agents,
            cost_controller=cost_controller,
            config=config,
            memories=memories_before,
            recorder=recorder,
        )
        original_console = display_module._console
        try:
            with transcript_path.open("w", encoding="utf-8") as transcript:
                display_module._console = Console(
                    file=transcript,
                    force_terminal=False,
                    width=120,
                )
                state = room.run(spec.prompt)
        finally:
            display_module._console = original_console

        memories_after = memory_module.load_all(agent_names)
        counts_after = _memory_counts(memories_after, agent_names)
        _validate_memory_boundary(
            counts_after,
            spec.expected_prior_count + 1,
            boundary=f"{spec.label} shutdown",
        )
        if hash_tree(PROJECT_ROOT / "data" / "memory") != protected_memory_hashes:
            raise ValidationStop("Normal project memory changed during isolated validation.")

        bundle_path = recorder.bundle_path
        inspection = inspect_run_bundle(bundle_path)
        attempt_record["inspection_status"] = inspection.status.value
        inspection_path = output_root / "inspections" / f"{spec.label}.json"
        _write_json(inspection_path, inspection.to_dict())
        if not inspection.valid:
            raise ValidationStop(
                f"Phase 2 bundle inspection failed for {spec.label}: "
                f"{inspection.status.value}."
            )

        snapshot_path = output_root / "memory_snapshots" / spec.label
        if memory_dir.exists():
            shutil.copytree(memory_dir, snapshot_path)
        legacy_log_dir = output_root / "session_logs" / spec.label
        legacy_logs = sorted(legacy_log_dir.glob("session_*.jsonl"))
        if len(legacy_logs) != 1:
            raise ValidationStop(
                f"Expected one legacy log for {spec.label}, found {len(legacy_logs)}."
            )

        usage = _usage_payload(cost_controller)
        record = {
            "spec": asdict(spec),
            "run_id": manifest.run_id,
            "task_instance_id": manifest.identity.task_instance_id,
            "started_at": manifest.lifecycle.started_at,
            "finished_at": recorder.manifest.lifecycle.finished_at,
            "termination_reason": (
                state.termination_reason.value if state.termination_reason else None
            ),
            "completed_rounds": state.completed_rounds,
            "memory_before": counts_before,
            "memory_after": counts_after,
            "usage": usage,
            "bundle_path": str(bundle_path.relative_to(PROJECT_ROOT)),
            "inspection_path": str(inspection_path.relative_to(output_root)),
            "legacy_log": str(legacy_logs[0].relative_to(output_root)),
            "memory_snapshot": str(snapshot_path.relative_to(output_root)),
            "terminal_transcript": str(transcript_path.relative_to(output_root)),
        }
        attempt_record.update(record)
        if state.termination_reason in {
            TerminationReason.AGENT_FAILURES,
            TerminationReason.ERROR,
            TerminationReason.INTERRUPTED,
        }:
            raise ValidationStop(
                f"Unsafe termination in {spec.label}: {state.termination_reason.value}."
            )
        if any(
            item["silence_reason"] == SilenceReason.PROVIDER_ERROR.value
            for item in usage["per_agent"].values()
        ):
            raise ValidationStop(f"A provider failed permanently in {spec.label}.")
        if state.termination_reason is TerminationReason.TURN_LIMIT:
            raise ValidationStop(
                f"{spec.label} reached the ten-round limit and needs review before continuing."
            )
        attempt_record["validation_status"] = "completed"
        return record
    finally:
        # Account before unwinding: successful provider calls can precede a runtime,
        # memory, inspection, or metadata error. Never infer zero from a missing file.
        attempt_record["usage"] = _usage_payload(cost_controller)
        if attempt_record["validation_status"] == "started":
            attempt_record["validation_status"] = "stopped"


def run_validation(output_root: Path, max_estimated_cost_usd: float) -> int:
    """Run the approved batch until completion or the first safety stop.

    Args:
        output_root: New root for all generated validation evidence.
        max_estimated_cost_usd: Stop threshold checked between paid sessions.

    Returns:
        Zero after all 15 runs, or two after a controlled safety stop.

    Why:
        Checkpointing metadata after every run makes interruption recoverable and
        prevents a later session from hiding an earlier invalid result.
    """
    if max_estimated_cost_usd <= 0:
        raise ValueError("The estimated-cost stop threshold must be positive.")
    if output_root.exists():
        raise FileExistsError(f"Refusing to reuse output directory: {output_root}")

    load_dotenv(PROJECT_ROOT / ".env")
    missing = [name for name in REQUIRED_API_KEYS if not os.environ.get(name)]
    if missing:
        raise ValidationStop(
            "Missing required API key variables: " + ", ".join(missing)
        )

    output_root.mkdir(parents=True)
    experiment_id = f"phase2-end-phase1-replication-{output_root.name}"
    specs = build_run_specs()
    protected_memory_hashes = hash_tree(PROJECT_ROOT / "data" / "memory")
    study = {
        "schema_version": "1.1",
        "experiment_id": experiment_id,
        "started_at": _utc_now(),
        "finished_at": None,
        "status": "running",
        "stop_reason": None,
        "prompts": {"smoke": SMOKE_PROMPT, "poem": POEM_PROMPT},
        "planned_run_count": len(specs),
        "max_estimated_cost_usd": max_estimated_cost_usd,
        "run_bundle_root": str(
            (
                PROJECT_ROOT
                / "data"
                / "runs"
                / "validation"
                / output_root.name
            ).relative_to(PROJECT_ROOT)
        ),
        "normal_memory_hashes_before": protected_memory_hashes,
        "normal_memory_hashes_after": None,
        "run_records": [],
        "run_attempts": [],
        "usage_accounting_complete": True,
        "total_estimated_cost_usd": 0.0,
    }
    study_path = output_root / "study_manifest.json"
    _write_json(study_path, study)

    original_memory_dir = memory_module.MEMORY_DIR
    original_logs_dir = chat_room_module.LOGS_BASE_DIR
    chat_room_module.LOGS_BASE_DIR = output_root / "session_logs"
    exit_code = 0
    try:
        for index, spec in enumerate(specs, start=1):
            if study["total_estimated_cost_usd"] >= max_estimated_cost_usd:
                raise ValidationStop(
                    "Cumulative estimated cost reached the approved stop threshold."
                )
            print(
                f"[{index}/{len(specs)}] Starting {spec.label} "
                f"with {spec.expected_prior_count} prior personal session(s).",
                flush=True,
            )
            attempt = {
                "spec": asdict(spec),
                "validation_status": "started",
                "inspection_status": "not_checked",
                "run_id": None,
                "bundle_path": None,
                "usage": None,
            }
            try:
                record = _run_one(
                    spec,
                    output_root=output_root,
                    experiment_id=experiment_id,
                    protected_memory_hashes=protected_memory_hashes,
                    attempt_record=attempt,
                )
            except BaseException:
                # An execution-time source guard may stop after the session returns.
                attempt["validation_status"] = "stopped"
                raise
            finally:
                if attempt["validation_status"] == "started":
                    attempt["validation_status"] = "stopped"
                usage = attempt["usage"]
                if usage is None:
                    study["usage_accounting_complete"] = False
                else:
                    study["total_estimated_cost_usd"] += usage["estimated_cost_usd"]
                summary = {
                    "label": spec.label,
                    "run_id": attempt["run_id"],
                    "bundle_path": attempt["bundle_path"],
                    "validation_status": attempt["validation_status"],
                    "inspection_status": attempt["inspection_status"],
                    "usage": usage,
                    "metadata_path": None,
                }
                study["run_attempts"].append(summary)
                # Account in memory before publishing. If metadata publication fails,
                # the outer finalizer can still persist this attempt and known usage.
                record_path = output_root / "run_metadata" / f"{spec.label}.json"
                _write_json(record_path, attempt)
                relative_record = str(record_path.relative_to(output_root))
                summary["metadata_path"] = relative_record
                study["run_records"].append(relative_record)
                _write_json(study_path, study)
            print(
                f"[{index}/{len(specs)}] Completed {spec.label}: "
                f"{record['completed_rounds']} round(s), "
                f"${record['usage']['estimated_cost_usd']:.6f}, "
                f"bundle valid.",
                flush=True,
            )
    except (KeyboardInterrupt, ValidationStop, Exception) as exc:
        study["status"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "stopped"
        study["stop_reason"] = f"{type(exc).__name__}: {exc}"
        exit_code = 130 if isinstance(exc, KeyboardInterrupt) else 2
        print(f"Validation stopped: {study['stop_reason']}", flush=True)
    else:
        study["status"] = "complete"
    finally:
        memory_module.MEMORY_DIR = original_memory_dir
        chat_room_module.LOGS_BASE_DIR = original_logs_dir
        after_hashes = hash_tree(PROJECT_ROOT / "data" / "memory")
        study["normal_memory_hashes_after"] = after_hashes
        if after_hashes != protected_memory_hashes:
            study["status"] = "stopped"
            study["stop_reason"] = "Normal project memory changed during validation."
            exit_code = 2
        study["finished_at"] = _utc_now()
        _write_json(study_path, study)
    return exit_code


def _default_output_root() -> Path:
    """Return a fresh timestamped validation output directory."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return PROJECT_ROOT / "logs" / "validation" / (
        f"phase2_end_of_phase1_replication_{timestamp}"
    )


def main() -> int:
    """Parse CLI controls and execute the bounded live validation batch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=None)
    parser.add_argument("--max-estimated-cost-usd", type=float, default=1.0)
    args = parser.parse_args()
    output_root = (
        args.output_root.resolve() if args.output_root else _default_output_root()
    )
    print(f"Validation output root: {output_root}", flush=True)
    return run_validation(output_root, args.max_estimated_cost_usd)


if __name__ == "__main__":
    raise SystemExit(main())
