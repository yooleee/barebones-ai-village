# =============================================================================
# tests/test_agent.py
# -----------------------------------------------------------------------------
# Tests for village/agent.py — primarily the parsing helpers and the adapter
# contract. Provider API calls are mocked so no real API keys are needed.
# =============================================================================

import pytest
from unittest.mock import MagicMock, call, patch

import village.agent as agent_module
from experiment.recorder import RecorderWriteError
from experiment.schema import EventType, ModelOperationPurpose
from village.agent import (
    Agent,
    AgentResponse,
    ResponseFormat,
    _parse_model_text,
    _parse_thinking_and_message,
    _parse_complete_vote,
    _parse_candidate_control,
    _parse_reuse_artifact_control,
    CandidateControlAction,
    _collapse_consecutive_roles,
    _build_system_prompt,
    _gemini_usage_counts,
    ClaudeAgent,
    OpenAIAgent,
    GeminiAgent,
    ToolBudgetExceededError,
)
from village.config import AgentConfig, Config, CostControls, Pricing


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

    @pytest.mark.parametrize(
        ("raw", "thinking", "message"),
        [
            (
                "[Thinking]: private note\n[MESSAGE]: public answer",
                "private note",
                "public answer",
            ),
            (
                "[THINKING] private note [/THINKING]\n[MESSAGE] public answer [/MESSAGE]",
                "private note",
                "public answer",
            ),
            (
                "[THINKING] private note [/MESSAGE] public answer [COMPLETE]",
                "private note",
                "public answer [COMPLETE]",
            ),
        ],
    )
    def test_recovers_historical_marker_variants(self, raw, thinking, message):
        """Known provider variants should not leak envelope markers into content."""
        parsed = _parse_model_text(raw, thinking_expected=True)
        assert parsed.thinking == thinking
        assert parsed.message == message
        assert parsed.response_format is ResponseFormat.RECOVERED
        assert parsed.raw_response == raw

    def test_preserves_ambiguous_malformed_response(self):
        """An uncertain split remains intact and observable instead of losing text."""
        raw = "[Flash]: [THINKING] private note\n[Flash]: public answer"
        parsed = _parse_model_text(raw, thinking_expected=True)
        assert parsed.thinking is None
        assert parsed.message == raw
        assert parsed.response_format is ResponseFormat.MALFORMED
        assert parsed.raw_response == raw

    def test_classifies_message_only_when_thinking_is_disabled(self):
        """The documented no-thinking envelope is valid rather than malformed."""
        parsed = _parse_model_text("[MESSAGE] concise answer", thinking_expected=False)
        assert parsed.thinking is None
        assert parsed.message == "concise answer"
        assert parsed.response_format is ResponseFormat.MESSAGE_ONLY
        assert parsed.raw_response is None

    def test_plain_text_is_malformed_only_when_sections_were_requested(self):
        """Plain output is valid without thinking and observable when sections were required."""
        raw = "A plain answer."
        assert _parse_model_text(
            raw, thinking_expected=False
        ).response_format is ResponseFormat.PLAIN
        assert _parse_model_text(
            raw, thinking_expected=True
        ).response_format is ResponseFormat.MALFORMED


# ---------------------------------------------------------------------------
# Tests for _parse_complete_vote
# ---------------------------------------------------------------------------

class TestParseCompleteVote:
    """Tests for the [COMPLETE] vote detection helper.

    Why this matters: Structured stopping depends on accurately detecting
    [COMPLETE] tags without false positives on similar words like "completed".
    """

    def test_detects_complete_tag_at_end(self):
        """A standalone final-line tag should count as an explicit vote."""
        assert _parse_complete_vote("Great work everyone!\n[COMPLETE]") is True

    def test_rejects_inline_complete_tag(self):
        """An inline tag may be quoted or conditional, so it is not a vote."""
        assert _parse_complete_vote("I think we're done [COMPLETE] for now.") is False

    def test_accepts_terminal_vote_after_finished_sentence(self):
        # Pair 2 expressed completion inline, which must not force more rounds.
        assert _parse_complete_vote("The plan is complete and ready for launch. [COMPLETE]")

    @pytest.mark.parametrize("message", [
        '"The plan is complete. [COMPLETE]"',
        "> The plan is complete. [COMPLETE]",
        "```text\nThe plan is complete. [COMPLETE]",
        "If everyone agrees, we are finished. [COMPLETE]",
        "We could finish now. [COMPLETE]",
        "Someone said [COMPLETE]",
        "The plan is complete. [COMPLETE] More to do.",
    ])
    def test_rejects_quoted_conditional_or_nonterminal_votes(self, message):
        # A mention or hypothetical completion is not the speaker's terminal vote.
        assert not _parse_complete_vote(message)

    def test_case_insensitive(self):
        """A standalone tag should be detected regardless of casing."""
        assert _parse_complete_vote("[complete]") is True
        assert _parse_complete_vote("[Complete]") is True
        assert _parse_complete_vote("[COMPLETE]") is True

    def test_accepts_bold_standalone_final_line(self):
        """Markdown emphasis should not invalidate an otherwise explicit vote."""
        assert _parse_complete_vote("Everything is settled.\n**[COMPLETE]**") is True

    def test_rejects_referenced_marker_from_live_session(self):
        """Reporting other agents' markers must not become this agent's vote."""
        message = "All three agents have marked [COMPLETE]. There is nothing left."
        assert _parse_complete_vote(message) is False

    def test_rejects_conditional_marker(self):
        """A condition after the marker means the agent has not voted unambiguously."""
        assert _parse_complete_vote("[COMPLETE] if the group agrees") is False

    def test_rejects_standalone_marker_followed_by_prose(self):
        """Only the final nonempty line can carry the machine-readable vote."""
        assert _parse_complete_vote("[COMPLETE]\nWaiting for feedback.") is False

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


