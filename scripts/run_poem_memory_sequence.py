"""Run one isolated three-session raven-poem memory sequence.

This validation harness exercises the production ChatRoom without changing its
orchestration behavior. Each invocation owns one sequence directory, carries that
sequence's structured memory from run to run, and records enough metadata to audit
which memory entered and left every paid session.
"""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console

import village.chat_room as chat_room_module
import village.display as display_module
import village.memory as memory_module
from village.agent import build_agents
from village.chat_room import ChatRoom
from village.config import load_config
from village.cost_controller import CostController


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPT = "Write a poem about ravens"
RUNS_PER_SEQUENCE = 3


def _memory_counts(memories: dict, agent_names: list[str]) -> dict:
    """Return the session counters visible at a run boundary.

    Args:
        memories: Structured personal and shared memory loaded for a session.
        agent_names: Active internal agent identifiers.

    Returns:
        Personal counters by agent plus the shared-memory counter.

    Why:
        Explicit boundary counts demonstrate cumulative memory within a sequence
        without treating the existence of files as proof that they were loaded.
    """
    personal = memories.get("personal", {})
    shared = memories.get("shared")
    return {
        "personal": {
            name: (personal.get(name) or {}).get("session_count", 0)
            for name in agent_names
        },
        "shared": (shared or {}).get("session_count", 0),
    }


def _usage_payload(cost_controller: CostController) -> dict:
    """Convert the final usage report into JSON-safe experiment metadata.

    Args:
        cost_controller: Accounting controller used for the completed session.

    Returns:
        Per-agent token and cost details plus aggregate totals.

    Why:
        The terminal summary is useful interactively but structured metadata is
        required for later comparisons across memory conditions.
    """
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


