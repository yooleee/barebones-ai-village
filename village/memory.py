# =============================================================================
# village/memory.py
# -----------------------------------------------------------------------------
# Responsible for: Structured and no-persistence memory policies, immutable prompt
#                  contributions, safe operator controls and operation evidence.
# Role in project: The selected policy owns startup loading, retrieval and writes.
#                  Legacy load/save wrappers preserve older callers.
# Assumptions: Ordinary structured memory defaults to data/memory/. Controlled
#              runs supply isolated roots. No persistence reads no inherited state.
#              Reads do not create directories. Approved writes initialize storage.
# =============================================================================

from __future__ import annotations

import json
import os
from hashlib import sha256
from uuid import uuid4
from copy import deepcopy
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Callable, Literal

from experiment.recorder import RecorderError, RecorderStateError, RunBundleRecorder, content_sha256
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
        This is the compatibility selection rule used by contribution preparation.
        Rendering consumes its selected records instead of applying a second slice.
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


@dataclass(frozen=True)
class MemoryContribution:
    """Snapshot rendered memory and its canonical source evidence.

    Text and reference JSON are immutable strings. Exported references are fresh
    dictionaries so consumers cannot mutate the snapshot through nested values.
    This keeps prompt construction and provenance tied to the same selection.
    """

    text: str
    references_json: str
    recipient_id: str
    operation_id: str | None = None
    selection_reason: str | None = None

    @property
    def references(self) -> list[dict[str, JsonValue]]:
        """Return an independent JSON-compatible copy for event serialization."""
        return json.loads(self.references_json)

    @property
    def memory_bytes(self) -> int:
        """Preserve the legacy reference-byte gate, including its empty-list rule."""
        return 0 if self.references_json == "[]" else len(self.references_json.encode("utf-8"))

    @property
    def rendered_bytes(self) -> int:
        """Measure the rendered contribution separately from reference overhead."""
        return len(self.text.encode("utf-8"))


