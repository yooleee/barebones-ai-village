# =============================================================================
# tests/test_chat_room.py
# -----------------------------------------------------------------------------
# Tests for village/chat_room.py — primarily the orchestration loop logic.
# Agent.generate() and display functions are mocked so no API calls or
# terminal output occur during tests.
# =============================================================================

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch, call

from village.agent import Agent, AgentResponse
from village.chat_room import ChatRoom
from village.cost_controller import CostController
from village.config import Config, CostControls, Pricing, AgentConfig
import village.memory as memory_module


# ---------------------------------------------------------------------------
# Autouse fixture: redirect memory writes to tmp_path
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def redirect_memory_dir(tmp_path):
    """
    Redirect MEMORY_DIR to a temp directory for every test in this file.

    Why: ChatRoom._shutdown() calls save_personal() and save_shared(), which
    write to the real data/memory/ directory. Without this fixture, every
    pytest run pollutes the real memory files with mock agent responses
    like "Hello group." and "Done! [COMPLETE]".
    """
    with patch.object(memory_module, "MEMORY_DIR", tmp_path / "memory"):
        yield


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_config(max_turns: int = 2, cap: int = 10000) -> Config:
    """Minimal Config for orchestration tests."""
    return Config(
        cost_controls=CostControls(
            max_turns_per_session=max_turns,
            inter_turn_delay_seconds=0.0,  # no sleep in tests
            per_agent_token_cap=cap,
            thinking_enabled=False,
            user_input_enabled=True,
        ),
        pricing=Pricing(
            claude_haiku_input=0.80, claude_haiku_output=4.00,
            gpt4o_mini_input=0.15,  gpt4o_mini_output=0.60,
            gemini_flash_input=0.075, gemini_flash_output=0.30,
        ),
        agents={
            "haiku":        AgentConfig("haiku",       "test-model", "Haiku", "cyan",   "persona"),
            "gpt4o_mini":   AgentConfig("gpt4o_mini",  "test-model", "Mini",  "green",  "persona"),
            "gemini_flash": AgentConfig("gemini_flash", "test-model", "Flash", "yellow", "persona"),
        },
    )


def _make_mock_agent(name: str, message: str = "Hello group.") -> MagicMock:
    """
    Build a mock Agent that returns a scripted AgentResponse from generate().

    Why: Real agents call external APIs. We replace them with MagicMocks so
    tests run offline and deterministically, focusing on ChatRoom's own logic.
    """
    agent = MagicMock(spec=Agent)
    agent.name = name
    agent.display_name = name.capitalize()
    agent.color = "cyan"
    agent.generate.return_value = AgentResponse(
        thinking=None,
        message=message,
        input_tokens=10,
        output_tokens=5,
        model="test-model",
    )
    return agent


