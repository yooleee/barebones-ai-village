"""Offline memory contracts exercised through real isolated SQLite databases."""

from dataclasses import FrozenInstanceError, asdict
import json
import os
import sqlite3

import pytest

from village.participant_memory import MemoryStore, MemoryStoreError, Operation, StoreLimits


def test_personal_memory_persists_across_tasks_without_cross_participant_access(tmp_path):
    # Ownership follows the participant, while task/request identity records provenance.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a", "b"),
                            limits=StoreLimits(1000, 100_000)) as store:
        a = store.for_participant("a")
        result = a.create("Check the assumptions", Operation("op-1", "task-1", "request-1"))
        assert result.outcome == "completed"
        assert result.persistence == "persisted"
        record_id = result.receipt.record_id
        assert a.read(record_id).record.content == "Check the assumptions"
        assert store.for_participant("b").read(record_id).status == "not_available"
        assert store.for_participant("b").list_records() == ()

    with MemoryStore.open(path, lineage_id="study", participants=("a", "b")) as store:
        record = store.for_participant("a").read(record_id).record
        assert record.owner_id == "a"
        assert record.revision == 1
        assert record.content == "Check the assumptions"
        assert store.inspect(record_id)[0].receipt.run_id == "task-1"
        with pytest.raises(FrozenInstanceError):
            record.content = "Mutated outside storage"


def test_revisions_require_ownership_and_the_exact_current_revision(tmp_path):
    # Two independent handles model stale reads, without assuming an in-process cache.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a", "b"),
                            limits=StoreLimits(1000, 100_000)) as first:
        a = first.for_participant("a")
        created = a.create("Original", Operation("create", "run", "r1"), visibility="shared")
        rid = created.receipt.record_id
        with MemoryStore.open(path, lineage_id="study", participants=("a", "b")) as second:
            stale = second.for_participant("a").read(rid).record
            changed = a.revise(rid, 1, "Revised", Operation("revise", "run", "r2"))
            assert changed.receipt.revision == 2
            rejected = second.for_participant("a").revise(
                rid, stale.revision, "Lost update", Operation("stale", "run", "r3"))
            assert rejected.outcome == "stale_revision"
            assert rejected.persistence == "unchanged"
        denied = first.for_participant("b").revise(
            rid, 2, "Not mine", Operation("denied", "run", "r4"))
        assert denied.outcome == "not_owned"
        assert first.for_participant("b").read(rid).record.content == "Revised"
        assert [entry.record.content for entry in first.inspect(rid)] == ["Original", "Revised"]


def test_publish_is_an_owned_copy_and_discard_does_not_erase_audit(tmp_path):
    # Publishing shares an exact revision. Source mutation/discard cannot rewrite that copy.
    with MemoryStore.create(tmp_path / "memory.sqlite", lineage_id="study", participants=("a", "b"),
                            limits=StoreLimits(1000, 100_000)) as store:
        a, b = store.for_participant("a"), store.for_participant("b")
        source = a.create("Useful lesson", Operation("create", "run", "r1")).receipt.record_id
        copy = a.publish(source, 1, Operation("publish", "run", "r2")).receipt.record_id
        assert b.read(copy).record.content == "Useful lesson"
        assert b.discard(copy, 1, Operation("deny", "run", "r3")).outcome == "not_owned"
        a.revise(source, 1, "Updated lesson", Operation("revise", "run", "r4"))
        before = store.retained_bytes
        a.discard(source, 2, Operation("discard", "run", "r5"))
        assert a.read(source).status == "not_available"
        assert source not in [record.record_id for record in a.list_records()]
        assert store.retained_bytes > before
        assert b.read(copy).record.content == "Useful lesson"
        audit = store.inspect(source)
        assert [entry.active for entry in audit] == [True, True, False]
        assert audit[1].record.content == "Updated lesson"
        assert store.inspect(copy)[0].source_record_id == source
        assert store.inspect(copy)[0].source_revision == 1
        a.discard(copy, 1, Operation("discard-copy", "run", "r6"))
        assert b.read(copy).status == "not_available"


