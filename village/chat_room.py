# =============================================================================
# village/chat_room.py
# -----------------------------------------------------------------------------
# Responsible for: Orchestrating the round-robin session loop — turn order,
#                  user interleaving, goal updates, session startup/shutdown,
#                  and JSONL logging.
# Role in project: The top-level controller. Instantiated in main.py and driven
#                  by ChatRoom.run(goal). All other village modules are called
#                  from here.
# Pattern: "Sequential orchestration with message-passing" — agents don't call
#          each other; all communication flows through the shared history list.
# Assumptions: Agents, cost_controller, memory, and display are fully initialized
#              before ChatRoom is constructed.
# =============================================================================

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from experiment.recorder import RecorderError, RunBundleRecorder
from experiment.schema import (
    EventType,
    LifecycleSummary,
    ModelOperationPurpose,
    RunState,
    ShutdownStage,
    ShutdownStageResult,
    ShutdownStageStatus,
    TerminationReason as ExperimentTerminationReason,
)
from village.agent import Agent, AgentResponse, _parse_complete_vote
from village.cost_controller import CostController, SilenceReason
from village.display import (
    show_session_start,
    show_autonomous_mode_notice,
    show_turn,
    show_agent_silenced,
    show_new_goal,
    show_user_message,
    prompt_user,
    show_session_summary,
    show_completion_vote,
    show_goal_complete,
    show_info,
    show_error,
)
import village.memory as memory_module
from village.config import Config


# Base directory for JSONL session logs, relative to project root.
# Actual logs go into a phase subdirectory (e.g., logs/phase_2a/).
LOGS_BASE_DIR = Path("logs")


class TerminationReason(str, Enum):
    """Classify why a session stopped at the orchestration boundary.

    Why:
        Explicit values keep successful completion, resource exhaustion, user
        interruption, and runtime failure from collapsing into the same state.
    """

    TURN_LIMIT = "turn_limit"
    CONSENSUS = "consensus"
    BUDGET_EXHAUSTED = "budget_exhausted"
    AGENT_FAILURES = "agent_failures"
    INTERRUPTED = "interrupted"
    ERROR = "error"


@dataclass
class SessionState:
    """Hold the authoritative lifecycle facts for the current session.

    Args:
        final_goal: Most recent valid session goal, including user updates.
        completed_rounds: Number of agent rounds that finished execution.
        termination_reason: Why the session ended, or None while it is running.

    Why:
        Shutdown previously reconstructed lifecycle facts from the initial history
        message and configuration. Mutable runtime state preserves later goal updates
        and partial-run progress even when execution raises.
    """

    final_goal: str
    completed_rounds: int = 0
    termination_reason: TerminationReason | None = None


def _open_session_log(log_phase: str = "default") -> tuple[Path, object]:
    """
    Create a new JSONL log file for this session with a timestamped filename.

    Args:
        log_phase: Phase subdirectory name (e.g., "phase_1", "phase_2a").
                   Read from config.yaml's cost_controls.log_phase field.

    Returns:
        Tuple of (log_path, open file handle). Caller is responsible for closing.

    Why:
        A new file per session (not one appended file) keeps logs self-contained
        and easy to diff or archive. JSONL (one JSON object per line) makes logs
        machine-readable without loading the entire file as a single JSON array.
        Phase subdirectories keep logs organized as the project grows.
    """
    logs_dir = LOGS_BASE_DIR / log_phase
    logs_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = logs_dir / f"session_{timestamp}.jsonl"
    return path, open(path, "w", encoding="utf-8")


def _log_turn(
    log_file,
    role: str,
    agent_name: str | None,
    content: str,
    thinking: str | None,
    input_tokens: int,
    output_tokens: int,
    model: str | None,
    round_num: int,
    turn_num: int,
    response_format: str | None = None,
    raw_response: str | None = None,
) -> None:
    """
    Write one turn's data as a JSON line to the session log file.

    Args:
        log_file: Open file handle to write to.
        role: "assistant" for agent turns, "user" for user messages.
        agent_name: Agent's internal name key, or None for user messages.
        content: The message content (what went into shared history).
        thinking: Chain-of-thought text, or None.
        input_tokens: Tokens consumed (0 for user messages).
        output_tokens: Tokens generated (0 for user messages).
        model: Model ID string, or None for user messages.
        round_num: Current round number.
        turn_num: Turn within the round.
        response_format: Provider-response format classification for assistant turns.
        raw_response: Original provider text when parsing recovered or retained a
            malformed response.

    Returns:
        None. Appends one line to log_file.

    Why:
        Structured logs (JSONL vs plain text) make it easy to replay sessions,
        compute token stats, or analyze agent behavior with pandas later.
    """
    entry = {
        "timestamp": datetime.now().isoformat(),
        "round": round_num,
        "turn": turn_num,
        "role": role,
        "agent": agent_name,
        "model": model,
        "thinking": thinking,
        "content": content,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "response_format": response_format,
        "raw_response": raw_response,
    }
    log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log_file.flush()  # flush after each turn so logs survive a crash


def _build_memory_summary_prompt(agent_name: str, transcript: list[dict]) -> str:
    """
    Build the prompt used to ask an agent to summarize the session for structured memory.

    Args:
        agent_name: The agent's internal name (used to address it by persona).
        transcript: List of {"role", "content"} dicts from the full session.

    Returns:
        A prompt string asking the agent to write a structured session summary
        with SUMMARY, MY_CONTRIBUTIONS, and OPEN_QUESTIONS sections.

    Why:
        Each agent generates its OWN structured summary rather than sharing one.
        The structured format allows automatic parsing into the personal memory
        schema. Each field serves a purpose: SUMMARY captures what happened,
        MY_CONTRIBUTIONS reinforces the agent's distinct voice, and OPEN_QUESTIONS
        seeds the next session with unresolved threads.
    """
    transcript_text = "\n".join(
        f"[{msg['role'].upper()}]: {msg['content']}" for msg in transcript
    )
    return (
        f"Below is the transcript of the AI Village session you just participated in.\n\n"
        f"{transcript_text}\n\n"
        f"Respond in this exact format:\n"
        f"SUMMARY: <2-3 sentences of what the group discussed and decided>\n"
        f"MY_CONTRIBUTIONS: <1-2 sentences about your specific contributions>\n"
        f"OPEN_QUESTIONS: <comma-separated list, or \"none\">"
    )


