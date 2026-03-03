# =============================================================================
# village/agent.py
# -----------------------------------------------------------------------------
# Responsible for: Wrapping three provider SDKs behind one shared interface.
# Role in project: ChatRoom calls agent.generate() and gets back AgentResponse
#                  regardless of which provider is underneath. This is the
#                  Adapter pattern — provider-specific details are isolated here.
# Assumptions: API keys are already loaded into environment variables before
#              any Agent is instantiated (handled by main.py via python-dotenv).
# Dependencies: anthropic, openai, google-generativeai SDKs must be installed.
# =============================================================================

from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

import anthropic
import openai
from google import genai
from google.genai import types as genai_types

from village.config import AgentConfig


@dataclass
class AgentResponse:
    """
    Standardized return type from every agent's generate() call.

    Args:
        thinking: Chain-of-thought prefix extracted from the response, or None
                  if thinking was disabled in config.
        message: The agent's actual message posted to the group chat.
        input_tokens: Token count for the prompt sent to the model.
        output_tokens: Token count for the response received.
        model: Provider model ID string (e.g., "claude-haiku-4-5-20251001").

    Why:
        A shared return type means ChatRoom never imports anthropic, openai, or
        google libraries — it only imports AgentResponse. This decoupling is the
        core benefit of the Adapter pattern: swap providers without touching
        orchestration logic.
    """

    thinking: str | None
    message: str
    input_tokens: int
    output_tokens: int
    model: str

    @property
    def total_tokens(self) -> int:
        """Sum of input and output tokens for budget tracking."""
        return self.input_tokens + self.output_tokens


def _parse_thinking_and_message(raw_text: str) -> tuple[str | None, str]:
    """
    Extract [THINKING] and [MESSAGE] sections from a raw model response string.

    Args:
        raw_text: The full text returned by the model, expected to contain
                  [THINKING] ... [MESSAGE] ... markers per the system prompt format.

    Returns:
        Tuple of (thinking_text_or_None, message_text). If the model didn't
        follow the format, thinking is None and the entire raw text is the message.

    Why:
        Parsing is done here (not in ChatRoom) to keep format-handling logic
        close to the agent layer. ChatRoom should work at the semantic level
        (thinking, message) not the string-parsing level.
    """
    # Match [THINKING] block — non-greedy so it stops at [MESSAGE]
    thinking_match = re.search(r"\[THINKING\](.*?)\[MESSAGE\]", raw_text, re.DOTALL)
    # Match [MESSAGE] block — everything after the marker
    message_match = re.search(r"\[MESSAGE\](.*)", raw_text, re.DOTALL)

    if thinking_match and message_match:
        return thinking_match.group(1).strip(), message_match.group(1).strip()
    else:
        # Model didn't follow the format — treat the whole response as the message.
        # This happens occasionally and is worth logging, but shouldn't crash the session.
        return None, raw_text.strip()


def _collapse_consecutive_roles(history: list[dict]) -> list[dict]:
    """
    Merge consecutive messages with the same role into a single message.

    Args:
        history: Shared group chat history as list of {"role": str, "content": str}.

    Returns:
        A new list where consecutive same-role messages are merged. Each merged
        message joins the original contents with double newlines, preserving the
        order and full text of each contribution.

    Why:
        Gemini's API enforces strict role alternation: user/model turns must
        alternate, and consecutive same-role messages cause a 400 error or a
        silent empty response. Our shared history naturally produces 3 consecutive
        "assistant" messages per round (one per agent). OpenAI and Anthropic are
        lenient about this, but Gemini is not.

        This is the standard fix used by LangChain, LibreChat, and other
        multi-model frameworks that hit this constraint. The merge is done at
        the adapter boundary (only for Gemini) so the shared history stays
        untouched for the other providers.
    """
    if not history:
        return []

    collapsed = []
    for msg in history:
        # If the previous message has the same role, merge into it
        if collapsed and collapsed[-1]["role"] == msg["role"]:
            collapsed[-1]["content"] += "\n\n" + msg["content"]
        else:
            # Start a new entry (copy to avoid mutating the shared history)
            collapsed.append({"role": msg["role"], "content": msg["content"]})

    return collapsed