def test_principles_can_be_absent_empty_revised_discarded_and_recreated(tmp_path):
    # A distinguished document is optional and has no required conceptual template.
    with MemoryStore.create(tmp_path / "memory.sqlite", lineage_id="study", participants=("a", "b"),
                            limits=StoreLimits(1000, 100_000)) as store:
        a = store.for_participant("a")
        assert a.principles().status == "not_available"
        rid = a.create("", Operation("p1", "run", "r1"), kind="principles").receipt.record_id
        assert a.principles().status == "found"
        assert a.principles().record.content == ""
        assert a.create("Another", Operation("p2", "run", "r2"), kind="principles").outcome == "principles_exist"
        assert a.create("Public", Operation("p3", "run", "r3"), kind="principles",
                        visibility="shared").outcome == "invalid_request"
        a.revise(rid, 1, "Check disputed assumptions", Operation("p4", "run", "r4"))
        assert a.principles().record.revision == 2
        assert store.for_participant("b").principles().status == "not_available"
        a.discard(rid, 2, Operation("p5", "run", "r5"))
        assert a.principles().status == "not_available"
        assert a.create("Try again", Operation("p6", "run", "r6"), kind="principles").outcome == "completed"


def test_retries_do_not_duplicate_mutations_or_recover_discarded_content(tmp_path):
    # Idempotency is durable, actor-bound, and returns receipts rather than old text.
    path = tmp_path / "memory.sqlite"
    operation = Operation("create", "run", "request")
    with MemoryStore.create(path, lineage_id="study", participants=("a", "b"),
                            limits=StoreLimits(1000, 100_000)) as store:
        a = store.for_participant("a")
        first = a.create("Private content", operation)
        assert a.create("Private content", operation) == first
        assert len(a.list_records()) == 1
        assert store.retained_bytes == first.receipt.logical_bytes
        assert a.create("Changed", operation).outcome == "operation_conflict"
        assert store.for_participant("b").create("Private content", operation).outcome == "operation_conflict"
        rid = first.receipt.record_id
        a.discard(rid, 1, Operation("discard", "run", "r2"))
        retained = store.retained_bytes
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        replay = store.for_participant("a").create("Private content", operation)
        assert replay == first
        assert "Private content" not in json.dumps(asdict(replay))
        assert store.for_participant("a").read(rid).status == "not_available"
        assert store.retained_bytes == retained


def test_utf8_record_limit_and_retained_limit_reject_without_changes(tmp_path):
    # Two non-ASCII characters take four UTF-8 bytes, plus any label bytes.
    with MemoryStore.create(tmp_path / "small.sqlite", lineage_id="study", participants=("a",),
                            limits=StoreLimits(4, 100_000)) as store:
        a = store.for_participant("a")
        accepted = a.create("éé", Operation("o1", "run", "r1"))
        rid = accepted.receipt.record_id
        before = store.retained_bytes
        assert a.revise(rid, 1, "éé!", Operation("o2", "run", "r2")).outcome == "record_limit"
        assert a.create("éé", Operation("o3", "run", "r3"), label="x").outcome == "record_limit"
        assert a.read(rid).record.content == "éé"
        assert len(store.inspect(rid)) == 1
        assert store.retained_bytes == before
    with MemoryStore.create(tmp_path / "full.sqlite", lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 1)) as store:
        result = store.for_participant("a").create("Fits record", Operation("o1", "run", "r1"))
        assert result.outcome == "retained_limit"
        assert result.persistence == "unchanged"
        assert store.retained_bytes == 0
        assert store.for_participant("a").list_records() == ()


