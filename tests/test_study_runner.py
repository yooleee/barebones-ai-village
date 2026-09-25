"""Offline study checks use real recording and memory with scripted SDK boundaries."""
import hashlib
import json
from types import SimpleNamespace as NS
from unittest.mock import patch

import pytest

from experiment.study_runner import execute, prepare, record_review


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def providers(monkeypatch):
    # Replace only external clients and delays. Session recording and maintenance stay real.
    monkeypatch.setenv('GOOGLE_API_KEY', 'offline-test-placeholder')
    text = 'DECISION: Retained design.\nSUMMARY: Retained design.\nMY_CONTRIBUTIONS: Proposed design.\nOPEN_QUESTIONS: None\n[COMPLETE]'
    with patch('village.agent.anthropic.Anthropic') as a, patch('village.agent.openai.OpenAI') as o, patch('village.agent.genai.Client') as g, patch('time.sleep'):
        a.return_value.messages.create.return_value = NS(
            content=[NS(type='text', text=text)], stop_reason='end_turn', usage=NS(input_tokens=100, output_tokens=20))
        o.return_value.chat.completions.create.return_value = NS(
            choices=[NS(message=NS(content=text, tool_calls=None), finish_reason='stop')],
            usage=NS(prompt_tokens=100, completion_tokens=20))
        g.return_value.models.generate_content.return_value = NS(
            text=text, candidates=[], usage_metadata=NS(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=0))
        yield a, o, g


def test_block_preserves_exact_prompts_memory_and_requires_review(tmp_path, providers):
    # Three real sessions must carry memory, produce companions, then stop for a human.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'awaiting_human_review', ledger
    assert [s['status'] for s in ledger['stages']] == ['completed'] * 3
    for stage in ledger['stages']:
        directory = plan.parent
        manifest = json.loads((directory / stage['bundle'] / 'manifest.json').read_bytes())
        expected = (directory / 'inputs/docs/phases/phase5/repeatability' / f'{stage["stage"]}.txt').read_bytes().decode()
        assert manifest['task']['prompt'] == expected
        assert (directory / stage['companion']).exists()
        assert len(stage['snapshot']['hashes']) == 4
    assert json.loads((plan.parent / 'memory/haiku.json').read_bytes())['session_count'] == 3
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare(tmp_path / 'study', 'A-R3', 1)
    record_review(plan.parent, digest(plan.parent / 'ledger.json'))
    next_plan = prepare(tmp_path / 'study', 'A-R3', 1)
    assert not (next_plan.parent / 'memory').exists()
    with pytest.raises((ValueError, FileExistsError)):
        execute(plan, digest(plan))


def test_wrong_approval_and_changed_snapshot_make_no_calls(tmp_path, providers):
    # Consent is bound to the plan and all snapshot bytes, before SDK construction.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    with pytest.raises(ValueError):
        execute(plan, '0' * 64)
    (plan.parent / 'inputs/config.yaml').write_text('changed')
    with pytest.raises(ValueError):
        execute(plan, digest(plan))
    for client in providers:
        client.assert_not_called()


def test_stop_file_prevents_first_session_and_consumes_plan(tmp_path, providers):
    # A requested stop is durable and cannot be turned into an implicit restart.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    (plan.parent / 'STOP').touch()
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert all(s['status'] == 'pending' for s in ledger['stages'])
    for client in providers:
        client.assert_not_called()
    with pytest.raises((ValueError, FileExistsError)):
        execute(plan, digest(plan))


def test_cost_threshold_stops_before_second_session(tmp_path, providers):
    # This is an inter-session threshold, not a promise of a hard invoice ceiling.
    plan = prepare(tmp_path / 'study', 'A-R2', 0.000001)
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped', ledger
    assert [s['status'] for s in ledger['stages']] == ['completed', 'pending', 'pending']


def test_interrupt_preserves_attempt_and_stops(tmp_path, providers):
    # An interrupted provider call is uncertain, never retried by the block controller.
    providers[0].return_value.messages.create.side_effect = KeyboardInterrupt
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert [s['status'] for s in ledger['stages']] == ['uncertain', 'pending', 'pending']
    assert 'bundle' in ledger['stages'][0]
    assert 'snapshot' in ledger['stages'][0]


def test_reused_paths_and_symlink_aliases_rejected(tmp_path, providers):
    # Output aliases must not bypass fresh-root reservation or the single-use marker.
    study = tmp_path / 'study'
    plan = prepare(study, 'A-R2', 1)
    with pytest.raises(FileExistsError):
        prepare(study, 'A-R2', 1)
    alias = tmp_path / 'alias'
    alias.symlink_to(study, target_is_directory=True)
    with pytest.raises(ValueError):
        prepare(alias, 'A-R2', 1)
    (plan.parent / 'consumed.json').write_text('another process owns this attempt')
    with pytest.raises(FileExistsError):
        execute(plan, digest(plan))
    for client in providers:
        client.assert_not_called()