def _build_system_prompt(
    persona: str,
    goal: str,
    memory: str | None,
    thinking_enabled: bool,
    user_input_enabled: bool = True,
) -> str:
    """
    Assemble the per-turn system prompt from its components.

    Args:
        persona: Agent personality text from config.yaml.
        goal: Current user-set goal string.
        memory: Prior session summary, or None if this is the first session.
        thinking_enabled: Whether to include the [THINKING]/[MESSAGE] format instruction.
        user_input_enabled: Whether the user can send messages this session. When
                            False, the prompt tells agents no user is present so they
                            stop addressing or waiting for one.

    Returns:
        A single string to pass as the system prompt for this turn.

    Why:
        Keeping system prompt assembly in one place (rather than duplicating it
        across three subclasses) is DRY. The structure follows:
        PERSONA → GOAL → MEMORY → USER ROLE → FORMAT.

        FORMAT is always the last section because the output-format instruction
        ([THINKING]/[MESSAGE]) needs maximum recency effect — especially for
        Gemini Flash, which produced degenerate short responses when FORMAT was
        not the final instruction. USER ROLE is placed immediately before FORMAT
        so it is still prominent but does not displace the format instruction.

        Memory framing was changed from passive context ("here's what you remember")
        to an actionable instruction ("treat these as settled decisions") after
        testing showed agents re-debated locked conclusions from prior sessions.
    """
    # Memory framing: "settled decisions" rather than passive context.
    # Prior version said "YOUR MEMORY FROM PRIOR SESSIONS:" which agents treated
    # as background information to re-evaluate. The new framing explicitly tells
    # them to build forward, not re-litigate.
    if memory:
        memory_section = (
            f"PRIOR SESSION MEMORY (treat decisions below as settled — "
            f"build forward, do not re-debate):\n{memory}"
        )
    else:
        memory_section = "No prior sessions."

    # USER ROLE: conditional on whether the user can actually send messages.
    # When user_input_enabled=False, we tell agents flatly that no user is present.
    # When True, we describe the user as a passive observer who may occasionally redirect.
    # In both cases, the instruction is embedded in FORMAT (the last section) for
    # maximum recency effect — testing showed a standalone section was ignored.
    if user_input_enabled:
        user_role_line = (
            "A human observer may occasionally send a brief message to redirect "
            "the conversation or add a constraint. They are NOT a collaborator or "
            "domain expert. Do not ask them questions or wait for their input. "
            "Make all decisions among the agents."
        )
    else:
        user_role_line = (
            "IMPORTANT: There is no active user in this conversation. Messages "
            "marked as 'user' are system placeholders. Do not ask questions to "
            "the user, do not wait for user input, and do not reference the user. "
            "All decisions must be made among the agents."
        )

    # USER ROLE is placed before FORMAT so that FORMAT remains the very last
    # instruction in the prompt. Testing showed that when user_role_line came
    # AFTER FORMAT, Gemini Flash lost track of the [THINKING]/[MESSAGE] output
    # structure and produced degenerate short responses. Keeping FORMAT last
    # gives the output-format instruction maximum recency effect across all
    # three providers.
    if thinking_enabled:
        format_instruction = (
            "\n\nFORMAT: Start your response with [THINKING] followed by 2-3 sentences "
            "of reasoning about what you want to say and why. Then write [MESSAGE] "
            "followed by your actual message to the group."
        )
    else:
        format_instruction = "\n\nWrite your message to the group directly."

    return (
        f"PERSONA:\n{persona}\n\n"
        f"CURRENT GOAL:\n{goal}\n\n"
        f"{memory_section}\n\n"
        f"{user_role_line}"
        f"{format_instruction}"
    )