class TestParseCandidateControl:
    """Verify that artifact-bound controls are exact and attribution-safe."""

    candidate_id = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
    artifact_hash = "a" * 64

    def test_parses_exact_standalone_final_line(self):
        """A final control with immutable identity should be accepted."""
        parsed = _parse_candidate_control(
            f"[APPROVE candidate={self.candidate_id} sha256={self.artifact_hash}]"
        )
        assert parsed is not None
        assert parsed.action is CandidateControlAction.APPROVE
        assert parsed.artifact_id == self.candidate_id
        assert parsed.sha256 == self.artifact_hash

    @pytest.mark.parametrize(
        "message",
        [
            "> [APPROVE candidate={candidate} sha256={digest}]",
            "[APPROVE candidate={candidate} sha256={digest}] if tests pass",
            "```text\n[APPROVE candidate={candidate} sha256={digest}]",
            "I would use [APPROVE candidate={candidate} sha256={digest}]",
            "Example control:\n[APPROVE candidate={candidate} sha256={digest}]",
        ],
    )
    def test_rejects_quoted_conditional_simulated_and_prose_controls(self, message):
        """Discussion or simulation of a control must not mutate approval state."""
        rendered = message.format(
            candidate=self.candidate_id, digest=self.artifact_hash
        )
        assert _parse_candidate_control(rendered) is None


