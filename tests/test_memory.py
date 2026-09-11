# =============================================================================
# tests/test_memory.py
# -----------------------------------------------------------------------------
# Tests for village/memory.py — structured memory (personal + shared),
# legacy migration, and backward-compatible load/save functions.
# Uses tmp_path (a pytest fixture) to write memory files to a temporary
# directory so tests don't pollute data/memory/ and can run independently.
# =============================================================================

import json
import pytest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import village.memory as memory_module
from experiment.recorder import content_sha256
from experiment.schema import EventType


@pytest.fixture(autouse=True)
def redirect_memory_dir(tmp_path):
    """
    Redirect MEMORY_DIR to a temp directory for every test in this file.

    Why: Without this, tests would write to data/memory/ in the real project
    directory and interfere with real session data. autouse=True means this
    fixture runs automatically — no test needs to call it explicitly.
    """
    # Patch the module-level MEMORY_DIR constant to use tmp_path instead
    with patch.object(memory_module, "MEMORY_DIR", tmp_path / "memory"):
        yield


# ---------------------------------------------------------------------------
# Tests for load_personal and load_shared
# ---------------------------------------------------------------------------

class TestLoadPersonal:
    """Tests for load_personal() — loading structured agent memory."""

    def test_returns_none_for_missing_agent(self):
        """An agent with no prior file should return None."""
        assert memory_module.load_personal("haiku") is None

    def test_returns_structured_dict(self):
        """A saved personal file should return the full dict with reflections."""
        # Write a new-format personal file directly
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "haiku.json"
        data = {
            "session_count": 1,
            "reflections": [
                {
                    "session": 1,
                    "goal": "Design a project name",
                    "summary": "We chose Experiment Replay.",
                    "my_contributions": "Pushed for concrete decisions.",
                    "open_questions": ["What is the primary user segment?"],
                }
            ],
        }
        path.write_text(json.dumps(data))

        result = memory_module.load_personal("haiku")
        assert result is not None
        assert result["session_count"] == 1
        assert len(result["reflections"]) == 1
        assert result["reflections"][0]["summary"] == "We chose Experiment Replay."


def test_explicit_memory_root_overrides_module_default(tmp_path):
    """A controlled run should read and write only its supplied memory root."""
    default_root = memory_module.MEMORY_DIR
    explicit_root = tmp_path / "isolated" / "memory"
    reflection = {
        "session": 1,
        "goal": "Test isolated memory.",
        "summary": "Isolation succeeded.",
        "my_contributions": "Checked paths.",
        "open_questions": [],
    }

    memory_module.save_personal(
        "haiku",
        reflection,
        session_count=1,
        memory_root=explicit_root,
    )
    loaded = memory_module.load_all(
        ["haiku"],
        memory_root=explicit_root,
    )

    assert (explicit_root / "haiku.json").exists()
    assert not (default_root / "haiku.json").exists()
    assert loaded["personal"]["haiku"]["reflections"] == [reflection]
    assert memory_module.memory_source_paths(
        ["haiku"], memory_root=explicit_root
    ) == [
        str(explicit_root / "haiku.json"),
        str(explicit_root / "shared.json"),
    ]


class TestLoadShared:
    """Tests for load_shared() — loading shared consensus decisions."""

    def test_returns_none_when_no_file(self):
        """No shared file should return None."""
        assert memory_module.load_shared() is None

    def test_returns_shared_dict(self):
        """A saved shared file should return the full dict with decisions."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "shared.json"
        data = {
            "session_count": 1,
            "decisions": [
                {
                    "session": 1,
                    "goal": "Name the project",
                    "items": ["Project name: Experiment Replay."],
                }
            ],
        }
        path.write_text(json.dumps(data))

        result = memory_module.load_shared()
        assert result is not None
        assert result["decisions"][0]["items"] == ["Project name: Experiment Replay."]


# ---------------------------------------------------------------------------
# Tests for save_personal and save_shared
# ---------------------------------------------------------------------------

class TestSavePersonal:
    """Tests for save_personal() — appending structured reflections."""

    def test_creates_file_on_first_save(self):
        """First save should create the agent's JSON file on disk."""
        reflection = {
            "session": 1,
            "goal": "Test goal",
            "summary": "We discussed testing.",
            "my_contributions": "I wrote tests.",
            "open_questions": [],
        }
        memory_module.save_personal("haiku", reflection, session_count=1)

        path = memory_module._agent_path("haiku")
        assert path.exists()

        data = json.loads(path.read_text())
        assert data["session_count"] == 1
        assert len(data["reflections"]) == 1
        assert data["reflections"][0]["summary"] == "We discussed testing."

    def test_appends_reflections_across_sessions(self):
        """Multiple saves should append reflections, not overwrite them."""
        r1 = {
            "session": 1, "goal": "Goal 1", "summary": "Session 1 summary.",
            "my_contributions": "Led discussion.", "open_questions": [],
        }
        r2 = {
            "session": 2, "goal": "Goal 2", "summary": "Session 2 summary.",
            "my_contributions": "Proposed new idea.", "open_questions": ["How to scale?"],
        }
        memory_module.save_personal("haiku", r1, session_count=1)
        memory_module.save_personal("haiku", r2, session_count=2)

        path = memory_module._agent_path("haiku")
        data = json.loads(path.read_text())
        assert data["session_count"] == 2
        assert len(data["reflections"]) == 2
        assert data["reflections"][0]["summary"] == "Session 1 summary."
        assert data["reflections"][1]["summary"] == "Session 2 summary."