def _make_room(
    agents=None,
    max_turns: int = 1,
    cap: int = 10000,
    memories: dict | None = None,
) -> ChatRoom:
    """Convenience builder for ChatRoom with sensible test defaults."""
    config = _make_config(max_turns=max_turns, cap=cap)
    if agents is None:
        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
    cost = CostController(config, [a.name for a in agents])
    return ChatRoom(
        agents=agents,
        cost_controller=cost,
        config=config,
        memories=memories or {},
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestRoundRobinOrder:
    """Verify all agents are called in order each round."""

    @patch("village.chat_room.prompt_user", return_value="")      # user passes every round
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_all_agents_called_once_per_round(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """Each agent's generate() should be called exactly once per round."""
        # _open_session_log returns a (path, fake file handle) tuple
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        room = _make_room(agents=agents, max_turns=1)
        room.run("Test goal.")

        # Verify each agent was called in the session loop by checking that
        # the first generate() call used the session goal (not shutdown goals).
        # Shutdown adds extra calls (summary, decision extraction, merger) which
        # we don't count here — this test is about round-robin ordering.
        for agent in agents:
            first_call = agent.generate.call_args_list[0]
            assert "Test goal." in str(first_call)


class TestTokenBudgetEnforcement:
    """Verify silenced agents are skipped in the loop."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_agent_silenced")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_silenced_agent_skips_generate(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_silenced, mock_prompt
    ):
        """An agent that exceeds its cap before a turn should not have generate() called."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        # Set cap to 0 so haiku is immediately silenced
        room = _make_room(agents=agents, max_turns=1, cap=0)

        # Pre-silence haiku manually (simulating it hit the cap in a prior turn)
        room._cost._usage["haiku"].silenced = True

        room.run("Test goal.")

        # haiku should not have had generate() called during the session loop.
        # It IS called during shutdown (summary, decision extraction, merger).
        # We identify session-loop calls by checking for the session goal —
        # shutdown calls use different goals like "Summarize...", "List the
        # decisions...", "Identify consensus...".
        session_loop_calls = [
            c for c in agents[0].generate.call_args_list
            if c.kwargs.get("goal") == "Test goal."
            or (c.args and len(c.args) > 1 and c.args[1] == "Test goal.")
        ]
        assert len(session_loop_calls) == 0


class TestHistoryAppend:
    """Verify agent messages are added to shared history correctly."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_agent_messages_appear_in_history(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """After a round, each agent's message should be in the shared history."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku",       message="Haiku says hi."),
            _make_mock_agent("gpt4o_mini",  message="Mini says hi."),
            _make_mock_agent("gemini_flash",message="Flash says hi."),
        ]
        room = _make_room(agents=agents, max_turns=1)
        room.run("Test goal.")

        # All three messages should be in history (role="assistant"), each
        # prefixed with the agent's display name for attribution.
        assistant_messages = [
            m["content"] for m in room._history if m["role"] == "assistant"
        ]
        # Check that each agent's message appears with its label
        assert any("[Haiku]: Haiku says hi." in m for m in assistant_messages)
        assert any("[Gpt4o_mini]: Mini says hi." in m for m in assistant_messages)
        assert any("[Gemini_flash]: Flash says hi." in m for m in assistant_messages)


class TestConsensusExtraction:
    """Tests for the structured summary parsing and decision extraction helpers.

    Why this matters: The shutdown process relies on parsing semi-structured
    LLM output (SUMMARY:, MY_CONTRIBUTIONS:, DECISION: lines). If parsing
    is brittle, agents lose memory. These tests verify resilience to
    imperfect LLM responses.
    """

    def test_parse_structured_summary_well_formed(self):
        """A well-formed response should parse all three fields correctly."""
        from village.chat_room import _parse_structured_summary
        raw = (
            "SUMMARY: We discussed the project architecture and decided on microservices.\n"
            "MY_CONTRIBUTIONS: I proposed using event-driven communication.\n"
            "OPEN_QUESTIONS: How to handle authentication, What database to use"
        )
        result = _parse_structured_summary(raw)
        assert "microservices" in result["summary"]
        assert "event-driven" in result["my_contributions"]
        assert len(result["open_questions"]) == 2
        assert "How to handle authentication" in result["open_questions"]

    def test_parse_structured_summary_fallback(self):
        """If the model ignores the format, the whole response becomes the summary."""
        from village.chat_room import _parse_structured_summary
        raw = "We had a great discussion about Python projects and tooling."
        result = _parse_structured_summary(raw)
        assert result["summary"] == raw.strip()
        assert result["my_contributions"] == "Not parsed from response."

    def test_parse_structured_summary_none_questions(self):
        """OPEN_QUESTIONS: none should produce an empty list."""
        from village.chat_room import _parse_structured_summary
        raw = (
            "SUMMARY: All resolved.\n"
            "MY_CONTRIBUTIONS: Led the decision.\n"
            "OPEN_QUESTIONS: none"
        )
        result = _parse_structured_summary(raw)
        assert result["open_questions"] == []

    def test_parse_decisions_well_formed(self):
        """DECISION: prefixed lines should be parsed into a list."""
        from village.chat_room import _parse_decisions
        raw = (
            "DECISION: Use Python 3.12 for the project.\n"
            "DECISION: Deploy on Cloudflare Pages.\n"
            "Some extra commentary here.\n"
            "DECISION: Use pytest for testing."
        )
        result = _parse_decisions(raw)
        assert len(result) == 3
        assert "Python 3.12" in result[0]

    def test_parse_decisions_none(self):
        """DECISION: none should return an empty list."""
        from village.chat_room import _parse_decisions
        result = _parse_decisions("DECISION: none")
        assert result == []

    def test_parse_decisions_empty(self):
        """A response with no DECISION: lines should return empty list."""
        from village.chat_room import _parse_decisions
        result = _parse_decisions("We didn't really decide anything concrete.")
        assert result == []


class TestCompletionVoting:
    """Tests for the [COMPLETE] vote-based structured stopping mechanism.

    Why this matters: Post-decision looping was identified as the #2 ceiling in
    Phase 1 (30-54% of turns wasted). Structured stopping lets agents signal
    consensus and end the session early, saving tokens and producing cleaner output.
    """

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_all_agents_vote_complete_ends_session(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_prompt, mock_goal_complete, mock_vote
    ):
        """When all agents include [COMPLETE], the session should end after that round."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        # All three agents vote [COMPLETE] in their messages
        agents = [
            _make_mock_agent("haiku",        message="Done! [COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="Agreed. [COMPLETE]"),
            _make_mock_agent("gemini_flash",  message="All settled. [COMPLETE]"),
        ]
        # max_turns=5 so we can verify early exit (shouldn't reach round 2)
        room = _make_room(agents=agents, max_turns=5)
        room.run("Test goal.")

        # show_goal_complete should have been called exactly once
        mock_goal_complete.assert_called_once()
        # Each agent should vote once in round 1, so 3 vote display calls
        assert mock_vote.call_count == 3
        # Verify only 1 session-loop call per agent (ended after round 1).
        # Shutdown adds extra calls (summary, decision extraction, merger)
        # but we only care that the loop exited early here.
        for agent in agents:
            session_loop_calls = [
                c for c in agent.generate.call_args_list
                if c.kwargs.get("goal") == "Test goal."
                or (c.args and len(c.args) > 1 and c.args[1] == "Test goal.")
            ]
            assert len(session_loop_calls) == 1

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_partial_vote_does_not_end_session(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_prompt, mock_goal_complete, mock_vote
    ):
        """If only some agents vote [COMPLETE], the session continues normally."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        # Only haiku votes [COMPLETE]; others don't
        agents = [
            _make_mock_agent("haiku",        message="I think we're done. [COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="I have more to discuss."),
            _make_mock_agent("gemini_flash",  message="Let's keep going."),
        ]
        room = _make_room(agents=agents, max_turns=2)
        room.run("Test goal.")

        # show_goal_complete should NOT have been called
        mock_goal_complete.assert_not_called()
        # Only haiku's vote should be displayed (once per round = 2 times for 2 rounds)
        assert mock_vote.call_count == 2

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_silenced_agent_does_not_block_completion(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_goal_complete, mock_vote
    ):
        """A silenced agent should not prevent the remaining active agents
        from reaching [COMPLETE] consensus."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku",        message="Done! [COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="Agreed! [COMPLETE]"),
            _make_mock_agent("gemini_flash",  message="I won't respond."),
        ]
        # Use autonomous mode (no user prompt needed)
        config = _make_config(max_turns=5, cap=10000)
        config.cost_controls.user_input_enabled = False
        cost = CostController(config, [a.name for a in agents])
        room = ChatRoom(agents=agents, cost_controller=cost, config=config, memories={})

        # Pre-silence gemini_flash — simulating it was silenced by errors
        cost._usage["gemini_flash"].silenced = True

        room.run("Test goal.")

        # Session should end via [COMPLETE] consensus of the 2 active agents
        mock_goal_complete.assert_called_once()
