# =============================================================================
# village/cost_controller.py
# -----------------------------------------------------------------------------
# Responsible for: Tracking token usage per agent, enforcing per-agent token
#                  caps, and producing an end-of-session cost report.
# Role in project: ChatRoom calls budget_remaining() before each agent turn
#                  and record() after. Display calls get_report() at shutdown.
# Assumptions: Token counts come from actual provider responses (not estimates).
#              Prices are loaded from config.yaml and are NOT fetched live.
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass, field

from village.config import Config, Pricing


@dataclass
class AgentUsage:
    """
    Tracks cumulative token usage for a single agent in this session.

    Args:
        name: Agent name (e.g., "haiku").
        input_tokens: Total input tokens consumed across all turns.
        output_tokens: Total output tokens generated across all turns.
        turns_taken: Number of turns this agent has completed.
        silenced: Whether this agent has hit its token cap and been silenced.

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
        total_input_tokens: Sum of input tokens across all agents.
        total_output_tokens: Sum of output tokens across all agents.
        estimated_cost_usd: Total estimated cost in USD, computed from config prices.

    Why:
        Packaging the report as a dataclass (rather than a raw dict) gives Display
        a typed contract to render from. It also makes tests easier — you can
        assert on specific fields without string-matching output.
    """

    per_agent: dict[str, AgentUsage]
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
        # Unknown agent — return 0 rather than crash; cost tracking is non-critical
        return 0.0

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
        ChatRoom needs two things from cost control: (1) a gate before each turn
        (budget_remaining) and (2) a record-keeping call after (record). Keeping
        this logic in its own class means the orchestration loop stays readable —
        it doesn't intermix business logic with accounting.
    """

    def __init__(self, config: Config, agent_names: list[str]) -> None:
        self._cap = config.cost_controls.per_agent_token_cap
        self._pricing = config.pricing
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
            True if the agent can take another turn; False if it's been silenced.

        Why:
            Called before each agent turn in the chat loop. Returning False here
            skips that agent entirely — it doesn't get a system prompt built or
            an API call made. This is more efficient than letting it generate and
            then discarding the result.
        """
        if agent_name not in self._usage:
            return True  # unknown agent — don't silently block it

        usage = self._usage[agent_name]
        if usage.silenced:
            return False

        # Check if current usage already exceeds cap; if so, silence the agent
        if usage.total_tokens >= self._cap:
            usage.silenced = True
            return False

        return True

    def record(self, agent_name: str, input_tokens: int, output_tokens: int) -> None:
        """
        Record token usage from a completed agent turn.

        Args:
            agent_name: The agent's internal name key.
            input_tokens: Input tokens consumed in this turn.
            output_tokens: Output tokens generated in this turn.

        Returns:
            None. Modifies internal usage state in place.

        Why:
            Called immediately after a successful agent.generate() call. Recording
            after (not before) the call means we never count tokens for a turn
            that failed mid-flight due to an API error.
        """
        if agent_name not in self._usage:
            return  # unknown agent — skip silently

        usage = self._usage[agent_name]
        usage.input_tokens  += input_tokens
        usage.output_tokens += output_tokens
        usage.turns_taken   += 1

        # Check cap after recording — agent may need to be silenced for next turn
        if usage.total_tokens >= self._cap:
            usage.silenced = True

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

        # Compute estimated cost per agent and sum across all agents
        total_cost = sum(
            _compute_cost(name, u.input_tokens, u.output_tokens, self._pricing)
            for name, u in self._usage.items()
        )

        return UsageReport(
            per_agent=self._usage,
            total_input_tokens=total_input,
            total_output_tokens=total_output,
            estimated_cost_usd=total_cost,
        )
