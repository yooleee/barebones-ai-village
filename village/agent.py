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


def _parse_complete_vote(message: str) -> bool:
    """
    Check whether an agent's message contains a [COMPLETE] vote.

    Args:
        message: The agent's post-parsed message text (the content that goes
                 into shared history, not the raw response with [THINKING] etc.).

    Returns:
        True if the message contains the [COMPLETE] tag; False otherwise.

    Why:
        This is the detection half of the structured stopping mechanism. Agents
        include [COMPLETE] when they believe the session goal has been achieved.
        We use a regex with word boundaries to avoid false positives on words
        like "completed" or "incomplete". The tag is case-insensitive so agents
        don't need to match exact casing.
    """
    # \b ensures we match the exact tag, not substrings like "completed".
    # re.IGNORECASE allows [complete], [Complete], [COMPLETE], etc.
    return bool(re.search(r"\[COMPLETE\]", message, re.IGNORECASE))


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


def _render_structured_memory(
    personal: dict | None,
    shared: dict | None,
    window: int = 3,
) -> str:
    """
    Render structured memory (personal + shared) into a prompt-ready string.

    Args:
        personal: Agent's personal memory dict with "reflections" list, or None.
        shared: Shared consensus memory dict with "decisions" list, or None.
        window: Maximum number of past sessions to include. Older sessions are
                trimmed to keep prompt size bounded.

    Returns:
        A formatted string containing the shared decisions section and personal
        memory section, ready to embed in the system prompt.

    Why:
        Structured memory needs to be rendered into human-readable text for the
        system prompt. Shared decisions are framed as "settled — do not re-debate"
        to prevent the re-litigation problem from Phase 1. Personal memory includes
        the agent's own contributions and open questions to reinforce identity
        differentiation across sessions.
    """
    sections = []

    # --- Shared decisions ---
    if shared and shared.get("decisions"):
        # Take the most recent `window` decision entries
        recent_decisions = shared["decisions"][-window:]
        lines = ["SHARED PROJECT MEMORY (consensus decisions — final, do not re-debate):"]
        for entry in recent_decisions:
            session_label = entry.get("session", "?")
            goal_label = entry.get("goal", "Unknown goal")
            lines.append(f"[Session {session_label} — {goal_label}]")
            for item in entry.get("items", []):
                lines.append(f"  • {item}")
        sections.append("\n".join(lines))

    # --- Personal reflections ---
    if personal and personal.get("reflections"):
        # Take the most recent `window` reflection entries
        recent_reflections = personal["reflections"][-window:]
        lines = ["YOUR PERSONAL MEMORY:"]
        for entry in recent_reflections:
            session_label = entry.get("session", "?")
            goal_label = entry.get("goal", "Unknown goal")
            lines.append(f"[Session {session_label} — {goal_label}]")
            lines.append(f"  Summary: {entry.get('summary', 'N/A')}")
            lines.append(f"  Your contributions: {entry.get('my_contributions', 'N/A')}")
            open_qs = entry.get("open_questions", [])
            if open_qs:
                lines.append(f"  Open questions: {', '.join(open_qs)}")
        sections.append("\n".join(lines))

    if not sections:
        return "No prior sessions."

    return "\n\n".join(sections)