class TestSaveShared:
    """Tests for save_shared() — appending consensus decisions."""

    def test_creates_shared_file(self):
        """First save should create shared.json on disk."""
        decisions = [
            {"session": 1, "goal": "Pick a name", "items": ["Name: Alpha."]}
        ]
        memory_module.save_shared(decisions, session_count=1)

        path = memory_module._shared_path()
        assert path.exists()

        data = json.loads(path.read_text())
        assert data["session_count"] == 1
        assert len(data["decisions"]) == 1

    def test_appends_decisions_across_sessions(self):
        """Multiple saves should append decisions, not overwrite them."""
        d1 = [{"session": 1, "goal": "Goal 1", "items": ["Decision A."]}]
        d2 = [{"session": 2, "goal": "Goal 2", "items": ["Decision B."]}]
        memory_module.save_shared(d1, session_count=1)
        memory_module.save_shared(d2, session_count=2)

        data = json.loads(memory_module._shared_path().read_text())
        assert data["session_count"] == 2
        assert len(data["decisions"]) == 2


# ---------------------------------------------------------------------------
# Tests for legacy migration
# ---------------------------------------------------------------------------

class TestMigration:
    """Tests for _migrate_legacy_file() — converting Phase 1 flat memory to new schema.

    Why this matters: Users who ran Phase 1 have data/memory/*.json files in the
    old format {"summary": "...", "session_count": N}. Migration must preserve
    their data transparently so agents don't lose context across the upgrade.
    """

    def test_migrates_old_format_to_new(self):
        """A Phase 1 file with {"summary": str} should become a reflections list."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "haiku.json"
        # Write old-format file
        path.write_text(json.dumps({"summary": "Old session summary.", "session_count": 3}))

        result = memory_module._migrate_legacy_file("haiku")
        assert result is not None
        assert "reflections" in result
        assert result["session_count"] == 3
        assert result["reflections"][0]["session"] == "legacy"
        assert result["reflections"][0]["summary"] == "Old session summary."

    def test_migration_persists_to_disk(self):
        """After migration, the file on disk should be in the new format."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "gpt4o_mini.json"
        path.write_text(json.dumps({"summary": "Old data.", "session_count": 1}))

        memory_module._migrate_legacy_file("gpt4o_mini")

        # Re-read from disk — should be new format
        data = json.loads(path.read_text())
        assert "reflections" in data
        assert "summary" not in data  # top-level "summary" key should be gone

    def test_no_double_migration(self):
        """A file already in new format should not be modified."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "haiku.json"
        new_format = {
            "session_count": 2,
            "reflections": [{"session": 1, "goal": "G", "summary": "S",
                             "my_contributions": "C", "open_questions": []}],
        }
        path.write_text(json.dumps(new_format))

        result = memory_module._migrate_legacy_file("haiku")
        assert result == new_format
        assert len(result["reflections"]) == 1  # not duplicated

    def test_load_personal_triggers_migration(self):
        """load_personal() on an old-format file should auto-migrate."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)
        path = memory_dir / "gemini_flash.json"
        path.write_text(json.dumps({"summary": "Flash remembered.", "session_count": 2}))

        result = memory_module.load_personal("gemini_flash")
        assert result is not None
        assert "reflections" in result
        assert result["reflections"][0]["summary"] == "Flash remembered."

    def test_returns_none_for_missing_file(self):
        """Migration on a nonexistent file should return None."""
        assert memory_module._migrate_legacy_file("nonexistent") is None


# ---------------------------------------------------------------------------
# Tests for load_all (new structured format)
# ---------------------------------------------------------------------------

class TestLoadAll:
    """Tests for load_all() — batch loading of structured memory at startup."""

    def test_returns_structured_dict_with_nones_for_new_agents(self):
        """Agents with no prior session file should have None in personal dict."""
        result = memory_module.load_all(["haiku", "gpt4o_mini"])
        assert result["personal"]["haiku"] is None
        assert result["personal"]["gpt4o_mini"] is None
        assert result["shared"] is None

    def test_returns_personal_and_shared_when_files_exist(self):
        """load_all should return both personal and shared memory when files exist."""
        memory_dir = memory_module.MEMORY_DIR
        memory_dir.mkdir(parents=True, exist_ok=True)

        # Write a new-format personal file
        haiku_data = {
            "session_count": 1,
            "reflections": [{"session": 1, "goal": "G", "summary": "S",
                             "my_contributions": "C", "open_questions": []}],
        }
        (memory_dir / "haiku.json").write_text(json.dumps(haiku_data))

        # Write a shared file
        shared_data = {
            "session_count": 1,
            "decisions": [{"session": 1, "goal": "G", "items": ["D1"]}],
        }
        (memory_dir / "shared.json").write_text(json.dumps(shared_data))

        result = memory_module.load_all(["haiku", "gpt4o_mini"])
        assert result["personal"]["haiku"] is not None
        assert result["personal"]["haiku"]["reflections"][0]["summary"] == "S"
        assert result["personal"]["gpt4o_mini"] is None
        assert result["shared"] is not None
        assert result["shared"]["decisions"][0]["items"] == ["D1"]

    def test_creates_memory_dir_if_missing(self):
        """load_all() should create the memory directory on first run."""
        result = memory_module.load_all(["haiku"])
        assert result["personal"]["haiku"] is None
        assert result["shared"] is None

    def test_recorded_loads_distinguish_present_and_missing_sources(self):
        """Startup records should preserve source state and exact loaded items."""
        memory_module.MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        reflection = {
            "session": 1,
            "goal": "G",
            "summary": "S",
            "my_contributions": "C",
            "open_questions": [],
        }
        personal = {"session_count": 1, "reflections": [reflection]}
        memory_module._agent_path("haiku").write_text(json.dumps(personal))
        recorder = _make_recorder()

        result = memory_module.load_all(
            ["haiku", "gpt4o_mini"], recorder=recorder
        )

        assert result["personal"]["haiku"] == personal
        payloads = [item.args[1] for item in recorder.record_event.call_args_list]
        assert [payload["status"] for payload in payloads] == [
            "completed",
            "missing",
            "missing",
        ]
        loaded = payloads[0]
        assert loaded["state_hash_after"] == content_sha256(personal)
        assert loaded["records_read"][0]["content"] == reflection
        assert loaded["records_read"][0]["json_pointer"] == "/reflections/0"

    def test_recorded_load_exposes_legacy_migration_transition(self):
        """A load-time migration should retain distinct before and after hashes."""
        memory_module.MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        legacy = {"summary": "Old summary", "session_count": 2}
        memory_module._agent_path("haiku").write_text(json.dumps(legacy))
        recorder = _make_recorder()

        loaded = memory_module.load_all(["haiku"], recorder=recorder)

        payload = recorder.record_event.call_args_list[0].args[1]
        assert payload["state_hash_before"] == content_sha256(legacy)
        assert payload["state_hash_after"] == content_sha256(
            loaded["personal"]["haiku"]
        )
        assert payload["state_changed"] is True
        assert payload["records_read"][0]["source_session"] == "legacy"


