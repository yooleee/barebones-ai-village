"""Tests for rendering authoritative cost-report values."""

from io import StringIO
from unittest.mock import patch

from rich.console import Console

import village.display as display_module
from village.cost_controller import AgentUsage, UsageReport


def test_session_summary_uses_reported_per_agent_cost():
    """Display must render the controller's price instead of a local price table."""
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=120)
    usage = AgentUsage(
        name="haiku",
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        turns_taken=4,
    )
    report = UsageReport(
        per_agent={"haiku": usage},
        per_agent_cost_usd={"haiku": 6.0},
        total_input_tokens=1_000_000,
        total_output_tokens=1_000_000,
        estimated_cost_usd=6.0,
    )

    with patch.object(display_module, "_console", console):
        display_module.show_session_summary(report)

    rendered = output.getvalue()
    assert "Calls" in rendered
    assert rendered.count("$6.0000") == 2
    assert "$4.8000" not in rendered
