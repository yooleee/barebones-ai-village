# =============================================================================
# tests/test_agent.py
# -----------------------------------------------------------------------------
# Tests for village/agent.py — primarily the parsing helpers and the adapter
# contract. Provider API calls are mocked so no real API keys are needed.
# =============================================================================

import pytest
from unittest.mock import MagicMock, patch

from village.agent import (
    AgentResponse,
    _parse_thinking_and_message,
    _build_system_prompt,
    ClaudeAgent,
    OpenAIAgent,
    GeminiAgent,
)
from village.config import AgentConfig


# ---------------------------------------------------------------------------
# Shared test fixture: a minimal AgentConfig for any provider
# ---------------------------------------------------------------------------

def _make_agent_config(name: str = "haiku") -> AgentConfig:
    """
    Build a minimal AgentConfig for testing.

    Why: Tests shouldn't depend on a real config.yaml. A hardcoded fixture
    lets tests run in any environment without file dependencies.
    """
    return AgentConfig(
        name=name,
        model=f"test-model-{name}",
        display_name=name.capitalize(),
        color="cyan",
        persona="You are a test agent.",
    )


# ---------------------------------------------------------------------------
# Tests for _parse_thinking_and_message
# ---------------------------------------------------------------------------

class TestParseThinkingAndMessage:
    """Tests for the shared format-parsing utility."""

    def test_parses_well_formed_response(self):
        """Standard [THINKING] + [MESSAGE] format should parse both sections correctly."""
        raw = "[THINKING] I should be concise. [MESSAGE] Here is my answer."
        thinking, message = _parse_thinking_and_message(raw)
        assert thinking == "I should be concise."
        assert message == "Here is my answer."

    def test_handles_multiline_thinking(self):
        """Thinking block spanning multiple lines should be captured fully."""
        raw = "[THINKING]\nLine one.\nLine two.\n[MESSAGE]\nThe message."
        thinking, message = _parse_thinking_and_message(raw)
        assert "Line one." in thinking
        assert "Line two." in thinking
        assert message == "The message."

    def test_fallback_when_format_missing(self):
        """If the model ignores the format instruction, return None thinking + full text."""
        raw = "This is just a plain response without markers."
        thinking, message = _parse_thinking_and_message(raw)
        assert thinking is None
        assert message == raw.strip()

    def test_strips_whitespace(self):
        """Parsed sections should have leading/trailing whitespace stripped."""
        raw = "[THINKING]   lots of space   [MESSAGE]   also space   "
        thinking, message = _parse_thinking_and_message(raw)
        assert thinking == "lots of space"
        assert message == "also space"


# ---------------------------------------------------------------------------
# Tests for _build_system_prompt
# ---------------------------------------------------------------------------

class TestBuildSystemPrompt:
    """Tests for system prompt assembly."""

    def test_includes_all_sections(self):
        """All four sections (PERSONA, GOAL, MEMORY, FORMAT) should appear."""
        prompt = _build_system_prompt(
            persona="You are concise.",
            goal="Discuss Python projects.",
            memory="Prior: we talked about web scraping.",
            thinking_enabled=True,
        )
        assert "You are concise." in prompt
        assert "Discuss Python projects." in prompt
        assert "Prior: we talked about web scraping." in prompt
        assert "[THINKING]" in prompt  # format instruction references the marker

    def test_no_prior_sessions_placeholder_when_memory_is_none(self):
        """None memory should produce the 'No prior sessions.' placeholder."""
        prompt = _build_system_prompt(
            persona="Test persona.",
            goal="Test goal.",
            memory=None,
            thinking_enabled=False,
        )
        assert "No prior sessions." in prompt

    def test_thinking_disabled_omits_format_markers(self):
        """With thinking disabled, the [THINKING]/[MESSAGE] markers should not appear."""
        prompt = _build_system_prompt(
            persona="P", goal="G", memory=None, thinking_enabled=False
        )
        assert "[THINKING]" not in prompt
        assert "[MESSAGE]" not in prompt


# ---------------------------------------------------------------------------
# Tests for ClaudeAgent (Anthropic SDK mocked)
# ---------------------------------------------------------------------------