class TestMemoryProvenance:
    """Verify item selection and writes without changing saved memory schemas."""

    def test_context_references_match_recent_render_window(self):
        """Only the exact recent shared and personal entries should be referenced."""
        personal_entries = [
            {
                "session": number,
                "goal": f"P{number}",
                "summary": f"S{number}",
                "my_contributions": "C",
                "open_questions": [],
            }
            for number in (1, 2, 3)
        ]
        shared_entries = [
            {"session": number, "goal": f"G{number}", "items": [f"D{number}"]}
            for number in (1, 2, 3)
        ]

        references = memory_module.select_context_references(
            "haiku",
            {"session_count": 3, "reflections": personal_entries},
            {"session_count": 3, "decisions": shared_entries},
            window=2,
        )

        assert [item["json_pointer"] for item in references] == [
            "/decisions/1",
            "/decisions/2",
            "/reflections/1",
            "/reflections/2",
        ]
        assert [item["content"] for item in references] == (
            shared_entries[1:] + personal_entries[1:]
        )
        assert all(
            item["item_sha256"] == content_sha256(item["content"])
            for item in references
        )

    def test_personal_write_records_transition_without_changing_file_shape(self):
        """A reflection write should expose hashes, item content, and its model call."""
        recorder = _make_recorder()
        reflection = {
            "session": 1,
            "goal": "Test",
            "summary": "Remembered",
            "my_contributions": "Checked provenance",
            "open_questions": [],
        }

        memory_module.save_personal(
            "haiku",
            reflection,
            1,
            recorder=recorder,
            related_model_operation_ids=["model-1"],
        )

        saved = json.loads(memory_module._agent_path("haiku").read_text())
        assert saved == {"session_count": 1, "reflections": [reflection]}
        event_type, payload = recorder.record_event.call_args.args[:2]
        assert event_type is EventType.MEMORY_OPERATION
        assert payload["state_hash_before"] is None
        assert payload["state_hash_after"] == content_sha256(saved)
        assert payload["records_written"][0]["content"] == reflection
        assert payload["records_written"][0]["source_run_id"] == "run-1"
        assert payload["related_model_operation_ids"] == ["model-1"]

    def test_shared_write_records_before_after_hashes_and_new_item(self):
        """A shared append should identify both states and its exact new decision."""
        first = {"session": 1, "goal": "First", "items": ["A"]}
        second = {"session": 2, "goal": "Second", "items": ["B"]}
        memory_module.save_shared([first], 1)
        before = {"session_count": 1, "decisions": [first]}
        recorder = _make_recorder()

        memory_module.save_shared(
            [second],
            2,
            recorder=recorder,
            related_model_operation_ids=["merge-1"],
        )

        after = {"session_count": 2, "decisions": [first, second]}
        saved = json.loads(memory_module._shared_path().read_text())
        assert saved == after
        payload = recorder.record_event.call_args.args[1]
        written = payload["records_written"][0]
        assert payload["state_hash_before"] == content_sha256(before)
        assert payload["state_hash_after"] == content_sha256(after)
        assert written["json_pointer"] == "/decisions/1"
        assert written["item_sha256"] == content_sha256(second)
        assert written["content"] == second
        assert payload["related_model_operation_ids"] == ["merge-1"]


def _make_recorder() -> MagicMock:
    """Build the minimal recorder contract used by memory provenance tests."""
    recorder = MagicMock()
    recorder.manifest.run_id = "run-1"
    recorder.manifest.memory = SimpleNamespace(
        policy_name="phase2a-structured",
        policy_version="1.0",
    )
    return recorder


# ---------------------------------------------------------------------------
# Tests for legacy load/save compatibility
# ---------------------------------------------------------------------------

class TestLegacyCompat:
    """Tests for the legacy save() and load() functions.

    Why these exist: During the transition, some code paths still call the
    old save(agent_name, summary) interface. These tests verify that the
    legacy functions correctly wrap the new structured format.
    """

    def test_legacy_save_creates_structured_file(self):
        """Legacy save() should create a file in the new structured format."""
        memory_module.save("haiku", summary="Legacy summary.", session_count=1)
        path = memory_module._agent_path("haiku")
        data = json.loads(path.read_text())

        assert "reflections" in data
        assert data["session_count"] == 1
        assert data["reflections"][0]["summary"] == "Legacy summary."

    def test_legacy_load_returns_most_recent_summary(self):
        """Legacy load() should return the most recent reflection's summary string."""
        memory_module.save("haiku", summary="Session 1.", session_count=1)
        memory_module.save("haiku", summary="Session 2.", session_count=2)
        result = memory_module.load("haiku")
        assert result == "Session 2."

    def test_legacy_load_returns_none_for_missing(self):
        """Legacy load() for a missing agent should return None."""
        assert memory_module.load("nonexistent") is None

    def test_legacy_save_auto_increments_count(self):
        """Legacy save without explicit count should auto-increment."""
        memory_module.save("haiku", summary="S1.", session_count=1)
        memory_module.save("haiku", summary="S2.")  # no count → should be 2
        path = memory_module._agent_path("haiku")
        data = json.loads(path.read_text())
        assert data["session_count"] == 2


