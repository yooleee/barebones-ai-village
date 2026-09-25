# =============================================================================
# village/agent.py
# -----------------------------------------------------------------------------
# Responsible for: Wrapping three provider SDKs behind one shared interface.
# Role in project: ChatRoom calls agent.generate() and gets back AgentResponse
#                  regardless of which provider is underneath. This is the
#                  Adapter pattern — provider-specific details are isolated here.
# Assumptions: API keys are already loaded into environment variables before
#              any Agent is instantiated (handled by main.py via python-dotenv).
# Dependencies: anthropic, openai, and google-genai SDKs must be installed.
# =============================================================================

from __future__ import annotations

from hashlib import sha256

import inspect
import json
import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

import anthropic
import openai
from google import genai
from google.genai import types as genai_types

from experiment.recorder import RecorderStateError, RunBundleRecorder, content_sha256
from experiment.schema import EventType, JsonValue, ModelOperationPurpose
from village.config import AgentConfig, Config
from village.memory import MemoryContextError, MemoryContribution, prepare_memory_contribution, observed_retrieval, strict_memory_evidence


CostEstimator = Callable[[str, int, int], float]
UsageRecorder = Callable[[str, int, int, ModelOperationPurpose], None]
ToolBudgetGate = Callable[[], bool]
ToolUsageRecorder = Callable[[int], None]
ModelBudgetGate = Callable[[str, ModelOperationPurpose], bool]
ContextBudgetGate = Callable[[int, int], bool]
TOOL_RESULT_RECORD_LIMIT = 8_000


class ResponseFormat(str, Enum):
    """Classify how faithfully a provider response followed the text protocol.

    Why:
        Normalized text is convenient for orchestration, but silently repairing a
        malformed response destroys evidence needed for later reliability studies.
        This status keeps that distinction observable in the session log.
    """

    STRUCTURED = "structured"
    MESSAGE_ONLY = "message_only"
    PLAIN = "plain"
    RECOVERED = "recovered"
    MALFORMED = "malformed"


class BudgetGateError(RuntimeError):
    """Base class for a deterministic pre-operation budget rejection."""


class ToolBudgetExceededError(BudgetGateError):
    """Report that a formal run has no remaining tool allowance."""


class ModelBudgetExceededError(BudgetGateError):
    """Report that a model purpose bucket is exhausted before a provider call."""


class ContextBudgetExceededError(BudgetGateError):
    """Report that a tool follow-up would exceed its model-visible byte cap."""


@dataclass(frozen=True)
class ParsedModelText:
    """Hold normalized response sections together with parsing provenance."""

    thinking: str | None
    message: str
    response_format: ResponseFormat
    raw_response: str | None = None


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
        response_format: Classification of the provider's response envelope.
        raw_response: Original provider text when parsing required recovery or
                      the response was malformed. Otherwise None.
        model_operation_ids: Provider-call IDs contributing to this response.
        usage_accounted: Whether usage was already recorded per provider call.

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
    response_format: ResponseFormat = ResponseFormat.PLAIN
    raw_response: str | None = None
    model_operation_ids: list[str] = field(default_factory=list)
    usage_accounted: bool = False

    @property
    def total_tokens(self) -> int:
        """Sum of input and output tokens for budget tracking."""
        return self.input_tokens + self.output_tokens


class CandidateControlAction(str, Enum):
    """Name the only two state changes an agent may make to its approval."""

    APPROVE = "approve"
    WITHDRAW = "withdraw"


@dataclass(frozen=True)
class CandidateControl:
    """Hold one unambiguous artifact-bound control parsed from an agent message."""

    action: CandidateControlAction
    artifact_id: str
    sha256: str


@dataclass(frozen=True)
class ReuseArtifactControl:
    """Hold one exact source-bound reuse request parsed from an agent message."""

    logical_reference: str
    artifact_id: str
    sha256: str


@dataclass(frozen=True)
class ContextByteUsage:
    """Measure model-visible prompt components in deterministic UTF-8 bytes."""

    total_bytes: int
    fixed_instruction_bytes: int
    task_context_bytes: int
    history_bytes: int
    memory_bytes: int
    memory_rendered_bytes: int = 0

_OPENING_MARKER_RE = re.compile(r"\[\s*(THINKING|MESSAGE)\s*\](?:\s*:)?", re.IGNORECASE)
_CLOSING_MARKER_RE = re.compile(r"\[\s*/\s*(THINKING|MESSAGE)\s*\]", re.IGNORECASE)
_CONTROL_UUID_PATTERN = (
    r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12}"
)


def _clean_section(text: str) -> str:
    """Remove leaked protocol markers from a confidently identified section."""
    return _CLOSING_MARKER_RE.sub("", text).strip()


def _parse_model_text(
    raw_text: str,
    *,
    thinking_expected: bool,
    formal_task: bool = False,
) -> ParsedModelText:
    """Parse response sections while preserving evidence of imperfect formatting.

    Args:
        raw_text: Full text returned by a model provider.
        thinking_expected: Whether the system prompt requested both protocol sections.
        formal_task: Preserve the whole response for strict cooperative action parsing.

    Returns:
        Normalized thinking and message text, a format classification, and the
        original text when normalization or malformed handling must remain auditable.

    Why:
        Historical sessions contain case variants, optional colons, closing tags,
        and one mistaken ``[/MESSAGE]`` separator. The parser recovers only splits
        that are unambiguous. Ambiguous text remains intact as the message.
    """
    stripped = raw_text.strip()
    if formal_task:
        # Never let legacy section recovery discard a formal action's prefix.
        return ParsedModelText(None, stripped, ResponseFormat.PLAIN)
    markers = list(_OPENING_MARKER_RE.finditer(stripped))
    thinking_markers = [m for m in markers if m.group(1).upper() == "THINKING"]
    message_markers = [m for m in markers if m.group(1).upper() == "MESSAGE"]

    if message_markers:
        message_marker = message_markers[0]
        prior_thinking = [m for m in thinking_markers if m.start() < message_marker.start()]

        if prior_thinking:
            thinking_marker = prior_thinking[0]
            thinking = _clean_section(
                stripped[thinking_marker.end():message_marker.start()]
            )
            message = _clean_section(stripped[message_marker.end():])
            canonical = (
                stripped.startswith("[THINKING]")
                and thinking_marker.group(0) == "[THINKING]"
                and message_marker.group(0) == "[MESSAGE]"
                and len(thinking_markers) == 1
                and len(message_markers) == 1
                and not _CLOSING_MARKER_RE.search(stripped)
            )
            response_format = (
                ResponseFormat.STRUCTURED if canonical else ResponseFormat.RECOVERED
            )
            return ParsedModelText(
                thinking=thinking,
                message=message,
                response_format=response_format,
                raw_response=None if canonical else stripped,
            )

        if len(message_markers) == 1 and not thinking_markers:
            message = _clean_section(stripped[message_marker.end():])
            canonical = (
                stripped.startswith("[MESSAGE]")
                and message_marker.group(0) == "[MESSAGE]"
                and not _CLOSING_MARKER_RE.search(stripped)
            )
            response_format = (
                ResponseFormat.MESSAGE_ONLY if canonical else ResponseFormat.RECOVERED
            )
            return ParsedModelText(
                thinking=None,
                message=message,
                response_format=response_format,
                raw_response=None if canonical else stripped,
            )

        return ParsedModelText(
            thinking=None,
            message=stripped,
            response_format=ResponseFormat.MALFORMED,
            raw_response=stripped,
        )

    # One historical response used [/MESSAGE] as the separator after [THINKING].
    # Recover that exact shape because the intended boundary is unambiguous.
    if len(thinking_markers) == 1:
        thinking_marker = thinking_markers[0]
        wrong_separator = re.search(r"\[\s*/\s*MESSAGE\s*\]", stripped, re.IGNORECASE)
        if wrong_separator and wrong_separator.start() > thinking_marker.end():
            return ParsedModelText(
                thinking=_clean_section(
                    stripped[thinking_marker.end():wrong_separator.start()]
                ),
                message=_clean_section(stripped[wrong_separator.end():]),
                response_format=ResponseFormat.RECOVERED,
                raw_response=stripped,
            )

    response_format = (
        ResponseFormat.MALFORMED
        if thinking_expected or markers or _CLOSING_MARKER_RE.search(stripped)
        else ResponseFormat.PLAIN
    )
    return ParsedModelText(
        thinking=None,
        message=stripped,
        response_format=response_format,
        raw_response=stripped if response_format is ResponseFormat.MALFORMED else None,
    )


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
    parsed = _parse_model_text(raw_text, thinking_expected=True)
    return parsed.thinking, parsed.message