def _parse_structured_summary(raw_text: str) -> dict:
    """
    Parse a structured summary response into its component fields.

    Args:
        raw_text: The raw text response from the summary prompt, expected to
                  contain SUMMARY:, MY_CONTRIBUTIONS:, and OPEN_QUESTIONS: lines.

    Returns:
        Dict with keys "summary", "my_contributions", "open_questions".
        If parsing fails, returns reasonable defaults using the raw text.

    Why:
        Agents may not perfectly follow the format — they sometimes add extra
        text or reorder the sections. This parser is resilient: it extracts
        what it can and falls back to the raw text if needed, so we always
        get usable memory even if the format is imperfect.
    """
    summary = ""
    contributions = ""
    open_questions: list[str] = []

    # Labels are line-anchored so prose that merely mentions "summary" does not
    # become a field boundary. Optional bullets and Markdown bold are common model
    # variants found in the historical session records.
    label_prefix = r"^[ \t]*(?:[-*]\s*)?(?:\*\*)?"
    label_suffix = r"\s*:(?:\*\*)?\s*"
    any_label = rf"{label_prefix}(?:SUMMARY|MY_CONTRIBUTIONS|OPEN_QUESTIONS){label_suffix}"

    def extract(label: str):
        return re.search(
            rf"{label_prefix}{label}{label_suffix}(.+?)(?={any_label}|\Z)",
            raw_text,
            re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )

    def clean(value: str) -> str:
        return re.sub(
            r"(?:\s*\[\s*/?\s*(?:THINKING|MESSAGE|COMPLETE)\s*\]\s*)+$",
            "",
            value,
            flags=re.IGNORECASE,
        ).strip()

    # Some live responses joined the requested SUMMARY label directly to the
    # final sentence of a thinking preamble. Prefer the last complete ordered
    # field block so that preamble is not persisted as durable memory.
    loose_label = re.compile(
        r"(?:[-*]\s*)?(?:\*\*)?"
        r"(SUMMARY|MY_CONTRIBUTIONS|OPEN_QUESTIONS)\s*:(?:\*\*)?\s*",
        re.IGNORECASE,
    )
    loose_matches = list(loose_label.finditer(raw_text))
    ordered_block = None
    expected_labels = ("SUMMARY", "MY_CONTRIBUTIONS", "OPEN_QUESTIONS")
    for index in range(len(loose_matches) - 3, -1, -1):
        candidate = loose_matches[index:index + 3]
        labels = tuple(match.group(1).upper() for match in candidate)
        if labels == expected_labels:
            ordered_block = candidate
            break

    if ordered_block:
        summary_label, contributions_label, questions_label = ordered_block
        summary = clean(
            raw_text[summary_label.end():contributions_label.start()]
        )
        contributions = clean(
            raw_text[contributions_label.end():questions_label.start()]
        )
        raw_questions = clean(raw_text[questions_label.end():])
    else:
        summary_match = extract("SUMMARY")
        contributions_match = extract("MY_CONTRIBUTIONS")
        questions_match = extract("OPEN_QUESTIONS")

        if summary_match:
            summary = clean(summary_match.group(1))
        else:
            # Fallback: use the whole response as the summary
            summary = clean(raw_text)

        if contributions_match:
            contributions = clean(contributions_match.group(1))
        else:
            contributions = "Not parsed from response."

        raw_questions = clean(questions_match.group(1)) if questions_match else ""

    if raw_questions and not re.match(
        r"^(?:none\b|n\s*/?\s*a\b|no open questions?\b)",
        raw_questions,
        re.IGNORECASE,
    ):
        # Split on commas and clean up each question
        open_questions = [clean(q) for q in raw_questions.split(",") if clean(q)]

    return {
        "summary": summary,
        "my_contributions": contributions,
        "open_questions": open_questions,
    }


def _build_decision_extraction_prompt(transcript: list[dict]) -> str:
    """
    Build the prompt to ask an agent to list concrete group decisions.

    Args:
        transcript: Full session history as list of role/content dicts.

    Returns:
        Prompt string asking for DECISION: prefixed lines.

    Why:
        Each agent independently lists what they think the group decided.
        By comparing across agents, we can identify consensus decisions
        (items that appear in 2+ lists). This is more robust than asking
        a single agent — it avoids one agent's bias dominating the record.
    """
    transcript_text = "\n".join(
        f"[{msg['role'].upper()}]: {msg['content']}" for msg in transcript
    )
    return (
        f"Below is the transcript of the session you just participated in.\n\n"
        f"{transcript_text}\n\n"
        f"List the concrete decisions your group reached this session.\n"
        f"One decision per line, prefixed with \"DECISION:\".\n"
        f"Only include things the group explicitly agreed on.\n"
        f"If no concrete decisions were made, respond with: DECISION: none"
    )


def _build_decision_merger_prompt(agent_decisions: dict[str, list[str]]) -> str:
    """
    Build the prompt for the consensus merger — one agent reviews all lists.

    Args:
        agent_decisions: Dict mapping agent display name → list of decision strings.

    Returns:
        Prompt string asking the merger to identify consensus decisions.

    Why:
        The merger uses a simple voting rule: decisions that appear in at least
        2 of the 3 lists are considered consensus. This is robust to one agent
        being wrong or hallucinating a decision. We use the cheapest agent
        (Haiku) for this task since it's a classification/comparison task.
    """
    lines = [
        "Three agents each listed what they think the group decided this session.",
        "Identify decisions that appear in at least two of the three lists.",
        "Write one clean DECISION: per line for each confirmed consensus decision.",
        "If no decisions appear in 2+ lists, respond with: DECISION: none",
        "",
    ]

    for agent_name, decisions in agent_decisions.items():
        lines.append(f"--- {agent_name} ---")
        for d in decisions:
            lines.append(f"  {d}")
        lines.append("")

    return "\n".join(lines)


def _parse_decisions(raw_text: str) -> list[str]:
    """
    Parse DECISION: prefixed lines from a raw agent response.

    Args:
        raw_text: The raw text response containing DECISION: lines.

    Returns:
        List of decision strings (without the DECISION: prefix).
        Returns empty list if no valid decisions found or if "none" is the only decision.

    Why:
        Simple line-by-line parsing with a prefix check. Robust to agents
        adding extra commentary between decisions.
    """
    decisions = []
    for line in raw_text.strip().split("\n"):
        line = line.strip()
        match = re.match(
            r"^(?:[-*]\s*)?(?:\*\*)?DECISION\s*:(?:\*\*)?\s*(.*)$",
            line,
            re.IGNORECASE,
        )
        if match:
            content = re.sub(
                r"(?:\s*\[\s*/?\s*(?:THINKING|MESSAGE|COMPLETE)\s*\]\s*)+$",
                "",
                match.group(1),
                flags=re.IGNORECASE,
            ).strip()
            if content.lower() != "none" and content:
                decisions.append(content)
    return decisions


