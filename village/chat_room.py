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

from village.agent import Agent, _parse_complete_vote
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
    import re

    summary = ""
    contributions = ""
    open_questions: list[str] = []

    # Extract each section using regex — flexible about whitespace and ordering
    summary_match = re.search(r"SUMMARY:\s*(.+?)(?=MY_CONTRIBUTIONS:|OPEN_QUESTIONS:|$)", raw_text, re.DOTALL)
    contributions_match = re.search(r"MY_CONTRIBUTIONS:\s*(.+?)(?=SUMMARY:|OPEN_QUESTIONS:|$)", raw_text, re.DOTALL)
    questions_match = re.search(r"OPEN_QUESTIONS:\s*(.+?)(?=SUMMARY:|MY_CONTRIBUTIONS:|$)", raw_text, re.DOTALL)

    if summary_match:
        summary = summary_match.group(1).strip()
    else:
        # Fallback: use the whole response as the summary
        summary = raw_text.strip()

    if contributions_match:
        contributions = contributions_match.group(1).strip()
    else:
        contributions = "Not parsed from response."

    if questions_match:
        raw_questions = questions_match.group(1).strip()
        if raw_questions.lower() != "none" and raw_questions:
            # Split on commas and clean up each question
            open_questions = [q.strip() for q in raw_questions.split(",") if q.strip()]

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
        if line.upper().startswith("DECISION:"):
            content = line[len("DECISION:"):].strip()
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

        log_path, log_file = _open_session_log(self._config.cost_controls.log_phase)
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
                        response = agent.generate(
                            history=self._history,
                            goal=goal,
                            personal_memory=personal_memories.get(agent.name),
                            shared_memory=self._memories.get("shared"),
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

                # Check if this agent voted [COMPLETE] in their message
                if _parse_complete_vote(response.message):
                    complete_votes.add(agent.name)
                    show_completion_vote(agent.display_name, agent.color)

                # Sleep between agent turns to stay within provider rate limits
                time.sleep(self._delay)

            # --- Check for [COMPLETE] consensus ---
            # Active agents = those not silenced (still contributing to the discussion).
            # If all active agents voted [COMPLETE] this round, the goal is achieved.
            active_agents = {
                a.name for a in self._agents
                if not self._cost._usage[a.name].silenced
            }
            if active_agents and complete_votes >= active_agents:
                show_goal_complete()
                return goal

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
        Run end-of-session cleanup: display summary, save structured memories.

        The shutdown process has three passes:
        1. Personal summaries — each agent summarizes the session (structured format)
        2. Decision extraction — each agent lists concrete group decisions
        3. Consensus merger — one agent (cheapest) identifies decisions in 2+ lists

        Args:
            log_path: Path to the completed session JSONL log file.

        Returns:
            None.

        Why:
            Shutdown is separated so run() can call it from a finally block,
            guaranteeing memory is saved even if the session loop raised an error.
            The 3-pass consensus extraction is more robust than asking a single
            agent — it avoids one agent's bias dominating the shared record.
        """
        # Show cost/token summary table
        report = self._cost.get_report()
        show_session_summary(report)

        # Determine the session number for this session
        # Check existing personal memory files to find the current session count
        session_count = 1
        for agent in self._agents:
            personal = self._memories.get("personal", {}).get(agent.name)
            if personal and personal.get("session_count", 0) >= session_count:
                session_count = personal["session_count"] + 1
                break

        # Extract the goal from the seed message in history
        goal = "Unknown goal"
        if self._history:
            # The first message is always "Let's get started. Our goal: <goal>"
            first_msg = self._history[0].get("content", "")
            if "Our goal:" in first_msg:
                goal = first_msg.split("Our goal:")[-1].strip()

        # --- Pass 1: Personal structured summaries ---
        show_info("Generating memory summaries...")
        available_agents = []  # agents that can make API calls (not error-silenced)

        for agent in self._agents:
            usage = self._cost._usage.get(agent.name)

            # Detect error-silenced agents: silenced=True but tokens well below cap
            error_silenced = (
                usage is not None
                and usage.silenced
                and usage.total_tokens < self._cost._cap
            )

            if error_silenced:
                # Save a fallback summary in structured format
                fallback = _build_fallback_summary(
                    agent_name=agent.display_name,
                    turns_taken=usage.turns_taken if usage else 0,
                    total_rounds=self._max_turns,
                    history=self._history,
                )
                reflection = {
                    "session": session_count,
                    "goal": goal,
                    "summary": fallback,
                    "my_contributions": "Agent was silenced due to API errors.",
                    "open_questions": [],
                }
                memory_module.save_personal(agent.name, reflection, session_count)
                show_info(
                    f"Memory saved for {agent.display_name} (fallback — "
                    f"silenced after {usage.turns_taken} turn(s) due to errors)."
                )
                continue

            try:
                summary_prompt = _build_memory_summary_prompt(agent.name, self._history)
                summary_history = [{"role": "user", "content": summary_prompt}]
                summary_response = agent.generate(
                    history=summary_history,
                    goal="Summarize this session for your memory.",
                )
                # Parse the structured response into components
                parsed = _parse_structured_summary(summary_response.message)
                reflection = {
                    "session": session_count,
                    "goal": goal,
                    "summary": parsed["summary"],
                    "my_contributions": parsed["my_contributions"],
                    "open_questions": parsed["open_questions"],
                }
                memory_module.save_personal(agent.name, reflection, session_count)
                available_agents.append(agent)
                show_info(f"Memory saved for {agent.display_name}.")
            except Exception as e:
                show_error(f"Failed to save memory for {agent.display_name}: {e}")

        # --- Pass 2: Decision extraction (each agent lists decisions) ---
        agent_decisions: dict[str, list[str]] = {}
        if available_agents:
            show_info("Extracting consensus decisions...")
            for agent in available_agents:
                try:
                    decision_prompt = _build_decision_extraction_prompt(self._history)
                    decision_history = [{"role": "user", "content": decision_prompt}]
                    decision_response = agent.generate(
                        history=decision_history,
                        goal="List the decisions from this session.",
                    )
                    decisions = _parse_decisions(decision_response.message)
                    agent_decisions[agent.display_name] = decisions
                except Exception as e:
                    show_error(f"Failed to extract decisions from {agent.display_name}: {e}")

        # --- Pass 3: Consensus merger (cheapest agent merges the lists) ---
        if len(agent_decisions) >= 2:
            # Use the first available agent (Haiku is first in the list, cheapest)
            merger_agent = available_agents[0]
            try:
                merger_prompt = _build_decision_merger_prompt(agent_decisions)
                merger_history = [{"role": "user", "content": merger_prompt}]
                merger_response = merger_agent.generate(
                    history=merger_history,
                    goal="Identify consensus decisions.",
                )
                consensus_decisions = _parse_decisions(merger_response.message)

                if consensus_decisions:
                    decision_entry = {
                        "session": session_count,
                        "goal": goal,
                        "items": consensus_decisions,
                    }
                    memory_module.save_shared([decision_entry], session_count)
                    show_info(
                        f"Shared memory saved: {len(consensus_decisions)} consensus decision(s)."
                    )
                else:
                    show_info("No consensus decisions identified this session.")
            except Exception as e:
                show_error(f"Failed to merge consensus decisions: {e}")
        elif agent_decisions:
            # Only one agent could extract decisions — save them directly
            # (no merger needed, but less confidence in consensus)
            only_agent_name = list(agent_decisions.keys())[0]
            single_decisions = agent_decisions[only_agent_name]
            if single_decisions:
                decision_entry = {
                    "session": session_count,
                    "goal": goal,
                    "items": single_decisions,
                }
                memory_module.save_shared([decision_entry], session_count)
                show_info(
                    f"Shared memory saved: {len(single_decisions)} decision(s) "
                    f"(from {only_agent_name} only — others unavailable)."
                )

        show_info(f"Session log saved to {log_path}")