class Agent(ABC):
    """
    Abstract base class for all provider-specific agent adapters.

    Args:
        config: AgentConfig dataclass with model, persona, color, etc.
        thinking_enabled: Whether to request [THINKING] blocks in responses.

    Why:
        The abstract base enforces that every concrete subclass implements
        generate(). Without this, a missing generate() would only fail at runtime
        when the method is first called, not at class definition time.
    """

    def __init__(self, config: AgentConfig, thinking_enabled: bool, user_input_enabled: bool = True) -> None:
        self.config = config
        self.thinking_enabled = thinking_enabled
        self.user_input_enabled = user_input_enabled
        # Expose frequently accessed fields directly to avoid config.config.name chains
        self.name = config.name
        self.display_name = config.display_name
        self.model = config.model
        self.color = config.color

    @abstractmethod
    def generate(
        self,
        history: list[dict],
        goal: str,
        memory: str | None,
    ) -> AgentResponse:
        """
        Generate a response given the current conversation history and context.

        Args:
            history: List of {"role": str, "content": str} dicts representing
                     the shared group chat so far.
            goal: Current user-set goal string.
            memory: Prior session summary for this agent, or None.

        Returns:
            AgentResponse with thinking, message, token counts, and model ID.
        """
        ...

    def build_system_prompt(self, goal: str, memory: str | None) -> str:
        """
        Convenience wrapper — builds the system prompt using this agent's persona.

        Args:
            goal: Current session goal.
            memory: Prior session summary or None.

        Returns:
            Assembled system prompt string.

        Why:
            Each subclass calls this instead of duplicating the assembly logic.
        """
        return _build_system_prompt(
            persona=self.config.persona,
            goal=goal,
            memory=memory,
            thinking_enabled=self.thinking_enabled,
            user_input_enabled=self.user_input_enabled,
        )


# =============================================================================
# Provider subclasses
# =============================================================================

class ClaudeAgent(Agent):
    """
    Agent adapter for Anthropic's Claude models (claude-haiku-4-5).

    Why:
        The Anthropic SDK uses a Messages API where the system prompt is a
        separate top-level parameter (not a message in the history list). This
        subclass handles that SDK-specific detail so ChatRoom doesn't have to.
    """

    def __init__(self, config: AgentConfig, thinking_enabled: bool, user_input_enabled: bool = True) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled)
        # anthropic.Anthropic() reads ANTHROPIC_API_KEY from the environment automatically
        self._client = anthropic.Anthropic()

    def generate(
        self,
        history: list[dict],
        goal: str,
        memory: str | None,
    ) -> AgentResponse:
        """
        Call the Anthropic Messages API and return a standardized AgentResponse.

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            memory: Prior session summary or None.

        Returns:
            AgentResponse parsed from the Anthropic API response.

        Why:
            max_tokens=1024 is a hard ceiling per call — without it, Anthropic's
            API will reject the request. 1024 is generous for a ≤150-word message
            plus a thinking block, while staying well inside the token budget.
        """
        system_prompt = self.build_system_prompt(goal, memory)

        response = self._client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system_prompt,    # Anthropic takes system as a separate param, not in messages
            messages=history,
        )

        raw_text = response.content[0].text  # content is a list; first block is the text

        # Anthropic response.usage has input_tokens and output_tokens
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        thinking, message = _parse_thinking_and_message(raw_text)
        return AgentResponse(
            thinking=thinking,
            message=message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
        )