class TestParseReuseArtifactControl:
    """Verify that source-bound reuse requests are exact and attribution-safe."""

    reference = "prior-primary-deliverable"
    artifact_id = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
    artifact_hash = "a" * 64

    def test_parses_exact_whole_message_request(self):
        """A complete logical and immutable source identity should be accepted."""
        parsed = _parse_reuse_artifact_control(
            f"[REUSE_ARTIFACT reference={self.reference} "
            f"artifact={self.artifact_id} sha256={self.artifact_hash}]"
        )

        assert parsed is not None
        assert parsed.logical_reference == self.reference
        assert parsed.artifact_id == self.artifact_id
        assert parsed.sha256 == self.artifact_hash

    @pytest.mark.parametrize(
        "message",
        [
            "> [REUSE_ARTIFACT reference={reference} artifact={artifact} sha256={digest}]",
            "[REUSE_ARTIFACT reference={reference} artifact={artifact} sha256={digest}] if valid",
            "```text\n[REUSE_ARTIFACT reference={reference} artifact={artifact} sha256={digest}]",
            "I suggest [REUSE_ARTIFACT reference={reference} artifact={artifact} sha256={digest}]",
            "[REUSE_ARTIFACT reference=has spaces artifact={artifact} sha256={digest}]",
        ],
    )
    def test_rejects_quoted_conditional_simulated_and_ambiguous_requests(
        self, message
    ):
        """Mentioning or qualifying a reuse request must not copy source bytes."""
        rendered = message.format(
            reference=self.reference,
            artifact=self.artifact_id,
            digest=self.artifact_hash,
        )

        assert _parse_reuse_artifact_control(rendered) is None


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
        """The system prompt should state the standalone final-line vote contract."""
        prompt = _build_system_prompt(
            persona="P", goal="G", thinking_enabled=False
        )
        assert "[COMPLETE]" in prompt
        assert "on its own final line" in prompt
        assert "session to end early" in prompt

    def test_authoritative_task_context_precedes_and_survives_memory_changes(self):
        """Memory content must not rewrite or displace the shared task contract."""
        task_context = (
            "TASK CONTRACT (AUTHORITATIVE)\n"
            "SEMANTIC: produce_new\n"
            "Produce a new primary artifact."
        )
        first = _build_system_prompt(
            persona="P",
            goal="G",
            task_context=task_context,
            shared_memory={
                "decisions": [{"session": 1, "goal": "old", "decision": "Reuse it."}]
            },
            thinking_enabled=False,
        )
        second = _build_system_prompt(
            persona="P",
            goal="G",
            task_context=task_context,
            shared_memory={
                "decisions": [{"session": 1, "goal": "old", "decision": "It is done."}]
            },
            thinking_enabled=False,
        )

        assert task_context in first
        assert task_context in second
        assert first.index(task_context) < first.index("SHARED PROJECT MEMORY")
        assert second.index(task_context) < second.index("SHARED PROJECT MEMORY")

    def test_shutdown_prompt_omits_conversation_completion_controls(self):
        """Memory maintenance must not accidentally vote to end a conversation."""
        prompt = _build_system_prompt(
            persona="P",
            goal="Summarize the session.",
            thinking_enabled=False,
            include_completion=False,
        )

        assert "[COMPLETE]" not in prompt
        assert "session to end early" not in prompt

    @pytest.mark.parametrize("thinking_enabled", [False, True])
    def test_formal_artifact_prompt_replaces_conversational_format(self, thinking_enabled):
        instruction = "FORMAL TASK RESPONSE\nSubmit the required artifact now."
        prompt = _build_system_prompt(
            persona="P", goal="G", thinking_enabled=thinking_enabled,
            task_context="TASK CONTRACT (AUTHORITATIVE)",
            include_completion=False, response_instruction=instruction,
        )

        assert "Execute the authoritative task contract" in prompt
        assert "All decisions must be made among the agents" not in prompt
        assert "Write your message to the group directly" not in prompt
        assert "FORMAT: Start your response with [THINKING]" not in prompt
        assert "All agents must include [COMPLETE]" not in prompt
        assert prompt.endswith(instruction)

    def test_response_instruction_is_the_exact_final_prompt_section(self):
        """A call-specific repair constraint must have final-position recency."""
        ordinary = _build_system_prompt(
            persona="P",
            goal="G",
            thinking_enabled=False,
            include_completion=False,
        )
        instruction = (
            "ARTIFACT SUBMISSION FEEDBACK (AUTHORITATIVE)\n"
            "Resubmit the artifact as the entire response."
        )

        repaired = _build_system_prompt(
            persona="P",
            goal="G",
            thinking_enabled=False,
            include_completion=False,
            response_instruction=instruction,
        )

        assert ordinary.endswith("Write your message to the group directly.")
        assert repaired == f"{ordinary}\n\n{instruction}"
        assert repaired.endswith(instruction)

    @patch("village.agent.anthropic.Anthropic")
    def test_response_instruction_is_measured_as_fixed_prompt_bytes(
        self, mock_anthropic_cls
    ):
        """The budget gate must measure the same repair text sent for generation."""
        agent = ClaudeAgent(_make_agent_config("haiku"), thinking_enabled=False)
        history = [{"role": "user", "content": "Start"}]
        task_context = "TASK CONTRACT (AUTHORITATIVE)\nSEMANTIC: produce_new"
        instruction = "FINAL RESPONSE INSTRUCTION\nReturn only the envelope."

        ordinary = agent.measure_context_bytes(
            history,
            "G",
            task_context=task_context,
            include_completion=False,
        )
        repaired = agent.measure_context_bytes(
            history,
            "G",
            task_context=task_context,
            include_completion=False,
            response_instruction=instruction,
        )

        added_bytes = len(f"\n\n{instruction}".encode("utf-8"))
        assert repaired.total_bytes == ordinary.total_bytes + added_bytes
        assert (
            repaired.fixed_instruction_bytes
            == ordinary.fixed_instruction_bytes + added_bytes
        )
        assert repaired.task_context_bytes == ordinary.task_context_bytes
        assert repaired.history_bytes == ordinary.history_bytes
        assert repaired.memory_bytes == ordinary.memory_bytes

    def test_prompt_template_hash_changes_with_builder_source(self):
        """Template identity must expose source drift independently of its label."""
        with patch.object(
            agent_module.inspect,
            "getsource",
            side_effect=["def prompt(): return 'a'", "def prompt(): return 'b'"],
        ):
            first = agent_module.get_prompt_template_hash()
            second = agent_module.get_prompt_template_hash()

        assert first != second

    @patch("village.agent.anthropic.Anthropic")
    def test_agent_wrapper_uses_configured_memory_window(self, mock_client):
        """Agent prompt assembly should honor the runtime memory-window setting."""
        # Exercise the real adapter with only the external SDK constructor replaced.
        agent = ClaudeAgent(
            _make_agent_config(), thinking_enabled=False,
            user_input_enabled=False, memory_history_window=1,
        )
        personal = {
            "session_count": 2,
            "reflections": [
                {
                    "session": 1,
                    "goal": "Old goal",
                    "summary": "Old summary",
                    "my_contributions": "Old contribution",
                    "open_questions": [],
                },
                {
                    "session": 2,
                    "goal": "Recent goal",
                    "summary": "Recent summary",
                    "my_contributions": "Recent contribution",
                    "open_questions": [],
                },
            ],
        }

        prompt = Agent.build_system_prompt(
            agent,
            goal="Current goal",
            personal_memory=personal,
        )

        assert "Recent summary" in prompt
        assert "Old summary" not in prompt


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

    @patch("village.agent.anthropic.Anthropic")
    def test_shutdown_generation_ignores_task_and_completion_controls(
        self, mock_anthropic_cls
    ):
        """Provider shutdown calls should receive only maintenance instructions."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.return_value = self._make_mock_anthropic_response(
            "[MESSAGE] summary", 10, 5
        )
        agent = ClaudeAgent(_make_agent_config(), thinking_enabled=False)

        agent.generate(
            history=[],
            goal="Summarize this session.",
            task_context="TASK CONTRACT (AUTHORITATIVE)\nSEMANTIC: produce_new",
            purpose=ModelOperationPurpose.PERSONAL_SUMMARY,
            response_instruction="THIS MUST NOT REACH SHUTDOWN",
        )

        system_prompt = mock_client.messages.create.call_args.kwargs["system"]
        assert "TASK CONTRACT" not in system_prompt
        assert "[COMPLETE]" not in system_prompt
        assert "THIS MUST NOT REACH SHUTDOWN" not in system_prompt

    @patch("village.agent.anthropic.Anthropic")
    def test_records_one_successful_provider_operation(
        self, mock_anthropic_cls, tmp_path
    ):
        """A successful API call should emit start and finish records with usage."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.return_value = self._make_mock_anthropic_response(
            "[MESSAGE] recorded", 20, 10
        )
        recorder = MagicMock()
        memory_root = tmp_path / "isolated-memory"
        agent = ClaudeAgent(
            _make_agent_config("haiku"),
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.00007,
            usage_recorder=lambda _name, _input, _output, _purpose: None,
            memory_root=memory_root,
        )

        result = agent.generate(
            history=[{"role": "user", "content": "Start"}],
            goal="goal",
            personal_memory={
                "session_count": 1,
                "reflections": [
                    {
                        "session": 1,
                        "goal": "Earlier",
                        "summary": "Prior summary",
                        "my_contributions": "Prior contribution",
                        "open_questions": [],
                    }
                ],
            },
            shared_memory={
                "session_count": 1,
                "decisions": [
                    {"session": 1, "goal": "Earlier", "items": ["Keep it small"]}
                ],
            },
            purpose=ModelOperationPurpose.CONVERSATION,
            retry_attempt=2,
            response_instruction="FINAL REPAIR INSTRUCTION",
        )

        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
        ]
        started = recorder.record_event.call_args_list[0].args[1]
        finished = recorder.record_event.call_args_list[1].args[1]
        assert started["purpose"] == "conversation"
        assert started["retry_attempt"] == 2
        assert started["system_prompt"].endswith("FINAL REPAIR INSTRUCTION")
        assert started["system_prompt_hash"] == agent_module.content_sha256(
            started["system_prompt"]
        )
        assert [
            item["content"] for item in started["memory_item_references"]
        ] == [
            {"session": 1, "goal": "Earlier", "items": ["Keep it small"]},
            {
                "session": 1,
                "goal": "Earlier",
                "summary": "Prior summary",
                "my_contributions": "Prior contribution",
                "open_questions": [],
            },
        ]
        assert [
            item["path"] for item in started["memory_item_references"]
        ] == [
            str(memory_root / "shared.json"),
            str(memory_root / "haiku.json"),
        ]
        assert finished["input_tokens"] == 20
        assert finished["output_tokens"] == 10
        assert finished["estimated_cost_usd"] == pytest.approx(0.00007)
        assert result.model_operation_ids == [
            recorder.record_event.call_args_list[0].kwargs["operation_id"]
        ]

    @patch("village.agent.anthropic.Anthropic")
    def test_failed_provider_call_records_no_invented_usage(self, mock_anthropic_cls):
        """Provider exceptions should emit failure metadata without token estimates."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.side_effect = RuntimeError("provider unavailable")
        recorder = MagicMock()
        agent = ClaudeAgent(
            _make_agent_config("haiku"),
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.0,
            usage_recorder=lambda _name, _input, _output, _purpose: None,
        )

        with pytest.raises(RuntimeError, match="provider unavailable"):
            agent.generate(history=[], goal="goal")

        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FAILED,
        ]
        failed = recorder.record_event.call_args_list[1].args[1]
        assert failed["exception_category"] == "RuntimeError"
        assert "input_tokens" not in failed
        assert "output_tokens" not in failed

    @patch("village.agent.anthropic.Anthropic")
    def test_recorder_start_failure_prevents_provider_call(self, mock_anthropic_cls):
        """Fail-closed recording must stop a paid call before it is attempted."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        recorder = MagicMock()
        recorder.record_event.side_effect = RecorderWriteError("disk unavailable")
        agent = ClaudeAgent(
            _make_agent_config("haiku"),
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.0,
            usage_recorder=lambda _name, _input, _output, _purpose: None,
        )

        with pytest.raises(RecorderWriteError, match="disk unavailable"):
            agent.generate(history=[], goal="goal")

        mock_client.messages.create.assert_not_called()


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

        recorder = MagicMock()
        agent = OpenAIAgent(
            _make_agent_config("gpt4o_mini"),
            thinking_enabled=True,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.0001,
            usage_recorder=lambda _name, _input, _output, _purpose: None,
        )
        result = agent.generate(history=[], goal="Test goal.")

        assert result.thinking == "My reasoning."
        assert result.message == "My message."
        assert result.input_tokens == 60
        assert result.output_tokens == 40
        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
        ]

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