def test_stop_requested_during_stage_finishes_stage_only(tmp_path, providers):
    # Operator STOP permits normal memory maintenance but suppresses the next session.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    response = providers[0].return_value.messages.create.return_value
    def respond(**kwargs):
        (plan.parent / 'STOP').touch()
        return response
    providers[0].return_value.messages.create.side_effect = respond
    ledger = execute(plan, digest(plan))
    assert [s['status'] for s in ledger['stages']] == ['completed', 'pending', 'pending']
    assert ledger['status'] == 'stopped'


def test_missing_companion_stops_dependent_stage(tmp_path, providers):
    # An output collision makes the real exporter fail without affecting session recording.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    response = providers[0].return_value.messages.create.return_value
    def respond(**kwargs):
        collision = plan.parent / 'logs/A1/readable'
        collision.parent.mkdir(parents=True, exist_ok=True)
        collision.write_text('blocked output')
        return response
    providers[0].return_value.messages.create.side_effect = respond
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert ledger['stop_reason'] == 'Readable companion is missing.'
    assert [s['status'] for s in ledger['stages']] == ['uncertain', 'pending', 'pending']
    assert len(ledger['stages'][0]['snapshot']['hashes']) == 4


def test_provider_failure_never_launches_next_stage(tmp_path, providers):
    # Runtime retries remain intact, but even a recorded provider failure forces review.
    providers[0].return_value.messages.create.side_effect = RuntimeError('scripted failure')
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert [s['status'] for s in ledger['stages']] == ['uncertain', 'pending', 'pending']
    with pytest.raises(ValueError):
        record_review(plan.parent, digest(plan.parent / 'ledger.json'))


def test_declared_study_isolates_blocks_and_requires_every_human_review(tmp_path, providers):
    # Exercise all block shapes, including A->B carryover, with offline SDK responses.
    from experiment.study_runner import BLOCKS, STUDY_ORDERS
    study = tmp_path / 'study'
    previous = None
    for block in STUDY_ORDERS['repeatability-v1']:
        stages = BLOCKS[block]
        if previous is not None:
            with pytest.raises(FileNotFoundError):
                prepare(study, block)
            record_review(previous, digest(previous / 'ledger.json'))
        plan = prepare(study, block)
        assert json.loads(plan.read_bytes())['estimated_cost_stop_usd'] == (4.0 if block.startswith('AB') else 2.0)
        ledger = execute(plan, digest(plan))
        assert ledger['status'] == 'awaiting_human_review', ledger
        assert len(ledger['stages']) == len(stages)
        for index, row in enumerate(ledger['stages']):
            events = [json.loads(line) for line in (plan.parent / row['bundle'] / 'events.jsonl').read_text().splitlines()]
            request = next(e for e in events if e['event_type'] == 'model_operation_started')
            refs = request['payload']['memory_item_references']
            assert bool(refs) == (index > 0)
            if block.startswith('AB') and row['stage'] == 'B1':
                assert {ref['source_session'] for ref in refs} == {1, 2, 3}
        assert json.loads((plan.parent / 'memory/haiku.json').read_bytes())['session_count'] == len(stages)
        previous = plan.parent
    assert len(list(study.glob('*/ledger.json'))) == 8
    assert not (previous / 'human-review.json').exists()
    record_review(previous, digest(previous / 'ledger.json'))


def test_unknown_gemini_usage_stops_before_next_session(tmp_path, providers):
    # Missing SDK usage currently maps to zero in accounting, so inspect provenance too.
    providers[2].return_value.models.generate_content.return_value.usage_metadata = None
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert ledger['stages'][1]['status'] == 'pending'
    assert not ledger['usage_complete']


