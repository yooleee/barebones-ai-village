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
    _parse_complete_vote,
    _collapse_consecutive_roles,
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
# Tests for _parse_complete_vote
# ---------------------------------------------------------------------------

class TestParseCompleteVote:
    """Tests for the [COMPLETE] vote detection helper.

    Why this matters: Structured stopping depends on accurately detecting
    [COMPLETE] tags without false positives on similar words like "completed".
    """

    def test_detects_complete_tag_at_end(self):
        """Standard usage: [COMPLETE] at the end of a message."""
        assert _parse_complete_vote("Great work everyone! [COMPLETE]") is True

    def test_detects_complete_tag_mid_message(self):
        """[COMPLETE] can appear anywhere in the message, not just at the end."""
        assert _parse_complete_vote("I think we're done [COMPLETE] for now.") is True

    def test_case_insensitive(self):
        """The tag should be detected regardless of casing."""
        assert _parse_complete_vote("[complete]") is True
        assert _parse_complete_vote("[Complete]") is True
        assert _parse_complete_vote("[COMPLETE]") is True

    def test_no_false_positive_on_completed(self):
        """The word 'completed' without brackets should NOT trigger a vote."""
        assert _parse_complete_vote("The task is completed.") is False

    def test_no_false_positive_on_incomplete(self):
        """Words containing 'complete' as a substring should NOT match."""
        assert _parse_complete_vote("This is incomplete.") is False

    def test_no_match_without_brackets(self):
        """The word COMPLETE without square brackets should not match."""
        assert _parse_complete_vote("COMPLETE") is False

    def test_empty_message(self):
        """Empty string should return False without errors."""
        assert _parse_complete_vote("") is False


# ---------------------------------------------------------------------------
# Tests for _collapse_consecutive_roles
# ---------------------------------------------------------------------------

class TestCollapseConsecutiveRoles:
    """Tests for the Gemini role-alternation fix.

    Why this matters: Gemini's API rejects conversations where the same role
    appears in consecutive turns. Our group chat naturally produces 3 consecutive
    'assistant' messages per round (one per agent). This helper merges them
    so Gemini sees a single 'assistant' turn containing all three contributions.
    """

    def test_no_change_when_roles_already_alternate(self):
        """If roles already alternate, the output should match the input exactly."""
        history = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
            {"role": "user", "content": "How are you?"},
        ]
        result = _collapse_consecutive_roles(history)
        assert result == history

    def test_merges_consecutive_assistant_messages(self):
        """Three consecutive assistant messages (our per-round pattern) should
        merge into one, joined by double newlines to preserve readability."""
        history = [
            {"role": "user", "content": "Goal: write a poem"},
            {"role": "assistant", "content": "Haiku's contribution"},
            {"role": "assistant", "content": "Mini's contribution"},
            {"role": "assistant", "content": "Flash's contribution"},
        ]
        result = _collapse_consecutive_roles(history)
        assert len(result) == 2  # user + one merged assistant
        assert result[0]["role"] == "user"
        assert result[1]["role"] == "assistant"
        # All three contributions should be present in the merged message
        assert "Haiku's contribution" in result[1]["content"]
        assert "Mini's contribution" in result[1]["content"]
        assert "Flash's contribution" in result[1]["content"]

    def test_multi_round_pattern(self):
        """Simulates 2 full rounds: each should collapse to user/assistant pairs."""
        history = [
            {"role": "user", "content": "Start"},
            {"role": "assistant", "content": "Agent A round 1"},
            {"role": "assistant", "content": "Agent B round 1"},
            {"role": "assistant", "content": "Agent C round 1"},
            {"role": "user", "content": "Observing"},
            {"role": "assistant", "content": "Agent A round 2"},
            {"role": "assistant", "content": "Agent B round 2"},
        ]
        result = _collapse_consecutive_roles(history)
        # Expected: user, merged-assistant, user, merged-assistant
        assert len(result) == 4
        assert [m["role"] for m in result] == ["user", "assistant", "user", "assistant"]

    def test_does_not_mutate_original_history(self):
        """The shared history list must not be modified — other agents depend on it."""
        history = [
            {"role": "assistant", "content": "First"},
            {"role": "assistant", "content": "Second"},
        ]
        original_len = len(history)
        original_content = history[0]["content"]
        _collapse_consecutive_roles(history)
        # Original list should be untouched
        assert len(history) == original_len
        assert history[0]["content"] == original_content

    def test_empty_history(self):
        """Empty input should return empty output without errors."""
        assert _collapse_consecutive_roles([]) == []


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
            thinking_enabled=True,
        )
        assert "You are concise." in prompt
        assert "Discuss Python projects." in prompt
        assert "[THINKING]" in prompt  # format instruction references the marker

    def test_no_prior_sessions_placeholder_when_memory_is_none(self):
        """None memory should produce the 'No prior sessions.' placeholder."""
        prompt = _build_system_prompt(
            persona="Test persona.",
            goal="Test goal.",
            thinking_enabled=False,
        )
        assert "No prior sessions." in prompt

    def test_thinking_disabled_omits_format_markers(self):
        """With thinking disabled, the [THINKING]/[MESSAGE] markers should not appear."""
        prompt = _build_system_prompt(
            persona="P", goal="G", thinking_enabled=False
        )
        assert "[THINKING]" not in prompt
        assert "[MESSAGE]" not in prompt

    def test_includes_completion_instruction(self):
        """The system prompt should include the [COMPLETE] voting instruction."""
        prompt = _build_system_prompt(
            persona="P", goal="G", thinking_enabled=False
        )
        assert "[COMPLETE]" in prompt
        assert "session to end early" in prompt


