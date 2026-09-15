# =============================================================================
# village/config.py
# -----------------------------------------------------------------------------
# Responsible for: Parsing config.yaml into typed Python dataclasses.
# Role in project: Every other module imports Config rather than reading YAML
#                  directly. This centralizes validation and gives IDE
#                  autocomplete for all config fields.
# Assumptions: config.yaml lives in the same directory as main.py (project root).
# =============================================================================

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


SUPPORTED_PROVIDERS = frozenset({"anthropic", "openai", "google"})
SUPPORTED_TASK_SEMANTICS = frozenset(
    {"produce_new", "continue", "revise", "reuse_if_valid", "verify"}
)


class ConfigError(ValueError):
    """Report an invalid configuration value with its field path.

    Why:
        Configuration failures should stop the program before an API call and identify
        the exact field the user needs to repair.
    """


@dataclass
class AgentConfig:
    """
    Holds all configuration for a single agent.

    Args:
        name: Internal key used for memory files and logging (e.g., "haiku").
        model: Provider model ID string (e.g., "claude-haiku-4-5-20251001").
        display_name: Short name shown in the terminal UI.
        color: rich color string for this agent's panel border.
        persona: System prompt segment describing the agent's personality.
        provider: Provider adapter name used to construct the agent.
        enabled: Whether the agent participates in the configured roster.
        anthropic_thinking_budget: Optional Haiku native thinking-token budget.
        anthropic_max_output_tokens: Combined thinking and answer-token ceiling.
        openai_reasoning_effort: Explicit Luna native reasoning level.
        openai_max_completion_tokens: Luna combined reasoning and visible-output cap.
        gemini_request_profile: Legacy history, ordinary text-v1, or formal cooperative-text-v1 requests.
        gemini_thinking_level: Explicit native reasoning level for the comparison profile.
        gemini_thinking_budget: Explicit 2.5 native token budget, with -1 for dynamic.
        gemini_max_output_tokens: Combined generation limit, independent of rationale prompts.

    Why:
        Grouping per-agent fields into a dataclass (rather than keeping them as a
        raw dict) lets us pass a single AgentConfig object to Agent.__init__,
        which is cleaner than unpacking keyword arguments at every call site.
    """

    name: str
    model: str
    display_name: str
    color: str
    persona: str
    # Defaults preserve direct construction in existing tests until Unit 2 updates
    # every runtime consumer to use the file-configured provider and roster state.
    provider: str = ""
    enabled: bool = True

    anthropic_thinking_budget: int | None = None
    anthropic_max_output_tokens: int = 1024

    openai_reasoning_effort: str | None = None
    openai_max_completion_tokens: int = 1024

    gemini_request_profile: str = "legacy"
    gemini_thinking_level: str | None = None
    gemini_thinking_budget: int | None = None
    gemini_max_output_tokens: int = 1024

    def __post_init__(self) -> None:
        """Validate model-specific settings before provider construction.

        Returns:
            None. Invalid or cross-provider settings raise ConfigError.
        Why:
            A comparison must not silently ignore settings or alter legacy defaults.
        """
        if self.anthropic_thinking_budget is not None or self.anthropic_max_output_tokens != 1024:
            if self.provider != "anthropic" or not self.model.startswith("claude-haiku-4-5"):
                raise ConfigError("Explicit Anthropic settings currently require Claude Haiku 4.5.")
        if type(self.anthropic_max_output_tokens) is not int or not 1 <= self.anthropic_max_output_tokens <= 64000:
            raise ConfigError("anthropic_max_output_tokens must be an integer from 1 to 64000.")
        budget = self.anthropic_thinking_budget
        if budget is not None and (type(budget) is not int or not 1024 <= budget < self.anthropic_max_output_tokens):
            raise ConfigError("anthropic_thinking_budget must be at least 1024 and below anthropic_max_output_tokens.")
        if self.model == "gpt-5.6-luna":
            if self.provider != "openai" or self.openai_reasoning_effort not in ("none", "low", "medium", "high", "xhigh", "max"):
                raise ConfigError("Luna requires provider openai and explicit openai_reasoning_effort.")
        elif self.openai_reasoning_effort is not None or self.openai_max_completion_tokens != 1024:
            raise ConfigError("Explicit OpenAI generation settings currently require gpt-5.6-luna.")
        if type(self.openai_max_completion_tokens) is not int or not 1 <= self.openai_max_completion_tokens <= 128000:
            raise ConfigError("openai_max_completion_tokens must be an integer from 1 to 128000.")
        if self.gemini_request_profile not in ("legacy", "text-v1", "cooperative-text-v1"):
            raise ConfigError("Unknown gemini_request_profile.")
        if self.gemini_request_profile == "legacy":
            if self.gemini_thinking_level is not None or self.gemini_thinking_budget is not None or self.gemini_max_output_tokens != 1024:
                raise ConfigError("Explicit Gemini settings require text-v1 or cooperative-text-v1.")
        else:
            if self.provider != "google":
                raise ConfigError("Gemini text profiles require provider google.")
            if self.model.startswith("gemini-2.5"):
                budget = self.gemini_thinking_budget
                if self.gemini_thinking_level is not None or type(budget) is not int or not -1 <= budget <= 24576:
                    raise ConfigError("Gemini 2.5 requires an explicit thinking budget (-1 for dynamic), not a thinking level.")
            elif self.gemini_thinking_budget is not None or self.gemini_thinking_level not in ("low", "medium", "high"):
                raise ConfigError("This profile requires an explicit low/medium/high thinking level.")
        if type(self.gemini_max_output_tokens) is not int or not 1 <= self.gemini_max_output_tokens <= 65536:
            raise ConfigError("gemini_max_output_tokens must be an integer from 1 to 65536.")