def test_missing_memory_after_recorded_write_stops(tmp_path, providers):
    # Simulate external file loss during the last provider request, after personal writes.
    plan = prepare(tmp_path / 'study', 'A-R2', 1)
    response = providers[0].return_value.messages.create.return_value
    calls = 0
    def respond(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 4:
            (plan.parent / 'memory/haiku.json').unlink()
        return response
    providers[0].return_value.messages.create.side_effect = respond
    ledger = execute(plan, digest(plan))
    assert ledger['status'] == 'stopped'
    assert ledger['stages'][1]['status'] == 'pending'
    assert 'haiku.json' not in ledger['stages'][0]['snapshot']['hashes']


@pytest.fixture
def completed_baseline(tmp_path, providers):
    # Use real offline sessions so the version boundary binds actual ledgers and snapshots.
    baseline = tmp_path / 'baseline'
    for block in ['A-R2', 'A-R3', 'B-R1', 'B-R2', 'B-R3']:
        plan = prepare(baseline, block)
        assert execute(plan, digest(plan))['status'] == 'awaiting_human_review'
        if block != 'B-R3':
            record_review(plan.parent, digest(plan.parent / 'ledger.json'))
    return plan.parent


def test_cross_task_version_carries_memory_both_directions_and_keeps_review_gates(tmp_path, completed_baseline):
    # A new source baseline must link to reviewed evidence, then isolate each six-stage block.
    cross = tmp_path / 'cross'
    with pytest.raises(FileNotFoundError):
        prepare(cross, 'AB-R1', study_version='cross-task-v2', baseline_block=completed_baseline)
    record_review(completed_baseline, digest(completed_baseline / 'ledger.json'))
    anchor = completed_baseline
    expected_order = ['AB-R1', 'BA-R1', 'AB-R2', 'BA-R2', 'AB-R3', 'BA-R3']
    previous = None
    for block in expected_order:
        kwargs = {'study_version': 'cross-task-v2'}
        if previous is None:
            kwargs['baseline_block'] = anchor
        else:
            with pytest.raises(FileNotFoundError):
                prepare(cross, block, **kwargs)
            record_review(previous, digest(previous / 'ledger.json'))
        plan = prepare(cross, block, **kwargs)
        definition = json.loads(plan.read_bytes())
        expected_stages = (['A1', 'A2', 'A3', 'B1', 'B2', 'B3'] if block.startswith('AB')
                           else ['B1', 'B2', 'B3', 'A1', 'A2', 'A3'])
        assert definition['stages'] == expected_stages
        assert definition['estimated_cost_stop_usd'] == 4.0
        assert not (plan.parent / 'memory').exists()
        ledger = execute(plan, digest(plan))
        assert ledger['status'] == 'awaiting_human_review', ledger
        assert [s['stage'] for s in ledger['stages']] == expected_stages
        for index, row in enumerate(ledger['stages']):
            manifest = json.loads((plan.parent / row['bundle'] / 'manifest.json').read_bytes())
            expected = (plan.parent / 'inputs/docs/phases/phase5/repeatability' / f'{row["stage"]}.txt').read_text()
            assert manifest['task']['prompt'] == expected
            events = [json.loads(line) for line in (plan.parent / row['bundle'] / 'events.jsonl').read_text().splitlines()]
            request = next(e for e in events if e['event_type'] == 'model_operation_started')
            refs = request['payload']['memory_item_references']
            assert {r['source_session'] for r in refs} == set(range(max(1, index - 2), index + 1))
        with pytest.raises(ValueError, match='Execution roots must be fresh'):
            execute(plan, digest(plan))
        previous = plan.parent
    assert not (previous / 'human-review.json').exists()


def test_transition_records_only_reviewed_source_changes(tmp_path, completed_baseline):
    # Copy frozen files to model a revised checkout without changing real project inputs.
    from shutil import copytree
    record_review(completed_baseline, digest(completed_baseline / 'ledger.json'))
    checkout = tmp_path / 'checkout'
    copytree(completed_baseline / 'inputs', checkout)
    changed = ['experiment/study_runner.py', 'scripts/run_phase5c_study.py',
               'docs/phases/phase5/PHASE5C_REPEATABILITY_PROTOCOL.md']
    for name in changed:
        with (checkout / name).open('a') as stream:
            stream.write('\n# Revised scheduling contract\n')
    plan = prepare(tmp_path / 'cross', 'AB-R1', root=checkout,
                   study_version='cross-task-v2', baseline_block=completed_baseline)
    definition = json.loads(plan.read_bytes())
    assert definition['previous_review']['plan_sha256'] == digest(completed_baseline / 'plan.json')
    assert definition['source_transition'] == {
        name: {'before': digest(completed_baseline / 'inputs' / name),
               'after': digest(checkout / name)} for name in changed}
    # A semantically harmless config edit still changes the frozen experimental condition.
    with (checkout / 'config.yaml').open('a') as stream:
        stream.write('\n# Changed config bytes\n')
    with pytest.raises(ValueError, match='beyond the reviewed scope'):
        prepare(tmp_path / 'other', 'AB-R1', root=checkout,
                study_version='cross-task-v2', baseline_block=completed_baseline)
    assert not (tmp_path / 'other').exists()


def test_cross_task_rejects_changed_baseline_before_provider_calls(tmp_path, completed_baseline, providers):
    # Review links and old input bytes remain approval dependencies even after preparation.
    record_review(completed_baseline, digest(completed_baseline / 'ledger.json'))
    plan = prepare(tmp_path / 'cross', 'AB-R1', study_version='cross-task-v2',
                   baseline_block=completed_baseline)
    for client in providers:
        client.reset_mock()
    frozen = completed_baseline / 'inputs/docs/phases/phase5/repeatability/B1.txt'
    frozen.write_text('corrupted baseline')
    with pytest.raises(ValueError, match='Baseline frozen inputs changed'):
        execute(plan, digest(plan))
    assert not (plan.parent / 'consumed.json').exists()
    for client in providers:
        client.assert_not_called()


def test_cross_task_requires_explicit_version_anchor_and_order(tmp_path):
    # Neither a reverse block in v1 nor a skipped predecessor may launch a new study.
    with pytest.raises(ValueError, match='not part'):
        prepare(tmp_path / 'cross', 'BA-R1')
    with pytest.raises(ValueError, match='requires a reviewed B-R3'):
        prepare(tmp_path / 'cross', 'AB-R1', study_version='cross-task-v2')
    with pytest.raises(FileNotFoundError):
        prepare(tmp_path / 'cross', 'BA-R1', study_version='cross-task-v2')
    with pytest.raises(ValueError, match='Only the first'):
        prepare(tmp_path / 'cross', 'BA-R1', study_version='cross-task-v2',
                baseline_block=tmp_path / 'baseline/B-R3')