def test_prepared_contribution_keeps_text_and_evidence_immutable(tmp_path):
    # A retained contribution must survive mutation of both source and exported data.
    personal = {"reflections": [{"session": 2, "goal": "Garden", "summary": "Résumé",
                                "my_contributions": "Water", "open_questions": ["When?"]}]}
    shared = {"decisions": [{"session": 1, "goal": "Garden", "items": ["Keep beds"]}]}
    contribution = memory_module.prepare_memory_contribution(
        "haiku", personal, shared, window=1, memory_root=tmp_path,
    )
    expected = (
        "SHARED PROJECT MEMORY (consensus decisions — final, do not re-debate):\n"
        "[Session 1 — Garden]\n  • Keep beds\n\nYOUR PERSONAL MEMORY:\n"
        "[Session 2 — Garden]\n  Summary: Résumé\n  Your contributions: Water\n"
        "  Open questions: When?"
    )
    assert contribution.text == expected
    assert contribution.rendered_bytes == len(expected.encode("utf-8"))
    references = contribution.references
    assert [(item["scope"], item["owner_id"]) for item in references] == [
        ("shared", None), ("personal", "haiku"),
    ]
    personal["reflections"][0]["summary"] = "Changed"
    references[1]["content"]["summary"] = "Changed again"
    assert contribution.references[1]["content"]["summary"] == "Résumé"
    assert contribution.text == expected


@pytest.mark.parametrize("window, expected", [(0, [1, 2, 3]), (1, [3]), (2, [2, 3]), (8, [1, 2, 3])])
def test_prepared_contribution_preserves_window_and_owner(window, expected):
    # Distinct owner labels and source positions survive the legacy slicing rule.
    personal = {"reflections": [{"session": i, "summary": f"Private {i}"} for i in (1, 2, 3)]}
    shared = {"decisions": [{"session": i, "items": [f"Shared {i}"]} for i in (1, 2, 3)]}
    for owner in ("haiku", "gpt4o_mini"):
        contribution = memory_module.prepare_memory_contribution(owner, personal, shared, window=window)
        refs = contribution.references
        assert [ref["source_session"] for ref in refs] == expected + expected
        assert [ref["owner_id"] for ref in refs] == [None] * len(expected) + [owner] * len(expected)
        for i in (1, 2, 3):
            assert (f"Private {i}" in contribution.text) == (i in expected)
            assert (f"Shared {i}" in contribution.text) == (i in expected)
        assert contribution.memory_bytes == len(contribution.references_json.encode("utf-8"))


@pytest.mark.parametrize("state", [None, {}, {"reflections": [], "decisions": []}])
def test_empty_contribution_preserves_placeholder_and_zero_gate(state):
    # The placeholder belongs to rendered context, but empty evidence costs zero historically.
    contribution = memory_module.prepare_memory_contribution("haiku", state, state, window=3)
    assert contribution.text == "No prior sessions."
    assert contribution.references == []
    assert contribution.memory_bytes == 0
    assert contribution.rendered_bytes == 18


def test_session_context_owns_snapshot_and_selects_by_recipient():
    # The caller cannot substitute another agent's records after the session starts.
    state = {"personal": {"haiku": {"reflections": [{"summary": "A only"}]},
                          "mini": {"reflections": [{"summary": "B only"}]}},
             "shared": {"decisions": [{"items": ["Group"]}]}}
    context = memory_module.StructuredMemoryContext(
        ["haiku", "mini"], state, window=3,
    )
    state["personal"]["haiku"]["reflections"][0]["summary"] = "Mutated"
    a, b = context.retrieve("haiku"), context.retrieve("mini")
    assert a.recipient_id == "haiku" and b.recipient_id == "mini"
    assert "A only" in a.text and "B only" not in a.text
    assert "B only" in b.text and "A only" not in b.text
    assert "Group" in a.text and "Group" in b.text
    with pytest.raises(memory_module.MemoryContextError):
        context.retrieve("unknown")


@pytest.mark.parametrize("bad_state", [
    {"personal": []},
    {"personal": {"haiku": []}},
    {"personal": {"haiku": {"reflections": None}}},
    {"personal": {"haiku": {"reflections": ["bad entry"]}}},
    {"personal": {"haiku": {"reflections": [{"open_questions": "not a list"}]}}},
    {"shared": {"decisions": [{"items": None}]}},
])
def test_session_context_rejects_invalid_state_instead_of_empty_memory(bad_state):
    # Invalid containers and collections must never look like legitimate first-run absence.
    with pytest.raises(memory_module.MemoryContextError):
        context = memory_module.StructuredMemoryContext(["haiku"], bad_state, window=3)
        context.retrieve("haiku")


def test_session_context_accepts_missing_state_and_optional_legacy_fields():
    # Missing sources and omitted entry labels remain supported compatibility cases.
    context = memory_module.StructuredMemoryContext(["haiku"], {}, window=3)
    assert context.retrieve("haiku").memory_bytes == 0
    context = memory_module.StructuredMemoryContext(
        ["haiku"], {"personal": {"haiku": {"reflections": [{"open_questions": None}]}}}, window=3,
    )
    assert "Summary: N/A" in context.retrieve("haiku").text


def test_policy_resolution_accepts_only_implemented_identity():
    # Metadata cannot silently select a different implementation or a future stub.
    assert memory_module.resolve_memory_policy("phase2a-structured", "1.0") is memory_module.StructuredMemoryContext
    for name, version in [("unknown", "1.0"), ("phase2a-structured", "9.0"), ("no-persistence", "9.0")]:
        with pytest.raises(memory_module.MemoryContextError):
            memory_module.resolve_memory_policy(name, version)


@pytest.mark.parametrize("raw", [
    '{"reflections": [], "reflections": []}', 'null', '[1]', '{broken',
    '{"unknown": 1}', '{"session_count": true, "reflections": []}',
    '{"session_count": -1, "reflections": []}', '{"reflections": null}',
    '{"summary": null}', '{"summary": "old", "session_count": "1"}',
    '{"reflections": [], "session_count": NaN}',
])
def test_disk_loader_rejects_invalid_state_without_mutating_source(tmp_path, raw):
    # Invalid files are neither missing memory nor candidates for silent repair.
    root = tmp_path / "source"
    root.mkdir()
    path = root / "haiku.json"
    path.write_text(raw)
    with pytest.raises(memory_module.MemoryContextError):
        memory_module.load_all(["haiku"], memory_root=root)
    assert path.read_text() == raw


