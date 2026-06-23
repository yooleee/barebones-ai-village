# =============================================================================
# village/display.py
# -----------------------------------------------------------------------------
# Responsible for: All terminal rendering — agent turns, thinking blocks,
#                  user prompts, session summary, and cost tables.
# Role in project: The single output surface. No other module calls print().
#                  ChatRoom calls Display methods; Display calls rich.
# Assumptions: Terminal supports ANSI color codes (standard on Linux/macOS,
#              requires Windows Terminal or WSL on Windows).
# Dependencies: rich library must be installed.
# =============================================================================

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from village.agent import AgentResponse
from village.cost_controller import UsageReport


# One Console instance shared across all Display methods.
# Console is the rich entry point — it handles color detection, width, etc.
_console = Console()


def show_autonomous_mode_notice() -> None:
    """
    Print a notice at session start when user input is disabled.

    Args:
        None.

    Returns:
        None. Prints to terminal.

    Why:
        Without this, a session running autonomously would look identical to one
        where the user simply never typed anything — the difference should be
        visible so the user knows the flag is active.
    """
    _console.print(
        Panel(
            "[dim]User input is disabled. The session will run autonomously "
            "until the turn limit is reached or all agents are silenced.[/dim]",
            border_style="dim white",
            padding=(0, 1),
        )
    )


def show_session_start(goal: str, agent_names: list[str]) -> None:
    """
    Print the session header with the current goal and participating agents.

    Args:
        goal: The user-set goal for this session.
        agent_names: Display names of the participating agents.

    Returns:
        None. Prints to terminal.

    Why:
        A clear session header helps the user know the session has started
        successfully and what goal the agents are working toward.
    """
    _console.print()
    _console.rule("[bold white]AI Village — Session Start[/bold white]")
    _console.print(f"[bold]Goal:[/bold] {goal}")
    _console.print(f"[bold]Agents:[/bold] {', '.join(agent_names)}")
    _console.print()


def show_turn(
    display_name: str,
    color: str,
    response: AgentResponse,
    turn_number: int,
    round_number: int,
) -> None:
    """
    Render one agent's turn as a colored panel with optional thinking block.

    Args:
        display_name: Agent's human-readable name (e.g., "Haiku").
        color: rich color string for the panel border (e.g., "cyan").
        response: The AgentResponse from agent.generate().
        turn_number: Position of this turn within the current round (1-indexed).
        round_number: Current round number (1-indexed).

    Returns:
        None. Prints to terminal.

    Why:
        Panels visually group each agent's output. The thinking block is shown
        in a dimmed style so it's readable but visually secondary to the message.
        Showing token counts per turn lets the user monitor budget consumption live.
    """
    # Build the panel content as a rich Text object so we can mix styles
    content = Text()

    if response.thinking:
        content.append("Thinking:\n", style="dim italic")
        content.append(f"{response.thinking}\n\n", style="dim")

    content.append(response.message)

    # Token count footer in subdued style — informational, not the focus
    token_info = f"\n\n[dim]↳ {response.input_tokens} in / {response.output_tokens} out[/dim]"

    header = f"[bold]{display_name}[/bold]  [dim]Round {round_number}, Turn {turn_number}[/dim]"

    _console.print(
        Panel(
            Text.assemble(content, Text.from_markup(token_info)),
            title=header,
            title_align="left",
            border_style=color,
            padding=(0, 1),
        )
    )


def show_agent_silenced(display_name: str, color: str) -> None:
    """
    Print a notice when an agent has been silenced due to token cap.

    Args:
        display_name: Agent's display name.
        color: Agent's color for consistent visual identity.

    Returns:
        None. Prints to terminal.

    Why:
        Without this notice, the user would see an agent simply stop appearing
        with no explanation. Making the silence visible prevents confusion.
    """
    _console.print(
        Panel(
            f"[dim]{display_name} has reached its token cap and will not respond further this session.[/dim]",
            title=f"[bold]{display_name}[/bold]  [dim]Silenced[/dim]",
            title_align="left",
            border_style=color,
            padding=(0, 1),
        )
    )


def show_new_goal(goal: str) -> None:
    """
    Print a notice when the user sets a new goal mid-session.

    Args:
        goal: The new goal string.

    Returns:
        None. Prints to terminal.

    Why:
        A visual marker helps distinguish "goal changed" from regular user
        messages in the terminal scroll history.
    """
    _console.print()
    _console.rule(f"[bold yellow]New Goal: {goal}[/bold yellow]")
    _console.print()


def prompt_user(round_number: int) -> str:
    """
    Prompt the user for input after a full agent round.

    Args:
        round_number: The round that just completed (for display).

    Returns:
        The user's raw input string (may be empty if they hit Enter to pass).

    Why:
        All user input goes through Display so that input prompts are consistently
        styled and the rest of the codebase never calls input() directly.
    """
    _console.print()
    _console.rule(f"[bold white]Round {round_number} complete — your turn[/bold white]")
    _console.print(
        "[dim]Type a message to join the conversation, "
        "type [bold]goal: <new goal>[/bold] to change the goal, "
        "or press [bold]Enter[/bold] to pass.[/dim]"
    )
    user_input = _console.input("[bold white]You > [/bold white]")
    _console.print()
    return user_input


def show_user_message(content: str) -> None:
    """
    Render the user's message as a panel in the chat flow.

    Args:
        content: The user's message string.

    Returns:
        None. Prints to terminal.

    Why:
        Showing the user's message in a panel (matching agent panels) keeps the
        conversation visually consistent — it's clear where the user spoke.
    """
    _console.print(
        Panel(
            content,
            title="[bold white]You[/bold white]",
            title_align="left",
            border_style="white",
            padding=(0, 1),
        )
    )