class TestGeminiUsageCounts:
    """Tests for mapping Gemini's split usage metadata into billable totals."""

    def test_includes_tool_prompt_and_native_thinking_tokens(self):
        """Gemini fields omitted by candidates-only accounting must be included."""
        usage = MagicMock()
        usage.prompt_token_count = 100
        usage.tool_use_prompt_token_count = 7
        usage.candidates_token_count = 20
        usage.thoughts_token_count = 30
        assert _gemini_usage_counts(usage) == (107, 50)

    def test_missing_usage_metadata_returns_zeroes(self):
        """A response without metadata should not invent token usage."""
        assert _gemini_usage_counts(None) == (0, 0)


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
    def test_tool_turn_records_two_model_calls_and_one_tool_operation(
        self, mock_anthropic_cls
    ):
        """A tool round trip should expose both paid calls and the local tool work."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        tool_use_block = MagicMock()
        tool_use_block.type = "tool_use"
        tool_use_block.id = "tool-123"
        tool_use_block.name = "web_search"
        tool_use_block.input = {"query": "raven memory"}
        first_response = MagicMock(
            stop_reason="tool_use", content=[tool_use_block]
        )
        first_response.usage.input_tokens = 10
        first_response.usage.output_tokens = 5
        text_block = MagicMock(text="[MESSAGE] result")
        second_response = MagicMock(
            stop_reason="end_turn", content=[text_block]
        )
        second_response.usage.input_tokens = 20
        second_response.usage.output_tokens = 8
        mock_client.messages.create.side_effect = [first_response, second_response]
        recorder = MagicMock()
        usage_recorder = MagicMock()
        agent = ClaudeAgent(
            _make_agent_config("haiku"),
            thinking_enabled=False,
            web_search_enabled=True,
            recorder=recorder,
            cost_estimator=lambda _name, input_tokens, output_tokens: (
                input_tokens + output_tokens
            ) / 1_000_000,
            usage_recorder=usage_recorder,
        )

        with (
            patch("village.tools._execute_tool", return_value="search result"),
            patch("village.display.show_tool_use"),
        ):
            result = agent.generate(history=[], goal="Research.")

        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
            EventType.TOOL_OPERATION_STARTED,
            EventType.TOOL_OPERATION_FINISHED,
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
        ]
        purposes = [
            item.args[1]["purpose"]
            for item in recorder.record_event.call_args_list
            if item.args[0] is EventType.MODEL_OPERATION_STARTED
        ]
        assert purposes == ["conversation", "tool_followup"]
        assert len(result.model_operation_ids) == 2
        assert result.usage_accounted is True
        assert usage_recorder.call_args_list == [
            call("haiku", 10, 5, ModelOperationPurpose.CONVERSATION),
            call("haiku", 20, 8, ModelOperationPurpose.TOOL_FOLLOWUP),
        ]

    @patch("village.agent.anthropic.Anthropic")
    def test_tool_gate_blocks_execution_before_external_tool_call(
        self, mock_anthropic_cls
    ):
        """An exhausted formal tool bucket must stop at the tool boundary."""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        tool_use_block = MagicMock()
        tool_use_block.type = "tool_use"
        tool_use_block.id = "tool-123"
        tool_use_block.name = "web_search"
        tool_use_block.input = {"query": "raven memory"}
        response = MagicMock(stop_reason="tool_use", content=[tool_use_block])
        response.usage.input_tokens = 10
        response.usage.output_tokens = 5
        mock_client.messages.create.return_value = response
        agent = ClaudeAgent(
            _make_agent_config("haiku"),
            thinking_enabled=False,
            web_search_enabled=True,
            tool_budget_gate=lambda: False,
        )

        with (
            patch("village.tools._execute_tool") as execute,
            patch("village.display.show_tool_use"),
            pytest.raises(ToolBudgetExceededError, match="Tool budget exhausted"),
        ):
            agent.generate(history=[], goal="Research.")

        execute.assert_not_called()
        assert mock_client.messages.create.call_count == 1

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

        recorder = MagicMock()
        agent = GeminiAgent(
            _make_agent_config("gemini_flash"),
            thinking_enabled=False,
            web_search_enabled=True,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.0001,
            usage_recorder=lambda _name, _input, _output, _purpose: None,
        )
        result = agent.generate(history=[], goal="Test.")

        assert mock_client.models.generate_content.call_count == 1
        assert result.message == "No search needed."
        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
        ]

    @patch.dict("os.environ", {"GOOGLE_API_KEY": "fake-key"})
    @patch("village.agent.genai.Client")
    def test_empty_candidate_parts_finish_as_malformed_operation(
        self, mock_genai_cls
    ):
        """An empty Gemini response must not leave an open paid operation."""
        mock_client = MagicMock()
        mock_genai_cls.return_value = mock_client
        response = MagicMock()
        response.candidates = [MagicMock()]
        response.candidates[0].content.parts = None
        response.candidates[0].finish_reason = "MAX_TOKENS"
        response.usage_metadata.prompt_token_count = 120
        response.usage_metadata.tool_use_prompt_token_count = 0
        response.usage_metadata.candidates_token_count = 0
        response.usage_metadata.thoughts_token_count = 1024
        response.usage_metadata.total_token_count = 1144
        mock_client.models.generate_content.return_value = response
        recorder = MagicMock()
        usage_recorder = MagicMock()
        agent = GeminiAgent(
            _make_agent_config("gemini_flash"),
            thinking_enabled=True,
            recorder=recorder,
            cost_estimator=lambda _name, _input, _output: 0.002596,
            usage_recorder=usage_recorder,
        )

        with pytest.raises(ValueError, match="Gemini returned no text content"):
            agent.generate(history=[], goal="Summarize this session.")

        assert [item.args[0] for item in recorder.record_event.call_args_list] == [
            EventType.MODEL_OPERATION_STARTED,
            EventType.MODEL_OPERATION_FINISHED,
        ]
        finished = recorder.record_event.call_args_list[-1]
        assert finished.args[1]["response_format"] == "malformed"
        assert finished.args[1]["input_tokens"] == 120
        assert finished.args[1]["output_tokens"] == 1024
        usage_recorder.assert_called_once_with(
            "gemini_flash",
            120,
            1024,
            ModelOperationPurpose.CONVERSATION,
        )


# ---------------------------------------------------------------------------
# Tests for configuration-driven agent construction
# ---------------------------------------------------------------------------

def _make_build_config(agents: dict[str, AgentConfig]) -> Config:
    """Build a complete runtime configuration around the requested agent roster."""
    return Config(
        cost_controls=CostControls(
            max_turns_per_session=2,
            inter_turn_delay_seconds=0.0,
            per_agent_token_cap=1_000,
            thinking_enabled=False,
            user_input_enabled=False,
            memory_history_window=7,
            web_search_enabled=True,
        ),
        pricing=Pricing(
            claude_haiku_input=1.0,
            claude_haiku_output=5.0,
            gpt4o_mini_input=0.15,
            gpt4o_mini_output=0.60,
            gemini_flash_input=0.30,
            gemini_flash_output=2.50,
        ),
        agents=agents,
    )


class TestBuildAgents:
    """Tests for provider selection, roster filtering, and control propagation."""

    def test_builds_enabled_agents_in_configuration_order(self):
        """Disabled providers should not initialize and YAML order should define turns."""
        mini = AgentConfig(
            "mini", "model-mini", "Mini", "green", "Creative.", "openai", True
        )
        haiku = AgentConfig(
            "haiku", "model-haiku", "Haiku", "cyan", "Pragmatic.", "anthropic", True
        )
        flash = AgentConfig(
            "flash", "model-flash", "Flash", "yellow", "Structured.", "google", False
        )
        config = _make_build_config({"mini": mini, "haiku": haiku, "flash": flash})
        openai_adapter = MagicMock(name="openai_adapter")
        anthropic_adapter = MagicMock(name="anthropic_adapter")
        google_adapter = MagicMock(name="google_adapter")

        with patch.dict(
            agent_module.PROVIDER_ADAPTERS,
            {
                "openai": openai_adapter,
                "anthropic": anthropic_adapter,
                "google": google_adapter,
            },
            clear=True,
        ):
            agents = agent_module.build_agents(config)

        assert agents == [
            openai_adapter.return_value,
            anthropic_adapter.return_value,
        ]
        openai_adapter.assert_called_once_with(
            mini,
            thinking_enabled=False,
            user_input_enabled=False,
            web_search_enabled=True,
            memory_history_window=7,
        )
        anthropic_adapter.assert_called_once_with(
            haiku,
            thinking_enabled=False,
            user_input_enabled=False,
            web_search_enabled=True,
            memory_history_window=7,
        )
        google_adapter.assert_not_called()

    def test_rejects_direct_config_with_no_enabled_agents(self):
        """The builder should remain safe when Config bypasses file validation."""
        disabled = AgentConfig(
            "haiku", "model", "Haiku", "cyan", "Persona.", "anthropic", False
        )

        with pytest.raises(ValueError, match="no enabled agents"):
            agent_module.build_agents(_make_build_config({"haiku": disabled}))


@patch("village.agent.anthropic.Anthropic")
def test_prepared_memory_drives_prompt_and_separate_byte_measurements(mock_client):
    # A prepared snapshot takes precedence over later changes to legacy input objects.
    from village.memory import prepare_memory_contribution

    personal = {"reflections": [{"summary": "Keep café", "my_contributions": "A"}]}
    contribution = prepare_memory_contribution("haiku", personal, None, window=1)
    personal["reflections"][0]["summary"] = "Changed"
    agent = ClaudeAgent(_make_agent_config(), thinking_enabled=False)
    prompt = agent.build_system_prompt("G", memory_contribution=contribution)
    usage = agent.measure_context_bytes([], "G", memory_contribution=contribution)
    assert "Keep café" in prompt
    assert "Changed" not in prompt
    assert usage.memory_bytes == contribution.memory_bytes
    assert usage.memory_rendered_bytes == contribution.rendered_bytes
    assert usage.total_bytes == len(prompt.encode("utf-8")) + 2  # Empty history is [].


@pytest.mark.parametrize("provider", ["claude", "openai", "gemini"])
def test_provider_prompt_and_evidence_share_prepared_memory(provider, tmp_path):
    # Fake SDK responses exercise each real adapter without credentials or network access.
    from contextlib import ExitStack
    from types import SimpleNamespace
    import json

    recorder = MagicMock()
    with ExitStack() as stack:
        stack.enter_context(patch.dict("os.environ", {"GOOGLE_API_KEY": "fake-key"}))
        if provider == "claude":
            client = stack.enter_context(patch("village.agent.anthropic.Anthropic")).return_value
            client.messages.create.return_value = SimpleNamespace(
                content=[SimpleNamespace(type="text", text="Done")], stop_reason="end_turn",
                usage=SimpleNamespace(input_tokens=10, output_tokens=2),
            )
            cls, owner = ClaudeAgent, "haiku"
        elif provider == "openai":
            client = stack.enter_context(patch("village.agent.openai.OpenAI")).return_value
            client.chat.completions.create.return_value = SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Done", tool_calls=None))],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2),
            )
            cls, owner = OpenAIAgent, "gpt4o_mini"
        else:
            client = stack.enter_context(patch("village.agent.genai.Client")).return_value
            client.models.generate_content.return_value = SimpleNamespace(
                text="Done", candidates=[SimpleNamespace(content=SimpleNamespace(parts=[]))],
                usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=2),
            )
            cls, owner = GeminiAgent, "gemini_flash"
        agent = cls(
            _make_agent_config(owner), thinking_enabled=False, memory_history_window=1,
            recorder=recorder, memory_root=tmp_path,
            cost_estimator=lambda *_: 0, usage_recorder=lambda *_: None,
        )
        personal = {"reflections": [{"summary": "Excluded"}, {"summary": "Retained café"}]}
        shared = {"decisions": [{"items": ["Shared choice"]}]}
        measured = agent.measure_context_bytes([], "G", personal, shared)
        agent.generate([], "G", personal, shared)
        event = recorder.record_event.call_args_list[0].args[1]
        refs = event["memory_item_references"]
        assert [ref["json_pointer"] for ref in refs] == ["/decisions/0", "/reflections/1"]
        assert refs[1]["owner_id"] == owner
        assert refs[1]["content"] == {"summary": "Retained café"}
        assert "Excluded" not in event["system_prompt"]
        assert "Retained café" in event["system_prompt"]
        assert "Shared choice" in event["system_prompt"]
        assert event["memory_rendered_bytes"] == measured.memory_rendered_bytes
        assert measured.memory_bytes == len(json.dumps(
            refs, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8"))
        if provider == "claude":
            sent = client.messages.create.call_args.kwargs["system"]
        elif provider == "openai":
            sent = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        else:
            sent = client.models.generate_content.call_args.kwargs["config"].system_instruction
        assert sent == event["system_prompt"]
        assert measured.total_bytes == len(sent.encode("utf-8")) + 2


@patch("village.agent.anthropic.Anthropic")
def test_agent_rejects_another_recipients_contribution_before_provider(mock_client):
    # Accidental cross-agent forwarding must not deliver private memory to the wrong model.
    from village.memory import MemoryContextError, prepare_memory_contribution

    agent = ClaudeAgent(_make_agent_config("haiku"), thinking_enabled=False)
    contribution = prepare_memory_contribution(
        "mini", {"reflections": [{"summary": "Private"}]}, None, window=1,
    )
    with pytest.raises(MemoryContextError):
        agent.measure_context_bytes([], "G", memory_contribution=contribution)
    with pytest.raises(MemoryContextError):
        agent.generate([], "G", memory_contribution=contribution)
    mock_client.return_value.messages.create.assert_not_called()


@patch.dict("os.environ", {"GOOGLE_API_KEY": "offline-placeholder"})
@patch("village.agent.genai.Client")
def test_gemini_comparison_records_and_measures_the_actual_request(mock_client_cls):
    """The comparison must end in user text without changing shared history."""
    from copy import deepcopy
    from google.genai import types
    config = AgentConfig(
        name="gemini_flash", model="gemini-3.8-flash", display_name="Flash",
        color="cyan", persona="Be precise.", provider="google",
        gemini_request_profile="cooperative-text-v1", gemini_thinking_level="low",
        gemini_max_output_tokens=2048,
    )
    # The real SDK response type exercises STOP with no text, as observed live.
    mock_client_cls.return_value.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[]), finish_reason="STOP")],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=2444, thoughts_token_count=0, total_token_count=2444),
    )
    recorder = MagicMock()
    agent = GeminiAgent(config, thinking_enabled=False, recorder=recorder,
                        cost_estimator=lambda *args: 0.0007332,
                        usage_recorder=lambda *args: None)
    history = [{"role": "user", "content": "Review the candidate."},
               {"role": "assistant", "content": "[Mini]: candidate text"}]
    original = deepcopy(history)
    measured = agent.measure_context_bytes(history, "Test.")
    with pytest.raises(ValueError, match="Gemini returned no text content"):
        agent.generate(history, "Test.")
    request = mock_client_cls.return_value.models.generate_content.call_args.kwargs
    assert history == original
    assert [c.role for c in request["contents"]] == ["user", "model", "user"]
    assert request["contents"][1].parts[0].text == "[Mini]: candidate text"
    assert "Flash" in request["contents"][-1].parts[0].text
    assert request["config"].max_output_tokens == 2048
    assert request["config"].thinking_config.thinking_level.value == "LOW"
    started = recorder.record_event.call_args_list[0].args[1]
    import json
    assert [m["content"] for m in started["input_messages"]] == [c.parts[0].text for c in request["contents"]]
    assert measured.history_bytes == len(json.dumps(started["input_messages"], ensure_ascii=False,
                                                  sort_keys=True, separators=(",", ":")).encode())
    finished = recorder.record_event.call_args_list[-1].args[1]
    assert finished["response_format"] == "malformed"
    assert finished["input_tokens"] == 2444
    assert finished["finish_metadata"]["finish_reason"] == "STOP"
    assert finished["finish_metadata"]["thoughts_token_count"] == 0


@patch('village.agent.genai.Client')
def test_gemini_comparison_rejects_tools_before_constructing_client(mock_client):
    # Direct dataclass users must receive the same guard as YAML callers.
    config = AgentConfig(name='gemini_flash', model='gemini-3.8-flash', display_name='Flash',
                         color='cyan', persona='Test', provider='google',
                         gemini_request_profile='cooperative-text-v1', gemini_thinking_level='low')
    with pytest.raises(ValueError, match='tools disabled'):
        GeminiAgent(config, thinking_enabled=False, web_search_enabled=True)
    mock_client.assert_not_called()


@pytest.mark.parametrize('history', [[], [{'role': 'user', 'content': 'Summarize this session.'}]])
@patch.dict('os.environ', {'GOOGLE_API_KEY': 'offline-placeholder'})
@patch('village.agent.genai.Client')
def test_comparison_handles_empty_and_user_ending_history(mock_client, history):
    # Lifecycle calls already end in user text, and isolated probes may have no transcript.
    from copy import deepcopy
    from google.genai import types
    original = deepcopy(history)
    config = AgentConfig(name='gemini_flash', model='gemini-3.8-flash', display_name='Flash',
                         color='cyan', persona='Test', provider='google',
                         gemini_request_profile='cooperative-text-v1', gemini_thinking_level='low')
    mock_client.return_value.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role='model', parts=[types.Part(text='[MESSAGE] Done.')]),
                                   finish_reason='STOP')],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=3),
    )
    agent = GeminiAgent(config, thinking_enabled=False)
    agent.generate(history, 'Test.')
    request = mock_client.return_value.models.generate_content.call_args.kwargs
    assert history == original
    assert len(request['contents']) == 1
    assert request['contents'][0].role == 'user'
    assert 'NEXT RESPONSE' in request['contents'][0].parts[0].text
    if original:
        assert request['contents'][0].parts[0].text.startswith(original[0]['content'])


@patch.dict('os.environ', {'GOOGLE_API_KEY': 'offline-placeholder'})
@patch('village.agent.genai.Client')
def test_gemini_25_comparison_uses_budget_without_thinking_level(mock_client):
    # GenerateContent 2.5 rejects thinking_level even though the SDK accepts the field.
    from google.genai import types
    config = AgentConfig(name='gemini_flash', model='gemini-2.5-flash', display_name='Flash',
                         color='cyan', persona='Test', provider='google',
                         gemini_request_profile='cooperative-text-v1', gemini_thinking_budget=-1)
    mock_client.return_value.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role='model', parts=[types.Part(text='[DISCUSS]\nReady.')]), finish_reason='STOP')],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=3),
    )
    agent = GeminiAgent(config, thinking_enabled=False)
    agent.generate([{'role': 'assistant', 'content': '[Mini]: candidate'}], 'Test.')
    request = mock_client.return_value.models.generate_content.call_args.kwargs
    assert request['model'] == 'gemini-2.5-flash'
    assert request['contents'][-1].role == 'user'
    assert request['config'].thinking_config.thinking_budget == -1
    assert request['config'].thinking_config.thinking_level is None
    assert request['config'].max_output_tokens == 1024


@patch("village.agent.openai.OpenAI")
def test_openai_cooperative_turn_is_addressed_recorded_and_measured(mock_client_cls):
    # Simulate the observed prefixed approval at the SDK boundary, without a provider.
    import json
    from copy import deepcopy
    from types import SimpleNamespace
    from experiment.cooperation import parse_task_action

    raw = '[Mini]: [APPROVE candidate=3a1fb304-794a-4112-a195-e4fdda618525 sha256=' + 'a' * 64 + ']'
    mock_client_cls.return_value.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=raw, tool_calls=None))],
        usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10),
    )
    recorder = MagicMock()
    agent = OpenAIAgent(_make_agent_config("mini"), thinking_enabled=False,
                        recorder=recorder, cost_estimator=lambda *args: 0,
                        usage_recorder=lambda *args: None)
    history = [{"role": "assistant", "content": "[Haiku]: prior approval"}]
    original = deepcopy(history)
    kwargs = dict(task_context="Authoritative candidate: final", include_completion=False)
    measured = agent.measure_context_bytes(history, "Goal", **kwargs)
    result = agent.generate(history, "Goal", **kwargs)
    sent = mock_client_cls.return_value.chat.completions.create.call_args.kwargs["messages"]
    assert sent[-1]["role"] == "user"
    assert "Mini" in sent[-1]["content"] and "participant mini" in sent[-1]["content"]
    assert "authoritative" in sent[-1]["content"]
    assert sent[1:-1] == original and history == original
    started = recorder.record_event.call_args_list[0].args[1]
    assert started["input_messages"] == sent[1:]
    assert measured.history_bytes == len(json.dumps(sent[1:], ensure_ascii=False,
        sort_keys=True, separators=(",", ":")).encode("utf-8"))
    assert measured.total_bytes == len(sent[0]["content"].encode("utf-8")) + measured.history_bytes
    assert result.message == raw
    assert parse_task_action(result.message).kind == "invalid"
    assert parse_task_action(result.message.removeprefix("[Mini]: ")).kind == "approve"


@pytest.mark.parametrize("task_context,include_completion,purpose", [
    (None, True, ModelOperationPurpose.CONVERSATION),
    ("Legacy task", True, ModelOperationPurpose.CONVERSATION),
    (None, False, ModelOperationPurpose.CONVERSATION),
    ("Task", False, ModelOperationPurpose.PERSONAL_SUMMARY),
    ("Task", False, ModelOperationPurpose.TOOL_FOLLOWUP),
])
@patch("village.agent.openai.OpenAI")
def test_openai_other_calls_keep_history(mock_client_cls, task_context, include_completion, purpose):
    # Lifecycle and legacy calls must not acquire cooperative turn instructions.
    from types import SimpleNamespace
    mock_client_cls.return_value.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Done", tool_calls=None))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2),
    )
    agent = OpenAIAgent(_make_agent_config("mini"), thinking_enabled=False)
    history = [{"role": "user", "content": "Continue"}]
    agent.generate(history, "Goal", task_context=task_context,
                   include_completion=include_completion, purpose=purpose)
    sent = mock_client_cls.return_value.chat.completions.create.call_args.kwargs["messages"]
    assert sent[1:] == history
