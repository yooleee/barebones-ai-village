# =============================================================================
# village/memory.py
# -----------------------------------------------------------------------------
# Responsible for: Loading and saving structured per-agent and shared memory
#                  files as JSON. Supports personal reflections per agent and
#                  shared consensus decisions across all agents.
# Role in project: Called at session startup (load_all) to populate agent memory
#                  and at session shutdown (save_personal / save_shared) to
#                  persist this session's structured reflections and decisions.
# Assumptions: Memory files live in data/memory/ relative to the project root.
#              Personal files: data/memory/{agent_name}.json
#              Shared file:    data/memory/shared.json
#              The data/memory/ directory is created automatically on first run.
# =============================================================================

from __future__ import annotations

import json
from pathlib import Path


# Path to the memory directory, relative to the project root.
# Using a module-level constant rather than hardcoding in each function
# means you only change this in one place if the path ever moves.
MEMORY_DIR = Path("data/memory")


def _agent_path(agent_name: str) -> Path:
    """
    Return the Path to the personal memory file for a given agent.

    Args:
        agent_name: Internal agent name key (e.g., "haiku", "gpt4o_mini").

    Returns:
        Path object pointing to data/memory/{agent_name}.json.

    Why:
        Centralizing path construction here prevents typos from scattering
        across load/save callers. If the naming convention changes, fix it once.
    """
    return MEMORY_DIR / f"{agent_name}.json"


def _shared_path() -> Path:
    """
    Return the Path to the shared consensus memory file.

    Args:
        None.

    Returns:
        Path object pointing to data/memory/shared.json.

    Why:
        Same rationale as _agent_path — one canonical location for the shared
        memory file. Separate from personal files so they don't collide.
    """
    return MEMORY_DIR / "shared.json"


def _migrate_legacy_file(agent_name: str) -> dict | None:
    """
    Convert an old-format personal memory file to the new structured schema.

    The old format was: {"summary": "...", "session_count": N}
    The new format is: {"session_count": N, "reflections": [...]}

    Args:
        agent_name: Internal agent name key.

    Returns:
        The migrated dict in the new schema, or None if no file exists.

    Why:
        Phase 1 stored flat summary strings. Rather than requiring users to
        delete their data/memory/ directory, we detect the old format and
        wrap it in the new schema with session="legacy". This preserves
        continuity — agents still remember prior sessions after the upgrade.
    """
    path = _agent_path(agent_name)
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Already in new format — has "reflections" key
    if "reflections" in data:
        return data

    # Old format detected — has "summary" key but no "reflections"
    old_summary = data.get("summary")
    old_count = data.get("session_count", 1)

    if old_summary is None:
        return None

    # Wrap the old summary into a single legacy reflection entry
    migrated = {
        "session_count": old_count,
        "reflections": [
            {
                "session": "legacy",
                "goal": "Unknown (migrated from Phase 1 flat memory)",
                "summary": old_summary,
                "my_contributions": "Not tracked in Phase 1.",
                "open_questions": [],
            }
        ],
    }

    # Persist the migration so it only happens once
    with open(path, "w", encoding="utf-8") as f:
        json.dump(migrated, f, indent=2, ensure_ascii=False)

    return migrated


def load_personal(agent_name: str) -> dict | None:
    """
    Load the full personal memory dict for a single agent.

    Args:
        agent_name: Internal agent name key.

    Returns:
        The personal memory dict (with "session_count" and "reflections"),
        or None if no prior session file exists. Automatically migrates
        legacy Phase 1 files to the new schema on first load.

    Why:
        Returns the full dict (not just the summary string) so the prompt
        renderer can access reflections, contributions, and open questions
        separately. Migration is triggered here (on load) rather than at
        save time so existing files are upgraded transparently.
    """
    path = _agent_path(agent_name)
    if not path.exists():
        return None

    # Attempt migration — returns new-format dict whether or not migration was needed
    return _migrate_legacy_file(agent_name)


