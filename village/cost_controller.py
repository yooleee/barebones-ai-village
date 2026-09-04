# =============================================================================
# village/cost_controller.py
# -----------------------------------------------------------------------------
# Responsible for: Tracking token usage per agent, enforcing per-agent token
#                  caps, and producing an end-of-session cost report.
# Role in project: ChatRoom gates calls through budget_remaining(). Recorded
#                  agents report each completed provider call through record().
#                  Display renders get_report() at shutdown.
# Assumptions: Token counts come from actual provider responses (not estimates).
#              Prices are loaded from config.yaml and verified using PRICING.md.
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from village.config import Config, Pricing


class SilenceReason(str, Enum):
    """Describe why a model is no longer eligible to make calls.

    Why:
        A boolean alone cannot distinguish expected budget exhaustion from repeated
        provider errors. The session lifecycle needs that distinction when it records
        why a run ended.
    """

    BUDGET = "budget"
    PROVIDER_ERROR = "provider_error"


@dataclass
class AgentUsage:
    """
    Tracks cumulative token usage for a single agent in this session.

    Args:
        name: Agent name (e.g., "haiku").
        input_tokens: Total input tokens consumed across all model calls.
        output_tokens: Total output tokens generated across all model calls.
        turns_taken: Number of successful model calls. The field retains its
            historical name for compatibility with saved code and tests.
        silenced: Whether this agent is no longer eligible to make model calls.
        silence_reason: Why the agent was silenced, or None while it remains active.

    Why:
        Storing input and output separately (rather than just total) lets us
        compute cost accurately — providers charge different rates for input vs
        output tokens, sometimes by 5–10x.
    """

    name: str
    input_tokens: int = 0
    output_tokens: int = 0
    turns_taken: int = 0
    silenced: bool = False
    silence_reason: SilenceReason | None = None

    @property
    def total_tokens(self) -> int:
        """Sum of input and output tokens for budget comparison."""
        return self.input_tokens + self.output_tokens


@dataclass
class UsageReport:
    """
    End-of-session summary passed to Display for rendering the cost table.

    Args:
        per_agent: Dict mapping agent name → AgentUsage.
        per_agent_cost_usd: Estimated USD cost for each registered agent.
        total_input_tokens: Sum of input tokens across all agents.
        total_output_tokens: Sum of output tokens across all agents.
        estimated_cost_usd: Total estimated cost in USD, computed from config prices.

    Why:
        Packaging the report as a dataclass (rather than a raw dict) gives Display
        a typed contract to render from. It also makes tests easier — you can
        assert on specific fields without string-matching output.
    """

    per_agent: dict[str, AgentUsage]
    per_agent_cost_usd: dict[str, float]
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float


def _compute_cost(
    agent_name: str,
    input_tokens: int,
    output_tokens: int,
    pricing: Pricing,
) -> float:
    """
    Compute estimated USD cost for one agent's total token usage.

    Args:
        agent_name: Internal name key ("haiku", "gpt4o_mini", "gemini_flash").
        input_tokens: Total input tokens for this agent.
        output_tokens: Total output tokens for this agent.
        pricing: Pricing dataclass with per-million-token rates.

    Returns:
        Estimated cost in USD as a float.

    Why:
        Cost = (tokens / 1_000_000) * price_per_million. We compute input and
        output separately because they have different prices. The result is
        approximate — providers may round token counts or apply volume discounts
        not reflected here.
    """
    # Map agent name to its input/output prices from the Pricing dataclass
    price_map = {
        "haiku":        (pricing.claude_haiku_input,  pricing.claude_haiku_output),
        "gpt4o_mini":   (pricing.gpt4o_mini_input,    pricing.gpt4o_mini_output),
        "gemini_flash": (pricing.gemini_flash_input,   pricing.gemini_flash_output),
    }

    if agent_name not in price_map:
        raise ValueError(f"No pricing configured for agent '{agent_name}'.")

    input_price, output_price = price_map[agent_name]
    input_cost  = (input_tokens  / 1_000_000) * input_price
    output_cost = (output_tokens / 1_000_000) * output_price
    return input_cost + output_cost