def prepare_memory_contribution(
    agent_name: str,
    personal: dict | None,
    shared: dict | None,
    *,
    window: int,
    memory_root: str | Path | None = None,
) -> MemoryContribution:
    """Select once and snapshot the current structured-memory contribution.

    Args:
        agent_name: Owner identity for the supplied personal state.
        personal: That owner's loaded memory, or None.
        shared: Loaded group memory, or None.
        window: Legacy recent-entry window. Zero retains its existing all-entry behavior.
        memory_root: Explicit source root used in provenance, without filesystem I/O.

    Returns:
        Immutable prompt text and canonical evidence from the same ordered selection.

    Why:
        Rendering selected references prevents independent prompt and evidence slicing.
        This compatibility helper trusts the caller's personal-state ownership, as the
        existing entry point does. The session policy enforces ownership before calling this helper.
    """
    references = select_context_references(
        agent_name, personal, shared, window=window, memory_root=memory_root,
    )
    references_json = json.dumps(
        references, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    sections = []
    for scope in ("shared", "personal"):
        entries = [item["content"] for item in references if item["scope"] == scope]
        if not entries:
            continue
        lines = [
            "SHARED PROJECT MEMORY (consensus decisions — final, do not re-debate):"
            if scope == "shared" else "YOUR PERSONAL MEMORY:"
        ]
        for entry in entries:
            session_label = entry.get("session", "?")
            goal_label = entry.get("goal", "Unknown goal")
            lines.append(f"[Session {session_label} — {goal_label}]")
            if scope == "shared":
                for item in entry.get("items", []):
                    lines.append(f"  • {item}")
            else:
                lines.append(f"  Summary: {entry.get('summary', 'N/A')}")
                lines.append(f"  Your contributions: {entry.get('my_contributions', 'N/A')}")
                open_questions = entry.get("open_questions", [])
                if open_questions:
                    lines.append(f"  Open questions: {', '.join(open_questions)}")
        sections.append("\n".join(lines))
    return MemoryContribution(
        "\n\n".join(sections) or "No prior sessions.", references_json, agent_name,
    )


class MemoryContextError(RuntimeError):
    """Stop an unintended memory condition, without exposing stored content."""

    def __init__(self, message: str, *, recipient_id: str | None = None) -> None:
        """Attach the intended recipient to a bounded, locally authored error."""
        super().__init__(message)
        self.recipient_id = recipient_id


class MemorySourceError(MemoryContextError):
    """Identify a source failure using only its path and locally authored diagnostics."""

    def __init__(self, path: Path, reason: str) -> None:
        """Build a safe operator diagnostic without including stored memory text.

        Args:
            path: Memory file being loaded.
            reason: Locally authored description, never raw exception or source text.
        Returns:
            None. The exception message identifies the failing source.
        Why:
            Startup can expose this bounded diagnostic while hiding arbitrary errors.
        """
        super().__init__(f"{path}: {reason}")


@dataclass(frozen=True)
class MemoryWriteResult:
    """Separate a write outcome from what is known to have reached storage."""

    outcome: str
    persistence: str
    growth_bytes: int | None = 0


class MemoryWriteError(MemoryContextError):
    """Stop a session after a write failure while retaining its storage outcome."""

    def __init__(self, result: MemoryWriteResult) -> None:
        super().__init__("Memory write failed. Further memory work stopped.")
        self.result = result


@dataclass(frozen=True)
class _MemoryTransition:
    """Freeze the source identity and the exact authorized replacement bytes."""

    source_hash: str | None
    state_json: str
    serialized: bytes
    growth_bytes: int


@dataclass(frozen=True)
class MemorySourceInspection:
    """Immutable operator view of one source, including unparseable-file identity.

    JSON strings keep nested content immutable. Accessors return detached values.
    Missing/unreadable sources have no bytes hash. Invalid readable bytes retain
    their hash but do not become trusted state or invented item references.
    """

    scope: str
    owner_id: str | None
    path: str
    status: Literal["missing", "empty", "structured", "legacy", "invalid", "unreadable"]
    bytes_sha256: str | None = None
    state_sha256: str | None = None
    state_json: str | None = None
    references_json: str = "[]"
    reason: str | None = None

    @property
    def state(self) -> dict | None:
        """Return a detached valid source state, without changing the inspected snapshot."""
        return json.loads(self.state_json) if self.state_json is not None else None

    @property
    def references(self) -> list[dict]:
        """Return detached provenance for current-format stored items."""
        return json.loads(self.references_json)


@dataclass(frozen=True)
class MemoryControlResult:
    """Explicit initialization or unsupported-operation outcome without hidden effects."""

    operation: Literal["reset", "consolidate"]
    status: Literal["created", "already_empty", "rejected", "failed", "unsupported"]
    root: str | None = None
    reason: str | None = None


class StructuredMemoryContext:
    """Own structured retrieval and budgeted writes for the sequential session.

    Personal state is selected by active identity. The same owned state determines
    shutdown transitions, preventing independent reconstruction by the environment.
    """

    policy_identity = ("phase2a-structured", "1.0")
    requires_persistence_shutdown = True

    def __init__(
        self, agent_ids: list[str], memories: dict, *, window: int,
        memory_root: str | Path | None = None,
    ) -> None:
        """Snapshot loaded state without reading or writing persistent files.

        Args:
            agent_ids: Active roster allowed to retrieve personal and shared records.
            memories: Loaded personal/shared dictionaries to copy, never mutate.
            window: Existing recent-entry selection parameter.
            memory_root: Provenance root, not an instruction to load files.

        Why:
            Callers must not substitute personal records or mutate a session snapshot.
            Validation errors use a distinct exception so provider retries cannot hide them.
        """
        if not isinstance(memories, dict) or not isinstance(memories.get("personal", {}), dict):
            raise MemoryContextError("Invalid memory container.")
        if len(set(agent_ids)) != len(agent_ids):
            raise MemoryContextError("Duplicate memory recipient identity.")
        self._agent_ids = frozenset(agent_ids)
        self._window = window
        self._memory_root = memory_root
        try:
            self._memories = deepcopy(memories)
        except Exception as exc:
            raise MemoryContextError("Cannot snapshot loaded memory.") from exc

    @staticmethod
    def requested_sources(
        agent_ids: list[str], *, memory_root: str | Path | None = None,
    ) -> list[str]:
        """Declare source paths without reading files or creating directories.

        Args:
            agent_ids: Active personal owners in manifest order.
            memory_root: Explicit experimental root or ordinary compatibility default.

        Returns:
            Personal paths followed by the shared source path.

        Why:
            The selected policy must declare its own inputs before loading them.
        """
        return memory_source_paths(agent_ids, memory_root=memory_root)

    @classmethod
    def load(
        cls, agent_ids: list[str], *, window: int,
        memory_root: str | Path | None = None, allow_migration: bool = True,
        recorder: RunBundleRecorder | None = None,
    ) -> StructuredMemoryContext:
        """Load and validate owned state before returning an initialized policy.

        Args:
            agent_ids: Active personal owners in source-loading order.
            window: Existing recent-entry selection setting.
            memory_root: Explicit controlled root or ordinary compatibility default.
            allow_migration: False for controlled runs, which require isolated current-format sources.
            recorder: Optional sink for source loading and migration evidence.

        Returns:
            The initialized policy. Invalid sources raise before a caller can use it.

        Why:
            The environment must not read structured memory before the selected
            policy decides how to load. Existing compatibility loaders stay inside
            this adapter, preserving their migration and evidence behavior.
        """
        memories = load_all(
            agent_ids, recorder=recorder, memory_root=memory_root,
            allow_migration=allow_migration,
        )
        context = cls(agent_ids, memories, window=window, memory_root=memory_root)
        context.validate()
        return context

    def validate(self) -> None:
        """Validate every active source before any provider is constructed."""
        for agent_id in self._agent_ids:
            _validate_structured_state(self._memories.get("personal", {}).get(agent_id), "personal")
        _validate_structured_state(self._memories.get("shared"), "shared")

    def check_session(self, agent_ids: list[str], *, window: int, memory_root: str | Path | None) -> None:
        """Reject substitution of the roster, settings, or root during context handoff.

        Args:
            agent_ids: Actual session recipients.
            window: Session selection setting.
            memory_root: Actual session provenance root.

        Why:
            The validated startup snapshot must describe the session that consumes it.
        """
        if (self._agent_ids != frozenset(agent_ids) or len(agent_ids) != len(self._agent_ids)
                or self._window != window
                or _resolve_memory_root(self._memory_root).resolve() != _resolve_memory_root(memory_root).resolve()):
            raise MemoryContextError("Memory context does not match the session.")

    @staticmethod
    def inspect(
        agent_ids: list[str], *, memory_root: str | Path,
        recorder: RunBundleRecorder | None = None,
    ) -> tuple[MemorySourceInspection, ...]:
        """Inspect explicitly scoped disk sources without loading or changing policy state.

        Args:
            agent_ids: Operator-selected personal owners, in report order.
            memory_root: Required root, which may be normal memory or an absent path.
            recorder: Optional external strict evidence sink, never created by inspection.

        Returns:
            Immutable per-source reports, personal sources followed by shared state.
            A bad source does not hide the remaining source reports.

        Why:
            Diagnostics must not migrate legacy files, create directories, refresh
            a live cache, or grant task-facing agents additional memory access.
        """
        return _observe_control(
            lambda: StructuredMemoryContext._inspect_sources(agent_ids, memory_root=memory_root),
            "inspect", recorder, memory_root,
        )

    @staticmethod
    def _inspect_sources(agent_ids: list[str], *, memory_root: str | Path) -> tuple[MemorySourceInspection, ...]:
        """Read operator-selected sources after the optional observation boundary."""
        if memory_root is None:
            raise MemoryContextError("Inspection requires an explicit memory root.")
        if (any(not isinstance(name, str) or not name or name in {".", "..", "shared"}
                or "/" in name or "\\" in name for name in agent_ids)
                or len(set(agent_ids)) != len(agent_ids)):
            raise MemoryContextError("Inspection requires distinct personal file identities.")
        root = Path(memory_root)
        sources = [("personal", name, _agent_path(name, memory_root=root)) for name in agent_ids]
        sources.append(("shared", None, _shared_path(memory_root=root)))
        return tuple(_inspect_memory_source(scope, owner, path, root) for scope, owner, path in sources)

    @staticmethod
    def reset(*, memory_root: str | Path, recorder: RunBundleRecorder | None = None) -> MemoryControlResult:
        """Initialize an explicitly requested isolated root without removing contents.

        Args:
            memory_root: Operator-owned experimental directory, never an implicit default.
            recorder: Optional external evidence sink, never a directory inside this root.

        Returns:
            Created, already empty, rejected, or failed, with a bounded reason.

        Why:
            Experimental initialization must not erase earlier evidence or ordinary
            memory. This operation never runs automatically between sessions and
            does not replace an existing policy instance's cached state.
        """
        return _observe_control(
            lambda: _initialize_memory_root(memory_root=memory_root),
            "reset", recorder, memory_root,
        )

    def consolidate(self, *, recorder: RunBundleRecorder | None = None) -> MemoryControlResult:
        """Declare unsupported consolidation without reading, writing, or calling a model.

        Returns:
            An unsupported result. Environment-scheduled summaries are not a
            substitute implementation of policy consolidation.
        """
        return _observe_control(
            lambda: MemoryControlResult(
                "consolidate", "unsupported", reason="Structured policy does not support consolidation.",
            ), "consolidate", recorder, None,
        )

    def next_session_count(self) -> int:
        """Return the next counter across the owned active personal and shared state."""
        states = [self._memories.get("personal", {}).get(name) for name in self._agent_ids]
        states.append(self._memories.get("shared"))
        return max([0, *[(state or {}).get("session_count", 0) for state in states]]) + 1

    def write(
        self, *, scope: str, entries: list[dict], session_count: int,
        authorize: Callable[[int], bool], account: Callable[[int], None],
        owner_id: str | None = None, recorder: RunBundleRecorder | None = None,
        related_model_operation_ids: list[str] | None = None,
    ) -> MemoryWriteResult:
        """Prepare, authorize and persist one owned transition without rebuilding it.

        Args:
            scope: Personal or shared storage namespace.
            entries: Accepted observations to append, copied before authorization.
            session_count: Session counter for the resulting state.
            authorize: Environment's non-mutating growth-budget check.
            account: Environment's accounting callback after confirmed persistence.
            owner_id: Active personal owner, absent for shared writes.
            recorder: Optional evidence sink, whose failure must stop the caller.
            related_model_operation_ids: Calls that produced the observations.

        Returns:
            Confirmed persistence or an explicit budget rejection.

        Why:
            Budgeting, storage and cache must describe the same transition. This
            sequential protocol does not lock out concurrent external writers.
        """
        purpose = "personal_reflection" if scope == "personal" else "shared_decision"
        operation_id = _start_memory_operation(recorder, "write", scope, purpose, actor_id=owner_id)
        started = time.perf_counter()
        path = None
        before = None
        transition = None
        first_index = 0
        accounting_status = "not_applied"
        related_model_operation_ids = list(related_model_operation_ids or [])
        field = "reflections" if scope == "personal" else "decisions"
        try:
            if scope not in {"personal", "shared"}:
                raise MemoryContextError("Invalid write scope.")
            if ((scope == "personal" and owner_id not in self._agent_ids)
                    or (scope == "shared" and owner_id is not None)):
                raise MemoryContextError("Invalid write owner.")
            path = (_agent_path(owner_id, memory_root=self._memory_root)
                    if scope == "personal" else _shared_path(memory_root=self._memory_root))
            before = (self._memories.get("personal", {}).get(owner_id)
                      if scope == "personal" else self._memories.get("shared"))
            baseline = before or {"session_count": 0, field: []}
            first_index = len(baseline.get(field, []))
            after = {**baseline, "session_count": session_count,
                     field: [*baseline.get(field, []), *deepcopy(entries)]}
            _validate_structured_state(after, scope)
            state_json = json.dumps(after, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False)
            baseline_json = json.dumps(baseline, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":"), allow_nan=False)
            transition = _MemoryTransition(
                _state_hash(before), state_json,
                json.dumps(after, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                max(0, len(state_json.encode("utf-8")) - len(baseline_json.encode("utf-8"))),
            )
        except Exception:
            result = MemoryWriteResult("preparation_failed", "unchanged")
        else:
            try:
                approved = authorize(transition.growth_bytes)
            except Exception:
                approved = None
            if not isinstance(approved, bool):
                result = MemoryWriteResult("authorization_failed", "unchanged")
            elif not approved:
                result = MemoryWriteResult("budget_rejected", "unchanged")
            else:
                try:
                    current = _read_memory_file(path)
                    if _state_hash(current) != transition.source_hash:
                        result = MemoryWriteResult("stale_state", "unchanged")
                    else:
                        _replace_memory_bytes(path, transition.serialized)
                        result = MemoryWriteResult("completed", "persisted", transition.growth_bytes)
                except Exception:
                    # An I/O error alone cannot establish whether replacement occurred.
                    try:
                        observed = _read_memory_file(path)
                        observed_hash = _state_hash(observed)
                        if observed_hash == transition.source_hash:
                            result = MemoryWriteResult("storage_failed", "unchanged")
                        elif path.read_bytes() == transition.serialized:
                            result = MemoryWriteResult("storage_failed", "persisted", transition.growth_bytes)
                        else:
                            result = MemoryWriteResult("storage_failed", "unknown", None)
                    except Exception:
                        result = MemoryWriteResult("storage_failed", "unknown", None)

        if result.persistence == "persisted":
            after = json.loads(transition.state_json)
            if scope == "personal":
                self._memories.setdefault("personal", {})[owner_id] = after
            else:
                self._memories["shared"] = after
            # These effects precede publication, which can independently fail.
            try:
                account(result.growth_bytes)
                accounting_status = "completed"
            except Exception:
                accounting_status = "failed"
                if result.outcome == "completed":
                    result = MemoryWriteResult("accounting_failed", "persisted", result.growth_bytes)
        records = []
        if result.persistence == "persisted":
            records = [_item_reference(
                scope=scope, owner_id=owner_id, path=path,
                json_pointer=f"/{field}/{index}", content=entry,
                source_run_id=recorder.manifest.run_id if recorder is not None else None,
            ) for index, entry in enumerate(after[field][first_index:], start=first_index)]
        _record_memory_operation(recorder, {
            "operation_type": "write", "purpose": "personal_reflection" if scope == "personal" else "shared_decision",
            "scope": scope, "path": str(path) if path is not None else None,
            "status": "completed" if result.outcome == "completed" else ("skipped" if result.outcome == "budget_rejected" else "failed"),
            "write_outcome": result.outcome, "persistence": result.persistence,
            "growth_bytes": result.growth_bytes,
            "accounting_status": accounting_status,
            "proposed_growth_bytes": transition.growth_bytes if transition else None,
            "state_hash_before": _state_hash(before),
            "state_hash_after": _state_hash(after) if result.persistence == "persisted" else None,
            "records_written": records,
            "related_model_operation_ids": related_model_operation_ids or [],
            "latency_seconds": time.perf_counter() - started,
        }, actor_id=owner_id, operation_id=operation_id)
        if result.outcome not in {"completed", "budget_rejected"}:
            raise MemoryWriteError(result)
        return result

    def retrieve(self, agent_id: str) -> MemoryContribution:
        """Return only the recipient's personal records and the group's shared records.

        Args:
            agent_id: Active recipient, never a caller-supplied memory owner override.

        Returns:
            An immutable, recipient-bound contribution from the session snapshot.

        Why:
            Missing state is normal, but malformed records and unknown recipients
            must fail instead of silently changing the memory condition.
        """
        if agent_id not in self._agent_ids:
            raise MemoryContextError("Unknown memory recipient.", recipient_id=agent_id)
        personal = self._memories.get("personal", {}).get(agent_id)
        shared = self._memories.get("shared")
        try:
            _validate_structured_state(personal, "personal")
            _validate_structured_state(shared, "shared")
            return prepare_memory_contribution(
                agent_id, personal, shared, window=self._window, memory_root=self._memory_root,
            )
        except Exception as exc:
            raise MemoryContextError(
                "Memory validation or retrieval failed.", recipient_id=agent_id,
            ) from exc


def _initialize_memory_root(*, memory_root: str | Path) -> MemoryControlResult:
    """Initialize an isolated empty root without deleting existing state for either policy."""
    if memory_root is None:
        return MemoryControlResult("reset", "rejected", reason="An explicit root is required.")
    path = Path(memory_root)
    try:
        root = path.resolve()
        normal = _resolve_memory_root(None).resolve()
        if root.is_relative_to(normal) or normal.is_relative_to(root):
            return MemoryControlResult("reset", "rejected", str(path), "Root overlaps normal memory.")
        if path.is_symlink():
            return MemoryControlResult("reset", "rejected", str(path), "A root link cannot be initialized.")
        if path.exists():
            if not path.is_dir():
                return MemoryControlResult("reset", "rejected", str(path), "Root is not a directory.")
            if next(path.iterdir(), None) is not None:
                return MemoryControlResult("reset", "rejected", str(path), "Root is populated.")
            return MemoryControlResult("reset", "already_empty", str(path))
        path.mkdir(parents=True, exist_ok=False)
    except (OSError, RuntimeError):
        return MemoryControlResult("reset", "failed", str(path), "Root initialization failed.")
    return MemoryControlResult("reset", "created", str(path))


@dataclass(frozen=True)
class MemoryInspectionResult:
    """Policy-level inspection when no persistent sources are managed.

    An empty source list here describes the policy, not the contents of a directory.
    Structured source inspection retains its existing per-source return records.
    """

    status: Literal["retention_disabled"] = "retention_disabled"
    sources: tuple[MemorySourceInspection, ...] = ()


class NoPersistenceMemoryContext:
    """Own an empty per-session memory condition without reading inherited storage.

    Current conversation history and task artifacts remain environment-owned.
    Configuration selects this policy without removing current conversation history.
    """

    policy_identity = ("no-persistence", "1.0")
    requires_persistence_shutdown = False

    def __init__(self, agent_ids: list[str], *, window: int, memory_root: str | Path | None = None) -> None:
        """Bind recipients and configuration without retaining observations or opening files."""
        self._agent_ids = tuple(agent_ids)
        self._window = window
        self._memory_root = memory_root
        self.validate()

    def validate(self) -> None:
        """Reject invalid identities/settings without consulting persistent state."""
        if (any(not isinstance(name, str) or not name for name in self._agent_ids)
                or len(set(self._agent_ids)) != len(self._agent_ids)
                or not isinstance(self._window, int) or isinstance(self._window, bool)
                or self._window < 0):
            raise MemoryContextError("Invalid no-persistence session configuration.")

    def check_session(self, agent_ids: list[str], *, window: int, memory_root: str | Path | None) -> None:
        """Reject substitution of the recipient roster, settings, or scoped root."""
        if (set(agent_ids) != set(self._agent_ids) or len(agent_ids) != len(self._agent_ids)
                or window != self._window
                or _resolve_memory_root(memory_root).resolve() != _resolve_memory_root(self._memory_root).resolve()):
            raise MemoryContextError("Memory context does not match the session.")

    @staticmethod
    def requested_sources(agent_ids: list[str], *, memory_root: str | Path | None = None) -> list[str]:
        """Declare no inherited sources regardless of the supplied roster or root."""
        return []

    @staticmethod
    def _check_recorder(recorder: RunBundleRecorder | None) -> None:
        """Prevent this policy from emitting evidence under another policy or older contract."""
        if recorder is not None and (
            recorder.manifest.schema_version not in {"1.8.0", "1.9.0"}
            or recorder.manifest.memory.evidence_version != "1.1"
            or recorder.manifest.memory.policy_name != "no-persistence"
            or recorder.manifest.memory.policy_version != "1.0"
        ):
            raise MemoryContextError("No persistence requires its declared versioned evidence sink.")

    @classmethod
    def load(cls, agent_ids: list[str], *, window: int, memory_root: str | Path | None = None,
             allow_migration: bool = True, recorder: RunBundleRecorder | None = None) -> NoPersistenceMemoryContext:
        """Initialize empty owned state, with paired evidence and no inherited file access.

        Args:
            agent_ids: Allowed session recipients.
            window: Preserved configuration value, unused for empty selection.
            memory_root: Scope identity only. Loading never reads or creates it.
            allow_migration: False requires controlled-root isolation. This policy never migrates.
            recorder: Optional external recorder declaring this policy and evidence 1.1.

        Returns:
            A validated empty policy instance. Invalid settings fail before use.
        """
        cls._check_recorder(recorder)
        operation_id = _start_memory_operation(recorder, "load", "session", "startup_context")
        payload = {"operation_type": "load", "scope": "session", "purpose": "startup_context",
                   "records_read": [], "state_hash_before": None, "state_hash_after": None,
                   "related_model_operation_ids": []}
        try:
            if not allow_migration:
                root = _resolve_memory_root(memory_root).resolve()
                normal = _resolve_memory_root(None).resolve()
                if memory_root is None or root == normal or root.is_relative_to(normal):
                    raise MemoryContextError("Controlled memory requires an explicit isolated root.")
            context = cls(agent_ids, window=window, memory_root=memory_root)
        except MemoryContextError:
            _record_memory_operation(recorder, {**payload, "status": "failed", "failure_stage": "validation"}, operation_id=operation_id)
            raise
        _record_memory_operation(recorder, {**payload, "status": "completed", "load_outcome": "retention_disabled"}, operation_id=operation_id)
        return context

    def retrieve(self, agent_id: str) -> MemoryContribution:
        """Return the standard empty rendering for a validated recipient without file access."""
        if agent_id not in self._agent_ids:
            raise MemoryContextError("Unknown memory recipient.", recipient_id=agent_id)
        return MemoryContribution("No prior sessions.", "[]", agent_id, selection_reason="retention_disabled")

    def write(self, *, scope: str, entries: list[dict], session_count: int,
              authorize: Callable[[int], bool], account: Callable[[int], None],
              owner_id: str | None = None, recorder: RunBundleRecorder | None = None,
              related_model_operation_ids: list[str] | None = None) -> MemoryWriteResult:
        """Decline retention explicitly without invoking storage or budget callbacks.

        Args:
            scope: Personal or shared destination requested by the environment.
            entries: Observations offered for retention, never copied or stored.
            session_count: Supplied session label, unused because no transition is proposed.
            authorize: Environment growth gate, unused without a proposed write.
            account: Environment growth accounting, unused without persistence.
            owner_id: Required active recipient for personal observations.
            recorder: Optional recorder for intent and policy-declined outcome.
            related_model_operation_ids: Producer links retained only in operation evidence.

        Returns:
            Policy-declined retention with unchanged storage and zero actual growth.
        """
        self._check_recorder(recorder)
        purpose = "personal_reflection" if scope == "personal" else "shared_decision"
        operation_id = _start_memory_operation(recorder, "write", scope, purpose, actor_id=owner_id)
        payload = {"operation_type": "write", "scope": scope, "purpose": purpose,
                   "persistence": "unchanged", "growth_bytes": 0, "proposed_growth_bytes": None,
                   "accounting_status": "not_applied", "state_hash_before": None, "state_hash_after": None,
                   "records_written": [], "related_model_operation_ids": related_model_operation_ids or []}
        if (scope not in {"personal", "shared"} or (scope == "personal" and owner_id not in self._agent_ids)
                or (scope == "shared" and owner_id is not None)):
            _record_memory_operation(recorder, {**payload, "status": "failed", "failure_stage": "validation"}, actor_id=owner_id, operation_id=operation_id)
            raise MemoryContextError("Invalid no-persistence write owner or scope.")
        _record_memory_operation(recorder, {**payload, "status": "skipped", "write_outcome": "policy_declined"}, actor_id=owner_id, operation_id=operation_id)
        return MemoryWriteResult("policy_declined", "unchanged", 0)

    @classmethod
    def inspect(cls, agent_ids: list[str], *, memory_root: str | Path,
                recorder: RunBundleRecorder | None = None) -> MemoryInspectionResult:
        """Report disabled retention, not directory emptiness, without reading sources."""
        cls._check_recorder(recorder)
        def report() -> MemoryInspectionResult:
            if memory_root is None:
                raise MemoryContextError("Inspection requires an explicit memory root.")
            cls(agent_ids, window=0, memory_root=memory_root).validate()
            return MemoryInspectionResult()

        return _observe_control(report, "inspect", recorder, memory_root)

    @classmethod
    def reset(cls, *, memory_root: str | Path, recorder: RunBundleRecorder | None = None) -> MemoryControlResult:
        """Apply shared safe initialization rules only on an explicit operator request."""
        cls._check_recorder(recorder)
        return _observe_control(lambda: _initialize_memory_root(memory_root=memory_root), "reset", recorder, memory_root)

    def consolidate(self, *, recorder: RunBundleRecorder | None = None) -> MemoryControlResult:
        """Report unsupported consolidation without substituting a write or model call."""
        self._check_recorder(recorder)
        return _observe_control(lambda: MemoryControlResult("consolidate", "unsupported",
            reason="No-persistence policy does not support consolidation."), "consolidate", recorder, None)


def resolve_memory_policy(name: str, version: str) -> type[StructuredMemoryContext] | type[NoPersistenceMemoryContext]:
    """Resolve an executable policy identity without I/O or provider construction.

    Args:
        name: Declared policy name from configuration.
        version: Exact declared implementation version.

    Returns:
        The concrete implementation for the exact configured identity.

    Why:
        Unknown metadata must not silently execute the current policy. Historical
        readers remain independent of this runtime selection restriction.
    """
    if (name, version) == StructuredMemoryContext.policy_identity:
        return StructuredMemoryContext
    if (name, version) == NoPersistenceMemoryContext.policy_identity:
        return NoPersistenceMemoryContext
    raise MemoryContextError("Unsupported memory policy name or version.")


def _validate_structured_state(state: dict | None, scope: str) -> None:
    """Validate loaded state using the same rules at startup and retrieval.

    Args:
        state: One personal/shared state. None is a missing source.
        scope: Personal or shared collection shape.

    Why:
        Empty objects and optional legacy entry fields remain valid, but malformed
        collections and counters cannot be hidden as first-run absence.
    """
    if state is None:
        return
    if not isinstance(state, dict):
        raise MemoryContextError("Invalid memory state.")
    counter = state.get("session_count", 0)
    if isinstance(counter, bool) or not isinstance(counter, int) or counter < 0:
        raise MemoryContextError("Invalid memory session counter.")
    collection, list_field = ("reflections", "open_questions") if scope == "personal" else ("decisions", "items")
    if collection not in state and set(state) - {"session_count"}:
        raise MemoryContextError("Unsupported memory file shape.")
    entries = state.get(collection, [])
    if not isinstance(entries, list):
        raise MemoryContextError("Invalid memory collection.")
    for entry in entries:
        if not isinstance(entry, dict):
            raise MemoryContextError("Invalid memory entry.")
        values = entry.get(list_field, [])
        if values is None and list_field == "open_questions":
            continue
        if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
            raise MemoryContextError("Invalid memory item list.")


def _unique_memory_keys(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous duplicate JSON keys without displaying their values."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise MemoryContextError("Duplicate memory JSON key.")
        result[key] = value
    return result


def _invalid_memory_constant(value: str) -> None:
    """Reject non-JSON numeric constants instead of retaining non-finite state."""
    raise MemoryContextError("Invalid memory JSON constant.")


def _read_memory_file(path: Path) -> dict | None:
    """Read one optional source strictly, retaining absence separately from JSON null.

    Args:
        path: Exact source to read without migration or mutation.

    Returns:
        A present JSON object, or None only when the file is absent.

    Why:
        Parse errors are bounded locally so source text never becomes an error message.
    """
    try:
        with path.open("r", encoding="utf-8") as file:
            value = json.load(file, object_pairs_hook=_unique_memory_keys,
                              parse_constant=_invalid_memory_constant)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        raise MemorySourceError(path, f"Invalid JSON at line {exc.lineno}, column {exc.colno}.") from exc
    except (OSError, ValueError, UnicodeError) as exc:
        raise MemorySourceError(path, "Cannot read or parse memory source.") from exc
    if not isinstance(value, dict):
        raise MemorySourceError(path, "Memory source must be a JSON object.")
    return value


def _inspect_memory_source(
    scope: str, owner_id: str | None, path: Path, root: Path,
) -> MemorySourceInspection:
    """Read and classify one source without invoking mutating compatibility loaders.

    Args:
        scope: Personal or shared namespace.
        owner_id: Personal owner, absent for shared state.
        path: Requested source path.
        root: Operator's explicit inspection boundary.

    Returns:
        A source report with exact byte identity when reading succeeds.

    Why:
        Independent source outcomes preserve useful diagnostics when one file is
        invalid or inaccessible. Error messages never include stored source text.
    """
    identity = {"scope": scope, "owner_id": owner_id, "path": str(path)}
    try:
        if not path.resolve().is_relative_to(root.resolve()):
            return MemorySourceInspection(**identity, status="unreadable", reason="Source escapes the scoped root.")
        raw = path.read_bytes()
    except FileNotFoundError:
        if path.is_symlink():
            return MemorySourceInspection(**identity, status="unreadable", reason="Source is a dangling link.")
        return MemorySourceInspection(**identity, status="missing")
    except (OSError, RuntimeError):
        return MemorySourceInspection(**identity, status="unreadable", reason="Cannot read source.")
    digest = sha256(raw).hexdigest()
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_memory_keys,
                          parse_constant=_invalid_memory_constant)
        if not isinstance(data, dict):
            raise MemoryContextError("Memory source must be an object.")
        legacy = scope == "personal" and "summary" in data and "reflections" not in data
        if legacy:
            if not isinstance(data["summary"], str):
                raise MemoryContextError("Invalid legacy summary.")
            _validate_structured_state({"session_count": data.get("session_count", 1)}, "personal")
            references = []  # Retain the legacy source, without inventing migrated items.
            status = "legacy"
        else:
            _validate_structured_state(data, scope)
            references = _all_item_references(scope, path, data, owner_id=owner_id)
            status = "structured" if references else "empty"
        state_json = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (ValueError, UnicodeError, RecursionError, MemoryContextError):
        return MemorySourceInspection(**identity, status="invalid", bytes_sha256=digest,
                                      reason="Invalid memory content.")
    return MemorySourceInspection(
        **identity, status=status, bytes_sha256=digest, state_sha256=_state_hash(data),
        state_json=state_json, references_json=json.dumps(references, ensure_ascii=False),
    )


def _replace_memory_bytes(path: Path, content: bytes) -> None:
    """Publish exact bytes through a synchronized temporary sibling.

    Args:
        path: Destination memory file.
        content: Already authorized replacement bytes.

    Returns:
        None after replacement. Exceptions require read-back before classifying storage.

    Why:
        Atomic replacement avoids exposing truncated JSON, without claiming a
        multi-file transaction or power-loss durability of directory metadata.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def strict_memory_evidence(recorder: RunBundleRecorder | None) -> bool:
    """Return whether this recorder's manifest requires the strict memory contract."""
    return (recorder is not None
            and getattr(recorder.manifest.memory, "evidence_version", None) in ("1.0", "1.1"))


def _start_memory_operation(
    recorder: RunBundleRecorder | None, operation: str, scope: str, purpose: str,
    *, actor_id: str | None = None,
) -> str | None:
    """Publish intent before a strict operation, leaving historical recording unchanged."""
    if not strict_memory_evidence(recorder):
        return None
    operation_id = str(uuid4())
    recorder.record_event(EventType.MEMORY_OPERATION, {
        "payload_version": recorder.manifest.memory.evidence_version, "phase": "started", "operation_type": operation,
        "scope": scope, "purpose": purpose,
        "memory_policy": {"name": recorder.manifest.memory.policy_name,
                          "version": recorder.manifest.memory.policy_version},
    }, actor_id=actor_id, operation_id=operation_id)
    return operation_id


def observed_retrieval(
    retrieve: Callable[[], MemoryContribution], recipient_id: str,
    recorder: RunBundleRecorder | None, *, purpose: str = "conversation_context",
) -> MemoryContribution:
    """Observe an actual selection before it runs and bind its immutable result to evidence.

    Args:
        retrieve: Actual policy selection or direct-call compatibility selection.
        recipient_id: Recipient whose contribution is being selected.
        recorder: Optional external evidence sink.
        purpose: Distinguish policy retrieval from the compatibility entry point.

    Returns:
        The selected contribution with its durable operation identity in strict runs.
    """
    operation_id = _start_memory_operation(recorder, "retrieve", "personal", purpose, actor_id=recipient_id)
    if operation_id is None:
        return retrieve()
    try:
        contribution = retrieve()
        if contribution.recipient_id != recipient_id:
            raise MemoryContextError("Memory contribution recipient mismatch.")
    except RecorderError:
        raise
    except Exception as exc:
        _record_memory_operation(recorder, {
            "operation_type": "retrieve", "scope": "personal", "purpose": purpose,
            "status": "failed", "failure_stage": "selection",
            "safe_message": "Memory selection failed.", "related_model_operation_ids": [],
        }, actor_id=recipient_id, operation_id=operation_id)
        raise MemoryContextError("Memory selection failed.", recipient_id=recipient_id) from exc
    _record_memory_operation(recorder, {
        "operation_type": "retrieve", "scope": "personal", "purpose": purpose,
        "status": "completed", "selection": "content" if contribution.references else "empty",
        **({"selection_reason": contribution.selection_reason} if contribution.selection_reason is not None else {}),
        "contribution_text": contribution.text,
        "contribution_sha256": sha256(contribution.text.encode("utf-8")).hexdigest(),
        "records_read": contribution.references, "memory_bytes": contribution.memory_bytes,
        "rendered_bytes": contribution.rendered_bytes, "related_model_operation_ids": [],
    }, actor_id=recipient_id, operation_id=operation_id)
    return replace(contribution, operation_id=operation_id)


def _observe_control(call: Callable, operation: str, recorder: RunBundleRecorder | None, root: str | Path | None):
    """Record an explicitly requested operator call using an external sink.

    Args:
        call: The actual read-only inspection or non-destructive control operation.
        operation: Inspect, reset, or consolidate.
        recorder: Optional externally constructed run recorder.
        root: Inspected or initialized root, if the operation has one.

    Returns:
        The original immutable operator result, without automatic run creation.
    """
    if recorder is None:
        return call()
    if not strict_memory_evidence(recorder):
        raise MemoryContextError("Operator evidence requires a supported strict memory evidence version (1.0 or 1.1).")
    if root is not None and recorder.bundle_path.resolve().is_relative_to(Path(root).resolve()):
        raise MemoryContextError("Operator evidence must be outside the target memory root.")
    scope = "session" if operation == "consolidate" else "root"
    operation_id = _start_memory_operation(recorder, operation, scope, "operator_request")
    payload = {"operation_type": operation, "scope": scope, "purpose": "operator_request",
               "related_model_operation_ids": []}
    try:
        result = call()
    except RecorderError:
        raise
    except Exception:
        _record_memory_operation(recorder, {**payload, "status": "failed",
            "safe_message": "Operator memory operation failed.", "failure_stage": "operator",
            **({"sources": []} if operation == "inspect" else {})}, operation_id=operation_id)
        raise
    if operation == "inspect":
        if isinstance(result, MemoryInspectionResult):
            payload.update(status="completed", inspection_outcome=result.status, sources=[])
        else:
            payload.update(status="completed", sources=[asdict(source) for source in result])
    elif operation == "reset":
        payload.update(status=result.status if result.status in {"rejected", "failed"} else "completed",
                       reset_outcome=result.status, root=result.root, reason=result.reason)
    else:
        payload.update(status=result.status, reason=result.reason)
    _record_memory_operation(recorder, payload, operation_id=operation_id)
    return result


def _record_memory_operation(
    recorder: RunBundleRecorder | None,
    payload: dict[str, JsonValue],
    *,
    actor_id: str | None = None,
    operation_id: str | None = None,
) -> None:
    """Send one observed memory operation to the optional durable recorder."""
    if recorder is None:
        return
    if strict_memory_evidence(recorder):
        if operation_id is None:
            raise RecorderStateError("Strict memory terminal requires its start identity.")
        payload = {**payload, "payload_version": recorder.manifest.memory.evidence_version, "phase": "finished"}
    payload["memory_policy"] = {
        "name": recorder.manifest.memory.policy_name,
        "version": recorder.manifest.memory.policy_version,
    }
    recorder.record_event(
        EventType.MEMORY_OPERATION,
        payload,
        actor_id=actor_id,
        **({"operation_id": operation_id} if operation_id is not None else {}),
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
    load: Callable[[], dict | None] | None,
    recorder: RunBundleRecorder | None,
    owner_id: str | None = None,
) -> dict | None:
    """Observe a load. A None loader validates the read snapshot without migration."""
    operation_id = _start_memory_operation(recorder, "load", scope, "startup_context", actor_id=owner_id)
    before = None
    started = time.perf_counter()
    try:
        before = _read_memory_file(path)
        loaded = load() if load is not None else _validate_controlled_source(before, scope)
        _validate_structured_state(loaded, scope)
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
                "safe_message": "Memory source loading failed.",
            },
            actor_id=owner_id, operation_id=operation_id,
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
        actor_id=owner_id, operation_id=operation_id,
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
    data = _read_memory_file(path)
    if data is None:
        return None
    if "summary" not in data or "reflections" in data:
        _validate_structured_state(data, "personal")
        return data
    old_summary = data["summary"]
    old_count = data.get("session_count", 1)
    if not isinstance(old_summary, str):
        raise MemoryContextError("Invalid legacy memory summary.")
    _validate_structured_state({"session_count": old_count}, "personal")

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
    data = _read_memory_file(path)
    _validate_structured_state(data, "shared")
    return data