class OpenAIAgent(Agent):
    """
    Agent adapter for OpenAI's GPT models (gpt-4o-mini).

    Why:
        OpenAI's Chat Completions API embeds the system prompt as the first
        message with role="system". This subclass prepends it to the history
        list before each call so the API sees the correct message structure.
    """

    def __init__(self, config: AgentConfig, thinking_enabled: bool, user_input_enabled: bool = True) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled)
        # openai.OpenAI() reads OPENAI_API_KEY from the environment automatically
        self._client = openai.OpenAI()

    def generate(
        self,
        history: list[dict],
        goal: str,
        memory: str | None,
    ) -> AgentResponse:
        """
        Call the OpenAI Chat Completions API and return a standardized AgentResponse.

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            memory: Prior session summary or None.

        Returns:
            AgentResponse parsed from the OpenAI API response.

        Why:
            OpenAI's system message must be the FIRST element in the messages list.
            We prepend it here rather than storing it in the shared history to keep
            the history clean (it would look odd to other agents to see a system
            message mid-conversation).
        """
        system_prompt = self.build_system_prompt(goal, memory)

        # Prepend system message; don't mutate the original history list
        messages = [{"role": "system", "content": system_prompt}] + history

        response = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=1024,
        )

        raw_text = response.choices[0].message.content  # first (and only) completion choice

        # OpenAI response.usage has prompt_tokens (input) and completion_tokens (output)
        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens

        thinking, message = _parse_thinking_and_message(raw_text)
        return AgentResponse(
            thinking=thinking,
            message=message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
        )


def _build_gemini_diagnostic(response, contents_sent: list) -> str:
    """
    Build a detailed diagnostic string from a Gemini response that returned no text.

    Args:
        response: The raw Gemini API response object.
        contents_sent: The list of Content objects that were sent to the API, so we
                       can inspect the conversation shape that triggered the issue.

    Returns:
        A multi-line string with all available diagnostic info.

    Why:
        Gemini Flash intermittently returns empty responses with finish_reason=STOP
        (not SAFETY), which means the model considers the empty output valid. Google's
        dashboard doesn't flag these as errors either. Without inspecting the full
        response structure, the root cause is invisible. This function exists purely
        for debugging and should be removed or reduced once the issue is understood.
    """
    lines = []

    # --- Candidate-level info ---
    lines.append(f"  candidates count: {len(response.candidates) if response.candidates else 0}")
    if response.candidates:
        for i, cand in enumerate(response.candidates):
            lines.append(f"  candidate[{i}].finish_reason: {cand.finish_reason}")
            lines.append(f"  candidate[{i}].safety_ratings: {cand.safety_ratings}")
            # Inspect the content/parts structure
            if hasattr(cand, "content") and cand.content:
                lines.append(f"  candidate[{i}].content.role: {cand.content.role}")
                if cand.content.parts:
                    for j, part in enumerate(cand.content.parts):
                        lines.append(f"  candidate[{i}].content.parts[{j}]: {repr(part)}")
                else:
                    lines.append(f"  candidate[{i}].content.parts: [] (empty)")
            else:
                lines.append(f"  candidate[{i}].content: None")

    # --- Usage metadata ---
    if response.usage_metadata:
        lines.append(f"  usage.prompt_token_count: {response.usage_metadata.prompt_token_count}")
        lines.append(f"  usage.candidates_token_count: {response.usage_metadata.candidates_token_count}")
        lines.append(f"  usage.total_token_count: {response.usage_metadata.total_token_count}")

    # --- Conversation shape sent (roles + content length, not full text) ---
    lines.append(f"  contents_sent count: {len(contents_sent)}")
    for i, content in enumerate(contents_sent):
        # content may be a genai_types.Content or a dict depending on construction
        if hasattr(content, "role"):
            role = content.role
            text_len = sum(len(p.text) for p in content.parts if hasattr(p, "text") and p.text)
        else:
            role = content.get("role", "?")
            text_len = len(content.get("content", ""))
        lines.append(f"    [{i}] role={role}, text_length={text_len}")

    return "\n".join(lines)