class TestRenderStructuredMemory:
    """Tests for _render_structured_memory() — the memory prompt renderer.

    Why this matters: The structured memory renderer transforms JSON data
    into prompt text. Getting the format wrong means agents either don't
    see their history or misinterpret it.
    """

    def test_no_memory_returns_no_prior_sessions(self):
        """Both None → 'No prior sessions.' placeholder."""
        from village.agent import _render_structured_memory
        result = _render_structured_memory(None, None)
        assert result == "No prior sessions."

    def test_shared_decisions_rendered(self):
        """Shared decisions should appear with 'do not re-debate' framing."""
        from village.agent import _render_structured_memory
        shared = {
            "session_count": 1,
            "decisions": [
                {"session": 1, "goal": "Name the project", "items": ["Name: Alpha."]}
            ],
        }
        result = _render_structured_memory(None, shared)
        assert "SHARED PROJECT MEMORY" in result
        assert "do not re-debate" in result
        assert "Name: Alpha." in result

    def test_personal_reflections_rendered(self):
        """Personal memory should include summary, contributions, and open questions."""
        from village.agent import _render_structured_memory
        personal = {
            "session_count": 1,
            "reflections": [
                {
                    "session": 1, "goal": "Design API",
                    "summary": "We designed the REST API.",
                    "my_contributions": "I proposed endpoint naming.",
                    "open_questions": ["Auth strategy?"],
                }
            ],
        }
        result = _render_structured_memory(personal, None)
        assert "YOUR PERSONAL MEMORY" in result
        assert "We designed the REST API." in result
        assert "I proposed endpoint naming." in result
        assert "Auth strategy?" in result

    def test_window_limits_entries(self):
        """Only the most recent `window` entries should be rendered."""
        from village.agent import _render_structured_memory
        personal = {
            "session_count": 5,
            "reflections": [
                {"session": i, "goal": f"Goal {i}", "summary": f"Summary {i}",
                 "my_contributions": "C", "open_questions": []}
                for i in range(1, 6)
            ],
        }
        result = _render_structured_memory(personal, None, window=2)
        # Only sessions 4 and 5 should appear
        assert "Summary 4" in result
        assert "Summary 5" in result
        assert "Summary 1" not in result
        assert "Summary 3" not in result

    def test_both_personal_and_shared(self):
        """When both exist, both sections should appear in the rendered output."""
        from village.agent import _render_structured_memory
        personal = {
            "session_count": 1,
            "reflections": [{"session": 1, "goal": "G", "summary": "S",
                             "my_contributions": "C", "open_questions": []}],
        }
        shared = {
            "session_count": 1,
            "decisions": [{"session": 1, "goal": "G", "items": ["D1"]}],
        }
        result = _render_structured_memory(personal, shared)
        assert "SHARED PROJECT MEMORY" in result
        assert "YOUR PERSONAL MEMORY" in result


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
        result = agent.generate(history=[], goal="Test goal.")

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
        agent.generate(history=history, goal="goal")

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
        result = agent.generate(history=[], goal="Test goal.")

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
        agent.generate(history=history, goal="goal")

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


