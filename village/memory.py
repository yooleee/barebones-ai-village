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
import time
from pathlib import Path
from typing import Callable

from experiment.recorder import RunBundleRecorder, content_sha256
from experiment.schema import EventType, JsonValue


# Path to the memory directory, relative to the project root.
# Using a module-level constant rather than hardcoding in each function
# means you only change this in one place if the path ever moves.
MEMORY_DIR = Path("data/memory")


def _resolve_memory_root(memory_root: str | Path | None) -> Path:
    """Return an explicit memory root or the interactive compatibility default."""
    return Path(memory_root) if memory_root is not None else MEMORY_DIR


def memory_source_paths(
    agent_names: list[str],
    *,
    memory_root: str | Path | None = None,
) -> list[str]:
    """Return every personal and shared path requested by the current policy.

    Args:
        agent_names: Enabled agent identities in configured order.
        memory_root: Optional root replacing the interactive default.

    Returns:
        Personal paths followed by the shared-memory path.

    Why:
        The run manifest must declare intended memory sources before loading them,
        including files that are currently absent.
    """
    return [
        str(_agent_path(name, memory_root=memory_root)) for name in agent_names
    ] + [str(_shared_path(memory_root=memory_root))]


def _state_hash(value: dict | None) -> str | None:
    """Hash a present canonical JSON state while preserving absence as None."""
    return content_sha256(value) if value is not None else None


def _item_reference(
    *,
    scope: str,
    path: Path,
    json_pointer: str,
    content: dict,
    owner_id: str | None = None,
    source_run_id: str | None = None,
) -> dict[str, JsonValue]:
    """Describe one stored memory item with content-addressed provenance.

    Args:
        scope: ``personal`` or ``shared`` memory namespace.
        path: JSON file containing the item.
        json_pointer: Pointer locating the item inside that file state.
        content: Exact JSON object selected or written.
        owner_id: Agent identity for personal memory.
        source_run_id: Known run that produced a newly written item.

    Returns:
        JSON-compatible reference containing the exact item and its SHA-256 hash.

    Why:
        Paths and positions aid inspection, while the content hash survives later
        appends that shift the meaning of a mutable file as a whole.
    """
    return {
        "scope": scope,
        "owner_id": owner_id,
        "path": str(path),
        "json_pointer": json_pointer,
        "source_run_id": source_run_id,
        "source_session": content.get("session"),
        "item_sha256": content_sha256(content),
        "content": content,
    }


def select_context_references(
    agent_name: str,
    personal: dict | None,
    shared: dict | None,
    *,
    window: int,
    memory_root: str | Path | None = None,
) -> list[dict[str, JsonValue]]:
    """Identify exactly the stored items rendered into one agent prompt.

    Args:
        agent_name: Owner of the supplied personal memory.
        personal: Loaded personal memory state, or None.
        shared: Loaded shared memory state, or None.
        window: Same recent-entry bound used by the prompt renderer.
        memory_root: Optional root used in the recorded item paths.

    Returns:
        Ordered shared then personal item references matching prompt rendering.

    Why:
        Reusing the renderer's slicing rule makes prompt provenance auditable
        without changing the current memory policy or stored JSON schema.
    """
    references: list[dict[str, JsonValue]] = []
    if shared and shared.get("decisions"):
        decisions = shared["decisions"]
        recent_decisions = decisions[-window:]
        start = len(decisions) - len(recent_decisions)
        references.extend(
            _item_reference(
                scope="shared",
                path=_shared_path(memory_root=memory_root),
                json_pointer=f"/decisions/{index}",
                content=decisions[index],
            )
            for index in range(start, len(decisions))
        )
    if personal and personal.get("reflections"):
        reflections = personal["reflections"]
        recent_reflections = reflections[-window:]
        start = len(reflections) - len(recent_reflections)
        references.extend(
            _item_reference(
                scope="personal",
                owner_id=agent_name,
                path=_agent_path(agent_name, memory_root=memory_root),
                json_pointer=f"/reflections/{index}",
                content=reflections[index],
            )
            for index in range(start, len(reflections))
        )
    return references


def _record_memory_operation(
    recorder: RunBundleRecorder | None,
    payload: dict[str, JsonValue],
    *,
    actor_id: str | None = None,
) -> None:
    """Send one observed memory operation to the optional durable recorder."""
    if recorder is None:
        return
    payload["memory_policy"] = {
        "name": recorder.manifest.memory.policy_name,
        "version": recorder.manifest.memory.policy_version,
    }
    recorder.record_event(
        EventType.MEMORY_OPERATION,
        payload,
        actor_id=actor_id,
    )


