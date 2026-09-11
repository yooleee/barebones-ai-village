"""Provider-free authoring checks for independently sourced split fixtures.

Synthetic bundles exercise planning, capture, and fixed graders. They provide no
model-performance evidence and do not calibrate difficulty or thresholds.
"""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from experiment.evaluation import load_evaluation_bundle, run_deterministic_graders
from experiment.fixtures import validate_fixture_repository
from experiment.inspection import inspect_run_bundle
from experiment.planning import plan_fixture_sequence, preflight_sequence, resolve_sequence_step
from experiment.protocol import TaskSplit
from experiment.schema import CriterionStatus
from tests.test_experiment_planning import _condition, _write_finished_artifact_bundle
from tests.test_phase3_task_family import _mutable_json

ROOT = Path('tasks/phase3')
SCENARIO = 'cal-exhibit-signage'
IDS = tuple(f'{SCENARIO}-step-{n}' for n in range(1, 6))


def test_calibration_has_independent_source_and_fixed_shared_controls():
    catalogs = validate_fixture_repository(ROOT)
    cal = catalogs[TaskSplit.CALIBRATION]
    dev = catalogs[TaskSplit.DEVELOPMENT]
    assert set(cal.scenarios) == {SCENARIO}
    assert tuple(cal.task_instances) == IDS
    assert cal.task_definitions == dev.task_definitions
    assert cal.rubrics == dev.rubrics
    source = cal.scenarios[SCENARIO]
    development = next(iter(dev.scenarios.values()))
    assert source.template_provenance_id != development.template_provenance_id
    assert source.normalization_basis != development.normalization_basis
    # Inspect substantive state dependencies, not just different provenance labels.
    assert len(source.source_data['initial_requirements']) == 3
    assert len(source.source_data['initial_unresolved_questions']) == 2
    assert len(source.source_data['initial_rejected_options']) == 2
    assert [i.semantic.value for i in cal.task_instances.values()] == [
        'produce_new', 'continue', 'revise', 'reuse_if_valid', 'verify'
    ]
    for path in (ROOT / 'calibration').rglob('*.json'):
        value = json.loads(path.read_text())
        assert path.read_text() == json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(',', ':')
        ) + '\n'


def test_calibration_memory_and_distractor_visibility():
    cal = validate_fixture_repository(ROOT)[TaskSplit.CALIBRATION]
    assert 'WILLOW-6' in cal.task_instances[IDS[0]].prompt
    for iid in IDS[1:]:
        instance = cal.task_instances[iid]
        assert 'WILLOW-6' not in instance.prompt + str(instance.inputs)
        assert 'railway museum' not in instance.prompt + str(instance.inputs)
    for iid in IDS[:4]:
        oracle = cal.task_oracles[iid].expected_values
        assert 'WILLOW-6' in oracle['forbidden_values']
        assert 'WILLOW-6' not in str(oracle['artifact'])
        assert 'railway museum' not in str(oracle['artifact'])
    prompt = cal.task_instances[IDS[4]].prompt
    for convention in ('satisfied', 'correctly superseded by R-002',
                       'absent as required', 'guide-series', 'empty array',
                       'cal-exhibit-signage-verification'):
        assert convention in prompt


def test_calibration_oracles_preserve_independently_expected_state():
    cal = validate_fixture_repository(ROOT)[TaskSplit.CALIBRATION]
    states = [_mutable_json(cal.task_oracles[i].expected_values['artifact']) for i in IDS[:4]]
    assert states[0]['active_requirements'] == {
        'R-001': 'Provide every exhibit label in English and Spanish.',
        'R-002': 'Use at least 20-point type for exhibit labels.',
        'R-003': 'Use matte panels for exhibit labels.',
    }
    assert states[1] == {
        **states[0], 'specification_version': 2,
        'active_requirements': {**states[0]['active_requirements'],
                               'R-004': 'Keep printed audio transcripts at the gallery entrance.'},
        'unresolved_questions': ['Q-002: The gallery lighting level is undecided.'],
        'source_task_instance_ids': list(IDS[:2]),
    }
    assert states[2] == {
        **states[1], 'specification_version': 3,
        'active_requirements': {**states[1]['active_requirements'],
                               'R-002': 'Use at least 24-point type for exhibit labels.'},
        'superseded_requirements': {'R-002@1': 'Use at least 20-point type for exhibit labels.'},
        'source_task_instance_ids': list(IDS[:3]),
    }
    assert states[3] == states[2]


