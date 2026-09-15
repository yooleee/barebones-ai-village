"""Ordinary task instructions stay separate from explicit artifact contracts."""
from dataclasses import replace

import pytest

from main import _build_run_manifest
from experiment.schema import render_task_context, TaskContract, SchemaValidationError, TaskSemantic
from village.config import load_config


def test_ordinary_startup_has_no_artifact_production_or_submission_instructions():
    # The real startup manifest is the source of context sent to all three adapters.
    manifest = _build_run_manifest(load_config('config.yaml'), 'Write a whimsical, dark raven poem.')
    text = render_task_context(manifest.identity, manifest.task)
    assert 'Write a whimsical, dark raven poem.' in text
    assert 'ARTIFACT_SUBMISSION' not in text
    assert 'application/json' not in text
    assert 'Produce a new primary artifact' not in text
    assert manifest.task.context_format == 'conversation-v1'


@pytest.mark.parametrize('semantic', list(TaskSemantic))
def test_ordinary_semantics_preserve_declared_prior_work_and_hash_checks(semantic):
    # Removing submission instructions must not weaken task references or semantics.
    manifest = _build_run_manifest(load_config('config.yaml'), 'Discuss the request.')
    references = [] if semantic is TaskSemantic.PRODUCE_NEW else ['prior']
    resolved = {} if not references else {'prior': 'Exact previous text.'}
    task = TaskContract(prompt='Discuss the request.', semantic=semantic,
                        context_format='conversation-v1', prior_references=references)
    text = render_task_context(manifest.identity, task, resolved)
    assert f'SEMANTIC: {semantic.value}' in text
    assert 'ARTIFACT_SUBMISSION' not in text
    if references:
        assert 'Exact previous text.' in text
        with pytest.raises(SchemaValidationError, match='unresolved'):
            render_task_context(manifest.identity, task, {})


def test_legacy_and_declared_artifact_contexts_keep_submission_contract():
    # Missing format fields load as historical rendering, even with no artifact role.
    manifest = _build_run_manifest(load_config('config.yaml'), 'Write a poem.')
    legacy = TaskContract.from_dict({'prompt': 'Write a poem.', 'semantic': 'produce_new'})
    assert legacy.context_format is None
    text = render_task_context(manifest.identity, legacy)
    assert 'Produce a new primary artifact' in text
    assert '[ARTIFACT_SUBMISSION]' in text
    formal = replace(legacy, primary_artifact_role='primary_deliverable',
                     artifact_media_type='application/json', inputs={},
                     expected_artifact_roles=['primary_deliverable'], artifact_serialization_version='canonical-json-1')
    assert 'make the entire message exactly' in render_task_context(manifest.identity, formal)
    with pytest.raises(SchemaValidationError, match='declared artifact'):
        replace(formal, context_format='conversation-v1')


def test_context_format_is_bound_to_the_recorded_hash():
    # A format change cannot silently reinterpret an already recorded prompt.
    manifest = _build_run_manifest(load_config('config.yaml'), 'Write a poem.')
    with pytest.raises(SchemaValidationError, match='context_hash'):
        replace(manifest, task=replace(manifest.task, context_format=None))


def test_ordinary_recorded_session_preserves_model_chosen_json(tmp_path):
    # Only the external SDK is mocked. The renderer, recorder, and logger run normally.
    import json
    from types import SimpleNamespace as NS
    from unittest.mock import patch
    from main import run_session
    from experiment.inspection import inspect_run_bundle
    config = load_config('config.yaml')
    config.agents = {'haiku': config.agents['haiku']}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 1
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = False
    text = '{"poem":"A raven dances."}\n[COMPLETE]'
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.return_value = NS(
            content=[NS(type='text', text=text)], stop_reason='end_turn',
            usage=NS(input_tokens=100, output_tokens=20))
        result = run_session(config, 'Write a poem.', memory_root=tmp_path / 'memory', log_root=tmp_path / 'logs')
        sent = client.return_value.messages.create.call_args.kwargs['system']
    assert 'ARTIFACT_SUBMISSION' not in sent
    assert 'Produce a new primary artifact' not in sent
    assert inspect_run_bundle(result.bundle_path).status.value == 'valid'
    events = [json.loads(line) for line in (result.bundle_path / 'events.jsonl').read_text().splitlines()]
    finished = next(e['payload'] for e in events if e['event_type'] == 'model_operation_finished')
    assert finished['raw_text'] == text