def _parse_complete_vote(message: str) -> bool:
    """
    Check whether an agent ends its message with an explicit [COMPLETE] vote.

    Args:
        message: The agent's post-parsed message text (the content that goes
                 into shared history, not the raw response with [THINKING] etc.).

    Returns:
        True for an unquoted terminal tag on its own line or after a finished,
        nonconditional prose sentence. Matching ignores case and permits bold tags.

    Why:
        Ordinary discussions should not continue merely because a final vote shares
        a line with prose. This bounded syntax check does not infer agreement from
        natural language. Quoted, conditional, and nonterminal mentions remain nonvotes.
    """
    text = message.rstrip()
    match = re.search(r"(?:\*\*)?\[COMPLETE\](?:\*\*)?\Z", text, re.IGNORECASE)
    if match is None:
        return False
    prefix = text[:match.start()]
    line = prefix.rsplit("\n", 1)[-1]
    # An unfinished Markdown fence or blockquote is quoted content, not a vote.
    if len(re.findall(r"(?m)^\s*(?:```|~~~)", prefix)) % 2 or line.lstrip().startswith(">"):
        return False
    if not line.strip():
        return True
    if not re.search(r"[.!]\s+$", line):
        return False
    # Conservatively reject conditional closing sentences without interpreting intent.
    sentence = re.split(r"[.!?]\s+", line.rstrip()[:-1])[-1]
    if re.search(r"\b(?:if|unless|until|would|could)\b", sentence, re.IGNORECASE):
        return False
    return not any(mark in line for mark in ('"', "“", "”", "`"))