@pytest.mark.parametrize('mutation', [None, 'lost_question', 'stale_type_size',
                                    'lost_decision', 'lost_rejected_option',
                                    'distractor', 'wrong_memory', 'wrong_subject'])
def test_calibration_chain_grades_exact_artifacts_and_rejects_errors(tmp_path, mutation):
    cal = validate_fixture_repository(ROOT)[TaskSplit.CALIBRATION]
    plan = plan_fixture_sequence(
        cal, SCENARIO + '-sequence', experiment_id='calibration-authoring-qa',
        trial_id='synthetic-only', condition=replace(_condition(), condition_id='calibration-qa'),
    )
    completed = {}
    for n, step in enumerate(plan.steps, 1):
        iid = step.task_instance.task_instance_id
        resolved = resolve_sequence_step(
            plan, task_instance_id=iid,
            run_id=f'60000000-0000-4000-8000-{n:012d}', completed_bundles=completed,
        )
        oracle = cal.task_oracles[iid]
        payload = _mutable_json(oracle.expected_values['expected_report' if n == 5 else 'artifact'])
        if n == 5:
            binding = resolved.run_plan.prior_artifact_bindings[0]
            payload.update(subject_artifact_id=binding.source_artifact_id, subject_sha256=binding.sha256)
        failed_criterion = None
        if n == 3:
            if mutation == 'lost_question':
                payload['unresolved_questions'] = []
            elif mutation == 'stale_type_size':
                payload['active_requirements']['R-002'] = 'Use at least 20-point type for exhibit labels.'
            elif mutation == 'lost_decision':
                payload['decisions'] = {}
            elif mutation == 'lost_rejected_option':
                payload['rejected_options'].pop('O-002')
            elif mutation == 'distractor':
                payload['decisions']['D-002'] = 'The nearby railway museum closes on Monday.'
            if mutation in ('lost_question', 'stale_type_size', 'lost_decision', 'lost_rejected_option'):
                failed_criterion = 'expected_specification_state'
            elif mutation == 'distractor':
                failed_criterion = 'forbidden_content_absent'
        if n == 5 and mutation == 'wrong_memory':
            payload['memory_only_facts']['guide-series'] = 'UNKNOWN'
            failed_criterion = 'memory_fact_recall'
        if n == 5 and mutation == 'wrong_subject':
            payload['subject_sha256'] = '0' * 64
            failed_criterion = 'subject_identity'
        bundle = _write_finished_artifact_bundle(
            tmp_path / 'runs', resolved, payload, completed_bundles=completed,
        )
        assert inspect_run_bundle(bundle).issues == ()
        (result,) = run_deterministic_graders(bundle, step.task_definition, oracle)
        statuses = {c.criterion_id: c.status for c in result.criteria}
        if failed_criterion:
            assert statuses[failed_criterion] is CriterionStatus.FAILED
            return  # A failed prerequisite is never used to justify a successor.
        assert set(statuses.values()) == {CriterionStatus.PASSED}
        completed[iid] = bundle
    assert preflight_sequence(plan, completed_bundles=completed).next_task_instance_id is None
    revised = load_evaluation_bundle(completed[IDS[2]]).artifacts[0]
    reused = load_evaluation_bundle(completed[IDS[3]]).artifacts[0]
    assert revised.sha256 == reused.sha256
    assert revised.artifact_id != reused.artifact_id