# ---------------------------------------------------------------------------
# Tests for ClaudeAgent tool-use loop
# ---------------------------------------------------------------------------

class TestClaudeAgentToolUse:
    """Tests for ClaudeAgent's single-step tool-use loop.

    Why this matters: The tool-use loop is the most complex part of each
    provider's generate() method. It must correctly detect tool calls,
    execute the tool, and make a follow-up API call with the tool result.
    """

    @patch("village.agent.anthropic.Anthropic")
    def test_tool_call_triggers_followup(self, mock_anthropic_cls):
        """When the model returns stop_reason='tool_use', a second API call
        should be made with the tool result."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client

        # First response: model wants to call web_search
        tool_use_block = MagicMock()
        tool_use_block.type = "tool_use"
        tool_use_block.id = "tool-123"
        tool_use_block.name = "web_search"
        tool_use_block.input = {"query": "python frameworks 2026"}

        first_response = MagicMock()
        first_response.stop_reason = "tool_use"
        first_response.content = [tool_use_block]
        first_response.usage.input_tokens = 50
        first_response.usage.output_tokens = 20

        # Second response: model gives final answer
        text_block = MagicMock()
        text_block.text = "[MESSAGE] Based on my research, FastAPI is popular."
        second_response = MagicMock()
        second_response.stop_reason = "end_turn"
        second_response.content = [text_block]
        second_response.usage.input_tokens = 80
        second_response.usage.output_tokens = 30

        mock_client.messages.create.side_effect = [first_response, second_response]

        agent = ClaudeAgent(_make_agent_config("haiku"), thinking_enabled=False, web_search_enabled=True)

        with patch("village.tools._execute_tool", return_value="[1] FastAPI guide\n    Popular framework.") as mock_exec, \
             patch("village.display.show_tool_use"):
            result = agent.generate(history=[], goal="Discuss frameworks.")

        # Verify two API calls were made
        assert mock_client.messages.create.call_count == 2
        # Verify tool was executed with correct args
        mock_exec.assert_called_once_with("web_search", {"query": "python frameworks 2026"})
        # Verify tokens are accumulated from both calls
        assert result.input_tokens == 130   # 50 + 80
        assert result.output_tokens == 50   # 20 + 30
        assert "FastAPI" in result.message

    @patch("village.agent.anthropic.Anthropic")
    def test_no_tool_call_skips_followup(self, mock_anthropic_cls):
        """When the model doesn't use tools, no second API call should happen."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client

        text_block = MagicMock()
        text_block.text = "I don't need to search."
        response = MagicMock()
        response.stop_reason = "end_turn"
        response.content = [text_block]
        response.usage.input_tokens = 40
        response.usage.output_tokens = 15

        mock_client.messages.create.return_value = response

        agent = ClaudeAgent(_make_agent_config("haiku"), thinking_enabled=False, web_search_enabled=True)
        result = agent.generate(history=[], goal="Test.")

        assert mock_client.messages.create.call_count == 1
        assert result.message == "I don't need to search."


# ---------------------------------------------------------------------------
# Tests for OpenAIAgent tool-use loop
# ---------------------------------------------------------------------------