def test_disk_loader_distinguishes_missing_and_present_empty(tmp_path):
    # Both yield no selected records, but source presence and hashes must remain distinct.
    root = tmp_path / "source"
    root.mkdir()
    (root / "haiku.json").write_text("{}")
    loaded = memory_module.load_all(["haiku", "mini"], memory_root=root)
    assert loaded["personal"] == {"haiku": {}, "mini": None}
    assert (root / "haiku.json").read_text() == "{}"


def test_controlled_loader_rejects_late_legacy_without_any_migration(tmp_path):
    # Discovering legacy state in the last active agent cannot mutate earlier files.
    root = tmp_path / "isolated"
    root.mkdir()
    sources = {"haiku.json": '{"reflections": []}', "mini.json": '{"summary": "old"}'}
    for name, raw in sources.items():
        (root / name).write_text(raw)
    with pytest.raises(memory_module.MemoryContextError, match="preparation"):
        memory_module.load_all(["haiku", "mini"], memory_root=root, allow_migration=False)
    assert {p.name: p.read_text() for p in root.iterdir()} == sources


def test_controlled_loader_requires_isolated_root_and_leaves_fresh_root_absent(tmp_path):
    # Controlled execution may initialize logically empty state without filesystem writes.
    for root in (None, memory_module.MEMORY_DIR, memory_module.MEMORY_DIR / "nested"):
        with pytest.raises(memory_module.MemoryContextError, match="isolated"):
            memory_module.load_all(["haiku"], memory_root=root, allow_migration=False)
    fresh = tmp_path / "fresh"
    assert memory_module.load_all(["haiku"], memory_root=fresh, allow_migration=False) == {
        "personal": {"haiku": None}, "shared": None,
    }
    assert not fresh.exists()


def test_controlled_loader_rejects_source_symlink_outside_isolated_root(tmp_path):
    # A file symlink must not let later unchanged shutdown writes reach normal memory.
    external = tmp_path / "original.json"
    external.write_text('{"reflections": []}')
    root = tmp_path / "isolated"
    root.mkdir()
    try:
        (root / "haiku.json").symlink_to(external)
    except OSError:
        pytest.skip("File symlinks unavailable on this platform")
    with pytest.raises(memory_module.MemoryContextError, match="isolated"):
        memory_module.load_all(["haiku"], memory_root=root, allow_migration=False)
    assert external.read_text() == '{"reflections": []}'


def test_policy_write_budget_rejection_preserves_disk_and_retrieval(tmp_path):
    # A rejected transition must not become visible through either storage or retrieval.
    context = memory_module.StructuredMemoryContext(
        ["haiku"], {"personal": {}, "shared": None}, window=3, memory_root=tmp_path,
    )
    before = context.retrieve("haiku")
    result = context.write(
        scope="personal", owner_id="haiku", entries=[{"summary": "remember"}],
        session_count=1, authorize=lambda growth: False, account=lambda growth: None,
    )
    assert result.outcome == "budget_rejected"
    assert result.persistence == "unchanged"
    assert not list(tmp_path.iterdir())
    assert context.retrieve("haiku") == before


def _write_context(root, memories=None):
    """Build a two-agent policy against real temporary storage for write contracts."""
    return memory_module.StructuredMemoryContext(
        ["haiku", "mini"], memories or {"personal": {}, "shared": None},
        window=3, memory_root=root,
    )


@pytest.mark.parametrize("allowance, accepted", [(21, False), (22, True)])
def test_policy_write_exact_growth_boundary_and_frozen_input(tmp_path, allowance, accepted):
    # The new compact state is 58 bytes versus the existing 36-byte empty baseline.
    entries = [{"summary": "remember"}]
    context = _write_context(tmp_path)
    charged = []

    def authorize(growth):
        assert growth == 22
        entries[0]["summary"] = "caller changed this after preparation"
        return growth <= allowance

    result = context.write(scope="personal", owner_id="haiku", entries=entries,
                           session_count=1, authorize=authorize, account=charged.append)
    assert result.outcome == ("completed" if accepted else "budget_rejected")
    assert charged == ([22] if accepted else [])
    if accepted:
        expected = {"session_count": 1, "reflections": [{"summary": "remember"}]}
        assert (tmp_path / "haiku.json").read_bytes() == json.dumps(
            expected, indent=2, ensure_ascii=False).encode("utf-8")
        assert "remember" in context.retrieve("haiku").text
        assert "caller changed" not in context.retrieve("haiku").text
        assert "remember" not in context.retrieve("mini").text
    else:
        assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("disk_value", [None, {}, {"session_count": 3, "reflections": []}])
def test_policy_write_rejects_changed_or_deleted_source(tmp_path, disk_value):
    # Absence, an empty object, and a different structured state are distinct sources.
    original = {"session_count": 1, "reflections": [{"summary": "old"}]}
    path = tmp_path / "haiku.json"
    path.write_text(json.dumps(original))
    context = _write_context(tmp_path, {"personal": {"haiku": original}})
    before = context.retrieve("haiku")
    if disk_value is None:
        path.unlink()
    else:
        path.write_text(json.dumps(disk_value))
    disk_bytes = path.read_bytes() if path.exists() else None
    charged = []
    with pytest.raises(memory_module.MemoryWriteError) as error:
        context.write(scope="personal", owner_id="haiku", entries=[{"summary": "new"}],
                      session_count=2, authorize=lambda growth: True, account=charged.append)
    assert error.value.result.outcome == "stale_state"
    assert (path.read_bytes() if path.exists() else None) == disk_bytes
    assert context.retrieve("haiku") == before
    assert charged == []