def show_session_summary(report: UsageReport) -> None:
    """
    Render the end-of-session cost and token usage table.

    Args:
        report: UsageReport dataclass from CostController.get_report().

    Returns:
        None. Prints to terminal.

    Why:
        Showing costs at the end of every session keeps the user aware of
        spending — critical for a project with tight cost controls. A table
        is clearer than a paragraph of numbers for quick scanning.
    """
    _console.print()
    _console.rule("[bold white]Session Summary[/bold white]")

    # Build a rich Table — rows are added programmatically below
    table = Table(box=box.SIMPLE_HEAVY, show_header=True, header_style="bold")
    table.add_column("Agent",          style="bold")
    table.add_column("Turns",          justify="right")
    table.add_column("Input Tokens",   justify="right")
    table.add_column("Output Tokens",  justify="right")
    table.add_column("Total Tokens",   justify="right")
    table.add_column("Est. Cost (USD)", justify="right")

    for name, usage in report.per_agent.items():
        # Per-agent estimated cost: proportional to their share of the total cost
        agent_cost = _per_agent_cost(name, usage.input_tokens, usage.output_tokens, report)
        silenced_marker = " [dim](silenced)[/dim]" if usage.silenced else ""
        table.add_row(
            f"{name}{silenced_marker}",
            str(usage.turns_taken),
            f"{usage.input_tokens:,}",
            f"{usage.output_tokens:,}",
            f"{usage.total_tokens:,}",
            f"${agent_cost:.4f}",
        )

    # Totals row
    table.add_section()  # visual separator before totals
    table.add_row(
        "[bold]TOTAL[/bold]",
        "",
        f"[bold]{report.total_input_tokens:,}[/bold]",
        f"[bold]{report.total_output_tokens:,}[/bold]",
        f"[bold]{report.total_input_tokens + report.total_output_tokens:,}[/bold]",
        f"[bold]${report.estimated_cost_usd:.4f}[/bold]",
    )

    _console.print(table)
    _console.print()


def _per_agent_cost(
    agent_name: str,
    input_tokens: int,
    output_tokens: int,
    report: UsageReport,
) -> float:
    """
    Compute the per-agent estimated USD cost for the summary table.

    Args:
        agent_name: Internal agent name key.
        input_tokens: Agent's total input tokens.
        output_tokens: Agent's total output tokens.
        report: Full UsageReport (used to cross-check total — not strictly needed
                here, but passed for potential future use).

    Returns:
        Estimated cost in USD for this agent.

    Why:
        This mirrors the logic in cost_controller._compute_cost() but is local to
        display because display shouldn't import CostController internals. The
        duplication is small and isolated — a DRY tradeoff worth making here to
        preserve module boundaries.
    """
    # Prices per million tokens (USD) — must match config.yaml
    price_map = {
        "haiku":        (0.80,  4.00),
        "gpt4o_mini":   (0.15,  0.60),
        "gemini_flash": (0.15,  0.60),   # gemini-2.5-flash
    }
    if agent_name not in price_map:
        return 0.0
    in_price, out_price = price_map[agent_name]
    return (input_tokens / 1_000_000) * in_price + (output_tokens / 1_000_000) * out_price


def show_completion_vote(display_name: str, color: str) -> None:
    """
    Print a notice when an agent votes [COMPLETE] for this round.

    Args:
        display_name: Agent's human-readable name (e.g., "Haiku").
        color: rich color string for consistent visual identity.

    Returns:
        None. Prints to terminal.

    Why:
        Making votes visible lets the user see consensus building in real time.
        Without this, the session would just end abruptly with no indication of
        why each agent thought the goal was achieved.
    """
    _console.print(
        f"  [{color}]>> {display_name} votes [COMPLETE][/{color}]"
    )


def show_goal_complete() -> None:
    """
    Print a notice when all agents have voted [COMPLETE] and the session ends.

    Args:
        None.

    Returns:
        None. Prints to terminal.

    Why:
        A clear visual marker distinguishes a consensus-driven session end from
        a turn-limit end, so the user knows the agents genuinely converged.
    """
    _console.print()
    _console.rule("[bold green]Goal Complete — All agents voted [COMPLETE][/bold green]")
    _console.print()


def show_tool_use(display_name: str, color: str, tool_name: str, query: str) -> None:
    """
    Print a notice when an agent invokes a tool (web_search or read_url).

    Args:
        display_name: Agent's human-readable name (e.g., "Haiku").
        color: rich color string for consistent visual identity.
        tool_name: Name of the tool being called (e.g., "web_search").
        query: The argument passed to the tool (search query or URL).

    Returns:
        None. Prints to terminal.

    Why:
        Making tool use visible lets the user see agents actively seeking external
        information. Without this, tool calls would be invisible — the user would
        only see the final response with no indication of how the agent got there.
    """
    _console.print(
        f"  [{color}]>> {display_name} calls {tool_name}: \"{query}\"[/{color}]"
    )


def show_error(message: str) -> None:
    """
    Print an error message in red to the terminal.

    Args:
        message: The error description to display.

    Returns:
        None. Prints to terminal.

    Why:
        Centralizing error output here ensures errors are consistently styled
        (red, labeled) across the whole application rather than ad-hoc print()
        calls scattered through the codebase.
    """
    _console.print(f"[bold red]ERROR:[/bold red] {message}")


def show_info(message: str) -> None:
    """
    Print a dim informational message to the terminal.

    Args:
        message: The informational text to display.

    Returns:
        None. Prints to terminal.

    Why:
        A low-visual-weight style for operational messages (e.g., "Saving memory...")
        that the user should see but not focus on.
    """
    _console.print(f"[dim]{message}[/dim]")