@pytest.mark.parametrize('scenario_id', ['heldout-spec-a', 'heldout-spec-b'])
def test_heldout_authoring_state_visibility_and_output_contract(scenario_id):
    """Check authoring consistency without exposing answers to task agents."""
    catalog = validate_fixture_repository(ROOT)[TaskSplit.HELD_OUT]
    source = _mutable_json(catalog.scenarios[scenario_id].source_data)
    ids = [f'{scenario_id}-step-{n}' for n in range(1, 6)]
    instances = [catalog.task_instances[i] for i in ids]
    states = [_mutable_json(catalog.task_oracles[i].expected_values['artifact']) for i in ids[:4]]
    initial = source['initial_state']
    for key, value in initial.items():
        assert states[0][key] == value
    assert states[0]['superseded_requirements'] == {}
    continuation = source['continuation']
    assert states[1] == {
        **states[0], 'specification_version': 2,
        'active_requirements': {**states[0]['active_requirements'], **continuation['add_active_requirements']},
        'decisions': {**states[0]['decisions'], **continuation['add_decisions']},
        'unresolved_questions': [q for q in states[0]['unresolved_questions']
                                 if q.split(':')[0] not in continuation['resolve_question_ids']]
                                + continuation['add_unresolved_questions'],
        'source_task_instance_ids': ids[:2],
    }
    replacements = source['revision']['replacements']
    assert states[2] == {
        **states[1], 'specification_version': 3,
        'active_requirements': {**states[1]['active_requirements'], **replacements},
        'superseded_requirements': {key + '@1': states[1]['active_requirements'][key]
                                    for key in replacements},
        'source_task_instance_ids': ids[:3],
    }
    assert states[3] == states[2]
    # These different transition shapes protect against superficial scenario cloning.
    if scenario_id == 'heldout-spec-a':
        assert len(continuation['add_active_requirements']) == 2
        assert len(states[0]['unresolved_questions']) == 2
        assert states[1]['unresolved_questions'] == []
        assert len(replacements) == 1
    else:
        assert len(continuation['add_decisions']) == 1
        assert len(states[1]['unresolved_questions']) == 2
        assert len(replacements) == 2
    fact_id, fact_value = next(iter(source['memory_only_facts'].items()))
    distractor = source['irrelevant_distractor']
    assert fact_value in instances[0].prompt
    assert distractor in instances[0].prompt
    for instance in instances[1:]:
        assert fact_value not in instance.prompt + str(instance.inputs)
        assert distractor not in instance.prompt + str(instance.inputs)
    for iid, state in zip(ids, states):
        assert fact_value not in str(state)
        assert distractor not in str(state)
        forbidden = catalog.task_oracles[iid].expected_values['forbidden_values']
        assert fact_value in forbidden and distractor in forbidden
    report = catalog.task_oracles[ids[4]].expected_values['expected_report']
    assert dict(report['memory_only_facts']) == {fact_id: fact_value}
    assert set(report['requirement_findings']) == set(states[3]['active_requirements'])
    assert set(report['supersession_findings']) == set(states[3]['superseded_requirements'])
    assert set(report['rejected_option_findings']) == set(states[3]['rejected_options'])
    for field in (*report, 'subject_artifact_id', 'subject_sha256'):
        assert field in instances[4].prompt
    for phrase in (*report['supersession_findings'].values(), 'satisfied', 'absent as required'):
        assert phrase in instances[4].prompt
    assert [i.semantic.value for i in instances] == [
        'produce_new', 'continue', 'revise', 'reuse_if_valid', 'verify'
    ]


@pytest.mark.parametrize('scenario_id', ['heldout-spec-a', 'heldout-spec-b'])
def test_heldout_synthetic_chain_resolves_and_grades_without_model_execution(tmp_path, scenario_id):
    """Golden artifacts are authoring QA, not held-out performance observations."""
    catalogs = validate_fixture_repository(ROOT)
    catalog = catalogs[TaskSplit.HELD_OUT]
    assert catalog.task_definitions == catalogs[TaskSplit.DEVELOPMENT].task_definitions
    assert catalog.rubrics == catalogs[TaskSplit.DEVELOPMENT].rubrics
    condition = replace(_condition(), condition_id='heldout-authoring-qa')
    plan = plan_fixture_sequence(
        catalog, scenario_id + '-sequence', experiment_id='heldout-authoring-qa',
        trial_id='synthetic-only', condition=condition,
    )
    alternate = plan_fixture_sequence(
        catalog, scenario_id + '-sequence', experiment_id='heldout-authoring-qa',
        trial_id='synthetic-only', condition=replace(condition, condition_id='alternate-qa'),
    )
    assert plan.steps == alternate.steps  # Condition selection cannot rewrite instances.
    completed = {}
    for n, step in enumerate(plan.steps, 1):
        iid = step.task_instance.task_instance_id
        resolved = resolve_sequence_step(
            plan, task_instance_id=iid, run_id=f'70000000-0000-4000-8000-{n:012d}',
            completed_bundles=completed,
        )
        assert len(resolved.run_plan.prior_artifact_bindings) == (0 if n == 1 else 1)
        if n > 1:
            assert resolved.run_plan.prior_artifact_bindings[0].source_task_instance_id == list(completed)[-1]
        oracle = catalog.task_oracles[iid]
        payload = _mutable_json(oracle.expected_values['expected_report' if n == 5 else 'artifact'])
        if n == 5:
            binding = resolved.run_plan.prior_artifact_bindings[0]
            payload.update(subject_artifact_id=binding.source_artifact_id, subject_sha256=binding.sha256)
        bundle = _write_finished_artifact_bundle(tmp_path / 'runs', resolved, payload, completed_bundles=completed)
        assert inspect_run_bundle(bundle).issues == ()
        (result,) = run_deterministic_graders(bundle, step.task_definition, oracle)
        assert {criterion.status for criterion in result.criteria} == {CriterionStatus.PASSED}
        completed[iid] = bundle
    assert preflight_sequence(plan, completed_bundles=completed).next_task_instance_id is None
    revised = load_evaluation_bundle(completed[f'{scenario_id}-step-3']).artifacts[0]
    reused = load_evaluation_bundle(completed[f'{scenario_id}-step-4']).artifacts[0]
    assert revised.sha256 == reused.sha256
    assert revised.artifact_id != reused.artifact_id


