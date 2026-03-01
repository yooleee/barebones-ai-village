# =============================================================================
# tests/test_memory.py
# -----------------------------------------------------------------------------
# Tests for village/memory.py.
# Uses tmp_path (a pytest fixture) to write memory files to a temporary
# directory so tests don't pollute data/memory/ and can run independently.
# =============================================================================

import json
import pytest
from pathlib import Path
from unittest.mock import patch

import village.memory as memory_module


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


class TestLoadAll:
    """Tests for load_all() — batch loading of agent memories at startup."""

    def test_returns_none_for_missing_agents(self):
        """Agents with no prior session file should map to None, not raise."""
        result = memory_module.load_all(["haiku", "gpt4o_mini"])
        assert result == {"haiku": None, "gpt4o_mini": None}

    def test_returns_summary_when_file_exists(self, tmp_path):
        """An agent with a saved memory file should return its summary string."""
        memory_dir = tmp_path / "memory"
        memory_dir.mkdir(parents=True)
        # Write a pre-existing memory file for haiku
        haiku_path = memory_dir / "haiku.json"
        haiku_path.write_text(json.dumps({"summary": "We discussed Python ideas.", "session_count": 2}))

        result = memory_module.load_all(["haiku", "gpt4o_mini"])
        assert result["haiku"] == "We discussed Python ideas."
        assert result["gpt4o_mini"] is None  # no file for this agent

    def test_creates_memory_dir_if_missing(self):
        """load_all() should create data/memory/ on first run without raising."""
        # The tmp_path/memory dir doesn't exist yet — load_all should create it
        result = memory_module.load_all(["haiku"])
        assert result == {"haiku": None}


class TestSave:
    """Tests for save() — persisting a session summary to disk."""

    def test_save_creates_file(self):
        """After save(), the agent's JSON file should exist on disk."""
        memory_module.save("haiku", summary="We discussed ideas.", session_count=1)
        path = memory_module._agent_path("haiku")
        assert path.exists()

    def test_save_content_is_correct(self):
        """The saved JSON should contain the exact summary and session_count."""
        memory_module.save("gpt4o_mini", summary="Three ideas emerged.", session_count=3)
        path = memory_module._agent_path("gpt4o_mini")
        data = json.loads(path.read_text())
        assert data["summary"] == "Three ideas emerged."
        assert data["session_count"] == 3

    def test_save_increments_session_count_automatically(self):
        """If session_count is not provided, it should auto-increment from the existing file."""
        # First save with count=1
        memory_module.save("haiku", summary="Session 1.", session_count=1)
        # Second save without explicit count — should become 2
        memory_module.save("haiku", summary="Session 2.")
        path = memory_module._agent_path("haiku")
        data = json.loads(path.read_text())
        assert data["session_count"] == 2
        assert data["summary"] == "Session 2."

    def test_save_overwrites_previous_summary(self):
        """A second save should replace the first summary, not append to it."""
        memory_module.save("haiku", summary="Old summary.", session_count=1)
        memory_module.save("haiku", summary="New summary.", session_count=2)
        result = memory_module.load("haiku")
        assert result == "New summary."


class TestLoad:
    """Tests for load() — single-agent memory retrieval."""

    def test_load_returns_none_for_missing_agent(self):
        """load() for an agent with no file should return None."""
        result = memory_module.load("gemini_flash")
        assert result is None

    def test_load_returns_saved_summary(self):
        """load() should return exactly what was saved."""
        memory_module.save("gemini_flash", summary="Organized our discussion.", session_count=1)
        result = memory_module.load("gemini_flash")
        assert result == "Organized our discussion."