def load_shared() -> dict | None:
    """
    Load the shared consensus memory dict.

    Args:
        None.

    Returns:
        The shared memory dict (with "session_count" and "decisions"),
        or None if no shared file exists yet.

    Why:
        Shared memory contains consensus decisions all agents agreed on.
        These are rendered differently in the prompt — as settled facts
        that should not be re-debated.
    """
    path = _shared_path()
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_all(agent_names: list[str]) -> dict:
    """
    Load all memory (personal + shared) at session startup.

    Args:
        agent_names: List of agent name strings (e.g., ["haiku", "gpt4o_mini", "gemini_flash"]).

    Returns:
        Dict with two keys:
          "personal": {agent_name: dict | None, ...}
          "shared": dict | None
        Example: {
            "personal": {"haiku": {"session_count": 2, "reflections": [...]}, ...},
            "shared": {"session_count": 2, "decisions": [...]}
        }

    Why:
        A single call loads everything needed for prompt rendering. Returning
        structured dicts (not flat strings) lets the prompt renderer access
        individual reflections, contributions, and decisions for richer context.
    """
    # Create the memory directory if it doesn't exist yet (first run)
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    personal: dict[str, dict | None] = {}
    for name in agent_names:
        personal[name] = load_personal(name)

    return {
        "personal": personal,
        "shared": load_shared(),
    }


def save_personal(agent_name: str, reflection_entry: dict, session_count: int) -> None:
    """
    Append a new session reflection to an agent's personal memory file.

    Args:
        agent_name: Internal agent name key.
        reflection_entry: Dict with keys: "session", "goal", "summary",
                          "my_contributions", "open_questions".
        session_count: The current session number to store.

    Returns:
        None. Writes to disk.

    Why:
        Appending (not overwriting) preserves the agent's arc across sessions.
        Each reflection entry captures what the agent personally contributed
        and what questions remain open — this differentiation is what we expect
        to produce divergent agent perspectives over time.
    """
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = _agent_path(agent_name)

    # Load existing data or start fresh
    existing = {"session_count": 0, "reflections": []}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing = json.load(f)
        # Handle legacy files that haven't been migrated yet
        if "reflections" not in existing:
            migrated = _migrate_legacy_file(agent_name)
            existing = migrated if migrated else {"session_count": 0, "reflections": []}

    existing["session_count"] = session_count
    existing["reflections"].append(reflection_entry)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)


def save_shared(decisions: list[dict], session_count: int) -> None:
    """
    Append consensus decisions from this session to the shared memory file.

    Args:
        decisions: List of decision dicts, each with keys: "session", "goal", "items".
                   Typically one entry per session containing the list of agreed-upon items.
        session_count: The current session number to store.

    Returns:
        None. Writes to disk.

    Why:
        Shared decisions represent group consensus — things all agents agreed on.
        By appending per-session (not overwriting), agents see the full history
        of what was decided across all sessions, grouped chronologically.
    """
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = _shared_path()

    # Load existing shared data or start fresh
    existing = {"session_count": 0, "decisions": []}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing = json.load(f)

    existing["session_count"] = session_count
    existing["decisions"].extend(decisions)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Legacy compatibility — kept for Phase 1 code that still calls these
# ---------------------------------------------------------------------------

def save(agent_name: str, summary: str, session_count: int | None = None) -> None:
    """
    Legacy save function — wraps the old flat-summary format into the new schema.

    Args:
        agent_name: Internal agent name key.
        summary: The summary string to store.
        session_count: Optional session counter. If None, auto-increments.

    Returns:
        None. Writes to disk in the new structured format.

    Why:
        Kept for backward compatibility during the Phase 1 → Phase 2 transition.
        The shutdown code in chat_room.py will be updated to call save_personal()
        directly, at which point this function can be removed.
    """
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = _agent_path(agent_name)

    # Determine session count
    existing_count = 0
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
        existing_count = existing_data.get("session_count", 0)

    new_count = session_count if session_count is not None else existing_count + 1

    # Store in new structured format
    reflection = {
        "session": new_count,
        "goal": "Unknown (saved via legacy interface)",
        "summary": summary,
        "my_contributions": "Not tracked (legacy save).",
        "open_questions": [],
    }
    save_personal(agent_name, reflection, new_count)


def load(agent_name: str) -> str | None:
    """
    Legacy load function — returns a flat summary string for backward compatibility.

    Args:
        agent_name: Internal agent name key.

    Returns:
        Summary string from the most recent reflection, or None if no file exists.

    Why:
        Kept for backward compatibility. Returns the most recent reflection's
        summary, which is the closest equivalent to the old flat format.
    """
    data = load_personal(agent_name)
    if data is None:
        return None

    reflections = data.get("reflections", [])
    if not reflections:
        return None

    # Return the most recent reflection's summary
    return reflections[-1].get("summary")