def _parse_candidate_control(message: str) -> CandidateControl | None:
    """Parse one exact whole-message candidate approval or withdrawal control.

    Args:
        message: Post-parsed agent message committed to shared history.

    Returns:
        The attributed control, or None for prose, quotes, conditions, and code blocks.

    Why:
        Artifact completion must bind the generating agent to immutable runtime
        identity. A strict whole-message grammar avoids treating examples or
        discussion of the protocol as an approval.
    """
    lines = [line for line in message.strip().splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    final_line = lines[0].strip()
    match = re.fullmatch(
        rf"\[(APPROVE|WITHDRAW) candidate=({_CONTROL_UUID_PATTERN}) "
        r"sha256=([0-9a-f]{64})\]",
        final_line,
    )
    if match is None:
        return None
    return CandidateControl(
        action=CandidateControlAction(match.group(1).lower()),
        artifact_id=match.group(2),
        sha256=match.group(3),
    )


def _parse_reuse_artifact_control(message: str) -> ReuseArtifactControl | None:
    """Parse one exact whole-message request to reuse a bound source artifact.

    Args:
        message: Post-parsed agent message committed to shared history.

    Returns:
        The source-bound request, or None for prose, quoting, or ambiguous syntax.

    Why:
        Exact reuse is a runtime byte-copy operation rather than model generation.
        Requiring a logical slot, artifact UUID, and hash attributes that decision
        to one agent without allowing a loose mention to trigger state changes.
    """
    lines = [line for line in message.strip().splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    match = re.fullmatch(
        rf"\[REUSE_ARTIFACT reference=([^\s\[\]]+) "
        rf"artifact=({_CONTROL_UUID_PATTERN}) sha256=([0-9a-f]{{64}})\]",
        lines[0].strip(),
    )
    if match is None:
        return None
    return ReuseArtifactControl(
        logical_reference=match.group(1),
        artifact_id=match.group(2),
        sha256=match.group(3),
    )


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
    return prepare_memory_contribution(
        "legacy-render", personal, shared, window=window,
    ).text


def _build_system_prompt(
    persona: str,
    goal: str,
    personal_memory: dict | None = None,
    shared_memory: dict | None = None,
    thinking_enabled: bool = True,
    user_input_enabled: bool = True,
    memory_history_window: int = 3,
    web_search_enabled: bool = False,
    task_context: str | None = None,
    include_completion: bool = True,
    response_instruction: str | None = None,
    memory_contribution: MemoryContribution | None = None,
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
        task_context: Pre-rendered authoritative task contract shared by all agents.
        include_completion: Whether conversation completion controls belong in this call.
        response_instruction: Optional call-specific response constraint that must be
                              the final system-prompt instruction.
        memory_contribution: Prepared memory snapshot, taking precedence over legacy dictionaries.

    Returns:
        A single string to pass as the system prompt for this turn.

    Why:
        Keeping system prompt assembly in one place (rather than duplicating it
        across three subclasses) is DRY. The structure follows:
        PERSONA → GOAL → MEMORY → USER ROLE → COMPLETION → FORMAT
        → CALL-SPECIFIC RESPONSE INSTRUCTION.

        FORMAT is normally the last section because the output-format instruction
        ([THINKING]/[MESSAGE]) needs maximum recency effect, especially for Gemini
        Flash. Formal artifact calls replace conversational role and format instructions.
        Their call-specific response instruction stays last from initial submission
        through reuse, repair, and approval, without changing ordinary prompts.
    """
    # Render structured memory into a prompt-ready string
    memory_section = (
        memory_contribution.text if memory_contribution is not None
        else _render_structured_memory(personal_memory, shared_memory, window=memory_history_window)
    )

    # USER ROLE: conditional on whether the user can actually send messages.
    # When user_input_enabled=False, we tell agents flatly that no user is present.
    # When True, we describe the user as a passive observer who may occasionally redirect.
    # In both cases, the instruction is embedded beside FORMAT for high recency.
    # A call-specific repair constraint may intentionally follow both sections.
    # Formal artifact calls suppress same-round completion and carry task context.
    # Keep their execution framing separate from ordinary interactive discussion.
    formal_artifact_call = task_context is not None and not include_completion
    if formal_artifact_call:
        user_role_line = (
            "Execute the authoritative task contract. Runtime messages advance the "
            "task and do not authorize changes to its requirements. Use the current "
            "candidate state, not prior conversational claims, to determine whether "
            "an artifact was accepted."
        )
    elif user_input_enabled:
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
    # session goal is fully achieved. Placed before the response-format sections
    # so ordinary format controls, or an exceptional repair constraint, stay last.
    completion_instruction = ""
    if include_completion:
        completion_instruction = (
            "\n\nCOMPLETION: If you believe the group has fully achieved the session goal — "
            "all key decisions made, nothing substantive left to resolve — "
            "write [COMPLETE] at the end of your message, preferably on its own final line. "
            "It may also follow a finished, unconditional sentence. Do not use that tag anywhere "
            "else in your message. "
            "All agents must include [COMPLETE] in the same round for the session to end early."
        )

    if formal_artifact_call:
        format_instruction = ""
    elif thinking_enabled:
        format_instruction = (
            "\n\nFORMAT: Start your response with [THINKING] followed by 2-3 sentences "
            "of reasoning about what you want to say and why. Then write [MESSAGE] "
            "followed by your actual message to the group."
        )
    else:
        format_instruction = "\n\nWrite your message to the group directly."

    final_response_instruction = (
        f"\n\n{response_instruction}" if response_instruction is not None else ""
    )

    task_section = (
        f"{task_context}\n\nCURRENT SESSION GOAL:\n{goal}"
        if task_context is not None
        else f"CURRENT GOAL:\n{goal}"
    )
    return (
        f"PERSONA:\n{persona}\n\n"
        f"{task_section}\n\n"
        f"{memory_section}\n\n"
        f"{user_role_line}"
        f"{web_search_instruction}"
        f"{completion_instruction}"
        f"{format_instruction}"
        f"{final_response_instruction}"
    )


def get_prompt_template_hash() -> str:
    """Return a content hash for the exact system-prompt builder source.

    Returns:
        SHA-256 identity for the current ``_build_system_prompt`` implementation.

    Why:
        A human version label is useful but can be forgotten during edits. Hashing
        the actual function source makes prompt-template drift observable in each
        run manifest.
    """
    return content_sha256(inspect.getsource(_build_system_prompt))


class Agent(ABC):
    """
    Abstract base class for all provider-specific agent adapters.

    Args:
        config: AgentConfig dataclass with model, persona, color, etc.
        thinking_enabled: Whether to request [THINKING] blocks in responses.
        user_input_enabled: Whether the prompt should describe an active user role.
        web_search_enabled: Whether provider tool definitions should be available.
        memory_history_window: Maximum prior sessions rendered into the prompt.
        recorder: Optional durable event sink for provider and tool operations.
        cost_estimator: Authoritative per-operation price calculator.
        usage_recorder: Authoritative per-operation token accounting callback.
        memory_root: Optional root used in provider-operation memory provenance.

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
        memory_history_window: int = 3,
        recorder: RunBundleRecorder | None = None,
        cost_estimator: CostEstimator | None = None,
        usage_recorder: UsageRecorder | None = None,
        tool_budget_gate: ToolBudgetGate | None = None,
        tool_usage_recorder: ToolUsageRecorder | None = None,
        model_budget_gate: ModelBudgetGate | None = None,
        context_budget_gate: ContextBudgetGate | None = None,
        memory_root: str | Path | None = None,
    ) -> None:
        self.config = config
        self.thinking_enabled = thinking_enabled
        self.user_input_enabled = user_input_enabled
        self.web_search_enabled = web_search_enabled
        self.memory_history_window = memory_history_window
        self._memory_root = Path(memory_root) if memory_root is not None else None
        if recorder is not None and cost_estimator is None:
            raise ValueError("A recorded agent requires a cost estimator.")
        if recorder is not None and usage_recorder is None:
            raise ValueError("A recorded agent requires a usage recorder.")
        self._recorder = recorder
        self._cost_estimator = cost_estimator
        self._usage_recorder = usage_recorder
        self._tool_budget_gate = tool_budget_gate
        self._tool_usage_recorder = tool_usage_recorder
        self._model_budget_gate = model_budget_gate
        self._context_budget_gate = context_budget_gate
        self._operation_purposes: dict[str, ModelOperationPurpose] = {}
        # Expose frequently accessed fields directly to avoid config.config.name chains
        self.name = config.name
        self.display_name = config.display_name
        self.model = config.model
        self.color = config.color

    def _start_model_operation(
        self,
        *,
        purpose: ModelOperationPurpose,
        retry_attempt: int,
        input_messages: list[dict],
        system_prompt: str,
        memory_item_references: list[dict[str, JsonValue]],
        parent_operation_id: str | None = None,
        memory_rendered_bytes: int | None = None,
        memory_contribution: MemoryContribution | None = None,
    ) -> str:
        """Record intent before a provider call and return its operation ID.

        Args:
            purpose: Lifecycle reason for this paid call.
            retry_attempt: One-based ChatRoom attempt number.
            input_messages: Canonical application-level messages for the call.
            system_prompt: Exact locally generated system instruction.
            memory_item_references: Exact stored items rendered in the prompt.
            parent_operation_id: Initial call that requested a tool follow-up.
            memory_rendered_bytes: Optional exact rendered-memory size, separate from the legacy gate.
            memory_contribution: Exact snapshot and retrieval identity used by this provider call.

        Returns:
            A fresh operation UUID shared by start and terminal events.

        Why:
            Writing the start event before invoking the SDK is the fail-closed
            boundary that prevents unrecorded paid calls.
        """
        operation_id = str(uuid4())
        if (
            self._model_budget_gate is not None
            and not self._model_budget_gate(self.name, purpose)
        ):
            raise ModelBudgetExceededError(
                f"{purpose.value} budget exhausted before provider call."
            )
        if self._context_budget_gate is not None and parent_operation_id is not None:
            history_bytes = len(
                json.dumps(
                    input_messages,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                ).encode("utf-8")
            )
            total_bytes = len(system_prompt.encode("utf-8")) + history_bytes
            if not self._context_budget_gate(total_bytes, 0):
                raise ContextBudgetExceededError(
                    "Tool follow-up context exceeds the formal byte budget."
                )
        application = {}
        if strict_memory_evidence(self._recorder):
            if memory_contribution is None:
                raise RecorderStateError("Provider call lacks memory application evidence.")
            application = {"memory_application": {
                "mode": "retrieved" if memory_contribution.operation_id is not None else "lifecycle_skip",
                "operation_id": memory_contribution.operation_id,
                "text": memory_contribution.text,
                "sha256": sha256(memory_contribution.text.encode("utf-8")).hexdigest(),
            }}
        self._operation_purposes[operation_id] = purpose
        if self._recorder is not None:
            tools = (
                [
                    {"name": "web_search", "version": "phase_2a"},
                    {"name": "read_url", "version": "phase_2a"},
                ]
                if self.web_search_enabled
                else []
            )
            self._recorder.record_event(
                EventType.MODEL_OPERATION_STARTED,
                {
                    "purpose": purpose.value,
                    "retry_attempt": retry_attempt,
                    "provider": self.config.provider,
                    "model_id": self.model,
                    "input_messages": input_messages,
                    "system_prompt": system_prompt,
                    "system_prompt_hash": content_sha256(system_prompt),
                    "memory_item_references": memory_item_references,
                    **application,
                    **(
                        {"memory_rendered_bytes": memory_rendered_bytes}
                        if memory_rendered_bytes is not None else {}
                    ),
                    "enabled_tools": tools,
                    "parent_operation_id": parent_operation_id,
                },
                actor_id=self.name,
                operation_id=operation_id,
            )
        return operation_id

    def _call_provider(self, operation_id: str, call: Callable[[], Any]) -> Any:
        """Execute one SDK call and record a safe failure if it raises.

        Args:
            operation_id: ID returned by ``_start_model_operation``.
            call: Zero-argument function that performs the provider request.

        Returns:
            The provider SDK response object.

        Why:
            One shared exception boundary guarantees failed calls never receive
            invented usage regardless of provider adapter.
        """
        try:
            return call()
        except Exception as exc:
            self._operation_purposes.pop(operation_id, None)
            if self._recorder is not None:
                self._recorder.record_event(
                    EventType.MODEL_OPERATION_FAILED,
                    {
                        "exception_category": type(exc).__name__,
                        "safe_message": str(exc)[:500],
                    },
                    actor_id=self.name,
                    operation_id=operation_id,
                )
            raise

    def _finish_model_operation(
        self,
        operation_id: str,
        *,
        input_tokens: int,
        output_tokens: int,
        raw_text: str | None,
        normalized_output: str | None,
        response_format: str,
        finish_metadata: dict[str, JsonValue],
    ) -> None:
        """Record authoritative usage and normalized output for a completed call.

        Args:
            operation_id: ID shared with the call's start event.
            input_tokens: Provider-reported input usage.
            output_tokens: Provider-reported output usage.
            raw_text: Provider text when available.
            normalized_output: Application-level output when one was produced.
            response_format: Parser or tool-request classification.
            finish_metadata: Bounded provider finish fields already available.

        Returns:
            None.

        Why:
            Per-call usage must be persisted before ChatRoom aggregates the
            response for its existing accounting path.
        """
        purpose = self._operation_purposes.pop(
            operation_id, ModelOperationPurpose.CONVERSATION
        )
        if self._recorder is None and self._usage_recorder is None:
            return
        estimated_cost = (
            self._cost_estimator(self.name, input_tokens, output_tokens)
            if self._cost_estimator is not None
            else None
        )
        recording_error: Exception | None = None
        try:
            if self._recorder is not None:
                self._recorder.record_event(
                    EventType.MODEL_OPERATION_FINISHED,
                    {
                        "provider": self.config.provider,
                        "model_id": self.model,
                        "raw_text": raw_text,
                        "normalized_output": normalized_output,
                        "response_format": response_format,
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "estimated_cost_usd": estimated_cost,
                        "pricing_snapshot_reference": "manifest.pricing",
                        "finish_metadata": finish_metadata,
                    },
                    actor_id=self.name,
                    operation_id=operation_id,
                )
        except Exception as exc:
            recording_error = exc

        # The provider call has already happened. Account for its real usage even
        # when persisting the terminal event failed, then preserve that failure.
        if self._usage_recorder is not None:
            self._usage_recorder(
                self.name, input_tokens, output_tokens, purpose
            )
        if recording_error is not None:
            raise recording_error

    def _execute_tool_operation(
        self,
        *,
        tool_name: str,
        arguments: dict[str, JsonValue],
        requested_by_operation_id: str,
        execute: Callable[[str, dict], str],
    ) -> str:
        """Execute one current tool call with bounded observable records.

        Args:
            tool_name: Validated provider-requested tool name.
            arguments: Parsed JSON arguments supplied to the tool.
            requested_by_operation_id: Model call that requested this tool.
            execute: Current tool dispatcher.

        Returns:
            Full local tool result passed to the follow-up model call.

        Why:
            The model needs the full local result, while the durable event uses
            a bounded excerpt plus a full-result hash to control record growth.
        """
        if self._tool_budget_gate is not None and not self._tool_budget_gate():
            raise ToolBudgetExceededError("Tool budget exhausted before execution.")
        operation_id = str(uuid4())
        if self._recorder is not None:
            self._recorder.record_event(
                EventType.TOOL_OPERATION_STARTED,
                {
                    "tool_name": tool_name,
                    "arguments": arguments,
                    "requested_by_operation_id": requested_by_operation_id,
                },
                actor_id=self.name,
                operation_id=operation_id,
            )
        started = time.perf_counter()
        try:
            result = execute(tool_name, arguments)
        except Exception as exc:
            if self._recorder is not None:
                self._recorder.record_event(
                    EventType.TOOL_OPERATION_FAILED,
                    {
                        "tool_name": tool_name,
                        "exception_category": type(exc).__name__,
                        "safe_message": str(exc)[:500],
                        "latency_seconds": time.perf_counter() - started,
                    },
                    actor_id=self.name,
                    operation_id=operation_id,
                )
            raise
        if self._tool_usage_recorder is not None:
            self._tool_usage_recorder(len(result.encode("utf-8")))
        if self._recorder is not None:
            self._recorder.record_event(
                EventType.TOOL_OPERATION_FINISHED,
                {
                    "tool_name": tool_name,
                    "result_text": result[:TOOL_RESULT_RECORD_LIMIT],
                    "result_sha256": content_sha256(result),
                    "result_truncated": len(result) > TOOL_RESULT_RECORD_LIMIT,
                    "latency_seconds": time.perf_counter() - started,
                    "requested_by_operation_id": requested_by_operation_id,
                },
                actor_id=self.name,
                operation_id=operation_id,
            )
        return result

    @abstractmethod
    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
        retry_attempt: int = 1,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
    ) -> AgentResponse:
        """
        Generate a response given the current conversation history and context.

        Args:
            history: List of {"role": str, "content": str} dicts representing
                     the shared group chat so far.
            goal: Current user-set goal string.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.
            task_context: Authoritative context for conversation calls, or None.
            purpose: Lifecycle reason for the provider call.
            retry_attempt: One-based attempt number for the logical operation.
            response_instruction: Optional final-position response constraint.

            memory_contribution: Optional prepared snapshot bound to this agent.

        Returns:
            AgentResponse with thinking, message, token counts, and model ID.
        """
        ...

    def _resolve_memory_contribution(
        self, personal: dict | None, shared: dict | None,
        contribution: MemoryContribution | None, *, record: bool = False,
    ) -> MemoryContribution:
        """Use a prepared recipient-bound snapshot or the legacy direct-call inputs.

        Args:
            personal: Legacy personal state, used only without a prepared snapshot.
            shared: Legacy shared state, used only without a prepared snapshot.
            contribution: Session-selected memory for this exact agent.
            record: Observe a direct-call selection during generation, never pure measurement.

        Returns:
            The original contribution unchanged, or a newly prepared legacy contribution.

        Why:
            Measurement and provider adapters must reject cross-agent forwarding before
            using private content. They must not reselect an already prepared snapshot.
        """
        if contribution is None:
            select = lambda: prepare_memory_contribution(
                self.name, personal, shared,
                window=self.memory_history_window, memory_root=self._memory_root,
            )
            return (observed_retrieval(select, self.name, self._recorder, purpose="legacy_adapter")
                    if record else select())
        if not isinstance(contribution, MemoryContribution) or contribution.recipient_id != self.name:
            raise MemoryContextError(
                "Memory contribution recipient mismatch.", recipient_id=self.name,
            )
        if record and strict_memory_evidence(self._recorder) and contribution.operation_id is None:
            raise MemoryContextError("Prepared memory lacks retrieval evidence.", recipient_id=self.name)
        return contribution

    def build_system_prompt(
        self,
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
    ) -> str:
        """
        Convenience wrapper — builds the system prompt using this agent's persona.

        Args:
            goal: Current session goal.
            personal_memory: Agent's structured personal memory dict, or None.
            shared_memory: Shared consensus memory dict, or None.
            task_context: Authoritative task contract for a conversation call.
            include_completion: Whether to include conversation stopping controls.
            response_instruction: Optional final-position response constraint.
            memory_contribution: Prepared snapshot, taking precedence over legacy dictionaries.

        Returns:
            Assembled system prompt string.

        Why:
            Each subclass calls this instead of duplicating the assembly logic.
        """
        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
        )
        return _build_system_prompt(
            persona=self.config.persona,
            goal=goal,
            personal_memory=personal_memory,
            shared_memory=shared_memory,
            thinking_enabled=self.thinking_enabled,
            user_input_enabled=self.user_input_enabled,
            web_search_enabled=self.web_search_enabled,
            memory_history_window=self.memory_history_window,
            task_context=task_context,
            include_completion=include_completion,
            response_instruction=response_instruction,
            memory_contribution=contribution,
        )

    def _measured_history(
        self, history: list[dict], *, task_context: str | None = None,
        include_completion: bool = True,
    ) -> list[dict]:
        """Return history used for byte accounting, preserving legacy measurement."""
        return history

    def measure_context_bytes(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
    ) -> ContextByteUsage:
        """Measure prompt components using deterministic UTF-8 byte lengths.

        Args:
            history: Shared application-level messages sent to the provider adapter.
            goal: Current task goal rendered into fixed instructions.
            personal_memory: Optional structured memory for this agent.
            shared_memory: Optional structured group memory.
            task_context: Optional authoritative formal-task context.
            include_completion: Whether legacy completion instructions are rendered.
            response_instruction: Optional final-position response constraint.
            memory_contribution: Prepared snapshot, taking precedence over legacy dictionaries.

        Returns:
            Component and total byte counts for the provider-neutral budget gate.

        Why:
            Providers tokenize differently. Canonical bytes give matched conditions a
            deterministic pre-call constraint while billed tokens remain authoritative.
        """
        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
        )
        system_prompt = self.build_system_prompt(
            goal,
            personal_memory,
            shared_memory,
            task_context=task_context,
            include_completion=include_completion,
            response_instruction=response_instruction,
            memory_contribution=contribution,
        )
        history_bytes = len(
            json.dumps(
                self._measured_history(
                    history, task_context=task_context, include_completion=include_completion,
                ),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        task_bytes = len((task_context or "").encode("utf-8"))
        memory_bytes = contribution.memory_bytes
        total_bytes = len(system_prompt.encode("utf-8")) + history_bytes
        return ContextByteUsage(
            total_bytes=total_bytes,
            fixed_instruction_bytes=max(
                0, total_bytes - history_bytes - task_bytes - memory_bytes
            ),
            task_context_bytes=task_bytes,
            history_bytes=history_bytes,
            memory_bytes=memory_bytes,
            memory_rendered_bytes=contribution.rendered_bytes,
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
        memory_history_window: int = 3,
        recorder: RunBundleRecorder | None = None,
        cost_estimator: CostEstimator | None = None,
        usage_recorder: UsageRecorder | None = None,
        tool_budget_gate: ToolBudgetGate | None = None,
        tool_usage_recorder: ToolUsageRecorder | None = None,
        model_budget_gate: ModelBudgetGate | None = None,
        context_budget_gate: ContextBudgetGate | None = None,
        memory_root: str | Path | None = None,
    ) -> None:
        super().__init__(
            config,
            thinking_enabled,
            user_input_enabled,
            web_search_enabled,
            memory_history_window,
            recorder,
            cost_estimator,
            usage_recorder,
            tool_budget_gate,
            tool_usage_recorder,
            model_budget_gate,
            context_budget_gate,
            memory_root,
        )
        # anthropic.Anthropic() reads ANTHROPIC_API_KEY from the environment automatically
        self._client = anthropic.Anthropic()

    def _measured_history(
        self, history: list[dict], *, task_context: str | None = None,
        include_completion: bool = True,
    ) -> list[dict]:
        """Return the native-thinking request history for measurement and sending.

        Args:
            history: Shared transcript, which may end in another participant's message.
            task_context: Optional formal task context, unused for this API requirement.
            include_completion: Completion mode, unused for this API requirement.
        Returns:
            Original history or a copy ending with a participant-addressing user turn.
        Why:
            Anthropic extended thinking rejects assistant prefill. The shared transcript
            must remain intact while the provider request ends with a user message.
        """
        if self.config.anthropic_thinking_budget is None or (history and history[-1]["role"] == "user"):
            return history
        return [*history, {"role": "user", "content": (
            f"Respond as {self.display_name} (participant {self.name}) under the current system instructions."
        )}]

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
        retry_attempt: int = 1,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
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
            task_context: Authoritative context used only for conversation calls.
            purpose: Lifecycle reason for the provider call.
            retry_attempt: One-based attempt number for the logical operation.
            response_instruction: Optional final-position response constraint.

            memory_contribution: Optional prepared snapshot bound to this agent.

        Returns:
            AgentResponse parsed from the Anthropic API response.

        Why:
            The configured max_tokens is a hard ceiling per call — without it, Anthropic's
            API will reject the request. 1024 is generous for a ≤150-word message
            plus a thinking block, while staying well inside the token budget.
        """
        from village.tools import ANTHROPIC_TOOLS, _execute_tool

        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
            record=purpose is ModelOperationPurpose.CONVERSATION,
        )
        is_conversation = purpose is ModelOperationPurpose.CONVERSATION
        system_prompt = self.build_system_prompt(
            goal,
            personal_memory,
            shared_memory,
            task_context=task_context if is_conversation else None,
            include_completion=is_conversation and include_completion,
            response_instruction=response_instruction if is_conversation else None,
            memory_contribution=contribution,
        )
        memory_references = contribution.references

        history = self._measured_history(history)

        # Only pass tools when feature is enabled — invisible otherwise
        api_kwargs: dict = {
            "model": self.model,
            "max_tokens": self.config.anthropic_max_output_tokens,
            "system": system_prompt,
            "messages": history,
        }
        if self.config.anthropic_thinking_budget is not None:
            api_kwargs["thinking"] = {
                "type": "enabled", "budget_tokens": self.config.anthropic_thinking_budget,
            }
        if self.web_search_enabled:
            api_kwargs["tools"] = ANTHROPIC_TOOLS

        operation_ids: list[str] = []
        operation_id = self._start_model_operation(
            purpose=purpose,
            retry_attempt=retry_attempt,
            input_messages=history,
            system_prompt=system_prompt,
            memory_item_references=memory_references,
            memory_rendered_bytes=contribution.rendered_bytes,
            memory_contribution=contribution,
        )
        operation_ids.append(operation_id)
        response = self._call_provider(
            operation_id,
            lambda: self._client.messages.create(**api_kwargs),
        )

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
                self._finish_model_operation(
                    operation_id,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    raw_text=None,
                    normalized_output=None,
                    response_format="tool_request",
                    finish_metadata={
                        "stop_reason": str(response.stop_reason),
                        "tool_name": tool_block.name,
                    },
                )
                from village.display import show_tool_use
                # Display only after the completed paid call has a terminal event.
                tool_query = tool_block.input.get("query") or tool_block.input.get(
                    "url", ""
                )
                show_tool_use(
                    self.display_name, self.color, tool_block.name, tool_query
                )
                tool_result = self._execute_tool_operation(
                    tool_name=tool_block.name,
                    arguments=dict(tool_block.input),
                    requested_by_operation_id=operation_id,
                    execute=_execute_tool,
                )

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
                followup_operation_id = self._start_model_operation(
                    purpose=ModelOperationPurpose.TOOL_FOLLOWUP,
                    retry_attempt=retry_attempt,
                    input_messages=list(history)
                    + [
                        {
                            "role": "assistant",
                            "content": None,
                            "tool_request": {
                                "name": tool_block.name,
                                "arguments": dict(tool_block.input),
                            },
                        },
                        {
                            "role": "tool",
                            "name": tool_block.name,
                            "content": tool_result,
                        },
                    ],
                    system_prompt=system_prompt,
                    memory_item_references=memory_references,
                    memory_rendered_bytes=contribution.rendered_bytes,
                    memory_contribution=contribution,
                    parent_operation_id=operation_id,
                )
                operation_ids.append(followup_operation_id)
                response2 = self._call_provider(
                    followup_operation_id,
                    lambda: self._client.messages.create(
                        model=self.model,
                        max_tokens=self.config.anthropic_max_output_tokens,
                        **({"thinking": api_kwargs["thinking"]} if "thinking" in api_kwargs else {}),
                        system=system_prompt,
                        messages=followup_messages,
                        tools=ANTHROPIC_TOOLS,
                    ),
                )

                input_tokens += response2.usage.input_tokens
                output_tokens += response2.usage.output_tokens
                response = response2
                operation_id = followup_operation_id

        # Extract text from the final response
        raw_text = next(
            (b.text for b in response.content if hasattr(b, "text")), ""
        )

        parsed = _parse_model_text(
            raw_text,
            thinking_expected=self.thinking_enabled,
            formal_task=is_conversation and task_context is not None and not include_completion,
        )
        final_input_tokens = response.usage.input_tokens
        final_output_tokens = response.usage.output_tokens
        self._finish_model_operation(
            operation_id,
            input_tokens=final_input_tokens,
            output_tokens=final_output_tokens,
            raw_text=raw_text,
            normalized_output=parsed.message,
            response_format=parsed.response_format.value,
            finish_metadata={"stop_reason": str(response.stop_reason)},
        )
        return AgentResponse(
            thinking=parsed.thinking,
            message=parsed.message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
            response_format=parsed.response_format,
            raw_response=parsed.raw_response,
            model_operation_ids=operation_ids,
            usage_accounted=self._usage_recorder is not None,
        )


class OpenAIAgent(Agent):
    """
    Agent adapter for legacy OpenAI requests and explicit Luna reasoning requests.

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
        memory_history_window: int = 3,
        recorder: RunBundleRecorder | None = None,
        cost_estimator: CostEstimator | None = None,
        usage_recorder: UsageRecorder | None = None,
        tool_budget_gate: ToolBudgetGate | None = None,
        tool_usage_recorder: ToolUsageRecorder | None = None,
        model_budget_gate: ModelBudgetGate | None = None,
        context_budget_gate: ContextBudgetGate | None = None,
        memory_root: str | Path | None = None,
    ) -> None:
        if config.model == "gpt-5.6-luna" and web_search_enabled and config.openai_reasoning_effort != "none":
            raise ValueError("Luna reasoning on Chat Completions requires web_search_enabled=false.")
        super().__init__(
            config,
            thinking_enabled,
            user_input_enabled,
            web_search_enabled,
            memory_history_window,
            recorder,
            cost_estimator,
            usage_recorder,
            tool_budget_gate,
            tool_usage_recorder,
            model_budget_gate,
            context_budget_gate,
            memory_root,
        )
        # openai.OpenAI() reads OPENAI_API_KEY from the environment automatically
        self._client = openai.OpenAI()

    def _measured_history(
        self, history: list[dict], *, task_context: str | None = None,
        include_completion: bool = True,
    ) -> list[dict]:
        """Prepare the same OpenAI history for measurement, recording, and sending.

        Args:
            history: Shared transcript with participant attribution.
            task_context: Authoritative task context, present for task conversations.
            include_completion: False for cooperative action turns.
        Returns:
            History with a final addressed user turn for cooperative requests only.
        Why:
            Another participant's assistant message should not frame the next response
            as a transcript continuation. Attribution stays intact in shared history.
        """
        if task_context is None or include_completion:
            return history
        return [*history, {
            "role": "user",
            "content": (
                f"Respond now as {self.display_name} (participant {self.name}). "
                "Use the authoritative task, candidate, and approval state in the "
                "system instructions to choose your next permitted action. "
                "Transcript speaker labels identify contributors and are not part "
                "of your response."
            ),
        }]

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
        retry_attempt: int = 1,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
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
            task_context: Authoritative context used only for conversation calls.
            purpose: Lifecycle reason for the provider call.
            retry_attempt: One-based attempt number for the logical operation.
            response_instruction: Optional final-position response constraint.

            memory_contribution: Optional prepared snapshot bound to this agent.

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

        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
            record=purpose is ModelOperationPurpose.CONVERSATION,
        )
        is_conversation = purpose is ModelOperationPurpose.CONVERSATION
        system_prompt = self.build_system_prompt(
            goal,
            personal_memory,
            shared_memory,
            task_context=task_context if is_conversation else None,
            include_completion=is_conversation and include_completion,
            response_instruction=response_instruction if is_conversation else None,
            memory_contribution=contribution,
        )
        memory_references = contribution.references

        history = self._measured_history(
            history, task_context=task_context if is_conversation else None,
            include_completion=include_completion,
        )
        # Prepend system message; don't mutate the original history list
        messages = [{"role": "system", "content": system_prompt}] + history

        api_kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 1024,
        }
        if self.model == "gpt-5.6-luna":
            api_kwargs.pop("max_tokens")
            api_kwargs["max_completion_tokens"] = self.config.openai_max_completion_tokens
            api_kwargs["reasoning_effort"] = self.config.openai_reasoning_effort
        if self.web_search_enabled:
            api_kwargs["tools"] = OPENAI_TOOLS

        operation_ids: list[str] = []
        operation_id = self._start_model_operation(
            purpose=purpose,
            retry_attempt=retry_attempt,
            input_messages=history,
            system_prompt=system_prompt,
            memory_item_references=memory_references,
            memory_rendered_bytes=contribution.rendered_bytes,
            memory_contribution=contribution,
        )
        operation_ids.append(operation_id)
        response = self._call_provider(
            operation_id,
            lambda: self._client.chat.completions.create(**api_kwargs),
        )

        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens

        # --- Single-step tool-use loop ---
        # OpenAI signals tool use via finish_reason="tool_calls" and a
        # tool_calls list on the message object.
        choice = response.choices[0]
        if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
            tool_call = choice.message.tool_calls[0]  # single-step: first call only
            self._finish_model_operation(
                operation_id,
                input_tokens=response.usage.prompt_tokens,
                output_tokens=response.usage.completion_tokens,
                raw_text=choice.message.content,
                normalized_output=None,
                response_format="tool_request",
                finish_metadata={
                    "finish_reason": str(choice.finish_reason),
                    "tool_name": tool_call.function.name,
                },
            )
            tool_args = _json.loads(tool_call.function.arguments)
            from village.display import show_tool_use
            tool_query = tool_args.get("query") or tool_args.get("url", "")
            show_tool_use(
                self.display_name,
                self.color,
                tool_call.function.name,
                tool_query,
            )
            tool_result = self._execute_tool_operation(
                tool_name=tool_call.function.name,
                arguments=tool_args,
                requested_by_operation_id=operation_id,
                execute=_execute_tool,
            )

            # Build follow-up messages with the assistant's tool call and the result
            followup_messages = messages + [
                choice.message,  # assistant message with tool_calls
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                },
            ]

            followup_operation_id = self._start_model_operation(
                purpose=ModelOperationPurpose.TOOL_FOLLOWUP,
                retry_attempt=retry_attempt,
                input_messages=list(history)
                + [
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_request": {
                            "name": tool_call.function.name,
                            "arguments": tool_args,
                        },
                    },
                    {
                        "role": "tool",
                        "name": tool_call.function.name,
                        "content": tool_result,
                    },
                ],
                system_prompt=system_prompt,
                memory_item_references=memory_references,
                memory_rendered_bytes=contribution.rendered_bytes,
                memory_contribution=contribution,
                parent_operation_id=operation_id,
            )
            operation_ids.append(followup_operation_id)
            response2 = self._call_provider(
                followup_operation_id,
                lambda: self._client.chat.completions.create(
                    model=self.model,
                    messages=followup_messages,
                    **{key: value for key, value in api_kwargs.items()
                       if key not in ("model", "messages", "tools")},
                    tools=OPENAI_TOOLS,
                ),
            )

            input_tokens += response2.usage.prompt_tokens
            output_tokens += response2.usage.completion_tokens
            response = response2
            choice = response2.choices[0]
            operation_id = followup_operation_id

        raw_text = choice.message.content or ""

        parsed = _parse_model_text(
            raw_text,
            thinking_expected=self.thinking_enabled,
            formal_task=is_conversation and task_context is not None and not include_completion,
        )
        finish_metadata = {"finish_reason": str(choice.finish_reason)}
        if self.model == "gpt-5.6-luna":
            details = getattr(response.usage, "completion_tokens_details", None)
            finish_metadata["reasoning_tokens"] = getattr(details, "reasoning_tokens", None)
        self._finish_model_operation(
            operation_id,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
            raw_text=raw_text,
            normalized_output=parsed.message,
            response_format=parsed.response_format.value,
            finish_metadata=finish_metadata,
        )
        return AgentResponse(
            thinking=parsed.thinking,
            message=parsed.message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
            response_format=parsed.response_format,
            raw_response=parsed.raw_response,
            model_operation_ids=operation_ids,
            usage_accounted=self._usage_recorder is not None,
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
            parts = getattr(content, "parts", None) or []
            text_len = sum(
                len(part.text)
                for part in parts
                if hasattr(part, "text") and part.text
            )
        else:
            role = content.get("role", "?")
            text_len = len(content.get("content", ""))
        lines.append(f"    [{i}] role={role}, text_length={text_len}")

    return "\n".join(lines)


def _gemini_usage_counts(usage_metadata) -> tuple[int, int]:
    """Map Gemini's usage fields into billable input and output totals.

    Args:
        usage_metadata: Gemini response usage metadata, or None.

    Returns:
        Tuple of (input_tokens, output_tokens). Tool-use prompt tokens count as
        input. Native thinking tokens count as output because Gemini 2.5 pricing
        includes them in the output rate.

    Why:
        ``candidates_token_count`` excludes native thinking tokens. Counting only
        that field can therefore understate both budget use and estimated cost.
    """
    if usage_metadata is None:
        return 0, 0

    def count(field: str) -> int:
        value = getattr(usage_metadata, field, None)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    return (
        count("prompt_token_count") + count("tool_use_prompt_token_count"),
        count("candidates_token_count") + count("thoughts_token_count"),
    )


class GeminiAgent(Agent):
    """
    Agent adapter for Google's Gemini models.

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
        memory_history_window: int = 3,
        recorder: RunBundleRecorder | None = None,
        cost_estimator: CostEstimator | None = None,
        usage_recorder: UsageRecorder | None = None,
        tool_budget_gate: ToolBudgetGate | None = None,
        tool_usage_recorder: ToolUsageRecorder | None = None,
        model_budget_gate: ModelBudgetGate | None = None,
        context_budget_gate: ContextBudgetGate | None = None,
        memory_root: str | Path | None = None,
    ) -> None:
        super().__init__(
            config,
            thinking_enabled,
            user_input_enabled,
            web_search_enabled,
            memory_history_window,
            recorder,
            cost_estimator,
            usage_recorder,
            tool_budget_gate,
            tool_usage_recorder,
            model_budget_gate,
            context_budget_gate,
            memory_root,
        )
        if config.gemini_request_profile != "legacy" and web_search_enabled:
            raise ValueError("Gemini comparison profiles require tools disabled.")
        # google-genai SDK uses a Client object (unlike the old genai.configure() global).
        # The Client reads GOOGLE_API_KEY from the environment automatically.
        self._client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    def _request_history(self, history: list[dict]) -> list[dict]:
        """Prepare Gemini text turns without mutating shared conversation history.

        Args:
            history: Attributed application-level transcript.
        Returns:
            Collapsed provider history, with a final user request for the opt-in profile.
        Why:
            New Gemini models require an explicit user turn instead of model prefill.
        """
        if self.config.gemini_request_profile == "legacy":
            return _collapse_consecutive_roles(history)
        instruction = (
            f"NEXT RESPONSE ({self.config.gemini_request_profile}): Respond as {self.display_name} "
            f"(participant {self.name}) under the current system instructions. "
        )
        if self.config.gemini_request_profile == "cooperative-text-v1":
            instruction += "For cooperative task turns, choose exactly one permitted action. "
        instruction += (
            "Transcript speaker labels identify contributors. Do not copy those "
            "labels into your response."
        )
        next_turn = {"role": "user", "content": instruction}
        return _collapse_consecutive_roles([*history, next_turn])

    def _measured_history(
        self, history: list[dict], *, task_context: str | None = None,
        include_completion: bool = True,
    ) -> list[dict]:
        """Include the comparison's exact provider history in context accounting."""
        if self.config.gemini_request_profile == "legacy":
            return history
        return self._request_history(history)

    def _finish_metadata(self, response, *, empty_text: bool) -> dict[str, JsonValue]:
        """Preserve bounded response diagnostics for opt-in comparison evidence.

        Args:
            response: SDK response whose usage has already been accounted.
            empty_text: Whether no usable text was returned.
        Returns:
            Legacy empty-text flag plus explicit comparison diagnostics when enabled.
        Why:
            STOP/empty output must remain distinguishable from reasoning truncation.
        """
        metadata: dict[str, JsonValue] = {"empty_text": empty_text}
        if self.config.gemini_request_profile != "legacy":
            candidates = response.candidates or []
            reason = candidates[0].finish_reason if candidates else None
            metadata["finish_reason"] = getattr(reason, "value", reason)
            usage = response.usage_metadata
            metadata["thoughts_token_count"] = getattr(usage, "thoughts_token_count", None)
            # Preserve missing usage separately from accounting's legacy zero fallback.
            metadata["usage_metadata_present"] = usage is not None
            metadata["reported_prompt_tokens"] = getattr(usage, "prompt_token_count", None)
            metadata["reported_candidate_tokens"] = getattr(usage, "candidates_token_count", None)
        return metadata

    def generate(
        self,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        task_context: str | None = None,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
        retry_attempt: int = 1,
        include_completion: bool = True,
        response_instruction: str | None = None,
        memory_contribution: MemoryContribution | None = None,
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
            task_context: Authoritative context used only for conversation calls.
            purpose: Lifecycle reason for the provider call.
            retry_attempt: One-based attempt number for the logical operation.
            response_instruction: Optional final-position response constraint.

            memory_contribution: Optional prepared snapshot bound to this agent.

        Returns:
            AgentResponse parsed from the Gemini API response.

        Why:
            The new google-genai SDK (replacing the deprecated google-generativeai)
            uses client.models.generate_content() with a GenerateContentConfig for
            the system instruction. Gemini uses "user"/"model" roles instead of
            "user"/"assistant" — we translate those here.
        """
        from village.tools import _execute_tool

        contribution = self._resolve_memory_contribution(
            personal_memory, shared_memory, memory_contribution,
            record=purpose is ModelOperationPurpose.CONVERSATION,
        )
        is_conversation = purpose is ModelOperationPurpose.CONVERSATION
        system_prompt = self.build_system_prompt(
            goal,
            personal_memory,
            shared_memory,
            task_context=task_context if is_conversation else None,
            include_completion=is_conversation and include_completion,
            response_instruction=response_instruction if is_conversation else None,
            memory_contribution=contribution,
        )
        memory_references = contribution.references

        # Gemini enforces strict role alternation (user/model must alternate).
        # Our shared history has 3 consecutive "assistant" messages per round
        # (one per agent). Collapse them before converting to Gemini format.
        collapsed = self._request_history(history)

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
            "max_output_tokens": self.config.gemini_max_output_tokens,
        }
        if self.config.gemini_request_profile != "legacy":
            config_kwargs["thinking_config"] = (
                genai_types.ThinkingConfig(thinking_budget=self.config.gemini_thinking_budget)
                if self.config.gemini_thinking_budget is not None
                else genai_types.ThinkingConfig(thinking_level=self.config.gemini_thinking_level)
            )
        if gemini_tools:
            config_kwargs["tools"] = gemini_tools

        operation_ids: list[str] = []
        operation_id = self._start_model_operation(
            purpose=purpose,
            retry_attempt=retry_attempt,
            input_messages=collapsed,
            system_prompt=system_prompt,
            memory_item_references=memory_references,
            memory_rendered_bytes=contribution.rendered_bytes,
            memory_contribution=contribution,
        )
        operation_ids.append(operation_id)
        response = self._call_provider(
            operation_id,
            lambda: self._client.models.generate_content(
                model=self.model,
                contents=gemini_contents,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            ),
        )

        # Track cumulative tokens
        input_tokens, output_tokens = _gemini_usage_counts(response.usage_metadata)

        # --- Single-step tool-use loop ---
        # Check if the response contains a function_call part
        has_function_call = False
        function_call_part = None
        if response.candidates and response.candidates[0].content:
            # Gemini can return a candidate whose ``parts`` field is None when
            # thinking consumes the output budget. Treat that as an empty
            # response below instead of raising before usage is recorded.
            for part in response.candidates[0].content.parts or []:
                if hasattr(part, "function_call") and part.function_call:
                    has_function_call = True
                    function_call_part = part.function_call
                    break

        if has_function_call and function_call_part:
            tool_name = function_call_part.name
            self._finish_model_operation(
                operation_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                raw_text=response.text,
                normalized_output=None,
                response_format="tool_request",
                finish_metadata={"tool_name": tool_name},
            )
            tool_args = (
                dict(function_call_part.args) if function_call_part.args else {}
            )
            from village.display import show_tool_use
            tool_query = tool_args.get("query") or tool_args.get("url", "")
            show_tool_use(self.display_name, self.color, tool_name, tool_query)
            tool_result = self._execute_tool_operation(
                tool_name=tool_name,
                arguments=tool_args,
                requested_by_operation_id=operation_id,
                execute=_execute_tool,
            )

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

            followup_operation_id = self._start_model_operation(
                purpose=ModelOperationPurpose.TOOL_FOLLOWUP,
                retry_attempt=retry_attempt,
                input_messages=list(collapsed)
                + [
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_request": {
                            "name": tool_name,
                            "arguments": tool_args,
                        },
                    },
                    {
                        "role": "tool",
                        "name": tool_name,
                        "content": tool_result,
                    },
                ],
                system_prompt=system_prompt,
                memory_item_references=memory_references,
                memory_rendered_bytes=contribution.rendered_bytes,
                memory_contribution=contribution,
                parent_operation_id=operation_id,
            )
            operation_ids.append(followup_operation_id)
            response2 = self._call_provider(
                followup_operation_id,
                lambda: self._client.models.generate_content(
                    model=self.model,
                    contents=gemini_contents,
                    config=genai_types.GenerateContentConfig(**config_kwargs),
                ),
            )

            followup_input, followup_output = _gemini_usage_counts(
                response2.usage_metadata
            )
            input_tokens += followup_input
            output_tokens += followup_output
            response = response2
            operation_id = followup_operation_id

        try:
            raw_text = response.text
        except (AttributeError, TypeError, ValueError):
            # The google-genai ``text`` property itself iterates content parts.
            # Empty-part responses therefore need the same malformed-output path
            # as an explicit None result.
            raw_text = None
        if not isinstance(raw_text, str):
            raw_text = None

        # response.text is None when Gemini returns an empty or blocked response.
        if raw_text is None:
            final_input, final_output = _gemini_usage_counts(response.usage_metadata)
            self._finish_model_operation(
                operation_id,
                input_tokens=final_input,
                output_tokens=final_output,
                raw_text=None,
                normalized_output=None,
                response_format=ResponseFormat.MALFORMED.value,
                finish_metadata=self._finish_metadata(response, empty_text=True),
            )
            diag = _build_gemini_diagnostic(response, gemini_contents)
            raise ValueError(
                f"Gemini returned no text content.\n{diag}"
            )

        parsed = _parse_model_text(
            raw_text,
            thinking_expected=self.thinking_enabled,
            formal_task=is_conversation and task_context is not None and not include_completion,
        )
        final_input, final_output = _gemini_usage_counts(response.usage_metadata)
        self._finish_model_operation(
            operation_id,
            input_tokens=final_input,
            output_tokens=final_output,
            raw_text=raw_text,
            normalized_output=parsed.message,
            response_format=parsed.response_format.value,
            finish_metadata=self._finish_metadata(response, empty_text=False),
        )
        return AgentResponse(
            thinking=parsed.thinking,
            message=parsed.message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=self.model,
            response_format=parsed.response_format,
            raw_response=parsed.raw_response,
            model_operation_ids=operation_ids,
            usage_accounted=self._usage_recorder is not None,
        )


PROVIDER_ADAPTERS: dict[str, type[Agent]] = {
    "anthropic": ClaudeAgent,
    "openai": OpenAIAgent,
    "google": GeminiAgent,
}


def build_agents(
    config: Config,
    recorder: RunBundleRecorder | None = None,
    cost_estimator: CostEstimator | None = None,
    usage_recorder: UsageRecorder | None = None,
    tool_budget_gate: ToolBudgetGate | None = None,
    tool_usage_recorder: ToolUsageRecorder | None = None,
    model_budget_gate: ModelBudgetGate | None = None,
    context_budget_gate: ContextBudgetGate | None = None,
    memory_root: str | Path | None = None,
) -> list[Agent]:
    """
    Construct the enabled provider agents in configuration order.

    Args:
        config: The top-level Config dataclass (from village/config.py).
        recorder: Optional durable sink created before provider construction.
        cost_estimator: CostController callback for per-operation prices.
        usage_recorder: CostController callback for per-operation token totals.
        tool_budget_gate: Callback enforcing the session's tool-call budget.
        tool_usage_recorder: Callback recording tool usage against that budget.
        model_budget_gate: Callback enforcing purpose-specific model budgets.
        context_budget_gate: Callback enforcing deterministic context byte limits.
        memory_root: Optional root used in provider-operation memory provenance.

    Returns:
        Enabled Agent instances in YAML declaration order, which defines turn order.

    Why:
        A provider registry removes identity-specific construction while retaining the
        explicit adapter boundary. Skipping disabled entries before construction means
        their API clients and credentials are not required for the session.
    """
    controls = config.cost_controls
    agents: list[Agent] = []

    for agent_config in config.agents.values():
        if not agent_config.enabled:
            continue

        try:
            adapter = PROVIDER_ADAPTERS[agent_config.provider]
        except KeyError as exc:
            raise ValueError(
                f"No adapter registered for provider '{agent_config.provider}'."
            ) from exc

        adapter_kwargs = {
            "thinking_enabled": controls.thinking_enabled,
            "user_input_enabled": controls.user_input_enabled,
            "web_search_enabled": controls.web_search_enabled,
            "memory_history_window": controls.memory_history_window,
        }
        if recorder is not None:
            adapter_kwargs["recorder"] = recorder
            adapter_kwargs["cost_estimator"] = cost_estimator
            adapter_kwargs["usage_recorder"] = usage_recorder
            adapter_kwargs["tool_budget_gate"] = tool_budget_gate
            adapter_kwargs["tool_usage_recorder"] = tool_usage_recorder
            adapter_kwargs["model_budget_gate"] = model_budget_gate
            adapter_kwargs["context_budget_gate"] = context_budget_gate
        if memory_root is not None:
            adapter_kwargs["memory_root"] = memory_root
        agents.append(adapter(agent_config, **adapter_kwargs))

    if not agents:
        raise ValueError("Cannot build a village with no enabled agents.")

    return agents
