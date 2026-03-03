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

        # Each agent should have been called exactly once in a 1-round session
        for agent in agents:
            assert agent.generate.call_count == 2  # 1 session turn + 1 memory summary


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

        # haiku should not have had generate() called during the session loop
        # (it IS called for the memory summary at shutdown — we check call_count <= 1)
        session_calls = [
            c for c in agents[0].generate.call_args_list
            if "Summarize" not in str(c)
        ]
        assert len(session_calls) == 0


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