def test_policy_shared_write_appends_with_producer_lineage(tmp_path):
    # Shared writes must be visible to both agents, without granting private access.
    context = _write_context(tmp_path)
    recorder = _make_recorder()
    context.write(scope="shared", entries=[{"items": ["first"]}], session_count=1,
                  authorize=lambda growth: True, account=lambda growth: None, recorder=recorder)
    context.write(scope="shared", entries=[{"items": ["second"]}], session_count=2,
                  authorize=lambda growth: True, account=lambda growth: None,
                  recorder=recorder, related_model_operation_ids=["producer-2"])
    state = json.loads((tmp_path / "shared.json").read_text())
    assert state == {"session_count": 2, "decisions": [{"items": ["first"]}, {"items": ["second"]}]}
    payload = recorder.record_event.call_args.args[1]
    assert payload["related_model_operation_ids"] == ["producer-2"]
    assert payload["records_written"][0]["json_pointer"] == "/decisions/1"
    assert payload["records_written"][0]["item_sha256"] == content_sha256({"items": ["second"]})
    assert payload["state_hash_after"] == content_sha256(state)
    assert "second" in context.retrieve("haiku").text
    assert "second" in context.retrieve("mini").text
    assert context.next_session_count() == 3


@pytest.mark.parametrize("scope, owner", [("personal", "outsider"), ("shared", "haiku")])
def test_policy_write_invalid_owner_never_reaches_budget_or_disk(tmp_path, scope, owner):
    # A caller cannot create an unregistered personal file or attribute shared state to it.
    context = _write_context(tmp_path)
    checked = []
    with pytest.raises(memory_module.MemoryWriteError) as error:
        context.write(scope=scope, owner_id=owner, entries=[], session_count=1,
                      authorize=lambda growth: checked.append(growth), account=lambda growth: None)
    assert error.value.result.outcome == "preparation_failed"
    assert checked == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("failure", ["before_replace", "after_replace", "unreadable"])
def test_policy_storage_failure_preserves_known_or_unknown_outcome(tmp_path, monkeypatch, failure):
    # Simulate the OS boundary, including replacement completing before an error is returned.
    context = _write_context(tmp_path)
    original_replace = memory_module.os.replace
    charged = []
    recorder = _make_recorder()

    def failing_replace(source, destination):
        if failure == "after_replace":
            original_replace(source, destination)
        elif failure == "unreadable":
            Path(destination).write_bytes(b"not JSON")
        raise OSError("private error contents must not enter evidence")

    monkeypatch.setattr(memory_module.os, "replace", failing_replace)
    with pytest.raises(memory_module.MemoryWriteError) as error:
        context.write(scope="personal", owner_id="haiku", entries=[{"summary": "remember"}],
                      session_count=1, authorize=lambda growth: True, account=charged.append,
                      recorder=recorder)
    expected = {"before_replace": "unchanged", "after_replace": "persisted", "unreadable": "unknown"}[failure]
    assert error.value.result.persistence == expected
    assert charged == ([22] if failure == "after_replace" else [])
    assert ("remember" in context.retrieve("haiku").text) == (failure == "after_replace")
    assert not list(tmp_path.glob(".*.tmp"))
    payload = recorder.record_event.call_args.args[1]
    assert payload["persistence"] == expected and payload["status"] == "failed"
    if failure == "unreadable":
        assert payload["growth_bytes"] is None
    assert "private error" not in json.dumps(payload)


def test_policy_recording_failure_keeps_confirmed_disk_cache_and_usage(tmp_path):
    # Evidence publication is an external boundary and may fail after storage succeeds.
    from experiment.recorder import RecorderWriteError
    recorder = _make_recorder()
    recorder.record_event.side_effect = RecorderWriteError("recording unavailable")
    context = _write_context(tmp_path)
    charged = []
    with pytest.raises(RecorderWriteError):
        context.write(scope="personal", owner_id="haiku", entries=[{"summary": "remember"}],
                      session_count=1, authorize=lambda growth: True, account=charged.append,
                      recorder=recorder)
    assert json.loads((tmp_path / "haiku.json").read_text())["reflections"] == [{"summary": "remember"}]
    assert "remember" in context.retrieve("haiku").text
    assert charged == [22]


def test_failed_noop_write_does_not_claim_new_persistence(tmp_path, monkeypatch):
    # Identical pre-existing state is not evidence that a failed replacement succeeded.
    state = {"session_count": 1, "decisions": []}
    (tmp_path / "shared.json").write_text(json.dumps(state))
    context = _write_context(tmp_path, {"personal": {}, "shared": state})

    def reject_replace(*args):
        raise OSError("replace failed")

    monkeypatch.setattr(memory_module.os, "replace", reject_replace)
    charged = []
    with pytest.raises(memory_module.MemoryWriteError) as error:
        context.write(scope="shared", entries=[], session_count=1,
                      authorize=lambda growth: True, account=charged.append)
    assert error.value.result.persistence == "unchanged"
    assert charged == []


@pytest.mark.parametrize("stage", ["authorization", "accounting"])
def test_environment_write_callback_error_preserves_storage_truth(tmp_path, stage):
    # A bug in a budget callback is an error, never a normal rejection or absent write.
    context = _write_context(tmp_path)
    recorder = _make_recorder()

    def fail_callback(growth):
        raise ValueError("local callback failed")

    with pytest.raises(memory_module.MemoryWriteError) as error:
        context.write(
            scope="personal", owner_id="haiku", entries=[{"summary": "remember"}],
            session_count=1, recorder=recorder,
            authorize=fail_callback if stage == "authorization" else lambda growth: True,
            account=fail_callback if stage == "accounting" else lambda growth: None,
        )
    assert error.value.result.outcome == f"{stage}_failed"
    assert (tmp_path / "haiku.json").exists() == (stage == "accounting")
    payload = recorder.record_event.call_args.args[1]
    assert payload["persistence"] == ("persisted" if stage == "accounting" else "unchanged")
    assert payload["status"] == "failed"


