"""Participant-owned SQLite memory, separate from runtime and research recording.

Trusted host code binds participant identities and operation provenance. Participants
receive only the bound interface, never the store, SQL connection, or audit API.
This is an access boundary for model tools, not an OS sandbox. No legacy memory is
loaded or migrated. Call one store handle serially and close it after storage errors.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat
from uuid import UUID, uuid4


class MemoryStoreError(RuntimeError):
    """Expose a safe storage category without SQLite messages or private contents."""

    def __init__(self, category: str):
        self.category = category
        super().__init__(category)


@dataclass(frozen=True)
class StoreLimits:
    """UTF-8 content/label limit per revision and retained logical journal-byte limit."""

    max_record_bytes: int
    max_retained_bytes: int

    def __post_init__(self):
        if any(type(value) is not int or value < 1 for value in asdict(self).values()):
            raise ValueError("Memory limits must be positive integers.")


@dataclass(frozen=True)
class Operation:
    """Trusted identities of a mutation, its source run, and its source request."""

    operation_id: str
    run_id: str
    request_id: str


@dataclass(frozen=True)
class MemoryRecord:
    """Exact active content and its ownership, classification, revision, and hash."""

    record_id: str
    owner_id: str
    visibility: str
    kind: str
    revision: int
    content: str
    label: str
    content_sha256: str


@dataclass(frozen=True)
class ReadResult:
    """A found snapshot or privacy-preserving not_available, never a storage failure.

    Missing, discarded, and inaccessible IDs are deliberately indistinguishable to
    participants. Operator inspection retains their actual history. Empty text is a
    found record, and failed reads raise MemoryStoreError instead of returning absence.
    """

    status: str
    record: MemoryRecord | None = None


@dataclass(frozen=True)
class MutationReceipt:
    """Content-free mutation provenance safe to return on an identical retry."""

    operation_id: str
    actor_id: str
    run_id: str
    request_id: str
    action: str
    record_id: str
    revision: int
    content_sha256: str
    committed_at: str
    logical_bytes: int


@dataclass(frozen=True)
class MutationResult:
    """Keep operation outcome independent of persisted/unchanged/unknown storage."""

    outcome: str
    persistence: str
    receipt: MutationReceipt | None = None


@dataclass(frozen=True)
class AuditRevision:
    """Operator-only historical contents, active flag, provenance and copy lineage."""

    record: MemoryRecord
    active: bool
    receipt: MutationReceipt
    source_record_id: str | None
    source_revision: int | None


_SCHEMA = """
CREATE TABLE metadata (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    version INTEGER NOT NULL, store_id TEXT NOT NULL, lineage_id TEXT NOT NULL,
    max_record_bytes INTEGER NOT NULL, max_retained_bytes INTEGER NOT NULL
);
CREATE TABLE heads (
    record_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    visibility TEXT NOT NULL CHECK(visibility IN ('personal','shared')),
    kind TEXT NOT NULL CHECK(kind IN ('experience','principles')),
    revision INTEGER NOT NULL CHECK(revision>0), active INTEGER NOT NULL CHECK(active IN (0,1))
);
CREATE UNIQUE INDEX one_active_principles ON heads(owner_id)
    WHERE kind='principles' AND active=1;
CREATE TABLE changes (
    operation_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL,
    record_id TEXT NOT NULL REFERENCES heads(record_id), revision INTEGER NOT NULL,
    fingerprint TEXT NOT NULL, snapshot TEXT NOT NULL, logical_bytes INTEGER NOT NULL,
    UNIQUE(record_id, revision)
);
"""


def _json(value: object) -> str:
    """Serialize value canonically so fingerprints and logical-byte accounting agree."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _identity(value: str) -> bool:
    """Check bounded host-supplied identities before storing or looking them up."""
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


