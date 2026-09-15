"""Offline Luna migration checks at SDK, accounting, and memory boundaries."""
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, patch

import pytest

from main import _generation_settings, _model_prices
from village.agent import OpenAIAgent
from village.config import ConfigError, load_config
from village.cost_controller import CostController
from village.memory import load_personal, save_personal
from experiment.schema import ModelOperationPurpose


@pytest.mark.parametrize('purpose', [ModelOperationPurpose.CONVERSATION,
    ModelOperationPurpose.PERSONAL_SUMMARY, ModelOperationPurpose.DECISION_EXTRACTION,
    ModelOperationPurpose.CONSENSUS_MERGE])
@pytest.mark.parametrize('reasoning_tokens,text,finish', [(800, '[MESSAGE] A proposal.', 'stop'), (None, '', 'length')])
def test_luna_requests_and_reported_usage(purpose, reasoning_tokens, text, finish, tmp_path):
    # SDK stubs exercise each lifecycle purpose, including missing usage detail and truncation.
    config = load_config('config.yaml')
    cc = CostController(config, ['luna'])
    recorder = MagicMock()
    with patch('village.agent.openai.OpenAI') as client:
        client.return_value.chat.completions.create.return_value = NS(
            usage=NS(prompt_tokens=100, completion_tokens=900,
                     completion_tokens_details=NS(reasoning_tokens=reasoning_tokens)),
            choices=[NS(finish_reason=finish, message=NS(content=text, tool_calls=None))])
        agent = OpenAIAgent(config.agents['luna'], thinking_enabled=False,
                            memory_root=tmp_path, recorder=recorder,
                            cost_estimator=cc.estimate_cost, usage_recorder=cc.record)
        result = agent.generate([], 'Plan a book club.', purpose=purpose)
        request = client.return_value.chat.completions.create.call_args.kwargs
    assert request['model'] == 'gpt-5.6-luna'
    assert request['max_completion_tokens'] == 4096
    assert request['reasoning_effort'] == 'low'
    assert 'max_tokens' not in request
    assert result.output_tokens == 900
    assert cc.estimate_cost('luna', 100, 900) == pytest.approx(.0011)
    assert cc.get_report().estimated_cost_usd == pytest.approx(.0011)
    payload = recorder.record_event.call_args.args[1]
    assert payload['finish_metadata'] == {'finish_reason': finish, 'reasoning_tokens': reasoning_tokens}


def test_luna_prices_settings_and_fresh_memory(tmp_path):
    # Existing Mini bytes must survive both Luna's first read and its first write.
    config = load_config('config.yaml')
    assert list(config.agents) == ['haiku', 'luna', 'gemini_36_flash']
    save_personal('gpt4o_mini', {'session': 1, 'goal': 'Old goal', 'summary': 'Mini only',
        'my_contributions': [], 'open_questions': []}, 1, memory_root=tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    assert load_personal('luna', memory_root=tmp_path) is None
    save_personal('luna', {'session': 1, 'goal': 'New goal', 'summary': 'Luna only',
        'my_contributions': [], 'open_questions': []}, 1, memory_root=tmp_path)
    assert all(p.read_bytes() == data for p, data in before.items())
    assert 'Mini only' not in str(load_personal('luna', memory_root=tmp_path))
    prices = _model_prices(config, [config.agents['luna']])[0]
    assert prices.input_usd_per_million == .20
    assert prices.output_usd_per_million == 1.20
    assert _generation_settings(config, [config.agents['luna']])['luna']['max_completion_tokens'] == 4096


def test_luna_rejects_unpriced_model_and_reasoning_tools_before_client():
    # Missing prices and incompatible requests must fail before spending provider usage.
    config = load_config('config.yaml')
    with pytest.raises(ConfigError, match='pricing'):
        replace(config.pricing, model_rates={}).rates_for(config.agents['luna'])
    with patch('village.agent.openai.OpenAI') as client:
        with pytest.raises(ValueError, match='web_search_enabled=false'):
            OpenAIAgent(config.agents['luna'], False, web_search_enabled=True)
        client.assert_not_called()


def test_luna_session_bundle_records_settings_and_reconciles_cost(tmp_path):
    # A real session and recorder verify durable evidence beyond the SDK unit boundary.
    import json
    from main import run_session
    from experiment.inspection import inspect_run_bundle
    config = load_config('config.yaml')
    config.agents = {'luna': config.agents['luna']}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 1
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = False
    with patch('village.agent.openai.OpenAI') as client:
        client.return_value.chat.completions.create.return_value = NS(
            usage=NS(prompt_tokens=100, completion_tokens=900,
                     completion_tokens_details=NS(reasoning_tokens=800)),
            choices=[NS(finish_reason='stop', message=NS(content='[MESSAGE] Meet weekly.\n[COMPLETE]', tool_calls=None))])
        result = run_session(config, 'Design a book club.', memory_root=tmp_path / 'memory', log_root=tmp_path / 'logs')
    assert inspect_run_bundle(result.bundle_path).status.value == 'valid'
    manifest = json.loads((result.bundle_path / 'manifest.json').read_text())
    assert manifest['execution']['generation_settings']['luna']['reasoning_effort'] == 'low'
    events = [json.loads(line) for line in (result.bundle_path / 'events.jsonl').read_text().splitlines()]
    finished = [event for event in events if event['event_type'] == 'model_operation_finished']
    assert len(finished) == 1
    assert finished[0]['payload']['finish_metadata']['reasoning_tokens'] == 800


def test_historical_operator_rejects_current_luna_roster():
    # Old live plans must not quietly become Luna experiments.
    from scripts.run_phase5a_live import build_inputs, LiveGateError
    with pytest.raises(LiveGateError, match='roster'):
        build_inputs('offline', 'offline')


@pytest.mark.parametrize('field,value', [
    ('openai_reasoning_effort', None), ('openai_reasoning_effort', 'invalid'),
    ('openai_max_completion_tokens', True), ('openai_max_completion_tokens', 0),
    ('openai_max_completion_tokens', 128001),
])
def test_luna_invalid_settings_fail_during_configuration(field, value, tmp_path):
    # Configuration errors should be found before credentials or SDK clients are needed.
    from pathlib import Path
    import yaml
    raw = yaml.safe_load(Path('config.yaml').read_text())
    raw['agents']['luna'][field] = value
    path = tmp_path / 'invalid.yaml'
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError):
        load_config(path)