@dataclass
class CostControls:
    """
    Holds session-level cost and rate-limit parameters.

    Args:
        max_turns_per_session: Number of full rounds before the session ends.
        inter_turn_delay_seconds: Sleep duration between agent turns (rate limit buffer).
        per_agent_token_cap: Legacy total cap, or conversation cap with memory reserves.
        memory_token_budgets: Optional independent input/output token limits for maintenance.
        thinking_enabled: Whether to include a [THINKING] block in each agent prompt.

    Why:
        Separating cost controls into their own dataclass makes it easy to pass
        just the budget parameters to CostController without leaking agent or
        pricing config into that module.
    """

    max_turns_per_session: int
    inter_turn_delay_seconds: float
    per_agent_token_cap: int
    thinking_enabled: bool
    user_input_enabled: bool
    memory_history_window: int = 3
    web_search_enabled: bool = False
    log_phase: str = "default"
    protocol_repair_max_rounds: int = 2
    memory_token_budgets: dict[str, int] | None = None

    def __post_init__(self) -> None:
        """Validate opt-in maintenance limits for YAML and direct callers.

        Returns:
            None, or raises ConfigError for incomplete or invalid allocations.
        Why:
            Missing stages must not silently share another stage's reserve.
        """
        limits = self.memory_token_budgets
        if limits is None:
            return
        expected = {"personal_summary", "decision_extraction", "consensus_merge"}
        if not isinstance(limits, dict) or set(limits) != expected:
            raise ConfigError("cost_controls.memory_token_budgets requires all three maintenance stages.")
        for name, value in limits.items():
            _require_int(value, f"cost_controls.memory_token_budgets.{name}", minimum=0)