def _validate_controlled_source(data: dict | None, scope: str) -> dict | None:
    """Validate the already read controlled snapshot without migration or a second read."""
    if scope == "personal" and data is not None and "summary" in data and "reflections" not in data:
        raise MemoryContextError("Legacy memory requires preparation outside controlled execution.")
    _validate_structured_state(data, scope)
    return data


def load_all(
    agent_names: list[str],
    *,
    recorder: RunBundleRecorder | None = None,
    memory_root: str | Path | None = None,
    allow_migration: bool = True,
) -> dict:
    """
    Load all memory (personal + shared) at session startup.

    Args:
        agent_names: List of agent name strings (e.g., ["haiku", "gpt4o_mini", "gemini_flash"]).
        recorder: Optional run recorder for load and migration provenance.
        memory_root: Optional root for every startup memory read.
        allow_migration: False for controlled runs, requiring explicit isolated roots and current state.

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
    root = _resolve_memory_root(memory_root)
    if not allow_migration:
        normal = _resolve_memory_root(None).resolve()
        if memory_root is None or root.resolve() == normal or root.resolve().is_relative_to(normal):
            raise MemoryContextError("Controlled memory requires an explicit isolated root.")
        # Validate every source location before any read. Later legacy writers
        # follow file symlinks, so containment must cover files as well as the root.
        for source in memory_source_paths(agent_names, memory_root=root):
            if not Path(source).resolve().is_relative_to(root.resolve()):
                raise MemoryContextError("Controlled memory source escapes its isolated root.")
        personal = {}
        for name in agent_names:
            path = _agent_path(name, memory_root=root)
            personal[name] = _observe_load(
                scope="personal", owner_id=name, path=path,
                load=None,
                recorder=recorder,
            )
        shared_path = _shared_path(memory_root=root)
        shared = _observe_load(
            scope="shared", path=shared_path,
            load=None, recorder=recorder,
        )
        return {"personal": personal, "shared": shared}

    # Reading missing state needs no directory. Writes create it after their start.
    root = _resolve_memory_root(memory_root)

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
    existing = _observe_load(
        scope="personal", owner_id=agent_name,
        path=_agent_path(agent_name, memory_root=memory_root),
        load=lambda: load_personal(agent_name, memory_root=memory_root), recorder=recorder,
    ) if strict_memory_evidence(recorder) else load_personal(agent_name, memory_root=memory_root)
    context = StructuredMemoryContext(
        [agent_name], {"personal": {agent_name: existing}, "shared": None},
        window=0, memory_root=memory_root,
    )
    context.write(
        scope="personal", owner_id=agent_name, entries=[reflection_entry],
        session_count=session_count, authorize=lambda growth: True, account=lambda growth: None,
        recorder=recorder, related_model_operation_ids=related_model_operation_ids,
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
    existing = _observe_load(
        scope="shared", path=_shared_path(memory_root=memory_root),
        load=lambda: load_shared(memory_root=memory_root), recorder=recorder,
    ) if strict_memory_evidence(recorder) else load_shared(memory_root=memory_root)
    context = StructuredMemoryContext(
        [], {"personal": {}, "shared": existing}, window=0, memory_root=memory_root,
    )
    context.write(
        scope="shared", entries=decisions, session_count=session_count,
        authorize=lambda growth: True, account=lambda growth: None,
        recorder=recorder, related_model_operation_ids=related_model_operation_ids,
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