def _build_system_prompt(
    persona: str,
    goal: str,
    personal_memory: dict | None = None,
    shared_memory: dict | None = None,
    thinking_enabled: bool = True,
    user_input_enabled: bool = True,
    memory_history_window: int = 3,
    web_search_enabled: bool = False,
) -> str:
    """
    Assemble the per-turn system prompt from its components.

    Args:
        persona: Agent personality text from config.yaml.
        goal: Current user-set goal string.
        personal_memory: Agent's structured personal memory dict, or None.
        shared_memory: Shared consensus memory dict, or None.
        thinking_enabled: Whether to include the [THINKING]/[MESSAGE] format instruction.
        user_input_enabled: Whether the user can send messages this session. When
                            False, the prompt tells agents no user is present so they
                            stop addressing or waiting for one.
        memory_history_window: Max past sessions to render in memory section.

    Returns:
        A single string to pass as the system prompt for this turn.

    Why:
        Keeping system prompt assembly in one place (rather than duplicating it
        across three subclasses) is DRY. The structure follows:
        PERSONA → GOAL → MEMORY → USER ROLE → COMPLETION → FORMAT.

        FORMAT is always the last section because the output-format instruction
        ([THINKING]/[MESSAGE]) needs maximum recency effect — especially for
        Gemini Flash, which produced degenerate short responses when FORMAT was
        not the final instruction. USER ROLE is placed immediately before FORMAT
        so it is still prominent but does not displace the format instruction.
    """
    # Render structured memory into a prompt-ready string
    memory_section = _render_structured_memory(
        personal_memory, shared_memory, window=memory_history_window
    )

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

    # Web search instruction: only included when the feature is enabled
    web_search_instruction = ""
    if web_search_enabled:
        web_search_instruction = (
            "\n\nYou have access to web_search and read_url tools. Use web_search when "
            "the discussion would benefit from current information or evidence you "
            "don't have from memory. Use read_url to get the full content of a page "
            "from search results. Use these tools sparingly — only when you genuinely "
            "need external information to contribute meaningfully."
        )

    # COMPLETION instruction: tells agents how to signal they believe the
    # session goal is fully achieved. Placed before FORMAT so FORMAT remains
    # the very last instruction (recency effect for output structure).
    completion_instruction = (
        "\n\nCOMPLETION: If you believe the group has fully achieved the session goal — "
        "all key decisions made, nothing substantive left to resolve — "
        "include [COMPLETE] at the end of your message. "
        "All agents must include [COMPLETE] in the same round for the session to end early."
    )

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
        f"{web_search_instruction}"
        f"{completion_instruction}"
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

    def __init__(
        self,
        config: AgentConfig,
        thinking_enabled: bool,
        user_input_enabled: bool = True,
        web_search_enabled: bool = False,
    ) -> None:
        self.config = config
        self.thinking_enabled = thinking_enabled
        self.user_input_enabled = user_input_enabled
        self.web_search_enabled = web_search_enabled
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
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
    ) -> AgentResponse:
        """
        Generate a response given the current conversation history and context.

        Args:
            history: List of {"role": str, "content": str} dicts representing
                     the shared group chat so far.
            goal: Current user-set goal string.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.

        Returns:
            AgentResponse with thinking, message, token counts, and model ID.
        """
        ...

    def build_system_prompt(
        self,
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
    ) -> str:
        """
        Convenience wrapper — builds the system prompt using this agent's persona.

        Args:
            goal: Current session goal.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.

        Returns:
            Assembled system prompt string.

        Why:
            Each subclass calls this instead of duplicating the assembly logic.
        """
        return _build_system_prompt(
            persona=self.config.persona,
            goal=goal,
            personal_memory=personal_memory,
            shared_memory=shared_memory,
            thinking_enabled=self.thinking_enabled,
            user_input_enabled=self.user_input_enabled,
            web_search_enabled=self.web_search_enabled,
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

    def __init__(
        self,
        config: AgentConfig,
        thinking_enabled: bool,
        user_input_enabled: bool = True,
        web_search_enabled: bool = False,
    ) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled, web_search_enabled)
        # anthropic.Anthropic() reads ANTHROPIC_API_KEY from the environment automatically
        self._client = anthropic.Anthropic()

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
    ) -> AgentResponse:
        """
        Call the Anthropic Messages API and return a standardized AgentResponse.

        Supports single-step tool use: if web_search_enabled is True and the
        model returns a tool_use block, we execute the tool and make a second
        API call with the result.

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.

        Returns:
            AgentResponse parsed from the Anthropic API response.

        Why:
            max_tokens=1024 is a hard ceiling per call — without it, Anthropic's
            API will reject the request. 1024 is generous for a ≤150-word message
            plus a thinking block, while staying well inside the token budget.
        """
        from village.tools import ANTHROPIC_TOOLS, _execute_tool

        system_prompt = self.build_system_prompt(goal, personal_memory, shared_memory)

        # Only pass tools when feature is enabled — invisible otherwise
        api_kwargs: dict = {
            "model": self.model,
            "max_tokens": 1024,
            "system": system_prompt,
            "messages": history,
        }
        if self.web_search_enabled:
            api_kwargs["tools"] = ANTHROPIC_TOOLS

        response = self._client.messages.create(**api_kwargs)

        # Track cumulative tokens across potential tool-use round trips
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        # --- Single-step tool-use loop ---
        # Anthropic signals tool use via stop_reason="tool_use" and a tool_use
        # content block. We execute the tool and make one follow-up call.
        if response.stop_reason == "tool_use":
            # Find the tool_use block in the response content
            tool_block = next(
                (b for b in response.content if b.type == "tool_use"), None
            )
            if tool_block:
                from village.display import show_tool_use
                # Display the tool call so the user can see what the agent is doing
                tool_query = tool_block.input.get("query") or tool_block.input.get("url", "")
                show_tool_use(self.display_name, self.color, tool_block.name, tool_query)
                tool_result = _execute_tool(tool_block.name, tool_block.input)

                # Build the follow-up messages:
                # 1. The assistant's response (including the tool_use block)
                # 2. The tool result as a user message
                followup_messages = list(history) + [
                    {"role": "assistant", "content": response.content},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_block.id,
                                "content": tool_result,
                            }
                        ],
                    },
                ]

                # Second API call — MUST include tools param because the
                # history now contains tool_use blocks. Anthropic rejects
                # the request if tools definition is missing when tool_use
                # blocks are present in the conversation.
                response2 = self._client.messages.create(
                    model=self.model,
                    max_tokens=1024,
                    system=system_prompt,
                    messages=followup_messages,
                    tools=ANTHROPIC_TOOLS,
                )

                input_tokens += response2.usage.input_tokens
                output_tokens += response2.usage.output_tokens
                response = response2

        # Extract text from the final response
        raw_text = next(
            (b.text for b in response.content if hasattr(b, "text")), ""
        )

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

    def __init__(
        self,
        config: AgentConfig,
        thinking_enabled: bool,
        user_input_enabled: bool = True,
        web_search_enabled: bool = False,
    ) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled, web_search_enabled)
        # openai.OpenAI() reads OPENAI_API_KEY from the environment automatically
        self._client = openai.OpenAI()

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
    ) -> AgentResponse:
        """
        Call the OpenAI Chat Completions API and return a standardized AgentResponse.

        Supports single-step tool use: if web_search_enabled is True and the
        model returns a tool_calls response, we execute the tool and make a
        second API call with the result.

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.

        Returns:
            AgentResponse parsed from the OpenAI API response.

        Why:
            OpenAI's system message must be the FIRST element in the messages list.
            We prepend it here rather than storing it in the shared history to keep
            the history clean (it would look odd to other agents to see a system
            message mid-conversation).
        """
        import json as _json
        from village.tools import OPENAI_TOOLS, _execute_tool

        system_prompt = self.build_system_prompt(goal, personal_memory, shared_memory)

        # Prepend system message; don't mutate the original history list
        messages = [{"role": "system", "content": system_prompt}] + history

        api_kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 1024,
        }
        if self.web_search_enabled:
            api_kwargs["tools"] = OPENAI_TOOLS

        response = self._client.chat.completions.create(**api_kwargs)

        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens

        # --- Single-step tool-use loop ---
        # OpenAI signals tool use via finish_reason="tool_calls" and a
        # tool_calls list on the message object.
        choice = response.choices[0]
        if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
            tool_call = choice.message.tool_calls[0]  # single-step: first call only
            tool_args = _json.loads(tool_call.function.arguments)
            from village.display import show_tool_use
            tool_query = tool_args.get("query") or tool_args.get("url", "")
            show_tool_use(self.display_name, self.color, tool_call.function.name, tool_query)
            tool_result = _execute_tool(tool_call.function.name, tool_args)

            # Build follow-up messages with the assistant's tool call and the result
            followup_messages = messages + [
                choice.message,  # assistant message with tool_calls
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                },
            ]

            response2 = self._client.chat.completions.create(
                model=self.model,
                messages=followup_messages,
                max_tokens=1024,
                tools=OPENAI_TOOLS,
            )

            input_tokens += response2.usage.prompt_tokens
            output_tokens += response2.usage.completion_tokens
            choice = response2.choices[0]

        raw_text = choice.message.content or ""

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
    Agent adapter for Google's Gemini models (gemini-2.5-flash).

    Why:
        The google-genai SDK has a different API shape: you configure
        the model object with a system instruction at construction time, then
        call generate_content() with a list of Content objects. This subclass
        handles that translation.
    """

    def __init__(
        self,
        config: AgentConfig,
        thinking_enabled: bool,
        user_input_enabled: bool = True,
        web_search_enabled: bool = False,
    ) -> None:
        super().__init__(config, thinking_enabled, user_input_enabled, web_search_enabled)
        # google-genai SDK uses a Client object (unlike the old genai.configure() global).
        # The Client reads GOOGLE_API_KEY from the environment automatically.
        self._client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
    ) -> AgentResponse:
        """
        Call the Google Generative AI API and return a standardized AgentResponse.

        Supports single-step tool use via Gemini's function calling API.
        Tool-use extension messages bypass _collapse_consecutive_roles() because
        they already follow strict alternation (model function_call → user
        function_response).

        Args:
            history: Shared group chat history as list of role/content dicts.
            goal: Current session goal.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.

        Returns:
            AgentResponse parsed from the Gemini API response.

        Why:
            The new google-genai SDK (replacing the deprecated google-generativeai)
            uses client.models.generate_content() with a GenerateContentConfig for
            the system instruction. Gemini uses "user"/"model" roles instead of
            "user"/"assistant" — we translate those here.
        """
        from village.tools import _execute_tool

        system_prompt = self.build_system_prompt(goal, personal_memory, shared_memory)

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

        # Build Gemini tool declarations when web search is enabled
        gemini_tools = None
        if self.web_search_enabled:
            gemini_tools = [
                genai_types.Tool(function_declarations=[
                    genai_types.FunctionDeclaration(
                        name="web_search",
                        description=(
                            "Search the web for current information. Use when the "
                            "discussion would benefit from up-to-date facts or evidence."
                        ),
                        parameters=genai_types.Schema(
                            type="OBJECT",
                            properties={
                                "query": genai_types.Schema(
                                    type="STRING",
                                    description="The search query to look up.",
                                ),
                            },
                            required=["query"],
                        ),
                    ),
                    genai_types.FunctionDeclaration(
                        name="read_url",
                        description=(
                            "Read the full content of a web page as clean Markdown."
                        ),
                        parameters=genai_types.Schema(
                            type="OBJECT",
                            properties={
                                "url": genai_types.Schema(
                                    type="STRING",
                                    description="The full URL to read.",
                                ),
                            },
                            required=["url"],
                        ),
                    ),
                ])
            ]

        # The system instruction is passed via GenerateContentConfig, not as a message.
        config_kwargs: dict = {
            "system_instruction": system_prompt,
            "max_output_tokens": 1024,
        }
        if gemini_tools:
            config_kwargs["tools"] = gemini_tools

        response = self._client.models.generate_content(
            model=self.model,
            contents=gemini_contents,
            config=genai_types.GenerateContentConfig(**config_kwargs),
        )

        # Track cumulative tokens
        input_tokens = response.usage_metadata.prompt_token_count or 0
        output_tokens = response.usage_metadata.candidates_token_count or 0

        # --- Single-step tool-use loop ---
        # Check if the response contains a function_call part
        has_function_call = False
        function_call_part = None
        if response.candidates and response.candidates[0].content:
            for part in response.candidates[0].content.parts:
                if hasattr(part, "function_call") and part.function_call:
                    has_function_call = True
                    function_call_part = part.function_call
                    break

        if has_function_call and function_call_part:
            tool_name = function_call_part.name
            tool_args = dict(function_call_part.args) if function_call_part.args else {}
            from village.display import show_tool_use
            tool_query = tool_args.get("query") or tool_args.get("url", "")
            show_tool_use(self.display_name, self.color, tool_name, tool_query)
            tool_result = _execute_tool(tool_name, tool_args)

            # Append the model's function call and the function response to contents.
            # These bypass _collapse_consecutive_roles because they already follow
            # strict model/user alternation.
            gemini_contents.append(response.candidates[0].content)
            gemini_contents.append(
                genai_types.Content(
                    role="user",
                    parts=[genai_types.Part.from_function_response(
                        name=tool_name,
                        response={"result": tool_result},
                    )],
                )
            )

            response2 = self._client.models.generate_content(
                model=self.model,
                contents=gemini_contents,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            )

            input_tokens += response2.usage_metadata.prompt_token_count or 0
            output_tokens += response2.usage_metadata.candidates_token_count or 0
            response = response2

        raw_text = response.text

        # response.text is None when Gemini returns an empty or blocked response.
        if raw_text is None:
            diag = _build_gemini_diagnostic(response, gemini_contents)
            raise ValueError(
                f"Gemini returned no text content.\n{diag}"
            )

        thinking, message = _parse_thinking_and_message(raw_text)
        return AgentResponse(
            thinking=thinking,
            message=message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
        )


def build_agents(
    config,
    thinking_enabled: bool,
    user_input_enabled: bool = True,
    web_search_enabled: bool = False,
) -> list[Agent]:
    """
    Construct all three provider agents from the loaded Config.

    Args:
        config: The top-level Config dataclass (from village/config.py).
        thinking_enabled: Whether to request chain-of-thought blocks.
        user_input_enabled: Whether the user can send messages. Passed into each
                            agent's system prompt so the USER ROLE instruction
                            matches the actual session mode.
        web_search_enabled: Whether agents can use web_search and read_url tools.
                            When False, no tools are passed to any provider API.

    Returns:
        List of Agent subclass instances in round-robin order: [haiku, gpt4o_mini, gemini_flash].

    Why:
        Centralizing agent construction here (rather than in main.py) keeps main.py
        thin. The order of the returned list defines turn order in the session.
    """
    agent_configs = config.agents
    return [
        ClaudeAgent(agent_configs["haiku"], thinking_enabled, user_input_enabled, web_search_enabled),
        OpenAIAgent(agent_configs["gpt4o_mini"], thinking_enabled, user_input_enabled, web_search_enabled),
        GeminiAgent(agent_configs["gemini_flash"], thinking_enabled, user_input_enabled, web_search_enabled),
    ]