@pytest.mark.parametrize("stage,persistence", [
    ("insert", "unchanged"), ("before_commit", "unchanged"),
    ("after_commit", "persisted"), ("unreadable", "unknown"),
])
def test_storage_failure_reconciles_atomic_effects_without_guessing(tmp_path, monkeypatch, stage, persistence):
    # Real SQLite does every write. A Connection subclass injects failures at its I/O boundary.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 100_000)):
        pass
    original_connect = sqlite3.connect
    commit_attempted = False

    class FaultyConnection(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if stage == "insert" and sql.startswith("INSERT INTO changes"):
                raise sqlite3.OperationalError("private SQLite error")
            return super().execute(sql, parameters)

        def commit(self):
            nonlocal commit_attempted
            commit_attempted = True
            if stage == "before_commit":
                raise sqlite3.OperationalError("private SQLite error")
            super().commit()
            if stage in {"after_commit", "unreadable"}:
                raise sqlite3.OperationalError("private SQLite error")

    def connect(database, **kwargs):
        if stage == "unreadable" and commit_attempted and "mode=ro" in database:
            raise sqlite3.OperationalError("private probe error")
        return original_connect(database, factory=FaultyConnection, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect)
    operation = Operation("write", "run", "request")
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        result = store.for_participant("a").create("Private memory", operation)
        assert result.outcome == "storage_failed"
        assert result.persistence == persistence
        assert "private SQLite error" not in repr(result)
        with pytest.raises(MemoryStoreError, match="closed"):
            store.for_participant("a")

    monkeypatch.setattr(sqlite3, "connect", original_connect)
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        a = store.for_participant("a")
        assert len(a.list_records()) == (1 if stage in {"after_commit", "unreadable"} else 0)
        retried = a.create("Private memory", operation)
        assert retried.outcome == "completed"
        assert len(a.list_records()) == 1
        assert store.retained_bytes == retried.receipt.logical_bytes


@pytest.mark.parametrize("damage", ["hash", "head", "bytes", "schema", "payload"])
def test_open_rejects_corrupt_or_incompatible_storage_without_repair(tmp_path, damage):
    # Valid SQLite is insufficient: active pointers, contents and history must agree.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 100_000)) as store:
        store.for_participant("a").create("Original", Operation("create", "run", "request"))
    with sqlite3.connect(path) as db:
        if damage == "hash":
            snapshot = json.loads(db.execute("SELECT snapshot FROM changes").fetchone()[0])
            snapshot["record"]["content"] = "Rewritten"
            db.execute("UPDATE changes SET snapshot=?", (json.dumps(snapshot),))
        elif damage == "head":
            db.execute("UPDATE heads SET revision=9")
        elif damage == "bytes":
            db.execute("UPDATE changes SET logical_bytes=1")
        elif damage == "schema":
            db.execute("DROP INDEX one_active_principles")
        else:
            db.execute("UPDATE changes SET snapshot='{}'")
    before = path.read_bytes()
    with pytest.raises(MemoryStoreError):
        MemoryStore.open(path, lineage_id="study", participants=("a",))
    assert path.read_bytes() == before


def test_open_and_create_never_silently_initialize_or_replace_existing_state(tmp_path):
    # Missing, invalid, wrong-lineage and unsupported-version stores are distinct errors.
    path = tmp_path / "memory.sqlite"
    with pytest.raises(MemoryStoreError, match="missing"):
        MemoryStore.open(path, lineage_id="study", participants=("a",))
    assert not path.exists()
    path.write_bytes(b"not sqlite")
    with pytest.raises(MemoryStoreError, match="invalid"):
        MemoryStore.open(path, lineage_id="study", participants=("a",))
    with pytest.raises(MemoryStoreError, match="exists"):
        MemoryStore.create(path, lineage_id="study", participants=("a",), limits=StoreLimits(10, 1000))
    assert path.read_bytes() == b"not sqlite"
    other = tmp_path / "valid.sqlite"
    with MemoryStore.create(other, lineage_id="study", participants=("a",), limits=StoreLimits(10, 1000)):
        pass
    with pytest.raises(MemoryStoreError, match="wrong_lineage"):
        MemoryStore.open(other, lineage_id="another-study", participants=("a",))
    with sqlite3.connect(other) as db:
        db.execute("UPDATE metadata SET version=99")
    before = other.read_bytes()
    with pytest.raises(MemoryStoreError, match="incompatible"):
        MemoryStore.open(other, lineage_id="study", participants=("a",))
    assert other.read_bytes() == before


@pytest.mark.parametrize("delta,accepted", [(-1, False), (0, True)])
def test_retained_limit_is_exact_and_loaded_on_reopen(tmp_path, delta, accepted):
    # Fixed-width IDs/timestamps make this independently measured byte boundary repeatable.
    operation = Operation("create", "run", "request")
    with MemoryStore.create(tmp_path / "measure.sqlite", lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 100_000)) as store:
        size = store.for_participant("a").create("Remember", operation).receipt.logical_bytes
    path = tmp_path / "bounded.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, size + delta)):
        pass
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        result = store.for_participant("a").create("Remember", operation)
        assert (result.outcome == "completed") is accepted
        assert store.retained_bytes == (size if accepted else 0)


