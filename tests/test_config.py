"""Tests for strict loading and validation of the YAML configuration contract."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from village.config import ConfigError, load_config


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def valid_config_data() -> dict[str, Any]:
    """Return the smallest complete configuration accepted by the loader."""
    return {
        "cost_controls": {
            "max_turns_per_session": 5,
            "inter_turn_delay_seconds": 0.0,
            "per_agent_token_cap": 1_000,
            "thinking_enabled": True,
            "user_input_enabled": False,
            "memory_history_window": 3,
            "web_search_enabled": False,
            "log_phase": "test",
        },
        "pricing": {
            "claude_haiku_input": 1.0,
            "claude_haiku_output": 5.0,
            "gpt4o_mini_input": 0.15,
            "gpt4o_mini_output": 0.60,
            "gemini_flash_input": 0.30,
            "gemini_flash_output": 2.50,
        },
        "experiment": {
            "run_root": "data/runs",
            "experiment_id": None,
            "task_definition_id": "interactive-session-v1",
            "task_definition_version": "1.0",
            "condition_id": "test-condition",
            "task_semantic": "produce_new",
            "prior_references": [],
            "memory_policy_name": "phase2a-structured",
            "memory_policy_version": "1.0",
            "pricing_verification_date": "2026-09-03",
            "prompt_template_version": "2.0",
        },
        "agents": {
            "haiku": {
                "provider": "anthropic",
                "enabled": True,
                "model": "test-claude",
                "display_name": "Haiku",
                "color": "cyan",
                "persona": "Be concise.",
            }
        },
    }


def _write_config(tmp_path: Path, data: Any) -> Path:
    """Serialize test configuration data and return its temporary path."""
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def _load_modified(
    tmp_path: Path,
    valid_config_data: dict[str, Any],
    field_path: tuple[str, ...],
    value: Any,
):
    """Load a valid configuration after replacing one nested field."""
    data = deepcopy(valid_config_data)
    target = data
    for key in field_path[:-1]:
        target = target[key]
    target[field_path[-1]] = value
    return load_config(_write_config(tmp_path, data))


def test_repository_config_loads_with_expected_roster_order():
    """The checked-in configuration should satisfy the new contract unchanged in order."""
    config = load_config(PROJECT_ROOT / "config.yaml")

    assert list(config.agents) == ["haiku", "luna", "gemini_36_flash"]
    assert [agent.provider for agent in config.agents.values()] == [
        "anthropic",
        "openai",
        "google",
    ]
    assert all(agent.enabled for agent in config.agents.values())
    assert config.experiment.run_root == "data/runs"
    assert config.experiment.task_semantic == "produce_new"
    assert config.experiment.task_definition_version == "1.0"
    assert config.experiment.prompt_template_version == "2.0"


def test_continuation_semantics_require_prior_references(
    tmp_path, valid_config_data
):
    """Tasks that depend on older work must name that work before startup."""
    data = deepcopy(valid_config_data)
    data["experiment"]["task_semantic"] = "revise"

    with pytest.raises(ConfigError, match="prior_references"):
        load_config(_write_config(tmp_path, data))


def test_experiment_pricing_date_must_be_an_iso_date(
    tmp_path, valid_config_data
):
    """Pricing provenance should fail clearly before a run bundle is created."""
    with pytest.raises(ConfigError, match="pricing_verification_date"):
        _load_modified(
            tmp_path,
            valid_config_data,
            ("experiment", "pricing_verification_date"),
            "September 3",
        )


def test_optional_cost_controls_keep_documented_defaults(
    tmp_path, valid_config_data
):
    """Optional Phase 2a controls should retain their existing defaults when omitted."""
    data = deepcopy(valid_config_data)
    del data["cost_controls"]["memory_history_window"]
    del data["cost_controls"]["web_search_enabled"]
    del data["cost_controls"]["log_phase"]
    data["cost_controls"].pop("protocol_repair_max_rounds", None)

    controls = load_config(_write_config(tmp_path, data)).cost_controls

    assert controls.memory_history_window == 3
    assert controls.web_search_enabled is False
    assert controls.log_phase == "default"
    assert controls.protocol_repair_max_rounds == 2


@pytest.mark.parametrize(
    ("field_path", "value", "error_field"),
    [
        (("cost_controls", "thinking_enabled"), "false", "thinking_enabled"),
        (("cost_controls", "user_input_enabled"), 1, "user_input_enabled"),
        (("cost_controls", "web_search_enabled"), "true", "web_search_enabled"),
        (("agents", "haiku", "enabled"), "yes", "agents.haiku.enabled"),
    ],
)
def test_boolean_fields_reject_truthy_non_booleans(
    tmp_path, valid_config_data, field_path, value, error_field
):
    """Strings and integers must not be silently converted with Python truthiness."""
    with pytest.raises(ConfigError, match=error_field):
        _load_modified(tmp_path, valid_config_data, field_path, value)


@pytest.mark.parametrize(
    ("field_path", "value", "error_field"),
    [
        (("cost_controls", "max_turns_per_session"), 0, "max_turns_per_session"),
        (("cost_controls", "max_turns_per_session"), 2.5, "max_turns_per_session"),
        (("cost_controls", "per_agent_token_cap"), 0, "per_agent_token_cap"),
        (("cost_controls", "memory_history_window"), -1, "memory_history_window"),
        (("cost_controls", "protocol_repair_max_rounds"), 0, "protocol_repair_max_rounds"),
    ],
)
def test_integer_controls_enforce_type_and_range(
    tmp_path, valid_config_data, field_path, value, error_field
):
    """Count and token-limit fields should remain nonnegative or positive integers."""
    with pytest.raises(ConfigError, match=error_field):
        _load_modified(tmp_path, valid_config_data, field_path, value)


@pytest.mark.parametrize(
    ("field_path", "value", "error_field"),
    [
        (
            ("cost_controls", "inter_turn_delay_seconds"),
            -0.1,
            "inter_turn_delay_seconds",
        ),
        (("pricing", "claude_haiku_input"), -1.0, "claude_haiku_input"),
        (("pricing", "gpt4o_mini_output"), float("inf"), "gpt4o_mini_output"),
    ],
)
def test_numeric_fields_reject_negative_or_nonfinite_values(
    tmp_path, valid_config_data, field_path, value, error_field
):
    """Delay and pricing values should be finite and respect their lower bounds."""
    with pytest.raises(ConfigError, match=error_field):
        _load_modified(tmp_path, valid_config_data, field_path, value)


@pytest.mark.parametrize("field", ["model", "display_name", "color", "persona"])
def test_agent_required_strings_cannot_be_empty(tmp_path, valid_config_data, field):
    """Every prompt, adapter, and display field needs meaningful string content."""
    with pytest.raises(ConfigError, match=rf"agents\.haiku\.{field}"):
        _load_modified(
            tmp_path,
            valid_config_data,
            ("agents", "haiku", field),
            "   ",
        )


def test_unsupported_provider_names_supported_values(
    tmp_path, valid_config_data
):
    """An unknown provider should fail before runtime adapter construction."""
    with pytest.raises(ConfigError, match="anthropic, google, openai"):
        _load_modified(
            tmp_path,
            valid_config_data,
            ("agents", "haiku", "provider"),
            "unknown",
        )


def test_at_least_one_agent_must_be_enabled(tmp_path, valid_config_data):
    """A roster with no active participants cannot produce a meaningful session."""
    with pytest.raises(ConfigError, match="enable at least one agent"):
        _load_modified(
            tmp_path,
            valid_config_data,
            ("agents", "haiku", "enabled"),
            False,
        )


def test_missing_required_section_names_the_field(tmp_path, valid_config_data):
    """Missing top-level sections should produce actionable configuration errors."""
    data = deepcopy(valid_config_data)
    del data["pricing"]

    with pytest.raises(ConfigError, match=r"config\.pricing"):
        load_config(_write_config(tmp_path, data))


def test_non_mapping_root_is_rejected(tmp_path):
    """A YAML list is syntactically valid but cannot represent project configuration."""
    with pytest.raises(ConfigError, match="config.*mapping"):
        load_config(_write_config(tmp_path, ["not", "a", "mapping"]))


def test_invalid_yaml_is_wrapped_as_configuration_error(tmp_path):
    """YAML syntax failures should use the same public configuration error type."""
    path = tmp_path / "config.yaml"
    path.write_text("agents: [unterminated", encoding="utf-8")

    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_config(path)


def test_gemini_comparison_yaml_settings_reach_run_condition(tmp_path, valid_config_data):
    # YAML and formal condition evidence must declare the same explicit generation choices.
    from main import _generation_settings
    data = deepcopy(valid_config_data)
    data['agents']['haiku'].update(provider='google', gemini_request_profile='cooperative-text-v1',
                                   gemini_thinking_level='low', gemini_max_output_tokens=2048)
    config = load_config(_write_config(tmp_path, data))
    settings = _generation_settings(config, list(config.agents.values()))['haiku']
    assert settings['max_output_tokens'] == 2048
    assert settings['gemini_thinking_level'] == 'low'
    assert settings['gemini_request_profile'] == 'cooperative-text-v1'


@pytest.mark.parametrize('overrides', [
    {'gemini_request_profile': 'unknown'}, {'gemini_thinking_level': 'low'},
    {'gemini_request_profile': 'cooperative-text-v1', 'gemini_thinking_level': 'minimal'},
    {'gemini_request_profile': 'cooperative-text-v1', 'gemini_thinking_level': 'low', 'gemini_max_output_tokens': True},
    {'gemini_request_profile': 'cooperative-text-v1', 'gemini_thinking_level': 'low', 'gemini_max_output_tokens': 0},
    {'gemini_request_profile': 'cooperative-text-v1', 'gemini_thinking_level': 'low', 'provider': 'openai'},
])
def test_invalid_gemini_comparison_settings_fail_before_startup(tmp_path, valid_config_data, overrides):
    # Reject ignored, unsupported, or ambiguous settings before credentials/provider setup.
    data = deepcopy(valid_config_data)
    data['agents']['haiku']['provider'] = 'google'
    data['agents']['haiku'].update(overrides)
    with pytest.raises(ConfigError):
        load_config(_write_config(tmp_path, data))


def test_comparison_tools_are_rejected_by_loader(tmp_path, valid_config_data):
    # This profile has only been designed for text, not tool signatures/call IDs.
    data = deepcopy(valid_config_data)
    data['agents']['haiku'].update(provider='google', gemini_request_profile='cooperative-text-v1',
                                   gemini_thinking_level='low')
    data['cost_controls']['web_search_enabled'] = True
    with pytest.raises(ConfigError, match='web_search_enabled=false'):
        load_config(_write_config(tmp_path, data))


@pytest.mark.parametrize('fields', [
    {'gemini_thinking_level': 'low'},
    {'gemini_thinking_level': 'low', 'gemini_thinking_budget': -1},
    {'gemini_thinking_budget': True}, {'gemini_thinking_budget': -2},
])
def test_gemini_25_rejects_unsupported_reasoning_settings(fields):
    # Invalid native settings must fail without a paid server rejection.
    from village.config import AgentConfig
    with pytest.raises(ConfigError):
        AgentConfig(name='flash', model='gemini-2.5-flash', display_name='Flash', color='cyan',
                    persona='Test', provider='google', gemini_request_profile='cooperative-text-v1', **fields)


@pytest.mark.parametrize("limits", [{}, {"personal_summary": 8000},
    {"personal_summary": True, "decision_extraction": 4000, "consensus_merge": 4000},
    {"personal_summary": -1, "decision_extraction": 4000, "consensus_merge": 4000}])
def test_reject_invalid_memory_allocations(limits):
    # Direct construction must enforce the same complete, nonnegative stage map as YAML.
    from village.config import CostControls
    with pytest.raises(ConfigError):
        CostControls(10, 0, 20000, False, False, memory_token_budgets=limits)
