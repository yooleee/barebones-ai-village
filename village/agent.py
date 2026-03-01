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


def _build_system_prompt(
    persona: str,
    goal: str,
    memory: str | None,
    thinking_enabled: bool,
) -> str:
    """
    Assemble the per-turn system prompt from its five components.

    Args:
        persona: Agent personality text from config.yaml.
        goal: Current user-set goal string.
        memory: Prior session summary, or None if this is the first session.
        thinking_enabled: Whether to include the [THINKING]/[MESSAGE] format instruction.

    Returns:
        A single string to pass as the system prompt for this turn.

    Why:
        Keeping system prompt assembly in one place (rather than duplicating it
        across three subclasses) is DRY. The structure follows five parts:
        PERSONA → GOAL → MEMORY → USER ROLE → FORMAT.
        USER ROLE was added after testing revealed agents were treating the human
        observer as a domain expert and stalling their discussion to wait for
        clarifying input that was never coming.
    """
    memory_section = memory if memory else "No prior sessions."

    # USER ROLE is placed after MEMORY and before FORMAT so it is read immediately
    # before the format instruction — the last thing the model sees before generating.
    # This placement gives it the strongest effect on output behavior.
    user_role_instruction = (
        "\n\nUSER ROLE: A human may occasionally send a short message to redirect "
        "the conversation or add a constraint. They are an observer, not a domain "
        "expert or active collaborator. Do not ask them questions, address them "
        "directly, or wait for their input. If the group needs to make a decision "
        "or assumption, make it among yourselves — state the assumption explicitly "
        "and move forward."
    )

    format_instruction = ""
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
        f"YOUR MEMORY FROM PRIOR SESSIONS:\n{memory_section}"
        f"{user_role_instruction}"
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

    def __init__(self, config: AgentConfig, thinking_enabled: bool) -> None:
        self.config = config
        self.thinking_enabled = thinking_enabled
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

    def __init__(self, config: AgentConfig, thinking_enabled: bool) -> None:
        super().__init__(config, thinking_enabled)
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

    def __init__(self, config: AgentConfig, thinking_enabled: bool) -> None:
        super().__init__(config, thinking_enabled)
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


class GeminiAgent(Agent):
    """
    Agent adapter for Google's Gemini models (gemini-1.5-flash).

    Why:
        The google-generativeai SDK has a different API shape: you configure
        the model object with a system instruction at construction time, then
        call generate_content() with a list of Content objects. This subclass
        handles that translation.
    """

    def __init__(self, config: AgentConfig, thinking_enabled: bool) -> None:
        super().__init__(config, thinking_enabled)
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

        # Convert shared history format → Gemini Content format.
        # Gemini uses "user"/"model" roles; our shared format uses "user"/"assistant".
        gemini_contents = []
        for msg in history:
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

        # response.text is None when Gemini's safety filters block the output or
        # the model returns an empty candidates list. Passing None to
        # _parse_thinking_and_message() causes "expected string, got NoneType".
        # Raise here so the retry loop in ChatRoom catches it and reports a clean error.
        if raw_text is None:
            finish_reason = "unknown"
            if response.candidates:
                finish_reason = str(response.candidates[0].finish_reason)
            raise ValueError(
                f"Gemini returned no text content (finish_reason: {finish_reason}). "
                "Response may have been blocked by safety filters."
            )

        # Gemini usage metadata lives in response.usage_metadata
        input_tokens = response.usage_metadata.prompt_token_count
        output_tokens = response.usage_metadata.candidates_token_count

        thinking, message = _parse_thinking_and_message(raw_text)
        return AgentResponse(
            thinking=thinking,
            message=message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
        )


def build_agents(config, thinking_enabled: bool) -> list[Agent]:
    """
    Construct all three provider agents from the loaded Config.

    Args:
        config: The top-level Config dataclass (from village/config.py).
        thinking_enabled: Whether to request chain-of-thought blocks.

    Returns:
        List of Agent subclass instances in round-robin order: [haiku, gpt4o_mini, gemini_flash].

    Why:
        Centralizing agent construction here (rather than in main.py) keeps main.py
        thin. The order of the returned list defines turn order in the session.
    """
    agent_configs = config.agents
    return [
        ClaudeAgent(agent_configs["haiku"], thinking_enabled),
        OpenAIAgent(agent_configs["gpt4o_mini"], thinking_enabled),
        GeminiAgent(agent_configs["gemini_flash"], thinking_enabled),
    ]