class TestOpenAIAgentToolUse:
    """Tests for OpenAIAgent's single-step tool-use loop."""

    @patch("village.agent.openai.OpenAI")
    def test_tool_call_triggers_followup(self, mock_openai_cls):
        """When finish_reason='tool_calls', a second API call should happen."""
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client

        # First response: model wants to call web_search
        tool_call = MagicMock()
        tool_call.id = "call-abc"
        tool_call.function.name = "web_search"
        tool_call.function.arguments = '{"query": "latest AI news"}'

        first_choice = MagicMock()
        first_choice.finish_reason = "tool_calls"
        first_choice.message.tool_calls = [tool_call]
        first_choice.message.content = None

        first_response = MagicMock()
        first_response.choices = [first_choice]
        first_response.usage.prompt_tokens = 60
        first_response.usage.completion_tokens = 10

        # Second response: model gives final answer
        second_choice = MagicMock()
        second_choice.finish_reason = "stop"
        second_choice.message.content = "[MESSAGE] Here are the latest developments."
        second_choice.message.tool_calls = None

        second_response = MagicMock()
        second_response.choices = [second_choice]
        second_response.usage.prompt_tokens = 90
        second_response.usage.completion_tokens = 25

        mock_client.chat.completions.create.side_effect = [first_response, second_response]

        agent = OpenAIAgent(_make_agent_config("gpt4o_mini"), thinking_enabled=False, web_search_enabled=True)

        with patch("village.tools._execute_tool", return_value="AI news results") as mock_exec, \
             patch("village.display.show_tool_use"):
            result = agent.generate(history=[], goal="Discuss AI.")

        assert mock_client.chat.completions.create.call_count == 2
        mock_exec.assert_called_once_with("web_search", {"query": "latest AI news"})
        assert result.input_tokens == 150   # 60 + 90
        assert result.output_tokens == 35   # 10 + 25

    @patch("village.agent.openai.OpenAI")
    def test_no_tool_call_skips_followup(self, mock_openai_cls):
        """When the model doesn't use tools, only one API call should occur."""
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client

        choice = MagicMock()
        choice.finish_reason = "stop"
        choice.message.content = "No search needed."
        choice.message.tool_calls = None

        response = MagicMock()
        response.choices = [choice]
        response.usage.prompt_tokens = 40
        response.usage.completion_tokens = 12

        mock_client.chat.completions.create.return_value = response

        agent = OpenAIAgent(_make_agent_config("gpt4o_mini"), thinking_enabled=False, web_search_enabled=True)
        result = agent.generate(history=[], goal="Test.")

        assert mock_client.chat.completions.create.call_count == 1
        assert result.message == "No search needed."


# ---------------------------------------------------------------------------
# Tests for GeminiAgent tool-use loop
# ---------------------------------------------------------------------------

class TestGeminiAgentToolUse:
    """Tests for GeminiAgent's single-step tool-use loop."""

    @patch.dict("os.environ", {"GOOGLE_API_KEY": "fake-key"})
    @patch("village.agent.genai.Client")
    def test_tool_call_triggers_followup(self, mock_genai_cls):
        """When Gemini returns a function_call part, a second API call should happen."""
        mock_client = MagicMock()
        mock_genai_cls.return_value = mock_client

        # First response: model wants to call web_search
        function_call_part = MagicMock()
        function_call_part.function_call.name = "web_search"
        function_call_part.function_call.args = {"query": "gemini research"}
        # Make hasattr checks work correctly
        function_call_part.text = None

        first_response = MagicMock()
        first_response.candidates = [MagicMock()]
        first_response.candidates[0].content.parts = [function_call_part]
        first_response.text = None  # no text when function_call
        first_response.usage_metadata.prompt_token_count = 55
        first_response.usage_metadata.candidates_token_count = 15

        # Second response: model gives final answer
        second_response = MagicMock()
        second_response.text = "[MESSAGE] Research shows interesting results."
        second_response.usage_metadata.prompt_token_count = 85
        second_response.usage_metadata.candidates_token_count = 20

        mock_client.models.generate_content.side_effect = [first_response, second_response]

        agent = GeminiAgent(_make_agent_config("gemini_flash"), thinking_enabled=False, web_search_enabled=True)

        with patch("village.tools._execute_tool", return_value="Search results") as mock_exec, \
             patch("village.display.show_tool_use"):
            result = agent.generate(history=[], goal="Research topic.")

        assert mock_client.models.generate_content.call_count == 2
        mock_exec.assert_called_once_with("web_search", {"query": "gemini research"})
        # Tokens accumulated across both calls
        assert result.input_tokens == 140   # 55 + 85
        assert result.output_tokens == 35   # 15 + 20

    @patch.dict("os.environ", {"GOOGLE_API_KEY": "fake-key"})
    @patch("village.agent.genai.Client")
    def test_no_tool_call_skips_followup(self, mock_genai_cls):
        """When the model doesn't use tools, only one API call should occur."""
        mock_client = MagicMock()
        mock_genai_cls.return_value = mock_client

        response = MagicMock()
        response.text = "No search needed."
        response.candidates = [MagicMock()]
        # Parts with no function_call — use spec=object to prevent auto-creating attributes
        text_part = MagicMock(spec=[])
        response.candidates[0].content.parts = [text_part]
        response.usage_metadata.prompt_token_count = 40
        response.usage_metadata.candidates_token_count = 10

        mock_client.models.generate_content.return_value = response

        agent = GeminiAgent(_make_agent_config("gemini_flash"), thinking_enabled=False, web_search_enabled=True)
        result = agent.generate(history=[], goal="Test.")

        assert mock_client.models.generate_content.call_count == 1
        assert result.message == "No search needed."