def _all_item_references(
    scope: str,
    path: Path,
    data: dict | None,
    *,
    owner_id: str | None = None,
) -> list[dict[str, JsonValue]]:
    """Return references for every item read from one current memory file."""
    if data is None:
        return []
    collection = "reflections" if scope == "personal" else "decisions"
    return [
        _item_reference(
            scope=scope,
            owner_id=owner_id,
            path=path,
            json_pointer=f"/{collection}/{index}",
            content=item,
        )
        for index, item in enumerate(data.get(collection, []))
    ]


def _observe_load(
    *,
    scope: str,
    path: Path,
    load: Callable[[], dict | None],
    recorder: RunBundleRecorder | None,
    owner_id: str | None = None,
) -> dict | None:
    """Load one memory file and record its read or migration transition."""
    before = None
    started = time.perf_counter()
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as file:
                before = json.load(file)
        loaded = load()
    except Exception as exc:
        _record_memory_operation(
            recorder,
            {
                "operation_type": "load",
                "purpose": "startup_context",
                "scope": scope,
                "path": str(path),
                "status": "failed",
                "state_hash_before": _state_hash(before),
                "state_hash_after": None,
                "records_read": [],
                "related_model_operation_ids": [],
                "latency_seconds": time.perf_counter() - started,
                "exception_category": type(exc).__name__,
                "safe_message": str(exc)[:500],
            },
            actor_id=owner_id,
        )
        raise
    _record_memory_operation(
        recorder,
        {
            "operation_type": "load",
            "purpose": "startup_context",
            "scope": scope,
            "path": str(path),
            "status": "completed" if loaded is not None else "missing",
            "state_hash_before": _state_hash(before),
            "state_hash_after": _state_hash(loaded),
            "state_changed": before != loaded,
            "records_read": _all_item_references(
                scope, path, loaded, owner_id=owner_id
            ),
            "related_model_operation_ids": [],
            "latency_seconds": time.perf_counter() - started,
        },
        actor_id=owner_id,
    )
    return loaded


def _agent_path(
    agent_name: str,
    *,
    memory_root: str | Path | None = None,
) -> Path:
    """
    Return the Path to the personal memory file for a given agent.

    Args:
        agent_name: Internal agent name key (e.g., "haiku", "gpt4o_mini").
        memory_root: Optional root replacing the interactive default.

    Returns:
        Path object pointing to data/memory/{agent_name}.json.

    Why:
        Centralizing path construction here prevents typos from scattering
        across load/save callers. If the naming convention changes, fix it once.
    """
    return _resolve_memory_root(memory_root) / f"{agent_name}.json"


def _shared_path(*, memory_root: str | Path | None = None) -> Path:
    """
    Return the Path to the shared consensus memory file.

    Args:
        memory_root: Optional root replacing the interactive default.

    Returns:
        Path object pointing to data/memory/shared.json.

    Why:
        Same rationale as _agent_path — one canonical location for the shared
        memory file. Separate from personal files so they don't collide.
    """
    return _resolve_memory_root(memory_root) / "shared.json"


def _migrate_legacy_file(
    agent_name: str,
    *,
    memory_root: str | Path | None = None,
) -> dict | None:
    """
    Convert an old-format personal memory file to the new structured schema.

    The old format was: {"summary": "...", "session_count": N}
    The new format is: {"session_count": N, "reflections": [...]}

    Args:
        agent_name: Internal agent name key.
        memory_root: Optional root replacing the interactive default.

    Returns:
        The migrated dict in the new schema, or None if no file exists.

    Why:
        Phase 1 stored flat summary strings. Rather than requiring users to
        delete their data/memory/ directory, we detect the old format and
        wrap it in the new schema with session="legacy". This preserves
        continuity — agents still remember prior sessions after the upgrade.
    """
    path = _agent_path(agent_name, memory_root=memory_root)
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