class TestClaudeAgent:
    """Tests for ClaudeAgent.generate() with the Anthropic SDK mocked out."""

    def _make_mock_anthropic_response(self, text: str, input_tokens: int, output_tokens: int):
        """
        Build a fake Anthropic API response object with the fields ClaudeAgent reads.

        Why: The real SDK returns a complex Messages object; we only need the
        fields our code actually accesses, so a MagicMock with those attributes
        set is sufficient and much simpler to construct.
        """
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=text)]
        mock_response.usage.input_tokens = input_tokens
        mock_response.usage.output_tokens = output_tokens
        return mock_response

    @patch("village.agent.anthropic.Anthropic")
    def test_generate_returns_agent_response(self, mock_anthropic_cls):
        """ClaudeAgent.generate() should return a well-formed AgentResponse."""
        # Set up the mock so client.messages.create() returns our scripted response
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.return_value = self._make_mock_anthropic_response(
            text="[THINKING] Thinking. [MESSAGE] Hello group.",
            input_tokens=50,
            output_tokens=30,
        )

        agent = ClaudeAgent(_make_agent_config("haiku"), thinking_enabled=True)
        result = agent.generate(history=[], goal="Test goal.", memory=None)

        assert isinstance(result, AgentResponse)
        assert result.thinking == "Thinking."
        assert result.message == "Hello group."
        assert result.input_tokens == 50
        assert result.output_tokens == 30
        assert result.total_tokens == 80

    @patch("village.agent.anthropic.Anthropic")
    def test_generate_passes_history_to_api(self, mock_anthropic_cls):
        """The shared history list should be forwarded to the Anthropic API unchanged."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.return_value = self._make_mock_anthropic_response(
            "[MESSAGE] response", 10, 5
        )

        agent = ClaudeAgent(_make_agent_config(), thinking_enabled=False)
        history = [{"role": "user", "content": "Hello"}]
        agent.generate(history=history, goal="goal", memory=None)

        # Verify the API was called with our history (not some transformed version)
        call_kwargs = mock_client.messages.create.call_args.kwargs
        assert call_kwargs["messages"] == history


# ---------------------------------------------------------------------------
# Tests for OpenAIAgent (mocked)
# ---------------------------------------------------------------------------

class TestOpenAIAgent:
    """Tests for OpenAIAgent.generate() with the OpenAI SDK mocked out."""

    def _make_mock_openai_response(self, text: str, prompt_tokens: int, completion_tokens: int):
        """Build a fake OpenAI ChatCompletion response object."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = text
        mock_response.usage.prompt_tokens = prompt_tokens
        mock_response.usage.completion_tokens = completion_tokens
        return mock_response

    @patch("village.agent.openai.OpenAI")
    def test_generate_returns_agent_response(self, mock_openai_cls):
        """OpenAIAgent.generate() should return a well-formed AgentResponse."""
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = self._make_mock_openai_response(
            text="[THINKING] My reasoning. [MESSAGE] My message.",
            prompt_tokens=60,
            completion_tokens=40,
        )

        agent = OpenAIAgent(_make_agent_config("gpt4o_mini"), thinking_enabled=True)
        result = agent.generate(history=[], goal="Test goal.", memory=None)

        assert result.thinking == "My reasoning."
        assert result.message == "My message."
        assert result.input_tokens == 60
        assert result.output_tokens == 40

    @patch("village.agent.openai.OpenAI")
    def test_system_message_prepended_to_history(self, mock_openai_cls):
        """OpenAI API call should receive system message as first element in messages list."""
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value = self._make_mock_openai_response(
            "[MESSAGE] ok", 10, 5
        )

        agent = OpenAIAgent(_make_agent_config(), thinking_enabled=False)
        history = [{"role": "user", "content": "Hello"}]
        agent.generate(history=history, goal="goal", memory=None)

        call_kwargs = mock_client.chat.completions.create.call_args.kwargs
        messages_sent = call_kwargs["messages"]
        # System message should be first; user history should follow
        assert messages_sent[0]["role"] == "system"
        assert messages_sent[1] == {"role": "user", "content": "Hello"}


# ---------------------------------------------------------------------------
# Tests for AgentResponse.total_tokens property
# ---------------------------------------------------------------------------

class TestAgentResponseTotalTokens:
    """Tests for the AgentResponse.total_tokens convenience property."""

    def test_total_tokens_sums_input_and_output(self):
        """total_tokens should equal input_tokens + output_tokens."""
        r = AgentResponse(
            thinking=None,
            message="hi",
            input_tokens=100,
            output_tokens=50,
            model="test-model",
        )
        assert r.total_tokens == 150
