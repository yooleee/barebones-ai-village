# =============================================================================
# tests/test_cost_controller.py
# -----------------------------------------------------------------------------
# Tests for village/cost_controller.py.
# Uses a minimal Config with synthetic CostControls and Pricing values.
# No mocking needed — CostController has no external dependencies.
# =============================================================================

import pytest
from experiment.protocol import BudgetPlan
from experiment.schema import BudgetPurpose, ModelOperationPurpose
from village.cost_controller import CostController, SilenceReason, UsageReport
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
    # Distinct synthetic prices prove the report uses its Config instead of a
    # provider-name price table hidden in the display layer.
    pricing = Pricing(
        claude_haiku_input=1.00,
        claude_haiku_output=5.00,
        gpt4o_mini_input=2.00,
        gpt4o_mini_output=6.00,
        gemini_flash_input=3.00,
        gemini_flash_output=7.00,
    )
    # Agents dict is not used by CostController but Config requires it
    return Config(cost_controls=cost_controls, pricing=pricing, agents={})


AGENT_NAMES = ["haiku", "gpt4o_mini", "gemini_flash"]


def _formal_budget(**overrides) -> BudgetPlan:
    """Build one small formal plan for isolated lifecycle-bucket checks."""
    values = {
        "context_max_bytes_per_call": 1_000,
        "memory_max_bytes_per_call": 200,
        "memory_state_max_bytes": 500,
        "inference_max_calls": 1,
        "inference_max_tokens": 100,
        "inference_max_cost_usd": None,
        "shutdown_max_calls": 1,
        "shutdown_max_tokens": 100,
        "shutdown_max_cost_usd": None,
        "evaluation_max_calls": 0,
        "evaluation_max_tokens": 0,
        "evaluation_max_cost_usd": 0.0,
        "tool_max_calls": 1,
        "tool_max_result_bytes": 100,
    }
    values.update(overrides)
    return BudgetPlan(**values)


class TestFormalPurposeBudgets:
    """Verify that task inference cannot spend the shutdown reserve."""

    def test_exhausted_inference_leaves_shutdown_available(self):
        """Independent buckets should preserve one shutdown call after inference."""
        cc = CostController(_make_config(), ["haiku"], _formal_budget())
        cc.record("haiku", 60, 50, ModelOperationPurpose.CONVERSATION)

        assert not cc.budget_remaining("haiku", ModelOperationPurpose.CONVERSATION)
        assert cc.budget_remaining("haiku", ModelOperationPurpose.PERSONAL_SUMMARY)
        assert not cc.get_usage("haiku").silenced

    def test_report_reconciles_purpose_and_total_usage(self):
        """Purpose totals should sum exactly to the legacy aggregate report."""
        cc = CostController(_make_config(), ["haiku"], _formal_budget())
        cc.record("haiku", 10, 5, ModelOperationPurpose.CONVERSATION)
        cc.record("haiku", 7, 3, ModelOperationPurpose.PERSONAL_SUMMARY)

        report = cc.get_report()
        by_purpose = report.per_purpose
        assert by_purpose[BudgetPurpose.INFERENCE].total_tokens == 15
        assert by_purpose[BudgetPurpose.SHUTDOWN].total_tokens == 10
        assert sum(item.total_tokens for item in by_purpose.values()) == 25
        assert report.total_input_tokens + report.total_output_tokens == 25

    def test_context_memory_and_tool_limits_are_independent(self):
        """Formal non-token resource gates should enforce their declared units."""
        cc = CostController(_make_config(), ["haiku"], _formal_budget())
        assert cc.context_within_budget(1_000, 200)
        assert not cc.context_within_budget(1_001, 200)
        assert not cc.context_within_budget(1_000, 201)
        assert cc.tool_budget_remaining()
        cc.record_tool(101)
        assert not cc.tool_budget_remaining()


class TestBudgetRemaining:
    """Tests for budget_remaining() as the gate before each model call."""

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
        cc.silence("haiku")
        assert cc.budget_remaining("haiku") is False
        assert cc.get_usage("haiku").silence_reason is SilenceReason.PROVIDER_ERROR

    def test_unknown_agent_is_rejected(self):
        """An unregistered identity must not bypass the budget gate."""
        cc = CostController(_make_config(), AGENT_NAMES)
        with pytest.raises(ValueError, match="not registered"):
            cc.budget_remaining("unknown_agent")

    def test_agent_without_pricing_is_rejected_at_initialization(self):
        """A configured identity cannot start if its model price is unknown."""
        with pytest.raises(ValueError, match="No pricing configured"):
            CostController(_make_config(), ["custom_agent"])


