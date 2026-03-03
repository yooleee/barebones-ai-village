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
import time
from datetime import datetime
from pathlib import Path

from village.agent import Agent
from village.cost_controller import CostController
from village.display import (
    show_session_start,
    show_autonomous_mode_notice,
    show_turn,
    show_agent_silenced,
    show_new_goal,
    show_user_message,
    prompt_user,
    show_session_summary,
    show_info,
    show_error,
)
import village.memory as memory_module
from village.config import Config


# JSONL session logs are written here, relative to project root
LOGS_DIR = Path("logs")


def _open_session_log() -> tuple[Path, object]:
    """
    Create a new JSONL log file for this session with a timestamped filename.

    Args:
        None.

    Returns:
        Tuple of (log_path, open file handle). Caller is responsible for closing.

    Why:
        A new file per session (not one appended file) keeps logs self-contained
        and easy to diff or archive. JSONL (one JSON object per line) makes logs
        machine-readable without loading the entire file as a single JSON array.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = LOGS_DIR / f"session_{timestamp}.jsonl"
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
    }
    log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log_file.flush()  # flush after each turn so logs survive a crash


def _build_memory_summary_prompt(agent_name: str, transcript: list[dict]) -> str:
    """
    Build the prompt used to ask an agent to summarize the session for memory.

    Args:
        agent_name: The agent's internal name (used to address it by persona).
        transcript: List of {"role", "content"} dicts from the full session.

    Returns:
        A prompt string asking the agent to write a brief session summary.

    Why:
        Each agent generates its OWN summary rather than sharing a single one.
        This gives each agent a slightly different perspective on what happened,
        which is more realistic and produces more interesting cross-session behavior.
    """
    transcript_text = "\n".join(
        f"[{msg['role'].upper()}]: {msg['content']}" for msg in transcript
    )
    return (
        f"Below is the transcript of the AI Village session you just participated in.\n\n"
        f"{transcript_text}\n\n"
        f"In 3-5 sentences, write a first-person summary of this session from your perspective. "
        f"Focus on: what the group discussed, any decisions or conclusions reached, "
        f"and what you personally contributed. This summary will be your memory for the next session."
    )


def _build_fallback_summary(
    agent_name: str,
    turns_taken: int,
    total_rounds: int,
    history: list[dict],
) -> str:
    """
    Build a minimal memory summary for an agent that was silenced by errors.

    Args:
        agent_name: Display name of the silenced agent (e.g., "Flash").
        turns_taken: How many turns the agent completed before being silenced.
        total_rounds: Total rounds in the session (for context on how much was missed).
        history: The full shared conversation history.

    Returns:
        A short summary string suitable for saving to the agent's memory file.

    Why:
        When an agent is silenced by API errors (not budget), calling agent.generate()
        for a memory summary would hit the same failure. Instead, we construct a
        factual summary from the transcript so the agent still has *some* context
        in the next session — knowing the topic and outcome is better than having
        no memory file at all. The summary is intentionally terse and factual
        (not generated by an LLM) to avoid misrepresenting what the agent contributed.
    """
    # Extract the last few assistant messages to capture the session's conclusion.
    # These are from OTHER agents (this agent was silenced), but they tell the
    # silenced agent what the group decided in its absence.
    assistant_messages = [m["content"] for m in history if m["role"] == "assistant"]
    # Take the last 3 messages as a snapshot of where the conversation ended
    recent = assistant_messages[-3:] if len(assistant_messages) >= 3 else assistant_messages
    conclusion_snippet = " | ".join(msg[:150] for msg in recent)

    return (
        f"[AUTO-GENERATED FALLBACK — {agent_name} was silenced after "
        f"{turns_taken} turn(s) due to API errors and could not self-summarize.]\n\n"
        f"Session ran for {total_rounds} rounds. {agent_name} participated in "
        f"{turns_taken} turn(s) before being silenced.\n\n"
        f"Final discussion snapshot (other agents): {conclusion_snippet}"
    )


class ChatRoom:
    """
    Orchestrates the round-robin session loop for the AI Village.

    Args:
        agents: List of Agent subclass instances in turn order.
        cost_controller: CostController instance for budget tracking.
        config: Top-level Config dataclass for session parameters.
        memories: Dict mapping agent name → prior session summary (or None).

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
        memories: dict[str, str | None],
    ) -> None:
        self._agents = agents
        self._cost = cost_controller
        self._config = config
        self._memories = memories
        self._max_turns = config.cost_controls.max_turns_per_session
        self._delay = config.cost_controls.inter_turn_delay_seconds
        self._user_input_enabled = config.cost_controls.user_input_enabled

        # The shared history list — all agents and the user append to this.
        # Format: [{"role": "user"|"assistant", "content": str}, ...]
        self._history: list[dict] = []

    def run(self, initial_goal: str) -> None:
        """
        Start and run a full session until turn limit or user exits.

        Args:
            initial_goal: The starting goal string provided by the user at launch.

        Returns:
            None. Runs the session to completion, then shuts down.

        Why:
            The session lifecycle lives in one method so the flow is readable
            top-to-bottom: setup → loop → shutdown. Sub-methods handle the
            complexity within each phase.
        """
        goal = initial_goal
        agent_display_names = [a.display_name for a in self._agents]
        show_session_start(goal, agent_display_names)
        if not self._user_input_enabled:
            show_autonomous_mode_notice()

        # Seed history with the opening goal as a user message BEFORE any agent turn.
        # This is required because Anthropic's API rejects an empty messages list —
        # it mandates at least one user message. Since Haiku goes first and history
        # starts empty, every Haiku call would fail without this seed. Seeding here
        # (at the ChatRoom level) fixes it for all providers uniformly rather than
        # adding a defensive patch inside ClaudeAgent.
        self._history.append({"role": "user", "content": f"Let's get started. Our goal: {goal}"})

        log_path, log_file = _open_session_log()
        show_info(f"Logging session to {log_path}")

        try:
            goal = self._run_loop(goal, log_file)
        finally:
            # Always close the log and save memory, even if an exception occurs
            log_file.close()
            self._shutdown(log_path)

    def _run_loop(self, goal: str, log_file) -> str:
        """
        Execute the main round-robin session loop.

        Args:
            goal: Current session goal (may be updated by user mid-session).
            log_file: Open JSONL file handle for logging each turn.

        Returns:
            The final goal string at the time the session ended.

        Why:
            Separating the loop from run() makes it easier to test the loop
            logic independently and keeps run() readable as a high-level summary.
        """
        for round_num in range(1, self._max_turns + 1):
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
                        response = agent.generate(
                            history=self._history,
                            goal=goal,
                            memory=self._memories.get(agent.name),
                        )
                        break  # success — exit the retry loop immediately
                    except Exception as e:
                        show_error(f"Error generating response for {agent.display_name}: {e}")
                        error_count += 1
                        # loop continues to retry; exits when error_count reaches max

                if response is None:
                    # All retries failed — silence this agent for the rest of the session
                    self._cost._usage[agent.name].silenced = True
                    show_agent_silenced(agent.display_name, agent.color)
                    continue

                self._cost.record(agent.name, response.input_tokens, response.output_tokens)

                # Add the agent's MESSAGE (not thinking) to shared history.
                # Thinking is intentionally kept private — other agents don't see it.
                # Prefix with the agent's display name so other agents (and the same
                # agent in later turns) can distinguish who said what. Without labels,
                # agents can't tell their own prior messages from others' — this causes
                # Gemini to think it already said everything (degenerate short responses)
                # and Haiku/Mini to repeat points they think are "theirs" (looping).
                labeled_message = f"[{agent.display_name}]: {response.message}"
                self._history.append({"role": "assistant", "content": labeled_message})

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
                )

                # Sleep between agent turns to stay within provider rate limits
                time.sleep(self._delay)

            # --- Early exit if all agents are silenced ---
            # Check after every agent round. If nobody can respond, prompting the
            # user would be misleading — the session is effectively over.
            if all(self._cost._usage[a.name].silenced for a in self._agents):
                show_info("All agents have been silenced. Ending session early.")
                return goal

            # --- User turn (after each full agent round) ---
            if not self._user_input_enabled:
                # Autonomous mode: skip the prompt entirely and inject the placeholder
                # directly. The placeholder is still required to keep message alternation
                # valid for Anthropic's API (last message must be a user turn).
                self._history.append({
                    "role": "user",
                    "content": "[User is observing this round - continue the discussion]",
                })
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
                continue

            # Check for goal update command: "goal: <new goal text>"
            if user_input.lower().startswith("goal:"):
                new_goal = user_input[len("goal:"):].strip()
                if new_goal:
                    goal = new_goal
                    show_new_goal(goal)
                    # Inject a system note into history so agents see the goal changed
                    goal_notice = f"[SYSTEM] The goal has been updated to: {goal}"
                    self._history.append({"role": "user", "content": goal_notice})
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

        return goal

    def _shutdown(self, log_path: Path) -> None:
        """
        Run end-of-session cleanup: display summary, save agent memories.

        Args:
            log_path: Path to the completed session JSONL log file.

        Returns:
            None.

        Why:
            Shutdown is separated so run() can call it from a finally block,
            guaranteeing memory is saved even if the session loop raised an error.
        """
        # Show cost/token summary table
        report = self._cost.get_report()
        show_session_summary(report)

        # Ask each agent to summarize the session for its memory file.
        # Agents silenced by errors (not budget) get a fallback summary instead
        # of another API call that would likely fail again.
        show_info("Generating memory summaries...")
        for agent in self._agents:
            usage = self._cost._usage.get(agent.name)

            # Detect error-silenced agents: silenced=True but tokens well below cap.
            # Budget-silenced agents have total_tokens >= cap; error-silenced agents
            # were silenced manually in the retry loop after 3 consecutive API failures.
            error_silenced = (
                usage is not None
                and usage.silenced
                and usage.total_tokens < self._cost._cap
            )

            if error_silenced:
                # Don't attempt an API call — the same failure will likely recur.
                # Save a fallback summary built from what we know about the session.
                fallback = _build_fallback_summary(
                    agent_name=agent.display_name,
                    turns_taken=usage.turns_taken if usage else 0,
                    total_rounds=self._max_turns,
                    history=self._history,
                )
                memory_module.save(agent.name, fallback)
                show_info(
                    f"Memory saved for {agent.display_name} (fallback — "
                    f"agent was silenced after {usage.turns_taken} turn(s) due to errors)."
                )
                continue

            try:
                summary_prompt = _build_memory_summary_prompt(agent.name, self._history)
                # Use a minimal history (just the summary request) for the memory call
                summary_history = [{"role": "user", "content": summary_prompt}]
                summary_response = agent.generate(
                    history=summary_history,
                    goal="Summarize this session for your memory.",
                    memory=None,  # don't pass prior memory into the summary call
                )
                # The summary is in response.message (thinking is discarded)
                memory_module.save(agent.name, summary_response.message)
                show_info(f"Memory saved for {agent.display_name}.")
            except Exception as e:
                # Memory saving failure is non-critical — log and continue
                show_error(f"Failed to save memory for {agent.display_name}: {e}")

        show_info(f"Session log saved to {log_path}")
