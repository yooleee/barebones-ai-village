"""Native Haiku reasoning requests, response handling, and usage evidence."""
from types import SimpleNamespace as NS
from unittest.mock import patch

import pytest

from experiment.schema import ModelOperationPurpose
from village.agent import ClaudeAgent
from village.config import load_config


@pytest.mark.parametrize('purpose', [ModelOperationPurpose.CONVERSATION,
    ModelOperationPurpose.PERSONAL_SUMMARY, ModelOperationPurpose.DECISION_EXTRACTION,
    ModelOperationPurpose.CONSENSUS_MERGE])
def test_native_thinking_is_enabled_for_each_lifecycle_purpose(purpose):
    # A thinking block precedes text, as in native responses. Only answer text is parsed.
    config = load_config('config.yaml')
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.return_value = NS(
            content=[NS(type='thinking', thinking='Provider summary', signature='opaque'),
                     NS(type='text', text='[MESSAGE] Meet weekly.')],
            usage=NS(input_tokens=100, output_tokens=500), stop_reason='end_turn')
        history = [{'role': 'user', 'content': 'Book club'}, {'role': 'assistant', 'content': '[Luna]: Weekly.'}]
        result = ClaudeAgent(config.agents['haiku'], thinking_enabled=False).generate(history, 'Book club', purpose=purpose)
        request = client.return_value.messages.create.call_args.kwargs
    assert request['messages'][-1]['role'] == 'user'
    assert len(history) == 2
    assert request['max_tokens'] == 4096
    assert request['thinking'] == {'type': 'enabled', 'budget_tokens': 1024}
    assert result.message == 'Meet weekly.'
    assert result.output_tokens == 500


@pytest.mark.parametrize('budget,cap', [(True,4096), (1023,4096), (4096,4096), (1024,1024), (1024,True)])
def test_invalid_native_thinking_budgets_fail_before_clients(budget, cap):
    # Enforce the provider's minimum and leave answer space below the completion cap.
    from dataclasses import replace
    from village.config import ConfigError
    with pytest.raises(ConfigError):
        replace(load_config('config.yaml').agents['haiku'],
                anthropic_thinking_budget=budget, anthropic_max_output_tokens=cap)


def test_native_thinking_session_records_settings_and_total_usage(tmp_path):
    # Real orchestration/recording with a mocked provider validates durable settings.
    import json
    from main import run_session
    from experiment.inspection import inspect_run_bundle
    config = load_config('config.yaml')
    config.agents = {'haiku': config.agents['haiku']}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 1
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = False
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.return_value = NS(
            content=[NS(type='thinking', thinking='Provider summary', signature='opaque'),
                     NS(type='text', text='[MESSAGE] Meet weekly.\n[COMPLETE]')],
            usage=NS(input_tokens=100, output_tokens=500), stop_reason='end_turn')
        result = run_session(config, 'Book club', memory_root=tmp_path / 'memory', log_root=tmp_path / 'logs')
    assert inspect_run_bundle(result.bundle_path).status.value == 'valid'
    manifest = json.loads((result.bundle_path / 'manifest.json').read_text())
    settings = manifest['execution']['generation_settings']['haiku']
    assert settings['anthropic_thinking_budget'] == 1024
    assert settings['max_output_tokens'] == 4096
    events = [json.loads(line) for line in (result.bundle_path / 'events.jsonl').read_text().splitlines()]
    finished = next(e['payload'] for e in events if e['event_type'] == 'model_operation_finished')
    assert finished['output_tokens'] == 500
    assert finished['estimated_cost_usd'] == pytest.approx(.0026)