def _connect(path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    """Open existing path with explicit transactions and SQLite durability enabled.

    Args:
        path: Validated absolute database file, never implicitly created here.
        readonly: Use a read-only connection for reconciliation after a write error.
    Returns:
        A configured connection owned by the caller.
    Why:
        rw/ro modes prevent opening a missing store from silently making an empty one.
    """
    mode = "ro" if readonly else "rw"
    connection = sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True, isolation_level=None)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _receipt(row: sqlite3.Row) -> MutationReceipt:
    """Extract content-free provenance from a persisted journal row."""
    snapshot = json.loads(row["snapshot"])
    record = snapshot["record"]
    return MutationReceipt(
        row["operation_id"], row["actor_id"], snapshot["operation"]["run_id"],
        snapshot["operation"]["request_id"], snapshot["action"], record["record_id"],
        record["revision"], record["content_sha256"], snapshot["committed_at"], row["logical_bytes"],
    )


def _validate_database(connection: sqlite3.Connection, limits: StoreLimits) -> None:
    """Validate persisted structure and memory invariants without repairing storage.

    Args:
        connection: Connection in a read transaction for a consistent startup snapshot.
        limits: Persisted storage limits for this lineage.
    Returns:
        None on success, otherwise an explicit invalid/incompatible store error.
    Why:
        SQLite integrity alone cannot detect a mismatched active pointer or altered
        content hash. This checks local consistency, not authenticity against tampering.
    """
    expected_schema = {statement.strip() for statement in _SCHEMA.split(";") if statement.strip()}
    actual_schema = {row[0] for row in connection.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")}
    if expected_schema != actual_schema:
        raise MemoryStoreError("incompatible")
    if (connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or connection.execute("PRAGMA foreign_key_check").fetchall()):
        raise MemoryStoreError("invalid")
    latest = {}
    snapshots = {}
    total = 0
    for row in connection.execute("SELECT * FROM changes ORDER BY record_id, revision"):
        snapshot = json.loads(row["snapshot"])
        if set(snapshot) != {"record", "active", "operation", "action", "committed_at",
                             "source_record_id", "source_revision"}:
            raise MemoryStoreError("invalid")
        record = MemoryRecord(**snapshot["record"])
        operation = Operation(**snapshot["operation"])
        if (not all(_identity(value) for value in asdict(operation).values())
                or not _identity(record.record_id) or not _identity(record.owner_id)
                or record.record_id != row["record_id"] or record.owner_id != row["actor_id"]
                or operation.operation_id != row["operation_id"]
                or type(record.revision) is not int or record.revision != row["revision"]
                or record.visibility not in {"personal", "shared"}
                or record.kind not in {"experience", "principles"}
                or record.kind == "principles" and record.visibility != "personal"
                or not isinstance(record.content, str) or not isinstance(record.label, str)
                or record.content_sha256 != _hash(record.content)
                or type(snapshot["active"]) is not bool
                or snapshot["action"] not in {"create", "revise", "discard", "publish"}
                or snapshot["active"] != (snapshot["action"] != "discard")
                or snapshot["action"] == "discard" and (record.content or record.label)):
            raise MemoryStoreError("invalid")
        when = datetime.fromisoformat(snapshot["committed_at"])
        if when.tzinfo is None or when.utcoffset().total_seconds() != 0:
            raise MemoryStoreError("invalid")
        fingerprint = row["fingerprint"]
        if (len(fingerprint) != 64 or any(char not in "0123456789abcdef" for char in fingerprint)
                or _json(snapshot) != row["snapshot"]
                or row["logical_bytes"] != len(row["snapshot"].encode("utf-8")) + 64
                or len(record.content.encode("utf-8")) + len(record.label.encode("utf-8")) > limits.max_record_bytes):
            raise MemoryStoreError("invalid")
        previous = latest.get(record.record_id)
        if previous is None:
            if record.revision != 1 or snapshot["action"] not in {"create", "publish"}:
                raise MemoryStoreError("invalid")
        else:
            old = previous["record"]
            if (not previous["active"] or record.revision != old["revision"] + 1
                    or snapshot["action"] not in {"revise", "discard"}
                    or any(snapshot["record"][key] != old[key] for key in ("owner_id", "visibility", "kind"))
                    or any(snapshot[key] != previous[key] for key in ("source_record_id", "source_revision"))):
                raise MemoryStoreError("invalid")
        latest[record.record_id] = snapshot
        snapshots[(record.record_id, record.revision)] = snapshot
        total += row["logical_bytes"]
    if total > limits.max_retained_bytes:
        raise MemoryStoreError("invalid")
    for snapshot in snapshots.values():
        source_id, source_revision = snapshot["source_record_id"], snapshot["source_revision"]
        if source_id is None and source_revision is None:
            if snapshot["action"] == "publish":
                raise MemoryStoreError("invalid")
            continue
        if not _identity(source_id) or type(source_revision) is not int or source_revision < 1:
            raise MemoryStoreError("invalid")
        source = snapshots.get((source_id, source_revision))
        if (source is None or not source["active"] or source["record"]["visibility"] != "personal"
                or source["record"]["owner_id"] != snapshot["record"]["owner_id"]
                or snapshot["record"]["visibility"] != "shared" or snapshot["record"]["kind"] != "experience"
                or snapshot["action"] == "create"):
            raise MemoryStoreError("invalid")
        if snapshot["action"] == "publish" and any(
            source["record"][key] != snapshot["record"][key] for key in ("content", "label", "content_sha256")
        ):
            raise MemoryStoreError("invalid")
    expected_heads = {
        key: {field: value["record"][field] for field in ("record_id", "owner_id", "visibility", "kind", "revision")}
        | {"active": int(value["active"])} for key, value in latest.items()
    }
    actual_heads = {row["record_id"]: dict(row) for row in connection.execute("SELECT * FROM heads")}
    if actual_heads != expected_heads:
        raise MemoryStoreError("invalid")


class MemoryStore:
    """Trusted storage and audit surface. Give models only ParticipantMemory methods."""

    def __init__(self, path: Path, connection: sqlite3.Connection, participants: tuple[str, ...],
                 lineage_id: str, limits: StoreLimits, store_id: str):
        """Hold a validated connection and host access configuration; use create/open.

        Args:
            path: Canonical database location used for error reconciliation.
            connection: Owned SQLite connection.
            participants: Identities authorized by this host session.
            lineage_id: Persistent memory namespace, independent of any task/run.
            limits: Immutable storage limits loaded from the database.
            store_id: Persistent identity distinguishing independently created databases.
        """
        self._path = path
        self._connection = connection
        self._participants = participants
        self.lineage_id = lineage_id
        self.limits = limits
        self._store_id = store_id
        info = path.stat()
        self._file_identity = (info.st_dev, info.st_ino)
        self._closed = False

    @classmethod
    def create(cls, path: str | Path, *, lineage_id: str, participants: tuple[str, ...],
               limits: StoreLimits) -> "MemoryStore":
        """Create a new store exclusively at path, returning its trusted host handle.

        Args:
            path: Explicit new file under an existing directory. Existing files are refused.
            lineage_id: Stable namespace for memory across tasks.
            participants: Authorized session identities, not model-supplied owners.
            limits: Per-record and retained-history byte bounds, persisted unchanged.
        Why:
            Creation and opening are distinct so missing or bad state is never reset.
        """
        cls._validate_access(lineage_id, participants)
        if not isinstance(limits, StoreLimits):
            raise ValueError("StoreLimits is required.")
        path = Path(path).absolute()
        connection = None
        store_id = str(uuid4())
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            path = path.resolve()
            connection = _connect(path)
            connection.executescript("BEGIN IMMEDIATE;\n" + _SCHEMA)
            connection.execute("INSERT INTO metadata VALUES (1,1,?,?,?,?)",
                               (store_id, lineage_id, limits.max_record_bytes, limits.max_retained_bytes))
            connection.commit()
        except FileExistsError:
            raise MemoryStoreError("exists") from None
        except (OSError, sqlite3.Error):
            if connection is not None:
                connection.close()
            # Retain a failed initialization for explicit inspection, never reset it.
            raise MemoryStoreError("initialization_failed") from None
        return cls(path, connection, participants, lineage_id, limits, store_id)

    @classmethod
    def open(cls, path: str | Path, *, lineage_id: str,
             participants: tuple[str, ...]) -> "MemoryStore":
        """Open existing compatible memory for an explicitly authorized session roster.

        Args:
            path: Existing regular database file without symlink or hardlink aliases.
            lineage_id: Expected namespace, checked against storage before use.
            participants: Current permitted identities, supplied by the host.
        Returns:
            A store handle, or an explicit missing/invalid/incompatible error.
        Why:
            New task identities do not reset memory or grant access to other owners.
        """
        cls._validate_access(lineage_id, participants)
        path = Path(path).absolute()
        connection = None
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise MemoryStoreError("invalid_path")
            path = path.resolve()
            connection = _connect(path)
            connection.execute("BEGIN")
            metadata = connection.execute("SELECT * FROM metadata").fetchall()
            if len(metadata) != 1 or metadata[0]["version"] != 1:
                raise MemoryStoreError("incompatible")
            meta = metadata[0]
            if str(UUID(meta["store_id"])) != meta["store_id"]:
                raise MemoryStoreError("invalid")
            if meta["lineage_id"] != lineage_id:
                raise MemoryStoreError("wrong_lineage")
            limits = StoreLimits(meta["max_record_bytes"], meta["max_retained_bytes"])
            _validate_database(connection, limits)
            connection.rollback()  # End the consistent read snapshot without writing.
            return cls(path, connection, participants, lineage_id, limits, meta["store_id"])
        except FileNotFoundError:
            raise MemoryStoreError("missing") from None
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
            if connection is not None:
                connection.close()
            raise MemoryStoreError("invalid") from None
        except MemoryStoreError:
            if connection is not None:
                connection.close()
            raise

    @staticmethod
    def _validate_access(lineage_id: str, participants: tuple[str, ...]) -> None:
        """Reject malformed lineage/roster input before any filesystem operation."""
        if (not _identity(lineage_id) or not isinstance(participants, tuple) or not participants
                or any(not _identity(actor) for actor in participants)
                or len(set(participants)) != len(participants)):
            raise ValueError("A lineage and distinct participant identities are required.")

    def for_participant(self, actor_id: str) -> "ParticipantMemory":
        """Bind an authorized actor_id to a participant-only interface and return it.

        Why:
            Every subsequent query and mutation derives ownership from this binding.
        """
        self._ensure_open()
        if actor_id not in self._participants:
            raise ValueError("Unauthorized participant.")
        return ParticipantMemory(self, actor_id)

    def inspect(self, record_id: str) -> tuple[AuditRevision, ...]:
        """Return operator-only history for record_id, including discarded revisions.

        Why:
            Audit retrieval must never be a participant tool or ordinary memory lookup.
        """
        rows = self._query("SELECT * FROM changes WHERE record_id=? ORDER BY revision", (record_id,))
        revisions = []
        for row in rows:
            snapshot = json.loads(row["snapshot"])
            revisions.append(AuditRevision(MemoryRecord(**snapshot["record"]), snapshot["active"],
                                           _receipt(row), snapshot["source_record_id"],
                                           snapshot["source_revision"]))
        return tuple(revisions)

    def receipt(self, operation_id: str) -> MutationReceipt | None:
        """Read an operator-only operation receipt without exposing historical contents.

        Args:
            operation_id: Trusted evidence identity to reconcile after interruption.
        Returns:
            The committed receipt, or None when this store has no such operation.
        Why:
            Inspectors need to compare a pending recorded intent with SQLite without
            replaying a mutation or granting participants access to the audit journal.
        """
        if not _identity(operation_id):
            raise ValueError("An operation identity is required.")
        rows = self._query("SELECT * FROM changes WHERE operation_id=?", (operation_id,))
        return _receipt(rows[0]) if rows else None

    @property
    def retained_bytes(self) -> int:
        return self._query("SELECT COALESCE(SUM(logical_bytes),0) AS total FROM changes")[0]["total"]

    @property
    def store_id(self) -> str:
        return self._store_id

    def close(self) -> None:
        """Close this handle without changing stored memory; bound views then reject use."""
        if not self._closed:
            self._connection.close()
            self._closed = True

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(self, *_exc):
        self.close()

    def _ensure_open(self) -> None:
        if self._closed:
            raise MemoryStoreError("closed")

    def _query(self, sql: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        """Run a parameterized read and return rows, keeping failed reads distinct from absence."""
        self._ensure_open()
        try:
            return self._connection.execute(sql, parameters).fetchall()
        except sqlite3.Error:
            raise MemoryStoreError("read_failed") from None

    def _current(self, actor: str, record_id: str | None = None) -> tuple[MemoryRecord, ...]:
        """Return only active records visible to actor, optionally restricted to record_id."""
        rows = self._query(
            "SELECT c.snapshot FROM heads h JOIN changes c ON "
            "h.record_id=c.record_id AND h.revision=c.revision "
            "WHERE h.active=1 AND (h.owner_id=? OR h.visibility='shared') "
            "AND (? IS NULL OR h.record_id=?) ORDER BY h.record_id", (actor, record_id, record_id),
        )
        return tuple(MemoryRecord(**json.loads(row["snapshot"])["record"]) for row in rows)

    def _mutate(self, actor: str, operation: Operation, action: str, **arguments) -> MutationResult:
        """Validate and commit an owned transition, returning an attributable receipt.

        Args:
            actor: Identity bound by the host, never selected by action arguments.
            operation: Source and idempotency identities.
            action: One of the participant lifecycle operations.
            arguments: Operation-specific content, target and expected revision.
        Why:
            BEGIN IMMEDIATE serializes ownership, revision and quota decisions with
            publication, including when two different handles share the database.
        """
        self._ensure_open()
        if (actor not in self._participants or not isinstance(operation, Operation)
                or any(not _identity(value) for value in asdict(operation).values())):
            return MutationResult("invalid_request", "unchanged")
        if not self._valid_arguments(action, arguments):
            return MutationResult("invalid_request", "unchanged")
        try:
            fingerprint = _hash(_json({"actor": actor, "operation": asdict(operation),
                                       "action": action, "arguments": arguments}))
        except (UnicodeError, ValueError, TypeError):
            return MutationResult("invalid_request", "unchanged")
        connection = self._connection
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT * FROM changes WHERE operation_id=?",
                                          (operation.operation_id,)).fetchone()
            if existing is not None:
                connection.rollback()
                if existing["actor_id"] != actor or existing["fingerprint"] != fingerprint:
                    return MutationResult("operation_conflict", "unchanged")
                return MutationResult("completed", "persisted", _receipt(existing))
            prepared = self._prepare(actor, operation, action, arguments)
            if isinstance(prepared, MutationResult):
                connection.rollback()
                return prepared
            record = prepared["record"]
            serialized = _json(prepared)
            logical_bytes = len(serialized.encode("utf-8")) + len(fingerprint.encode("ascii"))
            if len(record["content"].encode("utf-8")) + len(record["label"].encode("utf-8")) > self.limits.max_record_bytes:
                connection.rollback()
                return MutationResult("record_limit", "unchanged")
            if self.retained_bytes + logical_bytes > self.limits.max_retained_bytes:
                connection.rollback()
                return MutationResult("retained_limit", "unchanged")
            if record["revision"] == 1:
                connection.execute("INSERT INTO heads VALUES (?,?,?,?,?,?)", (
                    record["record_id"], actor, record["visibility"], record["kind"],
                    record["revision"], int(prepared["active"]),
                ))
            else:
                connection.execute("UPDATE heads SET revision=?,active=? WHERE record_id=?",
                                   (record["revision"], int(prepared["active"]), record["record_id"]))
            connection.execute("INSERT INTO changes VALUES (?,?,?,?,?,?,?)", (
                operation.operation_id, actor, record["record_id"], record["revision"],
                fingerprint, serialized, logical_bytes,
            ))
            row = connection.execute("SELECT * FROM changes WHERE operation_id=?",
                                     (operation.operation_id,)).fetchone()
            receipt = _receipt(row)
            connection.commit()
            return MutationResult("completed", "persisted", receipt)
        except (sqlite3.Error, OSError, MemoryStoreError):
            return self._reconcile(operation, actor, fingerprint)

    def _reconcile(self, operation: Operation, actor: str, fingerprint: str) -> MutationResult:
        """Close a failed handle and probe operation's durable receipt through a new reader.

        Args:
            operation: Mutation whose commit may have happened before an error.
            actor: Bound owner of that operation.
            fingerprint: Exact request identity expected in the durable journal.
        Returns:
            A storage_failed result with persisted, unchanged, or unknown disposition.
        Why:
            A commit exception alone cannot prove rollback. Unknown outcomes must stop
            this handle, and future retries must reconcile using the same operation ID.
        """
        try:
            self._connection.rollback()
        except sqlite3.Error:
            pass
        try:
            self.close()
        except sqlite3.Error:
            self._closed = True
        probe = None
        try:
            info = self._path.lstat()
            if (not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != self._file_identity):
                return MutationResult("storage_failed", "unknown")
            probe = _connect(self._path, readonly=True)
            meta = probe.execute("SELECT version,lineage_id,store_id FROM metadata WHERE singleton=1").fetchone()
            if (meta is None or meta["version"] != 1 or meta["lineage_id"] != self.lineage_id
                    or meta["store_id"] != self._store_id):
                return MutationResult("storage_failed", "unknown")
            row = probe.execute("SELECT * FROM changes WHERE operation_id=?", (operation.operation_id,)).fetchone()
            if row is not None and row["actor_id"] == actor and row["fingerprint"] == fingerprint:
                return MutationResult("storage_failed", "persisted", _receipt(row))
            return MutationResult("storage_failed", "unchanged")
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            return MutationResult("storage_failed", "unknown")
        finally:
            if probe is not None:
                probe.close()

    @staticmethod
    def _valid_arguments(action: str, arguments: dict) -> bool:
        """Return whether lifecycle arguments have safe types and meaningful controls."""
        if action in {"create", "revise"}:
            if not isinstance(arguments["content"], str):
                return False
            label = arguments["label"]
            if not isinstance(label, str) and not (action == "revise" and label is None):
                return False
        if action == "create":
            if arguments["visibility"] not in ("personal", "shared"):
                return False
            if arguments["kind"] not in ("experience", "principles"):
                return False
            return arguments["kind"] != "principles" or arguments["visibility"] == "personal"
        return (_identity(arguments["record_id"]) and type(arguments["expected_revision"]) is int
                and arguments["expected_revision"] > 0)

    def _prepare(self, actor: str, operation: Operation, action: str, arguments: dict) -> dict | MutationResult:
        """Build exact next-state bytes or a rejection inside the active transaction.

        Why:
            Validation and publication must use the same source revision. This helper
            computes a snapshot without changing active state or journal history.
        """
        source_record_id = source_revision = None
        if action == "create":
            if arguments["kind"] == "principles" and self._connection.execute(
                "SELECT 1 FROM heads WHERE owner_id=? AND kind='principles' AND active=1", (actor,),
            ).fetchone():
                return MutationResult("principles_exist", "unchanged")
            record = MemoryRecord(str(uuid4()), actor, arguments["visibility"], arguments["kind"],
                                  1, arguments["content"], arguments["label"], _hash(arguments["content"]))
        else:
            # Filter visibility before returning ownership or revision errors, so
            # guessed private IDs cannot reveal whether another participant owns them.
            visible = self._current(actor, arguments["record_id"])
            if not visible:
                return MutationResult("not_available", "unchanged")
            previous = visible[0]
            if previous.owner_id != actor:
                return MutationResult("not_owned", "unchanged")
            if previous.revision != arguments["expected_revision"]:
                return MutationResult("stale_revision", "unchanged")
            original = json.loads(self._connection.execute(
                "SELECT snapshot FROM changes WHERE record_id=? AND revision=?",
                (previous.record_id, previous.revision),
            ).fetchone()["snapshot"])
            source_record_id, source_revision = original["source_record_id"], original["source_revision"]
            if action == "publish":
                if previous.visibility != "personal":
                    return MutationResult("already_shared", "unchanged")
                source_record_id, source_revision = previous.record_id, previous.revision
                record = MemoryRecord(str(uuid4()), actor, "shared", "experience", 1,
                                      previous.content, previous.label, previous.content_sha256)
            else:
                content = "" if action == "discard" else arguments["content"]
                label = "" if action == "discard" else arguments["label"]
                if label is None:
                    label = previous.label
                record = MemoryRecord(previous.record_id, actor, previous.visibility, previous.kind,
                                      previous.revision + 1, content, label, _hash(content))
        return {"record": asdict(record), "active": action != "discard", "operation": asdict(operation),
                "action": action, "committed_at": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
                "source_record_id": source_record_id, "source_revision": source_revision}


class ParticipantMemory:
    """Model-facing memory operations bound by trusted host code to one identity."""

    def __init__(self, store: MemoryStore, actor_id: str):
        if actor_id not in store._participants:
            raise ValueError("Unauthorized participant.")
        self._store = store
        self._actor = actor_id

    def read(self, record_id: str) -> ReadResult:
        """Return current permitted record_id content, without exposing hidden history."""
        if not _identity(record_id):
            raise ValueError("A record identity is required.")
        records = self._store._current(self._actor, record_id)
        return ReadResult("found", records[0]) if records else ReadResult("not_available")

    def list_records(self) -> tuple[MemoryRecord, ...]:
        """Explicitly retrieve visible active snapshots in stable record-ID order."""
        return self._store._current(self._actor)

    def principles(self) -> ReadResult:
        """Return the bound owner's active principles, preserving absence versus empty text.

        Why:
            The future runtime can supply this exact snapshot without selecting or
            generating principles itself. This method does not build model prompts.
        """
        records = [record for record in self._store._current(self._actor)
                   if record.owner_id == self._actor and record.kind == "principles"]
        return ReadResult("found", records[0]) if records else ReadResult("not_available")

    def create(self, content: str, operation: Operation, *, label: str = "",
               visibility: str = "personal", kind: str = "experience") -> MutationResult:
        """Retain content under the bound owner and return its mutation receipt.

        Args:
            content: Participant-authored free-form text, including intentionally empty text.
            operation: Host-supplied idempotency and source identities.
            label: Optional participant-authored discovery label.
            visibility: Personal, or shared with the host-authorized roster.
            kind: Experience or the participant's optional working principles.
        Why:
            Retention is explicit and independent of task-end summary generation.
        """
        return self._store._mutate(self._actor, operation, "create", content=content, label=label,
                                   visibility=visibility, kind=kind)

    def revise(self, record_id: str, expected_revision: int, content: str, operation: Operation,
               *, label: str | None = None) -> MutationResult:
        """Revise owned record_id only from expected_revision, returning a receipt.

        Args:
            record_id: Active owned record to revise.
            expected_revision: Exact version read by the participant.
            content: Replacement free-form text, including an intentional empty value.
            operation: Trusted source and idempotency identities.
            label: Replacement label, or None to retain the existing one.
        Why:
            Compare-and-swap rejects stale updates instead of silently merging beliefs.
        """
        return self._store._mutate(self._actor, operation, "revise", record_id=record_id,
                                   expected_revision=expected_revision, content=content, label=label)

    def discard(self, record_id: str, expected_revision: int, operation: Operation) -> MutationResult:
        """Remove owned record_id at expected_revision from active access, returning a receipt.

        operation supplies trusted source identities. Prior contents remain only in
        operator audit history. Discard cannot erase context already delivered elsewhere.
        """
        return self._store._mutate(self._actor, operation, "discard", record_id=record_id,
                                   expected_revision=expected_revision)

    def publish(self, record_id: str, expected_revision: int, operation: Operation) -> MutationResult:
        """Copy owned personal record_id at expected_revision into shared experience memory.

        operation supplies trusted source identities. The returned receipt identifies
        a new independently editable record. Audit provenance retains the exact source.
        """
        return self._store._mutate(self._actor, operation, "publish", record_id=record_id,
                                   expected_revision=expected_revision)