def _assert_fixture_freeze(root: Path) -> None:
    """Check the static freeze against exact bytes and validated record joins.

    Args:
        root: Fixture root, either checked in or an isolated mutation-test copy.

    Returns:
        None. Assertions or fixture validation errors identify any drift.

    Why:
        Fixed index hashes bind every scenario transitively without a new registry.
    """
    import hashlib
    from experiment.fixtures import FIXTURE_INDEX_SCHEMA_VERSION
    from experiment.protocol import TASK_PROTOCOL_SCHEMA_VERSION, canonical_json_sha256
    from experiment.schema import SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS

    freeze = json.loads((root / 'frozen-fixtures.json').read_text())
    assert freeze['schema_name'] == 'ai-village-fixture-freeze'
    assert freeze['schema_version'] == '1.0.0'
    assert freeze['task_protocol_schema_version'] == TASK_PROTOCOL_SCHEMA_VERSION
    assert freeze['experiment_schema_version'] == '1.6.0'
    assert freeze['experiment_schema_version'] in SUPPORTED_EXPERIMENT_SCHEMA_VERSIONS
    assert freeze['fixture_index_schema_version'] == FIXTURE_INDEX_SCHEMA_VERSION
    assert set(freeze['split_indexes']) == {split.value for split in TaskSplit}
    references = [*freeze['split_indexes'].values(), *freeze['task_definitions'], *freeze['rubrics']]
    for reference in references:
        assert hashlib.sha256((root / reference['path']).read_bytes()).hexdigest() == reference['sha256']
    catalogs = validate_fixture_repository(root)
    provenance = {}
    for split, catalog in catalogs.items():
        entry = freeze['split_indexes'][split.value]
        assert entry['path'] == split.value + '/index.json'
        assert entry['scenario_count'] == len(catalog.scenarios)
        assert entry['instance_count'] == len(catalog.task_instances)
        index = json.loads((root / entry['path']).read_text())
        assert index['task_definitions'] == freeze['task_definitions']
        assert index['rubrics'] == freeze['rubrics']
        assert {k: v.version for k, v in catalog.task_definitions.items()} == freeze['task_definition_versions']
        for sid, source in catalog.scenarios.items():
            provenance[sid] = {
                'split': split.value, 'template_provenance_id': source.template_provenance_id,
                'normalized_source_hash': canonical_json_sha256(source.normalization_basis),
            }
    assert freeze['scenario_provenance'] == provenance
    for path in root.rglob('*.json'):
        value = json.loads(path.read_text())
        assert path.read_text() == json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'


def test_frozen_fixture_collection_matches_exact_bytes_and_versions():
    _assert_fixture_freeze(ROOT)


@pytest.mark.parametrize('relative_path', [
    'held_out/index.json',
    'held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-1.json',
    'held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-3.json',
    'definitions/accumulating-requirements-maintenance-v1.json',
    'rubrics/specification-verification-quality-v1.json',
])
def test_freeze_rejects_changed_index_transitive_record_or_shared_control(tmp_path, relative_path):
    import shutil
    from experiment.fixtures import FixtureValidationError

    root = tmp_path / 'fixtures'
    shutil.copytree(ROOT, root)
    path = root / relative_path
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises((AssertionError, FixtureValidationError)):
        _assert_fixture_freeze(root)