class CostController:
    """
    Tracks per-agent token usage, enforces caps, and generates usage reports.

    Args:
        config: Top-level Config dataclass (used for token cap and pricing).
        agent_names: List of agent name strings to track (e.g., ["haiku", ...]).

    Why:
        ChatRoom needs two things from cost control: (1) a gate before each call
        (budget_remaining) and (2) a record-keeping call after (record). Keeping
        this logic in its own class means the orchestration loop stays readable —
        it doesn't intermix business logic with accounting.
    """

    def __init__(self, config: Config, agent_names: list[str]) -> None:
        self._cap = config.cost_controls.per_agent_token_cap
        self._pricing = config.pricing
        # Validate pricing before a session can make an unaccounted provider call.
        for name in agent_names:
            _compute_cost(name, 0, 0, self._pricing)
        # Initialize a usage tracker for each agent
        self._usage: dict[str, AgentUsage] = {
            name: AgentUsage(name=name) for name in agent_names
        }

    def budget_remaining(self, agent_name: str) -> bool:
        """
        Check whether an agent still has token budget left for this session.

        Args:
            agent_name: The agent's internal name key.

        Returns:
            True if the agent can make another call; False if it has been silenced.

        Why:
            Called before each model operation. Returning False here
            skips that agent entirely — it doesn't get a system prompt built or
            an API call made. This is more efficient than letting it generate and
            then discarding the result.

            The cap is a soft pre-call limit. A successful call may cross it because
            its token usage is not known until the provider returns. Recording that
            call silences the agent before any later conversation or shutdown call.
        """
        usage = self.get_usage(agent_name)
        if usage.silenced:
            return False

        # Check if current usage already exceeds cap; if so, silence the agent
        if usage.total_tokens >= self._cap:
            usage.silenced = True
            usage.silence_reason = SilenceReason.BUDGET
            return False

        return True

    def record(self, agent_name: str, input_tokens: int, output_tokens: int) -> None:
        """
        Record token usage from a completed model call.

        Args:
            agent_name: The agent's internal name key.
            input_tokens: Input tokens consumed in this call.
            output_tokens: Output tokens generated in this call.

        Returns:
            None. Modifies internal usage state in place.

        Why:
            Called immediately after a provider returns authoritative usage. A
            provider exception without usage is not counted. A completed call is
            counted even if later parsing, tool work, or event persistence fails.
        """
        if (
            isinstance(input_tokens, bool)
            or not isinstance(input_tokens, int)
            or input_tokens < 0
            or isinstance(output_tokens, bool)
            or not isinstance(output_tokens, int)
            or output_tokens < 0
        ):
            raise ValueError("Token counts must be nonnegative integers.")

        usage = self.get_usage(agent_name)
        usage.input_tokens  += input_tokens
        usage.output_tokens += output_tokens
        usage.turns_taken   += 1

        # Check cap after recording — agent may need to be silenced for next turn
        if usage.total_tokens >= self._cap:
            usage.silenced = True
            usage.silence_reason = SilenceReason.BUDGET

    def estimate_cost(
        self, agent_name: str, input_tokens: int, output_tokens: int
    ) -> float:
        """Compute one operation's estimated cost from authoritative pricing.

        Args:
            agent_name: Registered agent whose configured price should apply.
            input_tokens: Provider-reported input tokens for one operation.
            output_tokens: Provider-reported output tokens for one operation.

        Returns:
            Estimated USD cost for this operation.

        Why:
            Provider adapters need per-call costs for experiment events. Routing
            the calculation through CostController keeps those event estimates
            consistent with the final report.
        """
        self.get_usage(agent_name)
        return _compute_cost(
            agent_name, input_tokens, output_tokens, self._pricing
        )

    def get_usage(self, agent_name: str) -> AgentUsage:
        """Return usage for a registered agent or reject an accounting mismatch.

        Args:
            agent_name: Internal agent identifier registered for this session.

        Returns:
            The mutable AgentUsage record owned by this controller.

        Why:
            Failing closed prevents new or misspelled identities from making calls that
            appear free in the final report.
        """
        try:
            return self._usage[agent_name]
        except KeyError as exc:
            raise ValueError(
                f"Agent '{agent_name}' is not registered for cost accounting."
            ) from exc

    def silence(
        self,
        agent_name: str,
        reason: SilenceReason = SilenceReason.PROVIDER_ERROR,
    ) -> None:
        """Prevent further calls for a registered agent after an external failure.

        Args:
            agent_name: Internal agent identifier registered for this session.
            reason: Explicit reason the agent can no longer make model calls.

        Returns:
            None. The agent's usage record is marked as silenced.

        Why:
            ChatRoom needs a public accounting operation instead of mutating the
            controller's private state after repeated provider errors.
        """
        usage = self.get_usage(agent_name)
        usage.silenced = True
        usage.silence_reason = reason

    def get_report(self) -> UsageReport:
        """
        Build and return the end-of-session usage summary.

        Args:
            None.

        Returns:
            UsageReport dataclass with per-agent breakdowns and total estimated cost.

        Why:
            Packaging the report as a dataclass (not printing it here) keeps
            CostController responsible only for accounting, not for display.
            Display handles rendering — that's its job.
        """
        total_input  = sum(u.input_tokens  for u in self._usage.values())
        total_output = sum(u.output_tokens for u in self._usage.values())

        # Compute costs once so the display cannot drift from configured pricing.
        per_agent_cost = {
            name: _compute_cost(name, usage.input_tokens, usage.output_tokens, self._pricing)
            for name, usage in self._usage.items()
        }

        return UsageReport(
            per_agent=self._usage,
            per_agent_cost_usd=per_agent_cost,
            total_input_tokens=total_input,
            total_output_tokens=total_output,
            estimated_cost_usd=sum(per_agent_cost.values()),
        )