def test_inspection_reports_legacy_without_migration_or_cache_replacement(tmp_path):
    # Operator inspection sees current disk bytes without changing a session's snapshot.
    path = tmp_path / "haiku.json"
    raw = b'{"summary": "legacy note", "session_count": 2}\n'
    path.write_bytes(raw)
    context = _write_context(tmp_path)
    before = context.retrieve("haiku")
    sources = context.inspect(["haiku", "mini"], memory_root=tmp_path)
    assert [source.status for source in sources] == ["legacy", "missing", "missing"]
    assert sources[0].state == {"summary": "legacy note", "session_count": 2}
    assert path.read_bytes() == raw
    assert context.retrieve("haiku") == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["haiku.json"]


def test_reset_refuses_populated_root_without_changing_any_file(tmp_path):
    # Reset must not become a deletion command, even for unrelated or hidden files.
    root = tmp_path / "condition"
    root.mkdir()
    (root / ".keep").write_bytes(b"experimental evidence")
    result = memory_module.StructuredMemoryContext.reset(memory_root=root)
    assert result.status == "rejected"
    assert (root / ".keep").read_bytes() == b"experimental evidence"
    assert list(root.iterdir()) == [root / ".keep"]


def test_consolidation_is_explicitly_unsupported_without_io(tmp_path, monkeypatch):
    # Unsupported consolidation is not simulated by retrieval, writing or file access.
    context = _write_context(tmp_path)
    before = context.retrieve("haiku")

    def forbid_io(*args, **kwargs):
        raise AssertionError("unsupported consolidation must not access storage")

    monkeypatch.setattr(Path, "open", forbid_io)
    monkeypatch.setattr(Path, "mkdir", forbid_io)
    result = context.consolidate()
    assert result.operation == "consolidate" and result.status == "unsupported"
    assert context.retrieve("haiku") == before


@pytest.mark.parametrize("raw, status", [
    (b'{}', "empty"),
    (b'{"session_count":2,"reflections":[]}', "empty"),
    (b'{"reflections":[{"summary":"retained"}]}', "structured"),
    (b'{"summary":"old"}', "legacy"),
    (b'{"summary":null}', "invalid"),
    (b'{"summary":"old","session_count":true}', "invalid"),
    (b'{"reflections":null}', "invalid"),
    (b'{"reflections":[],"reflections":[]}', "invalid"),
    (b'{"session_count":NaN}', "invalid"),
    (b'{"session_count":1e999}', "invalid"),
    (b'null', "invalid"),
    (b'[]', "invalid"),
    (b'broken private source text', "invalid"),
    (b'\xff', "invalid"),
])
def test_inspection_classifies_sources_without_changing_bytes(tmp_path, raw, status):
    # Valid empty, old, and broken files have distinct outcomes without migration.
    from hashlib import sha256
    path = tmp_path / "haiku.json"
    path.write_bytes(raw)
    source, shared = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=tmp_path)
    assert source.status == status
    assert source.bytes_sha256 == sha256(raw).hexdigest()
    assert source.owner_id == "haiku" and source.scope == "personal"
    assert source.path == str(path)
    assert shared.status == "missing" and shared.bytes_sha256 is None
    assert path.read_bytes() == raw
    if status == "invalid":
        assert source.state is None and source.state_sha256 is None
        assert source.references == []
        assert source.reason == "Invalid memory content."
    else:
        assert source.state == json.loads(raw)
        assert source.state_sha256 == content_sha256(json.loads(raw))


def test_inspection_snapshot_and_provenance_are_immutable(tmp_path):
    # Inspection exposes all current stored records, not merely the retrieval window.
    from dataclasses import FrozenInstanceError
    personal = {"reflections": [{"summary": "one"}, {"summary": "two"}]}
    shared = {"decisions": [{"items": ["group"]}]}
    (tmp_path / "haiku.json").write_text(json.dumps(personal))
    (tmp_path / "shared.json").write_text(json.dumps(shared))
    sources = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=tmp_path)
    assert isinstance(sources, tuple)
    assert [ref["json_pointer"] for ref in sources[0].references] == ["/reflections/0", "/reflections/1"]
    assert sources[1].references[0]["content"] == {"items": ["group"]}
    assert sources[1].references[0]["source_run_id"] is None
    sources[0].state["reflections"].clear()
    sources[0].references[0]["content"]["summary"] = "changed"
    assert sources[0].state == personal
    assert sources[0].references[0]["content"] == {"summary": "one"}
    with pytest.raises(FrozenInstanceError):
        sources[0].status = "missing"


def test_inspection_missing_root_does_not_create_it(tmp_path):
    # Inspection is usable on first-run state without performing initialization.
    root = tmp_path / "absent" / "memory"
    sources = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=root)
    assert [source.status for source in sources] == ["missing", "missing"]
    assert not (tmp_path / "absent").exists()


def test_inspection_unreadable_source_does_not_hide_valid_shared_state(tmp_path, monkeypatch):
    # An OS read failure remains different from malformed readable content.
    (tmp_path / "shared.json").write_text('{"decisions":[]}')
    original_read = Path.read_bytes

    def read_source(path):
        if path.name == "haiku.json":
            raise PermissionError("private path details")
        return original_read(path)

    monkeypatch.setattr(Path, "read_bytes", read_source)
    failed, shared = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=tmp_path)
    assert failed.status == "unreadable" and failed.bytes_sha256 is None
    assert failed.reason == "Cannot read source."
    assert shared.status == "empty"


@pytest.mark.parametrize("names", [["haiku", "haiku"], ["../outside"], ["a/b"], ["a\\b"], ["shared"], [""]])
def test_inspection_rejects_ambiguous_or_escaping_owners(tmp_path, names):
    # Operator scope cannot be widened through personal file names or shared-name collision.
    with pytest.raises(memory_module.MemoryContextError):
        memory_module.StructuredMemoryContext.inspect(names, memory_root=tmp_path)
    assert not list(tmp_path.iterdir())


def test_inspection_does_not_follow_source_outside_requested_root(tmp_path):
    # File aliases must not silently expand the operator's explicitly scoped root.
    root = tmp_path / "memory"
    root.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_bytes(b'{"summary":"outside"}')
    (root / "haiku.json").symlink_to(outside)
    source, _ = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=root)
    assert source.status == "unreadable" and source.bytes_sha256 is None
    assert source.state is None
    assert outside.read_bytes() == b'{"summary":"outside"}'


