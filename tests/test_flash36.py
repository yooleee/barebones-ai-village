"""Offline checks for the ordinary Gemini 3.6 Flash roster transition."""
from copy import deepcopy
from unittest.mock import patch

import pytest
from experiment.schema import ModelOperationPurpose
from google.genai import types

from village.agent import GeminiAgent
from village.config import AgentConfig


@pytest.mark.parametrize("purpose", [ModelOperationPurpose.CONVERSATION,
    ModelOperationPurpose.PERSONAL_SUMMARY, ModelOperationPurpose.DECISION_EXTRACTION,
    ModelOperationPurpose.CONSENSUS_MERGE])
def test_text_profile_addresses_participant_without_formal_action_instruction(purpose):
    # Real SDK types verify the sent request while the network client is replaced.
    config = AgentConfig(name='gemini_36_flash', model='gemini-3.6-flash',
        display_name='Flash', color='yellow', persona='Collaborate freely.', provider='google',
        gemini_request_profile='text-v1', gemini_thinking_level='low', gemini_max_output_tokens=4096)
    history = [{'role': 'user', 'content': 'Design a book club.'},
               {'role': 'assistant', 'content': '[Luna]: Meet weekly.'}]
    before = deepcopy(history)
    with patch.dict('os.environ', {'GOOGLE_API_KEY': 'offline-placeholder'}), patch('village.agent.genai.Client') as client:
        client.return_value.models.generate_content.return_value = types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(role='model', parts=[types.Part(text='[MESSAGE] Try short books.')]), finish_reason='STOP')],
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=80))
        agent = GeminiAgent(config, thinking_enabled=False)
        result = agent.generate(history, 'Design a book club.', purpose=purpose)
        request = client.return_value.models.generate_content.call_args.kwargs
    assert history == before
    assert request['model'] == 'gemini-3.6-flash'
    assert request['config'].max_output_tokens == 4096
    assert request['config'].thinking_config.thinking_level.value == 'LOW'
    assert request['contents'][-1].role == 'user'
    final = request['contents'][-1].parts[0].text
    assert 'gemini_36_flash' in final
    assert 'permitted action' not in final
    assert result.output_tokens == 100


def test_flash36_session_records_prices_settings_and_isolated_memory(tmp_path):
    # A real session exercises manifest and usage recording without network requests.
    import json
    import pytest
    from main import run_session, _model_prices
    from experiment.inspection import inspect_run_bundle
    from village.config import load_config, ConfigError
    from village.cost_controller import CostController
    from village.memory import save_personal, load_personal
    from dataclasses import replace
    config = load_config('config.yaml')
    flash = config.agents['gemini_36_flash']
    assert flash.model == 'gemini-3.6-flash'
    memory_root = tmp_path / 'memory'
    save_personal('gemini_flash', {'session': 1, 'goal': 'Old', 'summary': 'Old Flash only',
        'my_contributions': [], 'open_questions': []}, 1, memory_root=memory_root)
    before = {p: p.read_bytes() for p in memory_root.rglob('*') if p.is_file()}
    assert load_personal(flash.name, memory_root=memory_root) is None
    save_personal(flash.name, {'session': 1, 'goal': 'New', 'summary': 'New Flash only',
        'my_contributions': [], 'open_questions': []}, 1, memory_root=memory_root)
    assert all(p.read_bytes() == raw for p, raw in before.items())
    assert 'Old Flash only' not in str(load_personal(flash.name, memory_root=memory_root))
    cc = CostController(config, [flash.name])
    assert cc.estimate_cost(flash.name, 100, 100) == pytest.approx(.00045)
    prices = _model_prices(config, [flash])[0]
    assert (prices.input_usd_per_million, prices.output_usd_per_million) == (.75, 3.75)
    with pytest.raises(ConfigError, match='pricing'):
        replace(config.pricing, model_rates={}).rates_for(flash)
    config.agents = {flash.name: flash}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 1
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = False
    with patch.dict('os.environ', {'GOOGLE_API_KEY': 'offline-placeholder'}), patch('village.agent.genai.Client') as client:
        client.return_value.models.generate_content.return_value = types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(role='model', parts=[types.Part(text='[MESSAGE] Meet weekly.\n[COMPLETE]')]), finish_reason='STOP')],
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=80))
        result = run_session(config, 'Design a book club.', memory_root=tmp_path / 'isolated', log_root=tmp_path / 'logs')
    assert inspect_run_bundle(result.bundle_path).status.value == 'valid'
    manifest = json.loads((result.bundle_path / 'manifest.json').read_text())
    settings = manifest['execution']['generation_settings'][flash.name]
    assert settings['gemini_request_profile'] == 'text-v1'
    assert settings['gemini_thinking_level'] == 'low'
    assert settings['max_output_tokens'] == 4096