@pytest.mark.parametrize("content,label", [(None, ""), ([], ""), ("ok", []), ("\ud800", "")])
def test_malformed_content_never_reaches_storage(tmp_path, content, label):
    # Malformed model arguments must not leak a SQL exception or leave a transaction open.
    with MemoryStore.create(tmp_path / "memory.sqlite", lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 100_000)) as store:
        a = store.for_participant("a")
        assert a.create(content, Operation("bad", "run", "r1"), label=label).outcome == "invalid_request"
        assert store.retained_bytes == 0
        assert a.create("Corrected", Operation("good", "run", "r2")).outcome == "completed"


def test_changed_roster_does_not_transfer_private_ownership(tmp_path):
    # The host may grant a later participant shared access without importing anyone's private memory.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",),
                            limits=StoreLimits(1000, 100_000)) as store:
        a = store.for_participant("a")
        private = a.create("Private", Operation("private", "run-1", "r1")).receipt.record_id
        shared = a.create("Shared", Operation("shared", "run-1", "r2"), visibility="shared").receipt.record_id
    with MemoryStore.open(path, lineage_id="study", participants=("c",)) as store:
        c = store.for_participant("c")
        assert c.read(private) == c.read("nonexistent")
        assert c.revise(private, 1, "Guess", Operation("guess", "run-2", "r1")).outcome == "not_available"
        assert c.read(shared).record.owner_id == "a"
        with pytest.raises(ValueError, match="Unauthorized"):
            store.for_participant("a")
        assert not hasattr(c, "inspect")
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        a = store.for_participant("a")
        a.revise(private, 1, "Still mine", Operation("revision", "run-3", "r1"))
        assert [r.receipt.run_id for r in store.inspect(private)] == ["run-1", "run-3"]


def test_reopening_rejects_symlinks_and_hardlinks(tmp_path):
    # Explicit storage paths must not redirect mutations through an aliased database file.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",), limits=StoreLimits(1000, 100_000)):
        pass
    link = tmp_path / "alias.sqlite"
    try:
        link.symlink_to(path)
    except OSError:
        pytest.skip("Symlinks unavailable on this platform")
    with pytest.raises(MemoryStoreError, match="invalid_path"):
        MemoryStore.open(link, lineage_id="study", participants=("a",))
    link.unlink()
    os.link(path, link)
    with pytest.raises(MemoryStoreError, match="invalid_path"):
        MemoryStore.open(path, lineage_id="study", participants=("a",))


def test_failed_read_is_not_absent_memory(tmp_path, monkeypatch):
    # A real connection rejects only the participant retrieval SELECT, after valid opening.
    path = tmp_path / "memory.sqlite"
    with MemoryStore.create(path, lineage_id="study", participants=("a",), limits=StoreLimits(1000, 100_000)):
        pass
    original_connect = sqlite3.connect

    class FailedRead(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if sql.startswith("SELECT c.snapshot FROM heads"):
                raise sqlite3.OperationalError("private diagnostic")
            return super().execute(sql, parameters)

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: original_connect(*a, factory=FailedRead, **kw))
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        with pytest.raises(MemoryStoreError, match="read_failed") as error:
            store.for_participant("a").read("any-record")
        assert "private diagnostic" not in str(error.value)


def test_reconciliation_does_not_trust_a_replacement_database_with_same_lineage(tmp_path, monkeypatch):
    # A commit succeeds in the original file, then the path is replaced before its receipt is probed.
    path, replacement = tmp_path / "memory.sqlite", tmp_path / "replacement.sqlite"
    for candidate in (path, replacement):
        with MemoryStore.create(candidate, lineage_id="study", participants=("a",),
                                limits=StoreLimits(1000, 100_000)):
            pass
    original_connect = sqlite3.connect

    class ReplacedAfterCommit(sqlite3.Connection):
        def commit(self):
            super().commit()
            os.replace(replacement, path)
            raise sqlite3.OperationalError("commit receipt interrupted")

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: original_connect(*a, factory=ReplacedAfterCommit, **kw))
    with MemoryStore.open(path, lineage_id="study", participants=("a",)) as store:
        result = store.for_participant("a").create("Committed elsewhere", Operation("write", "run", "request"))
        assert result.outcome == "storage_failed"
        assert result.persistence == "unknown"