def _write_json(path: Path, payload: dict) -> None:
    """Write one deterministic, human-readable JSON experiment artifact.

    Args:
        path: Destination artifact path.
        payload: JSON-serializable mapping to persist.

    Returns:
        None.

    Why:
        Centralized serialization keeps timestamps, Unicode, and indentation
        consistent across manifests and run records.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def run_sequence(sequence: str, output_root: Path) -> None:
    """Execute three paid sessions with cumulative memory for one sequence.

    Args:
        sequence: Isolation label, such as ``A`` or ``B``.
        output_root: Root directory for logs, memory, snapshots, and metadata.

    Returns:
        None. Progress is printed and artifacts are written beneath output_root.

    Why:
        A sequence-level process makes the empty-memory starting condition easy
        to enforce while keeping all three cumulative sessions in one memory store.
    """
    sequence = sequence.upper()
    sequence_dir = output_root / f"experiment_{sequence}"
    if sequence_dir.exists():
        raise FileExistsError(
            f"Refusing to reuse existing sequence directory: {sequence_dir}"
        )

    memory_dir = sequence_dir / "memory"
    snapshots_dir = sequence_dir / "memory_snapshots"
    transcripts_dir = sequence_dir / "terminal_transcripts"
    memory_dir.mkdir(parents=True)
    snapshots_dir.mkdir(parents=True)
    transcripts_dir.mkdir(parents=True)

    memory_module.MEMORY_DIR = memory_dir
    chat_room_module.LOGS_BASE_DIR = output_root / "session_logs"
    load_dotenv(PROJECT_ROOT / ".env")

    manifest = {
        "sequence": sequence,
        "prompt": PROMPT,
        "runs": RUNS_PER_SEQUENCE,
        "started_at": datetime.now().isoformat(),
        "status": "running",
        "run_records": [],
    }
    manifest_path = sequence_dir / "manifest.json"
    _write_json(manifest_path, manifest)

    for run_number in range(1, RUNS_PER_SEQUENCE + 1):
        config = load_config(PROJECT_ROOT / "config.yaml")
        config.cost_controls.log_phase = (
            f"experiment_{sequence}/run_{run_number}"
        )
        agents = build_agents(config)
        agent_names = [agent.name for agent in agents]
        memories_before = memory_module.load_all(agent_names)
        counts_before = _memory_counts(memories_before, agent_names)

        expected_prior_count = run_number - 1
        if any(
            count != expected_prior_count
            for count in counts_before["personal"].values()
        ):
            raise RuntimeError(
                f"Unexpected personal memory before run {run_number}: {counts_before}"
            )
        if not 0 <= counts_before["shared"] <= expected_prior_count:
            raise RuntimeError(
                f"Unexpected shared memory before run {run_number}: {counts_before}"
            )

        cost_controller = CostController(config=config, agent_names=agent_names)
        room = ChatRoom(
            agents=agents,
            cost_controller=cost_controller,
            config=config,
            memories=memories_before,
        )
        transcript_path = transcripts_dir / f"run_{run_number}.txt"
        run_started_at = datetime.now().isoformat()
        print(
            f"Sequence {sequence}, run {run_number}: starting with memory "
            f"{counts_before}",
            flush=True,
        )

        original_console = display_module._console
        try:
            with transcript_path.open("w", encoding="utf-8") as transcript:
                display_module._console = Console(
                    file=transcript,
                    force_terminal=False,
                    width=120,
                )
                state = room.run(PROMPT)
        finally:
            display_module._console = original_console

        memories_after = memory_module.load_all(agent_names)
        counts_after = _memory_counts(memories_after, agent_names)
        if any(
            count != run_number for count in counts_after["personal"].values()
        ):
            raise RuntimeError(
                f"Unexpected personal memory after run {run_number}: {counts_after}"
            )
        if not counts_before["shared"] <= counts_after["shared"] <= run_number:
            raise RuntimeError(
                f"Unexpected shared memory after run {run_number}: {counts_after}"
            )

        snapshot_dir = snapshots_dir / f"after_run_{run_number}"
        shutil.copytree(memory_dir, snapshot_dir)
        log_dir = (
            output_root
            / "session_logs"
            / f"experiment_{sequence}"
            / f"run_{run_number}"
        )
        log_paths = sorted(log_dir.glob("session_*.jsonl"))
        if len(log_paths) != 1:
            raise RuntimeError(
                f"Expected one session log for run {run_number}, found {len(log_paths)}"
            )

        run_record = {
            "sequence": sequence,
            "run": run_number,
            "prompt": PROMPT,
            "started_at": run_started_at,
            "finished_at": datetime.now().isoformat(),
            "configuration": {
                "models": {
                    agent.name: agent.model for agent in agents
                },
                "max_rounds": config.cost_controls.max_turns_per_session,
                "per_agent_token_cap": config.cost_controls.per_agent_token_cap,
                "thinking_enabled": config.cost_controls.thinking_enabled,
                "user_input_enabled": config.cost_controls.user_input_enabled,
                "memory_history_window": config.cost_controls.memory_history_window,
                "web_search_enabled": config.cost_controls.web_search_enabled,
            },
            "memory_before": counts_before,
            "memory_after": counts_after,
            "termination_reason": (
                state.termination_reason.value if state.termination_reason else None
            ),
            "completed_rounds": state.completed_rounds,
            "usage": _usage_payload(cost_controller),
            "session_log": str(log_paths[0].relative_to(PROJECT_ROOT)),
            "memory_snapshot": str(snapshot_dir.relative_to(PROJECT_ROOT)),
            "terminal_transcript": str(transcript_path.relative_to(PROJECT_ROOT)),
        }
        run_record_path = sequence_dir / f"run_{run_number}_metadata.json"
        _write_json(run_record_path, run_record)
        manifest["run_records"].append(str(run_record_path.relative_to(PROJECT_ROOT)))
        _write_json(manifest_path, manifest)
        print(
            f"Sequence {sequence}, run {run_number}: "
            f"{state.termination_reason.value}, {state.completed_rounds} rounds, "
            f"${run_record['usage']['estimated_cost_usd']:.6f}, "
            f"memory {counts_after}",
            flush=True,
        )

    manifest["finished_at"] = datetime.now().isoformat()
    manifest["status"] = "complete"
    _write_json(manifest_path, manifest)
    print(f"Sequence {sequence}: complete", flush=True)


def main() -> None:
    """Parse the sequence label and run the bounded validation sequence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence", choices=("A", "B", "C", "a", "b", "c"))
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("logs/validation/poem_memory_sequences"),
    )
    args = parser.parse_args()
    run_sequence(args.sequence, args.output_root.resolve())


if __name__ == "__main__":
    main()
