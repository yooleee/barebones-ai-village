# =============================================================================
# tests/test_cost_controller.py
# -----------------------------------------------------------------------------
# Tests for village/cost_controller.py.
# Uses a minimal Config with real CostControls and Pricing values.
# No mocking needed — CostController has no external dependencies.
# =============================================================================

import pytest
from village.cost_controller import CostController, UsageReport
from village.config import Config, CostControls, Pricing, AgentConfig


def _make_config(per_agent_token_cap: int = 1000) -> Config:
    """
    Build a minimal Config object for testing purposes.

    Why: We need a real Config to pass to CostController, but we only care
    about cost_controls.per_agent_token_cap and pricing fields for these tests.
    """
    cost_controls = CostControls(
        max_turns_per_session=5,
        inter_turn_delay_seconds=0.0,
        per_agent_token_cap=per_agent_token_cap,
        thinking_enabled=False,
        user_input_enabled=True,
    )
    pricing = Pricing(
        claude_haiku_input=0.80,
        claude_haiku_output=4.00,
        gpt4o_mini_input=0.15,
        gpt4o_mini_output=0.60,
        gemini_flash_input=0.075,
        gemini_flash_output=0.30,
    )
    # Agents dict is not used by CostController but Config requires it
    return Config(cost_controls=cost_controls, pricing=pricing, agents={})


AGENT_NAMES = ["haiku", "gpt4o_mini", "gemini_flash"]


class TestBudgetRemaining:
    """Tests for budget_remaining() — the gate before each agent turn."""

    def test_new_agent_has_budget(self):
        """A freshly initialized agent should always have budget remaining."""
        cc = CostController(_make_config(per_agent_token_cap=1000), AGENT_NAMES)
        assert cc.budget_remaining("haiku") is True

    def test_budget_exhausted_after_cap(self):
        """An agent that hits the token cap should be denied further turns."""
        cc = CostController(_make_config(per_agent_token_cap=100), AGENT_NAMES)
        cc.record("haiku", input_tokens=60, output_tokens=50)  # 110 total > 100 cap
        assert cc.budget_remaining("haiku") is False

    def test_budget_remaining_below_cap(self):
        """An agent below the cap should still have budget."""
        cc = CostController(_make_config(per_agent_token_cap=1000), AGENT_NAMES)
        cc.record("haiku", input_tokens=400, output_tokens=400)  # 800 total < 1000 cap
        assert cc.budget_remaining("haiku") is True

    def test_silenced_agent_denied(self):
        """Once silenced, budget_remaining should return False even with tokens remaining."""
        cc = CostController(_make_config(per_agent_token_cap=1000), AGENT_NAMES)
        cc._usage["haiku"].silenced = True
        assert cc.budget_remaining("haiku") is False

    def test_unknown_agent_allowed(self):
        """An agent name not in the tracker should not be silenced (fail open)."""
        cc = CostController(_make_config(), AGENT_NAMES)
        # "unknown_agent" was never registered — budget_remaining should return True
        assert cc.budget_remaining("unknown_agent") is True


class TestRecord:
    """Tests for record() — token accounting after each turn."""

    def test_record_accumulates_tokens(self):
        """Multiple record() calls should sum correctly."""
        cc = CostController(_make_config(per_agent_token_cap=10000), AGENT_NAMES)
        cc.record("gpt4o_mini", input_tokens=100, output_tokens=50)
        cc.record("gpt4o_mini", input_tokens=200, output_tokens=75)
        usage = cc._usage["gpt4o_mini"]
        assert usage.input_tokens == 300
        assert usage.output_tokens == 125
        assert usage.turns_taken == 2

    def test_record_silences_at_cap(self):
        """record() should set silenced=True when total exceeds the cap."""
        cc = CostController(_make_config(per_agent_token_cap=500), AGENT_NAMES)
        cc.record("gemini_flash", input_tokens=300, output_tokens=250)  # 550 > 500
        assert cc._usage["gemini_flash"].silenced is True

    def test_record_unknown_agent_is_noop(self):
        """Recording for an unknown agent should not raise — it silently does nothing."""
        cc = CostController(_make_config(), AGENT_NAMES)
        cc.record("nonexistent", input_tokens=100, output_tokens=50)  # should not raise


class TestGetReport:
    """Tests for get_report() — end-of-session usage summary."""

    def test_report_totals_are_correct(self):
        """Total tokens in the report should equal the sum across all agents."""
        cc = CostController(_make_config(per_agent_token_cap=10000), AGENT_NAMES)
        cc.record("haiku",       input_tokens=100, output_tokens=50)
        cc.record("gpt4o_mini",  input_tokens=200, output_tokens=80)
        cc.record("gemini_flash",input_tokens=150, output_tokens=60)
        report = cc.get_report()
        assert report.total_input_tokens  == 100 + 200 + 150
        assert report.total_output_tokens == 50  + 80  + 60

    def test_report_cost_is_positive(self):
        """Estimated cost should be > 0 after any token usage."""
        cc = CostController(_make_config(per_agent_token_cap=10000), AGENT_NAMES)
        cc.record("haiku", input_tokens=1000, output_tokens=500)
        report = cc.get_report()
        assert report.estimated_cost_usd > 0.0

    def test_report_zero_cost_when_no_usage(self):
        """With no token usage, estimated cost should be exactly 0."""
        cc = CostController(_make_config(), AGENT_NAMES)
        report = cc.get_report()
        assert report.estimated_cost_usd == 0.0
        assert report.total_input_tokens == 0
        assert report.total_output_tokens == 0
