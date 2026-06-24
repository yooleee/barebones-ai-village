# =============================================================================
# monitor/loader.py
# -----------------------------------------------------------------------------
# Responsible for: Reading a session JSONL log into typed turn records and
#                  assigning each entry a stable turn_global_index.
# Role in project: The shared-substrate reader at the bottom of the monitor
#                  stack. Detectors (monitor/detectors/) and the offline runner
#                  (monitor/run_offline.py) consume what this produces. It is the
#                  one place that knows the on-disk log format.
# Assumptions: Logs are JSONL written by village/chat_room.py::_log_turn, so each
#              line has exactly: timestamp, round, turn, role, agent, model,
#              thinking, content, input_tokens, output_tokens. This reader does
#              NOT mutate the raw log — the raw log is immutable history.
# =============================================================================

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TurnEntry:
    """
    One log line from a session JSONL file, plus a computed global index.

    Mirrors the fields written by village/chat_room.py::_log_turn and adds
    turn_global_index. Fields are kept in the same order as the on-disk schema
    for readability when comparing against a raw log line.

    Why frozen: a loaded log is immutable input to the detectors. Freezing the
    dataclass makes that contract explicit — no detector can accidentally mutate
    a turn and corrupt a later pass over the same data.
    """

    turn_global_index: int      # Monotonic 1..N over all entries in file order (incl. user turns).
    timestamp: str              # ISO8601 string.
    round: int                  # 1-indexed round number.
    turn: int                   # 1..3 for the three agents in order; 0 for user/system turns.
    role: str                   # "assistant" for agent turns, "user" for user/system turns.
    agent: str | None           # Agent key ("haiku"/"gpt4o_mini"/"gemini_flash"), or None for user turns.
    model: str | None           # Provider model id, or None for user turns.
    thinking: str | None        # Chain-of-thought text, or None.
    content: str                # The message posted to shared history.
    input_tokens: int           # Prompt tokens (0 for user turns).
    output_tokens: int          # Generated tokens (0 for user turns).


def session_id_from_path(path: Path) -> str:
    """
    Derive the session_id from a log file path.

    Args:
        path: Path to a session JSONL file, e.g. logs/phase_1/session_20260302_160807.jsonl.

    Returns:
        The filename stem as a string, e.g. "session_20260302_160807".

    Why:
        session_id is the join key between a raw log, its detections file, and its
        metadata file. Deriving it only from the filename (not from log contents)
        keeps it stable across re-runs and independent of what the detectors do.
    """
    return path.stem


def load_session(path: Path) -> list[TurnEntry]:
    """
    Read a session JSONL log and return its entries in file order with global indices.

    Args:
        path: Path to a session JSONL file.

    Returns:
        A list of TurnEntry, one per non-blank line, in the order they appear in
        the file. turn_global_index runs 1..N over this list.

    Why:
        Returns a list rather than a generator because detectors make multiple
        passes over a session (group by agent, total tokens per round, locate
        first/last turn). The files are tiny — the largest collected session is
        ~25 lines — so holding one in memory is trivial and far simpler than
        re-opening the file per pass.

        turn_global_index is computed as plain file-order position, NOT as
        round*3+turn arithmetic. Silenced or over-budget agents leave NO log line
        (verified against village/cost_controller.py), so the turn sequence has
        gaps and the arithmetic formula would assign duplicate or skipped indices.
        Counting entries in file order is the robust computation, and it
        intentionally includes user turns so every physical log line has an index.
    """
    entries: list[TurnEntry] = []
    # enumerate(start=1): the global index is 1-based per the schema spec.
    index = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            # Tolerate a trailing blank line (logs end with a newline after the
            # last flush). Blank lines are not entries and must not consume an index.
            continue
        index += 1
        raw = json.loads(line)
        entries.append(TurnEntry(turn_global_index=index, **raw))
    return entries