class GeminiAgent(Agent):
    """
    Agent adapter for Google's Gemini models (gemini-1.5-flash).

    Why:
        The google-generativeai SDK has a different API shape: you configure
        the model object with a system instruction at construction time, then
        call generate_content() with a list of Content objects. This subclass
        handles that translation.
    """

    def __init__(self, config: AgentConfig, thinking_enabled: bool, user_input_enabled: bool = True) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled)
        # google-genai SDK uses a Client object (unlike the old genai.configure() global).
        # The Client reads GOOGLE_API_KEY from the environment automatically.
        self._client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    def generate(
        self,
        history: list[dict],
        goal: str,
        memory: str | None,
    ) -> AgentResponse:
        """
        Call the Google Generative AI API and return a standardized AgentResponse.

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            memory: Prior session summary or None.

        Returns:
            AgentResponse parsed from the Gemini API response.

        Why:
            The new google-genai SDK (replacing the deprecated google-generativeai)
            uses client.models.generate_content() with a GenerateContentConfig for
            the system instruction. Gemini uses "user"/"model" roles instead of
            "user"/"assistant" — we translate those here.
        """
        system_prompt = self.build_system_prompt(goal, memory)

        # Gemini enforces strict role alternation (user/model must alternate).
        # Our shared history has 3 consecutive "assistant" messages per round
        # (one per agent). Collapse them before converting to Gemini format.
        collapsed = _collapse_consecutive_roles(history)

        # Convert collapsed history → Gemini Content format.
        # Gemini uses "user"/"model" roles; our shared format uses "user"/"assistant".
        gemini_contents = []
        for msg in collapsed:
            role = "model" if msg["role"] == "assistant" else "user"
            gemini_contents.append(
                genai_types.Content(role=role, parts=[genai_types.Part(text=msg["content"])])
            )

        # The system instruction is passed via GenerateContentConfig, not as a message.
        # This mirrors Anthropic's approach (separate system param) vs OpenAI's (first message).
        response = self._client.models.generate_content(
            model=self.model,
            contents=gemini_contents,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=1024,
            ),
        )

        raw_text = response.text

        # response.text is None when Gemini returns an empty or blocked response.
        # Dump the full response structure for diagnostics — this has been hard to
        # debug because finish_reason is STOP (not SAFETY), meaning the model
        # considers the empty response a valid completion.
        if raw_text is None:
            diag = _build_gemini_diagnostic(response, gemini_contents)
            raise ValueError(
                f"Gemini returned no text content.\n{diag}"
            )

        # Gemini usage metadata lives in response.usage_metadata.
        # Either field can be None when Gemini returns a partial or filtered
        # response — default to 0 so downstream arithmetic (+=) doesn't TypeError.
        input_tokens = response.usage_metadata.prompt_token_count or 0
        output_tokens = response.usage_metadata.candidates_token_count or 0

        thinking, message = _parse_thinking_and_message(raw_text)
        return AgentResponse(
            thinking=thinking,
            message=message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
        )


def build_agents(config, thinking_enabled: bool, user_input_enabled: bool = True) -> list[Agent]:
    """
    Construct all three provider agents from the loaded Config.

    Args:
        config: The top-level Config dataclass (from village/config.py).
        thinking_enabled: Whether to request chain-of-thought blocks.
        user_input_enabled: Whether the user can send messages. Passed into each
                            agent's system prompt so the USER ROLE instruction
                            matches the actual session mode.

    Returns:
        List of Agent subclass instances in round-robin order: [haiku, gpt4o_mini, gemini_flash].

    Why:
        Centralizing agent construction here (rather than in main.py) keeps main.py
        thin. The order of the returned list defines turn order in the session.
    """
    agent_configs = config.agents
    return [
        ClaudeAgent(agent_configs["haiku"], thinking_enabled, user_input_enabled),
        OpenAIAgent(agent_configs["gpt4o_mini"], thinking_enabled, user_input_enabled),
        GeminiAgent(agent_configs["gemini_flash"], thinking_enabled, user_input_enabled),
    ]