def _build_fallback_summary(
    agent_name: str,
    turns_taken: int,
    total_rounds: int,
    history: list[dict],
) -> str:
    """
    Build a minimal memory summary for an agent unavailable during shutdown.

    Args:
        agent_name: Display name of the silenced agent (e.g., "Flash").
        turns_taken: How many model calls the agent completed before being silenced.
        total_rounds: Total rounds in the session (for context on how much was missed).
        history: The full shared conversation history.

    Returns:
        A short summary string suitable for saving to the agent's memory file.

    Why:
        Calling an agent after a provider failure or budget exhaustion would violate
        the shutdown policy. Instead, we construct a factual transcript summary so
        the next session retains some context. The summary is intentionally terse
        and is not generated by an LLM, which avoids inventing contributions.
    """
    # Extract the last few assistant messages to capture the session's conclusion.
    # These are from OTHER agents (this agent was silenced), but they tell the
    # silenced agent what the group decided in its absence.
    assistant_messages = [m["content"] for m in history if m["role"] == "assistant"]
    # Take the last 3 messages as a snapshot of where the conversation ended
    recent = assistant_messages[-3:] if len(assistant_messages) >= 3 else assistant_messages
    conclusion_snippet = " | ".join(msg[:150] for msg in recent)
    round_label = "round" if total_rounds == 1 else "rounds"

    return (
        f"[AUTO-GENERATED FALLBACK — {agent_name} was unavailable after "
        f"{turns_taken} model call(s) and could not self-summarize.]\n\n"
        f"Session ran for {total_rounds} {round_label}. {agent_name} participated in "
        f"{turns_taken} model call(s) before being silenced.\n\n"
        f"Final discussion snapshot (other agents): {conclusion_snippet}"
    )