def test_reset_creates_fresh_root_then_reports_existing_empty_without_clearing_cache(tmp_path):
    # Explicit initialization is repeatable on an empty root and is not a session hook.
    root = tmp_path / "conditions" / "fresh"
    context = _write_context(root, {"personal": {"haiku": {"reflections": [{"summary": "cached"}]}}})
    before = context.retrieve("haiku")
    created = context.reset(memory_root=root)
    repeated = context.reset(memory_root=root)
    assert created.status == "created" and repeated.status == "already_empty"
    assert root.is_dir() and list(root.iterdir()) == []
    assert context.retrieve("haiku") == before


@pytest.mark.parametrize("kind", ["normal", "normal_child", "normal_parent", "file", "link"])
def test_reset_rejects_protected_or_unsuitable_root(tmp_path, kind):
    # Protect normal memory, aliases, and non-directories without deleting anything.
    normal = memory_module.MEMORY_DIR
    normal.mkdir()
    (normal / "haiku.json").write_bytes(b"preserve")
    target = tmp_path / "empty"
    target.mkdir()
    file = tmp_path / "file"
    file.write_bytes(b"preserve file")
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    root = {"normal": normal, "normal_child": normal / "child", "normal_parent": tmp_path,
            "file": file, "link": link}[kind]
    result = memory_module.StructuredMemoryContext.reset(memory_root=root)
    assert result.status == "rejected"
    assert (normal / "haiku.json").read_bytes() == b"preserve"
    assert file.read_bytes() == b"preserve file"
    assert list(target.iterdir()) == [] and link.is_symlink()
    assert not (normal / "child").exists()


def test_reset_io_failure_is_not_rejection_or_success(tmp_path, monkeypatch):
    # An unavailable filesystem is an operation failure, not a normal policy refusal.
    root = tmp_path / "condition"

    def fail_mkdir(*args, **kwargs):
        raise PermissionError("private filesystem details")

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)
    result = memory_module.StructuredMemoryContext.reset(memory_root=root)
    assert result.status == "failed" and result.reason == "Root initialization failed."
    assert not root.exists()


def test_operator_operations_require_explicit_roots():
    # Neither operator entry point may accidentally use the ordinary memory default.
    with pytest.raises(memory_module.MemoryContextError):
        memory_module.StructuredMemoryContext.inspect([], memory_root=None)
    assert memory_module.StructuredMemoryContext.reset(memory_root=None).status == "rejected"


def test_inspection_deeply_nested_invalid_json_does_not_hide_other_sources(tmp_path):
    # Parser depth failures are invalid-file diagnostics, not loss of the entire report.
    raw = b'{"reflections":' + b'[' * 20000 + b']' * 20000 + b'}'
    (tmp_path / "haiku.json").write_bytes(raw)
    (tmp_path / "shared.json").write_bytes(b'{}')
    personal, shared = memory_module.StructuredMemoryContext.inspect(["haiku"], memory_root=tmp_path)
    assert personal.status == "invalid"
    assert shared.status == "empty"
    assert (tmp_path / "haiku.json").read_bytes() == raw


def test_policy_source_declaration_does_not_access_storage(tmp_path, monkeypatch):
    # Manifest construction needs declared paths before memory loading or directory creation.
    def forbid_io(*args, **kwargs):
        raise AssertionError("source declaration must not access storage")

    monkeypatch.setattr(Path, "open", forbid_io)
    monkeypatch.setattr(Path, "mkdir", forbid_io)
    sources = memory_module.StructuredMemoryContext.requested_sources(
        ["haiku", "mini"], memory_root=tmp_path / "missing",
    )
    assert sources == [str(tmp_path / "missing" / name) for name in ("haiku.json", "mini.json", "shared.json")]


def test_policy_load_returns_validated_owned_state_without_controlled_migration(tmp_path):
    # Controlled startup loads current files directly into a policy, not an exported dictionary.
    root = tmp_path / "condition"
    root.mkdir()
    raw = b'{"session_count":4,"reflections":[{"summary":"remember"}]}'
    source = root / "haiku.json"
    source.write_bytes(raw)
    policy = memory_module.StructuredMemoryContext.load(
        ["haiku"], memory_root=root, window=3, allow_migration=False,
    )
    assert isinstance(policy, memory_module.StructuredMemoryContext)
    assert policy.next_session_count() == 5
    assert "remember" in policy.retrieve("haiku").text
    assert source.read_bytes() == raw
    source.write_bytes(b'{"summary":"legacy"}')
    with pytest.raises(memory_module.MemoryContextError):
        memory_module.StructuredMemoryContext.load(
            ["haiku"], memory_root=root, window=3, allow_migration=False,
        )
    assert source.read_bytes() == b'{"summary":"legacy"}'


def test_policy_load_preserves_ordinary_migration_and_source_evidence(tmp_path):
    # The policy factory must retain the compatibility loader's observed migration.
    root = tmp_path / "ordinary"
    root.mkdir()
    old = {"summary": "old note", "session_count": 2}
    (root / "haiku.json").write_text(json.dumps(old))
    recorder = _make_recorder()
    policy = memory_module.StructuredMemoryContext.load(
        ["haiku"], memory_root=root, window=3, recorder=recorder,
    )
    migrated = json.loads((root / "haiku.json").read_text())
    assert migrated["reflections"][0]["summary"] == "old note"
    assert policy.next_session_count() == 3
    assert "old note" in policy.retrieve("haiku").text
    events = [call.args[1] for call in recorder.record_event.call_args_list]
    assert len(events) == 2  # One personal source and one missing shared source.
    assert events[0]["state_hash_before"] == content_sha256(old)
    assert events[0]["state_hash_after"] == content_sha256(migrated)
    assert events[0]["state_changed"] is True
    assert events[1]["status"] == "missing"