@dataclass
class Pricing:
    """
    Per-million-token prices (USD) for each model's input and output tokens.

    Args:
        claude_haiku_input / _output: Prices for claude-haiku-4-5.
        gpt4o_mini_input / _output:   Prices for gpt-4o-mini.
        gemini_flash_input / _output: Prices for gemini-2.5-flash.
        model_rates: Optional provider/model overrides with input/output USD rates.

    Why:
        Keeping prices in config (not hardcoded in CostController) means you can
        update them without touching Python. docs/reference/PRICING.md records the official sources,
        verification date, refresh procedure, and estimate limitations.
    """

    claude_haiku_input: float
    claude_haiku_output: float
    gpt4o_mini_input: float
    gpt4o_mini_output: float
    gemini_flash_input: float
    gemini_flash_output: float
    model_rates: dict[str, dict[str, float]] = field(default_factory=dict)

    def rates_for(self, agent: AgentConfig) -> tuple[float, float]:
        """Resolve configured per-million input/output prices for a participant.

        Args:
            agent: Participant whose provider/model identifies the price entry.
        Returns:
            Input and output USD rates. Legacy providers retain their old fields.
        Why:
            Runtime accounting and manifest snapshots must use the same rates.
        """
        key = f"{agent.provider}/{agent.model}"
        if key in self.model_rates:
            rate = self.model_rates[key]
            return rate["input"], rate["output"]
        if agent.model in ("gpt-5.6-luna", "gemini-3.6-flash"):
            raise ConfigError(f"Missing model-specific pricing for {key}.")
        legacy = {
            "anthropic": (self.claude_haiku_input, self.claude_haiku_output),
            "openai": (self.gpt4o_mini_input, self.gpt4o_mini_output),
            "google": (self.gemini_flash_input, self.gemini_flash_output),
        }
        return legacy[agent.provider]


@dataclass
class ExperimentConfig:
    """Configure durable run identity and provenance for interactive sessions.

    Args:
        run_root: Parent directory for per-run experiment bundles.
        experiment_id: Optional study identity shared by related runs.
        task_definition_id: Stable identity for this task entry point.
        task_definition_version: Version of the stable task contract.
        condition_id: Experimental condition represented by current configuration.
        task_semantic: Whether prior work may satisfy the new task instance.
        prior_references: Explicit prior artifacts or states required by the semantic.
        memory_policy_name: Executable policy identity validated before startup and pilot planning.
        memory_policy_version: Version of that implementation contract.
        pricing_verification_date: Date the configured rates were checked.
        prompt_template_version: Version label for the system prompt template.

    Why:
        Interactive prompts vary each run, while these values describe the stable
        experimental condition. Keeping them in configuration prevents main.py
        from inventing research metadata after execution.
    """

    run_root: str = "data/runs"
    experiment_id: str | None = None
    task_definition_id: str = "interactive-session-v1"
    task_definition_version: str = "1.0"
    condition_id: str = "phase2a-structured-memory"
    task_semantic: str = "produce_new"
    prior_references: list[str] = field(default_factory=list)
    memory_policy_name: str = "phase2a-structured"
    memory_policy_version: str = "1.0"
    pricing_verification_date: str = "2026-09-03"
    prompt_template_version: str = "1.0"


@dataclass
class Config:
    """
    Top-level config object assembled from config.yaml.

    Args:
        cost_controls: Session limits and rate-control settings.
        pricing: Per-million-token prices for cost estimates.
        agents: Dict mapping agent name → AgentConfig (e.g., "haiku" → AgentConfig(...)).
        experiment: Run identity, task semantics, and provenance configuration.

    Why:
        A single Config object is constructed once in main.py and passed to every
        component that needs it. This avoids passing a dozen individual parameters
        around and makes it easy to see exactly what configuration each component
        depends on.
    """

    cost_controls: CostControls
    pricing: Pricing
    agents: dict[str, AgentConfig] = field(default_factory=dict)
    experiment: ExperimentConfig = field(default_factory=ExperimentConfig)


def _require_mapping(value: Any, path: str) -> dict[str, Any]:
    """Return a configuration mapping or raise a field-specific error."""
    if not isinstance(value, dict):
        raise ConfigError(f"Configuration field '{path}' must be a mapping.")
    return value