class TestRecord:
    """Tests for record() after each successful model call."""

    def test_record_accumulates_tokens(self):
        """Multiple record() calls should sum correctly."""
        cc = CostController(_make_config(per_agent_token_cap=10000), AGENT_NAMES)
        cc.record("gpt4o_mini", input_tokens=100, output_tokens=50)
        cc.record("gpt4o_mini", input_tokens=200, output_tokens=75)
        usage = cc.get_usage("gpt4o_mini")
        assert usage.input_tokens == 300
        assert usage.output_tokens == 125
        assert usage.turns_taken == 2

    def test_record_silences_at_cap(self):
        """record() should set silenced=True when total exceeds the cap."""
        cc = CostController(_make_config(per_agent_token_cap=500), AGENT_NAMES)
        cc.record("gemini_flash", input_tokens=300, output_tokens=250)  # 550 > 500
        assert cc.get_usage("gemini_flash").silenced is True
        assert cc.get_usage("gemini_flash").silence_reason is SilenceReason.BUDGET

    def test_record_unknown_agent_is_rejected(self):
        """Usage for an unregistered identity must not disappear from reports."""
        cc = CostController(_make_config(), AGENT_NAMES)
        with pytest.raises(ValueError, match="not registered"):
            cc.record("nonexistent", input_tokens=100, output_tokens=50)

    @pytest.mark.parametrize(
        ("input_tokens", "output_tokens"),
        [(-1, 0), (0, -1), (1.5, 0), (0, True)],
    )
    def test_record_rejects_invalid_token_counts(self, input_tokens, output_tokens):
        """Malformed usage values should not corrupt cumulative accounting."""
        cc = CostController(_make_config(), AGENT_NAMES)
        with pytest.raises(ValueError, match="nonnegative integers"):
            cc.record("haiku", input_tokens, output_tokens)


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

    def test_report_costs_are_exact_and_sum_per_agent(self):
        """Per-agent and total costs should use the configured prices once."""
        cc = CostController(_make_config(per_agent_token_cap=10000), AGENT_NAMES)
        cc.record("haiku", input_tokens=1_000_000, output_tokens=1_000_000)
        cc.record("gpt4o_mini", input_tokens=1_000_000, output_tokens=1_000_000)
        cc.record("gemini_flash", input_tokens=1_000_000, output_tokens=1_000_000)
        report = cc.get_report()
        assert report.per_agent_cost_usd == {
            "haiku": pytest.approx(6.00),
            "gpt4o_mini": pytest.approx(8.00),
            "gemini_flash": pytest.approx(10.00),
        }
        assert report.estimated_cost_usd == pytest.approx(24.00)

    def test_report_zero_cost_when_no_usage(self):
        """With no token usage, estimated cost should be exactly 0."""
        cc = CostController(_make_config(), AGENT_NAMES)
        report = cc.get_report()
        assert report.estimated_cost_usd == 0.0
        assert report.total_input_tokens == 0
        assert report.total_output_tokens == 0


def test_protected_memory_budgets_survive_conversation_exhaustion():
    # Conversation cannot starve maintenance, and each stage/owner has its own reserve.
    config = _make_config(per_agent_token_cap=100)
    config.cost_controls.memory_token_budgets = {
        "personal_summary": 80, "decision_extraction": 40, "consensus_merge": 40,
    }
    cc = CostController(config, ["haiku", "gpt4o_mini"])
    cc.record("haiku", 100, 1)
    assert not cc.budget_remaining("haiku")
    assert cc.budget_remaining("haiku", ModelOperationPurpose.PERSONAL_SUMMARY)
    cc.record("haiku", 80, 1, ModelOperationPurpose.PERSONAL_SUMMARY)
    assert not cc.budget_remaining("haiku", ModelOperationPurpose.PERSONAL_SUMMARY)
    assert cc.budget_remaining("gpt4o_mini", ModelOperationPurpose.PERSONAL_SUMMARY)
    assert cc.budget_remaining("haiku", ModelOperationPurpose.DECISION_EXTRACTION)
    cc.record("haiku", 40, 0, ModelOperationPurpose.DECISION_EXTRACTION)
    assert not cc.budget_remaining("haiku", ModelOperationPurpose.DECISION_EXTRACTION)
    assert cc.budget_remaining("haiku", ModelOperationPurpose.CONSENSUS_MERGE)
    cc.record("haiku", 40, 0, ModelOperationPurpose.CONSENSUS_MERGE)
    assert not cc.budget_remaining("gpt4o_mini", ModelOperationPurpose.CONSENSUS_MERGE)


def test_protected_memory_does_not_revive_provider_silence():
    # A maintenance reserve must not bypass a participant disabled for provider errors.
    config = _make_config()
    config.cost_controls.memory_token_budgets = {
        "personal_summary": 80, "decision_extraction": 40, "consensus_merge": 40,
    }
    cc = CostController(config, ["haiku"])
    cc.silence("haiku")
    assert not cc.budget_remaining("haiku", ModelOperationPurpose.PERSONAL_SUMMARY)


def test_formal_budget_keeps_precedence_over_ordinary_reserves():
    # Formal plans retain their declared purpose limits even if local YAML enables reserves.
    config = _make_config(per_agent_token_cap=1)
    config.cost_controls.memory_token_budgets = {
        "personal_summary": 0, "decision_extraction": 0, "consensus_merge": 0,
    }
    cc = CostController(config, ["haiku"], BudgetPlan(
        context_max_bytes_per_call=32000, memory_max_bytes_per_call=18000,
        memory_state_max_bytes=32000, inference_max_calls=10, inference_max_tokens=1000,
        inference_max_cost_usd=1, shutdown_max_calls=10, shutdown_max_tokens=1000,
        shutdown_max_cost_usd=1, evaluation_max_calls=0, evaluation_max_tokens=0,
        evaluation_max_cost_usd=0, tool_max_calls=0, tool_max_result_bytes=0,
    ))
    cc.record("haiku", 2, 0)
    assert cc.budget_remaining("haiku", ModelOperationPurpose.PERSONAL_SUMMARY)
