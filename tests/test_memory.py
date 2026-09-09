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