def _required(mapping: dict[str, Any], key: str, parent: str) -> Any:
    """Return a required mapping value and name its full path when absent."""
    if key not in mapping:
        raise ConfigError(f"Missing required configuration field '{parent}.{key}'.")
    return mapping[key]


def _require_string(value: Any, path: str) -> str:
    """Return a stripped, nonempty string for a configuration field."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Configuration field '{path}' must be a nonempty string.")
    return value.strip()


def _require_bool(value: Any, path: str) -> bool:
    """Require an actual YAML boolean instead of applying Python truthiness."""
    if not isinstance(value, bool):
        raise ConfigError(f"Configuration field '{path}' must be a boolean.")
    return value


def _require_int(value: Any, path: str, *, minimum: int) -> int:
    """Require an integer at or above the specified inclusive minimum."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"Configuration field '{path}' must be an integer.")
    if value < minimum:
        raise ConfigError(
            f"Configuration field '{path}' must be at least {minimum}, got {value}."
        )
    return value


def _require_number(value: Any, path: str, *, minimum: float) -> float:
    """Require a finite numeric configuration value above a lower bound."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"Configuration field '{path}' must be a number.")
    numeric_value = float(value)
    if not math.isfinite(numeric_value):
        raise ConfigError(f"Configuration field '{path}' must be finite.")
    if numeric_value < minimum:
        raise ConfigError(
            f"Configuration field '{path}' must be at least {minimum}, got {value}."
        )
    return numeric_value


def _require_string_list(value: Any, path: str) -> list[str]:
    """Require a list of distinct nonempty strings for explicit references."""
    if not isinstance(value, list):
        raise ConfigError(f"Configuration field '{path}' must be a list.")
    validated = [
        _require_string(item, f"{path}[{index}]")
        for index, item in enumerate(value)
    ]
    if len(validated) != len(set(validated)):
        raise ConfigError(f"Configuration field '{path}' must not contain duplicates.")
    return validated


def load_config(config_path: str | Path = "config.yaml") -> Config:
    """
    Parse config.yaml and return a fully validated Config dataclass.

    Args:
        config_path: Path to the YAML file. Defaults to "config.yaml" in the
                     current working directory (i.e., the project root).

    Returns:
        Config dataclass with all fields populated from YAML.

    Why:
        Centralizing YAML parsing here means every other module calls
        load_config() and gets a typed object — no raw dict access, no KeyError
        surprises mid-session. Failing at startup (missing key) is far cheaper
        than failing on turn 8 of a 10-turn session.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found at '{path.resolve()}'. "
            "Make sure config.yaml is in the project root."
        )

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)  # safe_load prevents arbitrary Python object execution
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in '{path}': {exc}") from exc

    root = _require_mapping(raw, "config")
    cc_raw = _require_mapping(
        _required(root, "cost_controls", "config"), "cost_controls"
    )
    cost_controls = CostControls(
        memory_token_budgets=cc_raw.get("memory_token_budgets"),
        max_turns_per_session=_require_int(
            _required(cc_raw, "max_turns_per_session", "cost_controls"),
            "cost_controls.max_turns_per_session",
            minimum=1,
        ),
        inter_turn_delay_seconds=_require_number(
            _required(cc_raw, "inter_turn_delay_seconds", "cost_controls"),
            "cost_controls.inter_turn_delay_seconds",
            minimum=0.0,
        ),
        per_agent_token_cap=_require_int(
            _required(cc_raw, "per_agent_token_cap", "cost_controls"),
            "cost_controls.per_agent_token_cap",
            minimum=1,
        ),
        thinking_enabled=_require_bool(
            _required(cc_raw, "thinking_enabled", "cost_controls"),
            "cost_controls.thinking_enabled",
        ),
        user_input_enabled=_require_bool(
            _required(cc_raw, "user_input_enabled", "cost_controls"),
            "cost_controls.user_input_enabled",
        ),
        memory_history_window=_require_int(
            cc_raw.get("memory_history_window", 3),
            "cost_controls.memory_history_window",
            minimum=0,
        ),
        web_search_enabled=_require_bool(
            cc_raw.get("web_search_enabled", False),
            "cost_controls.web_search_enabled",
        ),
        log_phase=_require_string(
            cc_raw.get("log_phase", "default"), "cost_controls.log_phase"
        ),
        protocol_repair_max_rounds=_require_int(
            cc_raw.get("protocol_repair_max_rounds", 2),
            "cost_controls.protocol_repair_max_rounds",
            minimum=1,
        ),
    )

    # Build Pricing
    p_raw = _require_mapping(_required(root, "pricing", "config"), "pricing")
    pricing = Pricing(
        claude_haiku_input=_require_number(
            _required(p_raw, "claude_haiku_input", "pricing"),
            "pricing.claude_haiku_input",
            minimum=0.0,
        ),
        claude_haiku_output=_require_number(
            _required(p_raw, "claude_haiku_output", "pricing"),
            "pricing.claude_haiku_output",
            minimum=0.0,
        ),
        gpt4o_mini_input=_require_number(
            _required(p_raw, "gpt4o_mini_input", "pricing"),
            "pricing.gpt4o_mini_input",
            minimum=0.0,
        ),
        gpt4o_mini_output=_require_number(
            _required(p_raw, "gpt4o_mini_output", "pricing"),
            "pricing.gpt4o_mini_output",
            minimum=0.0,
        ),
        gemini_flash_input=_require_number(
            _required(p_raw, "gemini_flash_input", "pricing"),
            "pricing.gemini_flash_input",
            minimum=0.0,
        ),
        gemini_flash_output=_require_number(
            _required(p_raw, "gemini_flash_output", "pricing"),
            "pricing.gemini_flash_output",
            minimum=0.0,
        ),
    )

    for key, raw_rate in _require_mapping(p_raw.get("model_rates", {}), "pricing.model_rates").items():
        rate = _require_mapping(raw_rate, f"pricing.model_rates.{key}")
        pricing.model_rates[key] = {
            side: _require_number(_required(rate, side, key), f"pricing.model_rates.{key}.{side}", minimum=0.0)
            for side in ("input", "output")
        }

    experiment_raw = _require_mapping(
        _required(root, "experiment", "config"), "experiment"
    )
    task_semantic = _require_string(
        _required(experiment_raw, "task_semantic", "experiment"),
        "experiment.task_semantic",
    )
    if task_semantic not in SUPPORTED_TASK_SEMANTICS:
        supported = ", ".join(sorted(SUPPORTED_TASK_SEMANTICS))
        raise ConfigError(
            "Configuration field 'experiment.task_semantic' must be one of: "
            f"{supported}."
        )
    prior_references = _require_string_list(
        experiment_raw.get("prior_references", []),
        "experiment.prior_references",
    )
    if task_semantic != "produce_new" and not prior_references:
        raise ConfigError(
            "Configuration field 'experiment.prior_references' is required "
            f"for task semantic '{task_semantic}'."
        )
    pricing_verification_date = _require_string(
        _required(
            experiment_raw, "pricing_verification_date", "experiment"
        ),
        "experiment.pricing_verification_date",
    )
    try:
        date.fromisoformat(pricing_verification_date)
    except ValueError as exc:
        raise ConfigError(
            "Configuration field 'experiment.pricing_verification_date' "
            "must be an ISO date."
        ) from exc
    experiment_id = experiment_raw.get("experiment_id")
    if experiment_id is not None:
        experiment_id = _require_string(
            experiment_id, "experiment.experiment_id"
        )
    experiment = ExperimentConfig(
        run_root=_require_string(
            _required(experiment_raw, "run_root", "experiment"),
            "experiment.run_root",
        ),
        experiment_id=experiment_id,
        task_definition_id=_require_string(
            _required(experiment_raw, "task_definition_id", "experiment"),
            "experiment.task_definition_id",
        ),
        task_definition_version=_require_string(
            experiment_raw.get("task_definition_version", "1.0"),
            "experiment.task_definition_version",
        ),
        condition_id=_require_string(
            _required(experiment_raw, "condition_id", "experiment"),
            "experiment.condition_id",
        ),
        task_semantic=task_semantic,
        prior_references=prior_references,
        memory_policy_name=_require_string(
            _required(experiment_raw, "memory_policy_name", "experiment"),
            "experiment.memory_policy_name",
        ),
        memory_policy_version=_require_string(
            _required(experiment_raw, "memory_policy_version", "experiment"),
            "experiment.memory_policy_version",
        ),
        pricing_verification_date=pricing_verification_date,
        prompt_template_version=_require_string(
            _required(experiment_raw, "prompt_template_version", "experiment"),
            "experiment.prompt_template_version",
        ),
    )

    # Build one AgentConfig per agent key in the YAML
    agents_raw = _require_mapping(_required(root, "agents", "config"), "agents")
    if not agents_raw:
        raise ConfigError("Configuration field 'agents' must contain at least one agent.")

    agents: dict[str, AgentConfig] = {}
    for raw_name, raw_agent in agents_raw.items():
        name = _require_string(raw_name, "agents.<agent_id>")
        agent_path = f"agents.{name}"
        agent_raw = _require_mapping(raw_agent, agent_path)
        provider = _require_string(
            _required(agent_raw, "provider", agent_path), f"{agent_path}.provider"
        )
        if provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
            raise ConfigError(
                f"Configuration field '{agent_path}.provider' must be one of: {supported}."
            )

        agents[name] = AgentConfig(
            name=name,
            model=_require_string(
                _required(agent_raw, "model", agent_path), f"{agent_path}.model"
            ),
            display_name=_require_string(
                _required(agent_raw, "display_name", agent_path),
                f"{agent_path}.display_name",
            ),
            color=_require_string(
                _required(agent_raw, "color", agent_path), f"{agent_path}.color"
            ),
            persona=_require_string(
                _required(agent_raw, "persona", agent_path), f"{agent_path}.persona"
            ),
            anthropic_thinking_budget=agent_raw.get("anthropic_thinking_budget"),
            anthropic_max_output_tokens=agent_raw.get("anthropic_max_output_tokens", 1024),
            openai_reasoning_effort=agent_raw.get("openai_reasoning_effort"),
            openai_max_completion_tokens=agent_raw.get("openai_max_completion_tokens", 1024),
            gemini_request_profile=agent_raw.get("gemini_request_profile", "legacy"),
            gemini_thinking_level=agent_raw.get("gemini_thinking_level"),
            gemini_thinking_budget=agent_raw.get("gemini_thinking_budget"),
            gemini_max_output_tokens=agent_raw.get("gemini_max_output_tokens", 1024),
            provider=provider,
            enabled=_require_bool(
                _required(agent_raw, "enabled", agent_path), f"{agent_path}.enabled"
            ),
        )

    for agent in agents.values():
        if agent.enabled:
            pricing.rates_for(agent)
            if agent.model == "gpt-5.6-luna" and cost_controls.web_search_enabled and agent.openai_reasoning_effort != "none":
                raise ConfigError("Luna reasoning on Chat Completions requires web_search_enabled=false.")

    if cost_controls.web_search_enabled and any(
        agent.enabled and agent.gemini_request_profile != "legacy" for agent in agents.values()
    ):
        raise ConfigError("Gemini comparison profiles require web_search_enabled=false.")

    if not any(agent.enabled for agent in agents.values()):
        raise ConfigError("Configuration must enable at least one agent.")

    return Config(
        cost_controls=cost_controls,
        pricing=pricing,
        agents=agents,
        experiment=experiment,
    )
