# =============================================================================
# village/cost_controller.py
# -----------------------------------------------------------------------------
# Responsible for: Tracking token usage per agent, enforcing per-agent token
#                  caps, and producing an end-of-session cost report.
# Role in project: ChatRoom gates calls through budget_remaining(). Recorded
#                  agents report each completed provider call through record().
#                  Display renders get_report() at shutdown.
# Assumptions: Token counts come from actual provider responses (not estimates).
#              Prices are loaded from config.yaml and verified using docs/reference/PRICING.md.
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from experiment.protocol import BudgetPlan
from experiment.schema import BudgetPurpose, ModelOperationPurpose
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
class PurposeUsage:
    """Track provider usage for one declared lifecycle budget bucket."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        """Return billed input and output tokens in this bucket."""
        return self.input_tokens + self.output_tokens


@dataclass
class ToolUsage:
    """Track tool calls and full result bytes independently from provider use."""

    calls: int = 0
    result_bytes: int = 0
    estimated_cost_usd: float = 0.0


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
    per_purpose: dict[BudgetPurpose, PurposeUsage] = field(default_factory=dict)
    tool_usage: ToolUsage = field(default_factory=ToolUsage)
    memory_state_growth_bytes: int = 0


def budget_purpose_for_operation(purpose: ModelOperationPurpose) -> BudgetPurpose:
    """Map one model operation to its independently enforced lifecycle bucket."""
    if purpose in {
        ModelOperationPurpose.CONVERSATION,
        ModelOperationPurpose.TOOL_FOLLOWUP,
    }:
        return BudgetPurpose.INFERENCE
    return BudgetPurpose.SHUTDOWN


def _compute_cost(
    agent_name: str,
    input_tokens: int,
    output_tokens: int,
    pricing: Pricing,
    model_rates: dict[str, tuple[float, float]] | None = None,
) -> float:
    """
    Compute estimated USD cost for one agent's total token usage.

    Args:
        agent_name: Internal name key ("haiku", "gpt4o_mini", "gemini_flash").
        input_tokens: Total input tokens for this agent.
        output_tokens: Total output tokens for this agent.
        pricing: Pricing dataclass with legacy per-million-token rates.
        model_rates: Resolved participant rates overriding legacy name defaults.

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

    price_map.update(model_rates or {})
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

    def __init__(
        self,
        config: Config,
        agent_names: list[str],
        budget_plan: BudgetPlan | None = None,
    ) -> None:
        self._memory_limits = (
            dict(config.cost_controls.memory_token_budgets)
            if budget_plan is None and config.cost_controls.memory_token_budgets is not None
            else None
        )
        self._operation_tokens: dict[tuple[str | None, str], int] = {}
        self._cap = config.cost_controls.per_agent_token_cap
        self._pricing = config.pricing
        self._model_rates = {
            name: config.pricing.rates_for(config.agents[name])
            for name in agent_names
            if name in config.agents and config.agents[name].provider
        }
        self._budget_plan = budget_plan
        # Validate pricing before a session can make an unaccounted provider call.
        for name in agent_names:
            _compute_cost(name, 0, 0, self._pricing, self._model_rates)
        # Initialize a usage tracker for each agent
        self._usage: dict[str, AgentUsage] = {
            name: AgentUsage(name=name) for name in agent_names
        }
        self._purpose_usage = {
            purpose: PurposeUsage() for purpose in BudgetPurpose
        }
        self._tool_usage = ToolUsage()
        self._memory_state_growth_bytes = 0

    @property
    def formal_budget_enabled(self) -> bool:
        """Return whether this run uses a resolved Phase 3 budget plan."""
        return self._budget_plan is not None

    @property
    def protocol_repair_max_rounds(self) -> int | None:
        """Return the formal repair allowance, if this run declares one."""
        return (
            self._budget_plan.protocol_repair_max_rounds
            if self._budget_plan is not None
            else None
        )

    def _purpose_limits(
        self, purpose: BudgetPurpose
    ) -> tuple[int, int, float | None]:
        """Return call, token, and cost caps for one formal budget bucket."""
        if self._budget_plan is None:
            raise ValueError("Purpose limits require a formal budget plan.")
        prefix = purpose.value
        return (
            getattr(self._budget_plan, f"{prefix}_max_calls"),
            getattr(self._budget_plan, f"{prefix}_max_tokens"),
            getattr(self._budget_plan, f"{prefix}_max_cost_usd"),
        )

    def purpose_remaining(self, purpose: BudgetPurpose) -> bool:
        """Check a formal lifecycle bucket without consuming another bucket."""
        if self._budget_plan is None:
            return True
        usage = self._purpose_usage[purpose]
        max_calls, max_tokens, max_cost = self._purpose_limits(purpose)
        return not (
            usage.calls >= max_calls
            or usage.total_tokens >= max_tokens
            or (
                max_cost is not None
                and usage.estimated_cost_usd >= max_cost
            )
        )

    def _allocation(self, agent_name: str, purpose: ModelOperationPurpose) -> tuple[tuple[str | None, str], int]:
        """Resolve an ordinary-run token allocation and its accounting key.

        Args:
            agent_name: Participant requesting or reporting a call.
            purpose: Existing operation purpose.
        Returns:
            Owner/stage key and limit. Shared merge has no individual owner.
        Why:
            Independent stages prevent conversation and earlier maintenance from
            exhausting later reserves. Tool follow-ups share conversation capacity.
        """
        if budget_purpose_for_operation(purpose) is BudgetPurpose.INFERENCE:
            return (agent_name, "conversation"), self._cap
        owner = None if purpose is ModelOperationPurpose.CONSENSUS_MERGE else agent_name
        return (owner, purpose.value), self._memory_limits[purpose.value]

    def budget_remaining(
        self,
        agent_name: str,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
    ) -> bool:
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
            call stops subsequent work in that allocation. With protected reserves,
            conversation budget silence still permits independently funded maintenance.
        """
        usage = self.get_usage(agent_name)
        if self._memory_limits is not None:
            # Budget silence stops conversation, not independently funded maintenance.
            if usage.silenced and usage.silence_reason is not SilenceReason.BUDGET:
                return False
            key, limit = self._allocation(agent_name, purpose)
            return self._operation_tokens.get(key, 0) < limit
        if usage.silenced:
            return False

        if self._budget_plan is not None:
            return self.purpose_remaining(budget_purpose_for_operation(purpose))

        # Check if current usage already exceeds cap; if so, silence the agent
        if usage.total_tokens >= self._cap:
            usage.silenced = True
            usage.silence_reason = SilenceReason.BUDGET
            return False

        return True

    def record(
        self,
        agent_name: str,
        input_tokens: int,
        output_tokens: int,
        purpose: ModelOperationPurpose = ModelOperationPurpose.CONVERSATION,
    ) -> None:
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

        bucket = self._purpose_usage[budget_purpose_for_operation(purpose)]
        bucket.calls += 1
        bucket.input_tokens += input_tokens
        bucket.output_tokens += output_tokens
        bucket.estimated_cost_usd += _compute_cost(
            agent_name, input_tokens, output_tokens, self._pricing, self._model_rates
        )

        # Check cap after recording — agent may need to be silenced for next turn
        if self._memory_limits is not None:
            key, limit = self._allocation(agent_name, purpose)
            self._operation_tokens[key] = self._operation_tokens.get(key, 0) + input_tokens + output_tokens
            if key[1] == "conversation" and self._operation_tokens[key] >= limit:
                usage.silenced = True
                usage.silence_reason = SilenceReason.BUDGET
        elif self._budget_plan is None and usage.total_tokens >= self._cap:
            usage.silenced = True
            usage.silence_reason = SilenceReason.BUDGET

    def context_within_budget(self, total_bytes: int, memory_bytes: int) -> bool:
        """Enforce provider-neutral per-call context and memory byte limits."""
        if self._budget_plan is None:
            return True
        return (
            total_bytes <= self._budget_plan.context_max_bytes_per_call
            and memory_bytes <= self._budget_plan.memory_max_bytes_per_call
        )

    def tool_budget_remaining(self) -> bool:
        """Check the formal tool allowance before external tool execution."""
        if self._budget_plan is None:
            return True
        return (
            self._tool_usage.calls < self._budget_plan.tool_max_calls
            and self._tool_usage.result_bytes < self._budget_plan.tool_max_result_bytes
            and (
                self._budget_plan.tool_max_cost_usd is None
                or self._tool_usage.estimated_cost_usd
                < self._budget_plan.tool_max_cost_usd
            )
        )

    def record_tool(
        self, result_bytes: int, estimated_cost_usd: float = 0.0
    ) -> None:
        """Account for one completed tool call using full UTF-8 result bytes."""
        if isinstance(result_bytes, bool) or not isinstance(result_bytes, int) or result_bytes < 0:
            raise ValueError("Tool result bytes must be a nonnegative integer.")
        if (
            isinstance(estimated_cost_usd, bool)
            or not isinstance(estimated_cost_usd, (int, float))
            or estimated_cost_usd < 0
        ):
            raise ValueError("Tool estimated cost must be a nonnegative number.")
        self._tool_usage.calls += 1
        self._tool_usage.result_bytes += result_bytes
        self._tool_usage.estimated_cost_usd += float(estimated_cost_usd)

    def memory_state_growth_remaining(self, additional_bytes: int) -> bool:
        """Check cumulative persistent-memory growth before a write occurs."""
        if (
            isinstance(additional_bytes, bool)
            or not isinstance(additional_bytes, int)
            or additional_bytes < 0
        ):
            raise ValueError("Memory growth bytes must be a nonnegative integer.")
        if self._budget_plan is None or self._budget_plan.memory_state_max_bytes is None:
            return True
        return (
            self._memory_state_growth_bytes + additional_bytes
            <= self._budget_plan.memory_state_max_bytes
        )

    def record_memory_state_growth(self, additional_bytes: int) -> None:
        """Account for canonical persistent-state bytes after a successful write."""
        if not self.memory_state_growth_remaining(additional_bytes):
            raise ValueError("Memory state growth exceeds the formal budget.")
        self._memory_state_growth_bytes += additional_bytes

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
            agent_name, input_tokens, output_tokens, self._pricing, self._model_rates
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
            name: _compute_cost(name, usage.input_tokens, usage.output_tokens, self._pricing, self._model_rates)
            for name, usage in self._usage.items()
        }

        return UsageReport(
            per_agent=self._usage,
            per_agent_cost_usd=per_agent_cost,
            total_input_tokens=total_input,
            total_output_tokens=total_output,
            estimated_cost_usd=sum(per_agent_cost.values()),
            per_purpose=self._purpose_usage,
            tool_usage=self._tool_usage,
            memory_state_growth_bytes=self._memory_state_growth_bytes,
        )
