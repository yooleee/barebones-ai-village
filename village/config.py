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

import yaml
from dataclasses import dataclass, field
from pathlib import Path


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


@dataclass
class CostControls:
    """
    Holds session-level cost and rate-limit parameters.

    Args:
        max_turns_per_session: Number of full rounds before the session ends.
        inter_turn_delay_seconds: Sleep duration between agent turns (rate limit buffer).
        per_agent_token_cap: Maximum tokens an agent may consume in one session.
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


@dataclass
class Pricing:
    """
    Per-million-token prices (USD) for each model's input and output tokens.

    Args:
        claude_haiku_input / _output: Prices for claude-haiku-4-5.
        gpt4o_mini_input / _output:   Prices for gpt-4o-mini.
        gemini_flash_input / _output: Prices for gemini-1.5-flash.

    Why:
        Keeping prices in config (not hardcoded in CostController) means you can
        update them without touching Python. They are never fetched live — this is
        intentional to avoid an external dependency in a learning project.
    """

    claude_haiku_input: float
    claude_haiku_output: float
    gpt4o_mini_input: float
    gpt4o_mini_output: float
    gemini_flash_input: float
    gemini_flash_output: float


@dataclass
class Config:
    """
    Top-level config object assembled from config.yaml.

    Args:
        cost_controls: Session limits and rate-control settings.
        pricing: Per-million-token prices for cost estimates.
        agents: Dict mapping agent name → AgentConfig (e.g., "haiku" → AgentConfig(...)).

    Why:
        A single Config object is constructed once in main.py and passed to every
        component that needs it. This avoids passing a dozen individual parameters
        around and makes it easy to see exactly what configuration each component
        depends on.
    """

    cost_controls: CostControls
    pricing: Pricing
    agents: dict[str, AgentConfig] = field(default_factory=dict)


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

    with open(path, "r") as f:
        raw = yaml.safe_load(f)  # safe_load prevents arbitrary Python object execution

    # Build CostControls — this will raise KeyError immediately if a field is missing,
    # which is intentional: better a clear error at startup than a confusing one later.
    cc_raw = raw["cost_controls"]
    cost_controls = CostControls(
        max_turns_per_session=int(cc_raw["max_turns_per_session"]),
        inter_turn_delay_seconds=float(cc_raw["inter_turn_delay_seconds"]),
        per_agent_token_cap=int(cc_raw["per_agent_token_cap"]),
        thinking_enabled=bool(cc_raw["thinking_enabled"]),
        user_input_enabled=bool(cc_raw["user_input_enabled"]),
        # memory_history_window defaults to 3 if not specified in config.yaml
        memory_history_window=int(cc_raw.get("memory_history_window", 3)),
        # web_search_enabled defaults to False — feature is invisible when off
        web_search_enabled=bool(cc_raw.get("web_search_enabled", False)),
        # log_phase determines the subdirectory under logs/ for session JSONL files
        log_phase=str(cc_raw.get("log_phase", "default")),
    )

    # Build Pricing
    p_raw = raw["pricing"]
    pricing = Pricing(
        claude_haiku_input=float(p_raw["claude_haiku_input"]),
        claude_haiku_output=float(p_raw["claude_haiku_output"]),
        gpt4o_mini_input=float(p_raw["gpt4o_mini_input"]),
        gpt4o_mini_output=float(p_raw["gpt4o_mini_output"]),
        gemini_flash_input=float(p_raw["gemini_flash_input"]),
        gemini_flash_output=float(p_raw["gemini_flash_output"]),
    )

    # Build one AgentConfig per agent key in the YAML
    agents: dict[str, AgentConfig] = {}
    for name, agent_raw in raw["agents"].items():
        agents[name] = AgentConfig(
            name=name,
            model=agent_raw["model"],
            display_name=agent_raw["display_name"],
            color=agent_raw["color"],
            persona=agent_raw["persona"].strip(),  # strip leading/trailing whitespace from YAML block scalar
        )

    return Config(cost_controls=cost_controls, pricing=pricing, agents=agents)