def load_personal(
    agent_name: str,
    *,
    memory_root: str | Path | None = None,
) -> dict | None:
    """
    Load the full personal memory dict for a single agent.

    Args:
        agent_name: Internal agent name key.
        memory_root: Optional root replacing the interactive default.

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
    path = _agent_path(agent_name, memory_root=memory_root)
    if not path.exists():
        return None

    # Attempt migration — returns new-format dict whether or not migration was needed
    return _migrate_legacy_file(agent_name, memory_root=memory_root)


def load_shared(*, memory_root: str | Path | None = None) -> dict | None:
    """
    Load the shared consensus memory dict.

    Args:
        memory_root: Optional root replacing the interactive default.

    Returns:
        The shared memory dict (with "session_count" and "decisions"),
        or None if no shared file exists yet.

    Why:
        Shared memory contains consensus decisions all agents agreed on.
        These are rendered differently in the prompt — as settled facts
        that should not be re-debated.
    """
    path = _shared_path(memory_root=memory_root)
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_all(
    agent_names: list[str],
    *,
    recorder: RunBundleRecorder | None = None,
    memory_root: str | Path | None = None,
) -> dict:
    """
    Load all memory (personal + shared) at session startup.

    Args:
        agent_names: List of agent name strings (e.g., ["haiku", "gpt4o_mini", "gemini_flash"]).
        recorder: Optional run recorder for load and migration provenance.
        memory_root: Optional root for every startup memory read.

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
    root = _resolve_memory_root(memory_root)
    root.mkdir(parents=True, exist_ok=True)

    personal: dict[str, dict | None] = {}
    for name in agent_names:
        personal[name] = _observe_load(
            scope="personal",
            owner_id=name,
            path=_agent_path(name, memory_root=root),
            load=lambda name=name: load_personal(name, memory_root=root),
            recorder=recorder,
        )

    return {
        "personal": personal,
        "shared": _observe_load(
            scope="shared",
            path=_shared_path(memory_root=root),
            load=lambda: load_shared(memory_root=root),
            recorder=recorder,
        ),
    }


def save_personal(
    agent_name: str,
    reflection_entry: dict,
    session_count: int,
    *,
    recorder: RunBundleRecorder | None = None,
    related_model_operation_ids: list[str] | None = None,
    memory_root: str | Path | None = None,
) -> None:
    """
    Append a new session reflection to an agent's personal memory file.

    Args:
        agent_name: Internal agent name key.
        reflection_entry: Dict with keys: "session", "goal", "summary",
                          "my_contributions", "open_questions".
        session_count: The current session number to store.
        recorder: Optional run recorder for before and after state provenance.
        related_model_operation_ids: Calls that generated the written reflection.
        memory_root: Optional root for this personal-memory write.

    Returns:
        None. Writes to disk.

    Why:
        Appending (not overwriting) preserves the agent's arc across sessions.
        Each reflection entry captures what the agent personally contributed
        and what questions remain open — this differentiation is what we expect
        to produce divergent agent perspectives over time.
    """
    root = _resolve_memory_root(memory_root)
    root.mkdir(parents=True, exist_ok=True)
    path = _agent_path(agent_name, memory_root=root)
    started = time.perf_counter()

    # Load existing data or start fresh
    existing = {"session_count": 0, "reflections": []}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing = json.load(f)
        # Handle legacy files that haven't been migrated yet
        if "reflections" not in existing:
            migrated = _migrate_legacy_file(agent_name, memory_root=root)
            existing = migrated if migrated else {"session_count": 0, "reflections": []}

    existing["session_count"] = session_count
    existing["reflections"].append(reflection_entry)

    before = None
    if path.exists():
        with path.open("r", encoding="utf-8") as file:
            before = json.load(file)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        _record_memory_operation(
            recorder,
            {
                "operation_type": "write",
                "purpose": "personal_reflection",
                "scope": "personal",
                "path": str(path),
                "status": "failed",
                "state_hash_before": _state_hash(before),
                "state_hash_after": None,
                "records_written": [],
                "related_model_operation_ids": related_model_operation_ids or [],
                "latency_seconds": time.perf_counter() - started,
                "exception_category": type(exc).__name__,
                "safe_message": str(exc)[:500],
            },
            actor_id=agent_name,
        )
        raise
    written_index = len(existing["reflections"]) - 1
    _record_memory_operation(
        recorder,
        {
            "operation_type": "write",
            "purpose": "personal_reflection",
            "scope": "personal",
            "path": str(path),
            "status": "completed",
            "state_hash_before": _state_hash(before),
            "state_hash_after": _state_hash(existing),
            "records_written": [
                _item_reference(
                    scope="personal",
                    owner_id=agent_name,
                    path=path,
                    json_pointer=f"/reflections/{written_index}",
                    content=reflection_entry,
                    source_run_id=(
                        recorder.manifest.run_id if recorder is not None else None
                    ),
                )
            ],
            "related_model_operation_ids": related_model_operation_ids or [],
            "latency_seconds": time.perf_counter() - started,
        },
        actor_id=agent_name,
    )