class ChatRoom:
    """
    Orchestrates the round-robin session loop for the AI Village.

    Args:
        agents: List of Agent subclass instances in turn order.
        cost_controller: CostController instance for budget tracking.
        config: Top-level Config dataclass for session parameters.
        memories: Structured memory dict with "personal" and "shared" keys.

    Why:
        ChatRoom is intentionally thin — it coordinates calls to the other
        modules but doesn't implement their logic. This is the "orchestrator"
        role in the orchestrator/worker pattern: it directs traffic without
        duplicating the work each component already knows how to do.
    """

    def __init__(
        self,
        agents: list[Agent],
        cost_controller: CostController,
        config: Config,
        memories: dict,
        recorder: RunBundleRecorder | None = None,
    ) -> None:
        self._agents = agents
        self._cost = cost_controller
        self._config = config
        self._memories = memories
        self._recorder = recorder
        self._recording_blocked = False
        self._shutdown_results: dict[ShutdownStage, list[ShutdownStageResult]] = {
            stage: [] for stage in ShutdownStage
        }
        self._shutdown_result_actors: dict[ShutdownStage, set[str | None]] = {
            stage: set() for stage in ShutdownStage
        }
        self._max_turns = config.cost_controls.max_turns_per_session
        self._delay = config.cost_controls.inter_turn_delay_seconds
        self._user_input_enabled = config.cost_controls.user_input_enabled
        self._session_state: SessionState | None = None

        # The shared history list — all agents and the user append to this.
        # Format: [{"role": "user"|"assistant", "content": str}, ...]
        self._history: list[dict] = []

    def _generate_with_budget(
        self,
        agent: Agent,
        *,
        history: list[dict],
        goal: str,
        personal_memory: dict | None = None,
        shared_memory: dict | None = None,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
        retry_attempt: int = 1,
    ) -> AgentResponse | None:
        """Run and account for one model operation when budget remains.

        Args:
            agent: Provider adapter making the model call.
            history: Messages supplied to the adapter.
            goal: Goal string supplied to prompt construction.
            personal_memory: Optional personal memory for a conversation turn.
            shared_memory: Optional shared memory for a conversation turn.

        Returns:
            The successful AgentResponse, or None when the pre-call budget gate
            prevents the operation.

        Why:
            Conversation and shutdown calls must share one accounting path. The cap
            is a soft pre-call gate because final token use is unknown until the
            provider returns, so one completed call may cross it but no later call runs.
        """
        if not self._cost.budget_remaining(agent.name):
            return None

        response = agent.generate(
            history=history,
            goal=goal,
            personal_memory=personal_memory,
            shared_memory=shared_memory,
            purpose=purpose,
            retry_attempt=retry_attempt,
        )
        if not response.usage_accounted:
            self._cost.record(
                agent.name, response.input_tokens, response.output_tokens
            )
        return response

    def _record_committed_turn(
        self,
        *,
        round_num: int,
        turn_num: int,
        role: str,
        content: str,
        agent: Agent | None = None,
        response: AgentResponse | None = None,
    ) -> None:
        """Record one message after it enters the authoritative shared history.

        Args:
            round_num: Current one-based round, or zero for the opening seed.
            turn_num: Configured position within the round.
            role: Shared-history role.
            content: Exact content committed to shared history.
            agent: Producing agent for assistant turns.
            response: Normalized provider response for assistant turns.

        Returns:
            None.

        Why:
            Provider completion and history mutation are different facts. A
            committed-turn event identifies which successful operation actually
            became visible to later agents.
        """
        if self._recorder is None:
            return
        operation_id = (
            response.model_operation_ids[-1]
            if response is not None and response.model_operation_ids
            else None
        )
        self._recorder.record_event(
            EventType.TURN_COMMITTED,
            {
                "round": round_num,
                "turn": turn_num,
                "role": role,
                "agent_id": agent.name if agent is not None else None,
                "content": content,
                "rationale": response.thinking if response is not None else None,
                "completion_vote": (
                    _parse_complete_vote(response.message)
                    if response is not None
                    else False
                ),
                "response_format": (
                    response.response_format.value if response is not None else None
                ),
                "producing_model_operation_id": operation_id,
                "input_tokens": response.input_tokens if response is not None else 0,
                "output_tokens": response.output_tokens if response is not None else 0,
            },
            actor_id=agent.name if agent is not None else "user",
            operation_id=operation_id,
        )

    @property
    def session_state(self) -> SessionState | None:
        """Return the current or most recently completed session state.

        Returns:
            SessionState after run() begins, otherwise None.

        Why:
            Callers and tests need to inspect abnormal termination facts even when
            run() re-raises the original interruption or error.
        """
        return self._session_state

    def _finish_experiment_record(self, state: SessionState) -> None:
        """Record final accounting and atomically finalize the run manifest.

        Args:
            state: Authoritative ChatRoom lifecycle facts after shutdown.

        Returns:
            None.

        Why:
            Runtime termination and experiment persistence meet at ChatRoom. The
            mapping keeps the existing runtime enum stable while the experiment
            schema uses a broader cross-phase vocabulary.
        """
        if (
            self._recorder is None
            or self._recording_blocked
            or self._recorder.failed
        ):
            return
        if state.termination_reason is None:
            state.termination_reason = TerminationReason.ERROR

        reason_map = {
            TerminationReason.TURN_LIMIT: ExperimentTerminationReason.TURN_LIMIT,
            TerminationReason.CONSENSUS: ExperimentTerminationReason.CONSENSUS,
            TerminationReason.BUDGET_EXHAUSTED: (
                ExperimentTerminationReason.BUDGET_EXHAUSTED
            ),
            TerminationReason.AGENT_FAILURES: (
                ExperimentTerminationReason.AGENT_FAILURES
            ),
            TerminationReason.INTERRUPTED: ExperimentTerminationReason.INTERRUPTED,
            TerminationReason.ERROR: ExperimentTerminationReason.RUNTIME_ERROR,
        }
        report = self._cost.get_report()
        finished_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        shutdown_results = self._finalize_shutdown_results()
        self._recorder.record_event(
            EventType.RUN_FINISHED,
            {
                "termination_reason": state.termination_reason.value,
                "completed_rounds": state.completed_rounds,
                "final_goal": state.final_goal,
                "total_input_tokens": report.total_input_tokens,
                "total_output_tokens": report.total_output_tokens,
                "estimated_cost_usd": report.estimated_cost_usd,
            },
            timestamp=finished_at,
        )
        initial_lifecycle = self._recorder.manifest.lifecycle
        self._recorder.finalize(
            LifecycleSummary(
                state=RunState.FINISHED,
                started_at=initial_lifecycle.started_at,
                finished_at=finished_at,
                completed_rounds=state.completed_rounds,
                final_goal=state.final_goal,
                termination_reason=reason_map[state.termination_reason],
                requested_shutdown_stages=(
                    initial_lifecycle.requested_shutdown_stages
                ),
                shutdown_stages=shutdown_results,
                error_summary=(
                    "Runtime terminated with an error."
                    if state.termination_reason is TerminationReason.ERROR
                    else None
                ),
            )
        )

    def _record_shutdown_stage(
        self,
        stage: ShutdownStage,
        status: ShutdownStageStatus,
        *,
        actor_id: str | None = None,
        reason: str | None = None,
        related_model_operation_ids: list[str] | None = None,
    ) -> None:
        """Record one concrete shutdown-stage attempt and retain its result.

        Args:
            stage: Maintenance operation being reported.
            status: Completed, skipped, or failed result.
            actor_id: Agent responsible for per-agent stages.
            reason: Required explanation for skipped or failed work.
            related_model_operation_ids: Calls that generated the stage output.

        Returns:
            None.

        Why:
            Event records preserve per-agent detail, while the final manifest
            later aggregates each stage into one honest lifecycle result.
        """
        result = ShutdownStageResult(stage=stage, status=status, reason=reason)
        self._shutdown_results[stage].append(result)
        self._shutdown_result_actors[stage].add(actor_id)
        if self._recorder is not None:
            self._recorder.record_event(
                EventType.SHUTDOWN_STAGE,
                {
                    "stage": stage.value,
                    "status": status.value,
                    "reason": reason,
                    "related_model_operation_ids": (
                        related_model_operation_ids or []
                    ),
                },
                actor_id=actor_id,
            )

    def _finalize_shutdown_results(self) -> list[ShutdownStageResult]:
        """Aggregate detailed stage events into the manifest lifecycle contract.

        Returns:
            One result for every stage requested by the initial manifest.

        Why:
            The manifest schema forbids an apparently complete run with missing
            shutdown outcomes. Per-instance events retain the finer detail.
        """
        if self._recorder is None:
            return []
        results: list[ShutdownStageResult] = []
        for stage in self._recorder.manifest.lifecycle.requested_shutdown_stages:
            if stage in {
                ShutdownStage.PERSONAL_SUMMARY,
                ShutdownStage.DECISION_EXTRACTION,
                ShutdownStage.PERSONAL_MEMORY_WRITE,
            }:
                for agent in self._agents:
                    if agent.name not in self._shutdown_result_actors[stage]:
                        self._record_shutdown_stage(
                            stage,
                            ShutdownStageStatus.SKIPPED,
                            actor_id=agent.name,
                            reason="Shutdown did not reach this agent's stage.",
                        )
            instances = self._shutdown_results[stage]
            if not instances:
                self._record_shutdown_stage(
                    stage,
                    ShutdownStageStatus.SKIPPED,
                    reason="Shutdown did not reach this stage.",
                )
                instances = self._shutdown_results[stage]

            failed = [item for item in instances if item.status is ShutdownStageStatus.FAILED]
            skipped = [
                item for item in instances if item.status is ShutdownStageStatus.SKIPPED
            ]
            if failed:
                results.append(
                    ShutdownStageResult(
                        stage=stage,
                        status=ShutdownStageStatus.FAILED,
                        reason=(
                            f"{len(failed)} of {len(instances)} stage instance(s) failed."
                        ),
                    )
                )
            elif skipped:
                results.append(
                    ShutdownStageResult(
                        stage=stage,
                        status=ShutdownStageStatus.SKIPPED,
                        reason=(
                            f"{len(skipped)} of {len(instances)} stage instance(s) "
                            "were skipped."
                        ),
                    )
                )
            else:
                results.append(
                    ShutdownStageResult(
                        stage=stage,
                        status=ShutdownStageStatus.COMPLETED,
                    )
                )
        return results

    def _save_personal_memory(
        self,
        agent: Agent,
        reflection: dict,
        session_count: int,
        *,
        related_model_operation_ids: list[str],
    ) -> bool:
        """Persist one reflection and record its shutdown-stage result.

        Args:
            agent: Owner of the personal memory file.
            reflection: Existing structured reflection entry.
            session_count: Current cross-memory session number.
            related_model_operation_ids: Calls that generated the entry.

        Returns:
            True after a successful write, otherwise False.

        Why:
            Keeping write observation beside the existing save call distinguishes
            model generation success from durable memory success.
        """
        try:
            memory_module.save_personal(
                agent.name,
                reflection,
                session_count,
                recorder=self._recorder,
                related_model_operation_ids=related_model_operation_ids,
            )
        except RecorderError:
            raise
        except Exception as exc:
            self._record_shutdown_stage(
                ShutdownStage.PERSONAL_MEMORY_WRITE,
                ShutdownStageStatus.FAILED,
                actor_id=agent.name,
                reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                related_model_operation_ids=related_model_operation_ids,
            )
            show_error(f"Failed to save memory for {agent.display_name}: {exc}")
            return False
        self._record_shutdown_stage(
            ShutdownStage.PERSONAL_MEMORY_WRITE,
            ShutdownStageStatus.COMPLETED,
            actor_id=agent.name,
            related_model_operation_ids=related_model_operation_ids,
        )
        return True

    def _save_shared_memory(
        self,
        decisions: list[dict],
        session_count: int,
        *,
        related_model_operation_ids: list[str],
    ) -> bool:
        """Persist shared decisions and record their shutdown-stage result.

        Args:
            decisions: Existing shared-memory decision entries.
            session_count: Current cross-memory session number.
            related_model_operation_ids: Calls that produced or merged decisions.

        Returns:
            True after a successful write, otherwise False.

        Why:
            Shared output can be missing despite a normal runtime termination.
            This wrapper makes durable success, failure, and later skips explicit.
        """
        try:
            memory_module.save_shared(
                decisions,
                session_count,
                recorder=self._recorder,
                related_model_operation_ids=related_model_operation_ids,
            )
        except RecorderError:
            raise
        except Exception as exc:
            self._record_shutdown_stage(
                ShutdownStage.SHARED_MEMORY_WRITE,
                ShutdownStageStatus.FAILED,
                reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                related_model_operation_ids=related_model_operation_ids,
            )
            show_error(f"Failed to save shared memory: {exc}")
            return False
        self._record_shutdown_stage(
            ShutdownStage.SHARED_MEMORY_WRITE,
            ShutdownStageStatus.COMPLETED,
            related_model_operation_ids=related_model_operation_ids,
        )
        return True

    def run(self, initial_goal: str) -> SessionState:
        """
        Start and run a full session until turn limit or user exits.

        Args:
            initial_goal: The starting goal string provided by the user at launch.

        Returns:
            The completed SessionState for a normal termination. If execution is
            interrupted or fails, the exception is re-raised and session_state
            retains the abnormal termination reason.

        Why:
            The session lifecycle lives in one method so the flow is readable
            top-to-bottom: setup → loop → shutdown. Sub-methods handle the
            complexity within each phase.
        """
        state = SessionState(final_goal=initial_goal)
        self._session_state = state
        agent_display_names = [a.display_name for a in self._agents]
        show_session_start(state.final_goal, agent_display_names)
        if not self._user_input_enabled:
            show_autonomous_mode_notice()

        if self._recorder is not None:
            self._recorder.record_event(
                EventType.RUN_STARTED,
                {
                    "initial_goal": state.final_goal,
                    "agent_ids": [agent.name for agent in self._agents],
                },
            )

        # Seed history with the opening goal as a user message BEFORE any agent turn.
        # This is required because Anthropic's API rejects an empty messages list —
        # it mandates at least one user message. Since Haiku goes first and history
        # starts empty, every Haiku call would fail without this seed. Seeding here
        # (at the ChatRoom level) fixes it for all providers uniformly rather than
        # adding a defensive patch inside ClaudeAgent.
        self._history.append({
            "role": "user",
            "content": f"Let's get started. Our goal: {state.final_goal}",
        })
        self._record_committed_turn(
            round_num=0,
            turn_num=0,
            role="user",
            content=self._history[-1]["content"],
        )

        log_path, log_file = _open_session_log(self._config.cost_controls.log_phase)
        show_info(f"Logging session to {log_path}")

        try:
            self._run_loop(state, log_file)
        except RecorderError:
            self._recording_blocked = True
            state.termination_reason = TerminationReason.ERROR
            raise
        except KeyboardInterrupt:
            state.termination_reason = TerminationReason.INTERRUPTED
            raise
        except Exception:
            state.termination_reason = TerminationReason.ERROR
            raise
        finally:
            # Always close the legacy log and save memory, even if execution fails.
            log_file.close()
            try:
                self._shutdown(state)
            except RecorderError:
                self._recording_blocked = True
                state.termination_reason = TerminationReason.ERROR
                raise
            except KeyboardInterrupt:
                state.termination_reason = TerminationReason.INTERRUPTED
                raise
            except Exception:
                state.termination_reason = TerminationReason.ERROR
                raise
            finally:
                # Shutdown performs model calls, so accounting and the experiment
                # manifest are finalized only after it finishes or fails.
                self._finish_experiment_record(state)
                show_session_summary(self._cost.get_report())
                show_info(f"Session log saved to {log_path}")

        return state

    def _run_loop(self, state: SessionState, log_file) -> None:
        """
        Execute the main round-robin session loop.

        Args:
            state: Mutable lifecycle state containing the current session goal.
            log_file: Open JSONL file handle for logging each turn.

        Returns:
            None. Updates state as rounds complete and the session terminates.

        Why:
            Separating the loop from run() makes it easier to test the loop
            logic independently and keeps run() readable as a high-level summary.
        """
        for round_num in range(1, self._max_turns + 1):
            # Track [COMPLETE] votes per round — reset each round so votes
            # always reflect the current state, not stale prior-round opinions.
            complete_votes: set[str] = set()

            # --- Agent turns (one per agent in round-robin order) ---
            for turn_num, agent in enumerate(self._agents, start=1):
                if not self._cost.budget_remaining(agent.name):
                    show_agent_silenced(agent.display_name, agent.color)
                    continue

                # Retry up to max_error_count times before silencing the agent.
                # This handles transient failures (network blips, rate limits)
                # without crashing the whole session over one bad API call.
                error_count = 0
                max_error_count = 3
                response = None

                while error_count < max_error_count:
                    try:
                        # Extract structured memory for this agent from the
                        # memories dict. personal_memories is keyed by agent name;
                        # shared_memory is the same for all agents.
                        personal_memories = self._memories.get("personal", {})
                        response = self._generate_with_budget(
                            agent,
                            history=self._history,
                            goal=state.final_goal,
                            personal_memory=personal_memories.get(agent.name),
                            shared_memory=self._memories.get("shared"),
                            purpose=ModelOperationPurpose.CONVERSATION,
                            retry_attempt=error_count + 1,
                        )
                        break  # success — exit the retry loop immediately
                    except RecorderError:
                        raise
                    except Exception as e:
                        show_error(f"Error generating response for {agent.display_name}: {e}")
                        error_count += 1
                        # loop continues to retry; exits when error_count reaches max

                if response is None:
                    # All retries failed — silence this agent for the rest of the session
                    self._cost.silence(agent.name)
                    show_agent_silenced(agent.display_name, agent.color)
                    continue

                # Add the agent's MESSAGE (not thinking) to shared history.
                # Thinking is intentionally kept private — other agents don't see it.
                # Prefix with the agent's display name so other agents (and the same
                # agent in later turns) can distinguish who said what. Without labels,
                # agents can't tell their own prior messages from others' — this causes
                # Gemini to think it already said everything (degenerate short responses)
                # and Haiku/Mini to repeat points they think are "theirs" (looping).
                labeled_message = f"[{agent.display_name}]: {response.message}"
                self._history.append({"role": "assistant", "content": labeled_message})
                self._record_committed_turn(
                    round_num=round_num,
                    turn_num=turn_num,
                    role="assistant",
                    content=response.message,
                    agent=agent,
                    response=response,
                )

                show_turn(
                    display_name=agent.display_name,
                    color=agent.color,
                    response=response,
                    turn_number=turn_num,
                    round_number=round_num,
                )

                _log_turn(
                    log_file=log_file,
                    role="assistant",
                    agent_name=agent.name,
                    content=response.message,
                    thinking=response.thinking,
                    input_tokens=response.input_tokens,
                    output_tokens=response.output_tokens,
                    model=response.model,
                    round_num=round_num,
                    turn_num=turn_num,
                    response_format=response.response_format.value,
                    raw_response=response.raw_response,
                )

                # Check if this agent voted [COMPLETE] in their message
                if _parse_complete_vote(response.message):
                    complete_votes.add(agent.name)
                    show_completion_vote(agent.display_name, agent.color)

                # Sleep between agent turns to stay within provider rate limits
                time.sleep(self._delay)

            # A round is complete once every eligible agent had its opportunity
            # to act. Consensus and exhaustion below therefore count this round.
            state.completed_rounds = round_num

            # --- Check for [COMPLETE] consensus ---
            # Active agents = those not silenced (still contributing to the discussion).
            # If all active agents voted [COMPLETE] this round, the goal is achieved.
            active_agents = {
                a.name for a in self._agents
                if not self._cost.get_usage(a.name).silenced
            }
            if active_agents and complete_votes >= active_agents:
                show_goal_complete()
                state.termination_reason = TerminationReason.CONSENSUS
                return

            # --- Early exit if all agents are silenced ---
            # Check after every agent round. If nobody can respond, prompting the
            # user would be misleading — the session is effectively over.
            if all(self._cost.get_usage(a.name).silenced for a in self._agents):
                show_info("All agents have been silenced. Ending session early.")
                silence_reasons = {
                    self._cost.get_usage(agent.name).silence_reason
                    for agent in self._agents
                }
                if silence_reasons == {SilenceReason.BUDGET}:
                    state.termination_reason = TerminationReason.BUDGET_EXHAUSTED
                else:
                    state.termination_reason = TerminationReason.AGENT_FAILURES
                return

            # --- User turn (after each full agent round) ---
            if not self._user_input_enabled:
                # Autonomous mode: skip the prompt entirely and inject the placeholder
                # directly. The placeholder is still required to keep message alternation
                # valid for Anthropic's API (last message must be a user turn).
                self._history.append({
                    "role": "user",
                    "content": "[User is observing this round - continue the discussion]",
                })
                self._record_committed_turn(
                    round_num=round_num,
                    turn_num=0,
                    role="user",
                    content=self._history[-1]["content"],
                )
                continue

            user_input = prompt_user(round_number=round_num)

            if not user_input.strip():
                # Empty input = "pass" — user watches without contributing this round.
                # We still inject a placeholder into history because Anthropic's API
                # requires the last message before generation to be a user turn.
                self._history.append({
                    "role": "user",
                    "content": "[User is observing this round - continue the discussion]",
                })
                self._record_committed_turn(
                    round_num=round_num,
                    turn_num=0,
                    role="user",
                    content=self._history[-1]["content"],
                )
                continue

            # Check for goal update command: "goal: <new goal text>"
            if user_input.lower().startswith("goal:"):
                new_goal = user_input[len("goal:"):].strip()
                if new_goal:
                    state.final_goal = new_goal
                    show_new_goal(state.final_goal)
                    # Inject a system note into history so agents see the goal changed
                    goal_notice = (
                        f"[SYSTEM] The goal has been updated to: {state.final_goal}"
                    )
                    self._history.append({"role": "user", "content": goal_notice})
                    self._record_committed_turn(
                        round_num=round_num,
                        turn_num=0,
                        role="user",
                        content=goal_notice,
                    )
                    _log_turn(
                        log_file=log_file,
                        role="user",
                        agent_name=None,
                        content=goal_notice,
                        thinking=None,
                        input_tokens=0,
                        output_tokens=0,
                        model=None,
                        round_num=round_num,
                        turn_num=0,
                    )
                    continue

            # Regular user message — add to shared history and display
            self._history.append({"role": "user", "content": user_input})
            self._record_committed_turn(
                round_num=round_num,
                turn_num=0,
                role="user",
                content=user_input,
            )
            show_user_message(user_input)
            _log_turn(
                log_file=log_file,
                role="user",
                agent_name=None,
                content=user_input,
                thinking=None,
                input_tokens=0,
                output_tokens=0,
                model=None,
                round_num=round_num,
                turn_num=0,
            )

        state.termination_reason = TerminationReason.TURN_LIMIT

    def _shutdown(self, state: SessionState) -> None:
        """
        Run end-of-session cleanup by saving structured memories.

        The shutdown process has three passes:
        1. Personal summaries — each agent summarizes the session (structured format)
        2. Decision extraction — each agent lists concrete group decisions
        3. Consensus merger — one agent (cheapest) identifies decisions in 2+ lists

        Args:
            state: Authoritative final goal, completed rounds, and termination reason.

        Returns:
            None.

        Why:
            Shutdown is separated so run() can call it from a finally block,
            guaranteeing memory is saved even if the session loop raised an error.
            The 3-pass consensus extraction is more robust than asking a single
            agent — it avoids one agent's bias dominating the shared record.
        """
        if self._recording_blocked or (
            self._recorder is not None and self._recorder.failed
        ):
            return

        # Use the highest active personal or shared count so one stale file cannot
        # cause a duplicate session number in another memory stream.
        prior_session_counts = [0]
        for agent in self._agents:
            personal = self._memories.get("personal", {}).get(agent.name)
            if personal:
                prior_session_counts.append(personal.get("session_count", 0))
        shared = self._memories.get("shared")
        if shared:
            prior_session_counts.append(shared.get("session_count", 0))
        session_count = max(prior_session_counts) + 1

        # --- Pass 1: Personal structured summaries ---
        show_info("Generating memory summaries...")
        available_agents = []  # agents that completed a personal summary

        for agent in self._agents:
            usage = self._cost.get_usage(agent.name)

            if not self._cost.budget_remaining(agent.name):
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_SUMMARY,
                    ShutdownStageStatus.SKIPPED,
                    actor_id=agent.name,
                    reason="Token budget exhausted before personal summary.",
                )
                # Save a fallback summary in structured format
                fallback = _build_fallback_summary(
                    agent_name=agent.display_name,
                    turns_taken=usage.turns_taken,
                    total_rounds=state.completed_rounds,
                    history=self._history,
                )
                reflection = {
                    "session": session_count,
                    "goal": state.final_goal,
                    "summary": fallback,
                    "my_contributions": "Agent was unavailable for memory generation.",
                    "open_questions": [],
                }
                if self._save_personal_memory(
                    agent,
                    reflection,
                    session_count,
                    related_model_operation_ids=[],
                ):
                    show_info(
                        f"Memory saved for {agent.display_name} (fallback — "
                        f"silenced after {usage.turns_taken} model call(s))."
                    )
                continue

            try:
                summary_prompt = _build_memory_summary_prompt(agent.name, self._history)
                summary_history = [{"role": "user", "content": summary_prompt}]
                summary_response = self._generate_with_budget(
                    agent,
                    history=summary_history,
                    goal="Summarize this session for your memory.",
                    purpose=ModelOperationPurpose.PERSONAL_SUMMARY,
                )
            except RecorderError:
                raise
            except Exception as exc:
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_SUMMARY,
                    ShutdownStageStatus.FAILED,
                    actor_id=agent.name,
                    reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                )
                show_error(
                    f"Failed to generate memory for {agent.display_name}: {exc}"
                )
                # Preserve the session boundary even when a provider cannot
                # produce its own reflection. This is the same deterministic
                # fallback used after budget exhaustion and contains no invented
                # provider-authored claims.
                usage = self._cost.get_usage(agent.name)
                fallback = _build_fallback_summary(
                    agent_name=agent.display_name,
                    turns_taken=usage.turns_taken,
                    total_rounds=state.completed_rounds,
                    history=self._history,
                )
                reflection = {
                    "session": session_count,
                    "goal": state.final_goal,
                    "summary": fallback,
                    "my_contributions": "Agent was unavailable for memory generation.",
                    "open_questions": [],
                }
                if self._save_personal_memory(
                    agent,
                    reflection,
                    session_count,
                    related_model_operation_ids=[],
                ):
                    show_info(
                        f"Memory saved for {agent.display_name} "
                        "(fallback after summary failure)."
                    )
                continue

            if summary_response is None:
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_SUMMARY,
                    ShutdownStageStatus.SKIPPED,
                    actor_id=agent.name,
                    reason="Token budget exhausted before personal summary.",
                )
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_MEMORY_WRITE,
                    ShutdownStageStatus.SKIPPED,
                    actor_id=agent.name,
                    reason="Personal summary was unavailable.",
                )
                continue

            try:
                parsed = _parse_structured_summary(summary_response.message)
            except Exception as exc:
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_SUMMARY,
                    ShutdownStageStatus.FAILED,
                    actor_id=agent.name,
                    reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                    related_model_operation_ids=(
                        summary_response.model_operation_ids
                    ),
                )
                self._record_shutdown_stage(
                    ShutdownStage.PERSONAL_MEMORY_WRITE,
                    ShutdownStageStatus.SKIPPED,
                    actor_id=agent.name,
                    reason="Personal summary could not be parsed.",
                    related_model_operation_ids=(
                        summary_response.model_operation_ids
                    ),
                )
                show_error(
                    f"Failed to parse memory for {agent.display_name}: {exc}"
                )
                continue

            self._record_shutdown_stage(
                ShutdownStage.PERSONAL_SUMMARY,
                ShutdownStageStatus.COMPLETED,
                actor_id=agent.name,
                related_model_operation_ids=summary_response.model_operation_ids,
            )
            reflection = {
                "session": session_count,
                "goal": state.final_goal,
                "summary": parsed["summary"],
                "my_contributions": parsed["my_contributions"],
                "open_questions": parsed["open_questions"],
            }
            if self._save_personal_memory(
                agent,
                reflection,
                session_count,
                related_model_operation_ids=summary_response.model_operation_ids,
            ):
                available_agents.append(agent)
                show_info(f"Memory saved for {agent.display_name}.")

        # --- Pass 2: Decision extraction (each agent lists decisions) ---
        agent_decisions: dict[str, list[str]] = {}
        agent_decision_operations: dict[str, list[str]] = {}
        if available_agents:
            show_info("Extracting consensus decisions...")
        available_names = {agent.name for agent in available_agents}
        for agent in self._agents:
            if agent.name not in available_names:
                self._record_shutdown_stage(
                    ShutdownStage.DECISION_EXTRACTION,
                    ShutdownStageStatus.SKIPPED,
                    actor_id=agent.name,
                    reason="No successfully written personal summary was available.",
                )
                continue
            try:
                decision_prompt = _build_decision_extraction_prompt(self._history)
                decision_history = [{"role": "user", "content": decision_prompt}]
                decision_response = self._generate_with_budget(
                    agent,
                    history=decision_history,
                    goal="List the decisions from this session.",
                    purpose=ModelOperationPurpose.DECISION_EXTRACTION,
                )
                if decision_response is None:
                    self._record_shutdown_stage(
                        ShutdownStage.DECISION_EXTRACTION,
                        ShutdownStageStatus.SKIPPED,
                        actor_id=agent.name,
                        reason="Token budget exhausted before decision extraction.",
                    )
                    show_info(
                        f"Skipping decision extraction for {agent.display_name}: "
                        "token budget exhausted."
                    )
                    continue
                decisions = _parse_decisions(decision_response.message)
                agent_decisions[agent.display_name] = decisions
                agent_decision_operations[agent.display_name] = (
                    decision_response.model_operation_ids
                )
                self._record_shutdown_stage(
                    ShutdownStage.DECISION_EXTRACTION,
                    ShutdownStageStatus.COMPLETED,
                    actor_id=agent.name,
                    related_model_operation_ids=(
                        decision_response.model_operation_ids
                    ),
                )
            except RecorderError:
                raise
            except Exception as exc:
                self._record_shutdown_stage(
                    ShutdownStage.DECISION_EXTRACTION,
                    ShutdownStageStatus.FAILED,
                    actor_id=agent.name,
                    reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                )
                show_error(
                    f"Failed to extract decisions from {agent.display_name}: {exc}"
                )

        # --- Pass 3: Consensus merger (cheapest agent merges the lists) ---
        if len(agent_decisions) >= 2:
            # Prefer the first agent with extracted decisions and remaining budget.
            merger_agent = next(
                (
                    agent
                    for agent in available_agents
                    if agent.display_name in agent_decisions
                    and self._cost.budget_remaining(agent.name)
                ),
                None,
            )
            if merger_agent is None:
                self._record_shutdown_stage(
                    ShutdownStage.CONSENSUS_MERGE,
                    ShutdownStageStatus.SKIPPED,
                    reason="No eligible agent had token budget remaining.",
                )
                self._record_shutdown_stage(
                    ShutdownStage.SHARED_MEMORY_WRITE,
                    ShutdownStageStatus.SKIPPED,
                    reason="Consensus merge did not produce decisions.",
                )
                show_info("Skipping consensus merge: no agent has token budget remaining.")
            else:
                merger_response: AgentResponse | None = None
                consensus_decisions: list[str] | None = None
                try:
                    merger_prompt = _build_decision_merger_prompt(agent_decisions)
                    merger_history = [{"role": "user", "content": merger_prompt}]
                    merger_response = self._generate_with_budget(
                        merger_agent,
                        history=merger_history,
                        goal="Identify consensus decisions.",
                        purpose=ModelOperationPurpose.CONSENSUS_MERGE,
                    )
                    if merger_response is None:
                        self._record_shutdown_stage(
                            ShutdownStage.CONSENSUS_MERGE,
                            ShutdownStageStatus.SKIPPED,
                            actor_id=merger_agent.name,
                            reason="Token budget exhausted before consensus merge.",
                        )
                        self._record_shutdown_stage(
                            ShutdownStage.SHARED_MEMORY_WRITE,
                            ShutdownStageStatus.SKIPPED,
                            reason="Consensus merge did not produce decisions.",
                        )
                        show_info(
                            "Skipping consensus merge: merger token budget exhausted."
                        )
                    else:
                        consensus_decisions = _parse_decisions(
                            merger_response.message
                        )
                except RecorderError:
                    raise
                except Exception as exc:
                    self._record_shutdown_stage(
                        ShutdownStage.CONSENSUS_MERGE,
                        ShutdownStageStatus.FAILED,
                        actor_id=merger_agent.name,
                        reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                    )
                    self._record_shutdown_stage(
                        ShutdownStage.SHARED_MEMORY_WRITE,
                        ShutdownStageStatus.SKIPPED,
                        reason="Consensus merge failed.",
                    )
                    show_error(f"Failed to merge consensus decisions: {exc}")

                if merger_response is not None and consensus_decisions is not None:
                    self._record_shutdown_stage(
                        ShutdownStage.CONSENSUS_MERGE,
                        ShutdownStageStatus.COMPLETED,
                        actor_id=merger_agent.name,
                        related_model_operation_ids=(
                            merger_response.model_operation_ids
                        ),
                    )
                    if consensus_decisions:
                        decision_entry = {
                            "session": session_count,
                            "goal": state.final_goal,
                            "items": consensus_decisions,
                        }
                        if self._save_shared_memory(
                            [decision_entry],
                            session_count,
                            related_model_operation_ids=(
                                merger_response.model_operation_ids
                            ),
                        ):
                            show_info(
                                f"Shared memory saved: {len(consensus_decisions)} "
                                "consensus decision(s)."
                            )
                    else:
                        self._record_shutdown_stage(
                            ShutdownStage.SHARED_MEMORY_WRITE,
                            ShutdownStageStatus.SKIPPED,
                            reason="Consensus merge produced no decisions.",
                            related_model_operation_ids=(
                                merger_response.model_operation_ids
                            ),
                        )
                        show_info("No consensus decisions identified this session.")
        elif agent_decisions:
            # Only one agent could extract decisions — save them directly
            # (no merger needed, but less confidence in consensus)
            only_agent_name = list(agent_decisions.keys())[0]
            single_decisions = agent_decisions[only_agent_name]
            self._record_shutdown_stage(
                ShutdownStage.CONSENSUS_MERGE,
                ShutdownStageStatus.SKIPPED,
                reason="Only one agent completed decision extraction.",
            )
            if single_decisions:
                decision_entry = {
                    "session": session_count,
                    "goal": state.final_goal,
                    "items": single_decisions,
                }
                if self._save_shared_memory(
                    [decision_entry],
                    session_count,
                    related_model_operation_ids=agent_decision_operations[
                        only_agent_name
                    ],
                ):
                    show_info(
                        f"Shared memory saved: {len(single_decisions)} decision(s) "
                        f"(from {only_agent_name} only — others unavailable)."
                    )
            else:
                self._record_shutdown_stage(
                    ShutdownStage.SHARED_MEMORY_WRITE,
                    ShutdownStageStatus.SKIPPED,
                    reason="The only decision extraction produced no decisions.",
                    related_model_operation_ids=agent_decision_operations[
                        only_agent_name
                    ],
                )
        else:
            self._record_shutdown_stage(
                ShutdownStage.CONSENSUS_MERGE,
                ShutdownStageStatus.SKIPPED,
                reason="No agent completed decision extraction.",
            )
            self._record_shutdown_stage(
                ShutdownStage.SHARED_MEMORY_WRITE,
                ShutdownStageStatus.SKIPPED,
                reason="No decisions were available to write.",
            )