def save_shared(
    decisions: list[dict],
    session_count: int,
    *,
    recorder: RunBundleRecorder | None = None,
    related_model_operation_ids: list[str] | None = None,
    memory_root: str | Path | None = None,
) -> None:
    """
    Append consensus decisions from this session to the shared memory file.

    Args:
        decisions: List of decision dicts, each with keys: "session", "goal", "items".
                   Typically one entry per session containing the list of agreed-upon items.
        session_count: The current session number to store.
        recorder: Optional run recorder for before and after state provenance.
        related_model_operation_ids: Calls that generated or consolidated the decisions.
        memory_root: Optional root for this shared-memory write.

    Returns:
        None. Writes to disk.

    Why:
        Shared decisions represent group consensus — things all agents agreed on.
        By appending per-session (not overwriting), agents see the full history
        of what was decided across all sessions, grouped chronologically.
    """
    root = _resolve_memory_root(memory_root)
    root.mkdir(parents=True, exist_ok=True)
    path = _shared_path(memory_root=root)
    started = time.perf_counter()

    # Load existing shared data or start fresh
    existing = {"session_count": 0, "decisions": []}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing = json.load(f)

    existing["session_count"] = session_count
    existing["decisions"].extend(decisions)

    before = None
    if path.exists():
        with path.open("r", encoding="utf-8") as file:
            before = json.load(file)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        _record_memory_operation(
            recorder,
            {
                "operation_type": "write",
                "purpose": "shared_decision",
                "scope": "shared",
                "path": str(path),
                "status": "failed",
                "state_hash_before": _state_hash(before),
                "state_hash_after": None,
                "records_written": [],
                "related_model_operation_ids": related_model_operation_ids or [],
                "latency_seconds": time.perf_counter() - started,
                "exception_category": type(exc).__name__,
                "safe_message": str(exc)[:500],
            },
        )
        raise
    first_written_index = len(existing["decisions"]) - len(decisions)
    _record_memory_operation(
        recorder,
        {
            "operation_type": "write",
            "purpose": "shared_decision",
            "scope": "shared",
            "path": str(path),
            "status": "completed",
            "state_hash_before": _state_hash(before),
            "state_hash_after": _state_hash(existing),
            "records_written": [
                _item_reference(
                    scope="shared",
                    path=path,
                    json_pointer=f"/decisions/{first_written_index + offset}",
                    content=decision,
                    source_run_id=(
                        recorder.manifest.run_id if recorder is not None else None
                    ),
                )
                for offset, decision in enumerate(decisions)
            ],
            "related_model_operation_ids": related_model_operation_ids or [],
            "latency_seconds": time.perf_counter() - started,
        },
    )


# ---------------------------------------------------------------------------
# Legacy compatibility — kept for Phase 1 code that still calls these
# ---------------------------------------------------------------------------

def save(
    agent_name: str,
    summary: str,
    session_count: int | None = None,
    *,
    memory_root: str | Path | None = None,
) -> None:
    """
    Legacy save function — wraps the old flat-summary format into the new schema.

    Args:
        agent_name: Internal agent name key.
        summary: The summary string to store.
        session_count: Optional session counter. If None, auto-increments.
        memory_root: Optional root for this compatibility write.

    Returns:
        None. Writes to disk in the new structured format.

    Why:
        Kept for backward compatibility during the Phase 1 → Phase 2 transition.
        The shutdown code in chat_room.py will be updated to call save_personal()
        directly, at which point this function can be removed.
    """
    root = _resolve_memory_root(memory_root)
    root.mkdir(parents=True, exist_ok=True)
    path = _agent_path(agent_name, memory_root=root)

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
    save_personal(agent_name, reflection, new_count, memory_root=root)


def load(
    agent_name: str,
    *,
    memory_root: str | Path | None = None,
) -> str | None:
    """
    Legacy load function — returns a flat summary string for backward compatibility.

    Args:
        agent_name: Internal agent name key.
        memory_root: Optional root for this compatibility read.

    Returns:
        Summary string from the most recent reflection, or None if no file exists.

    Why:
        Kept for backward compatibility. Returns the most recent reflection's
        summary, which is the closest equivalent to the old flat format.
    """
    data = load_personal(agent_name, memory_root=memory_root)
    if data is None:
        return None

    reflections = data.get("reflections", [])
    if not reflections:
        return None

    # Return the most recent reflection's summary
    return reflections[-1].get("summary")
