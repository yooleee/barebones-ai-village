"""Bounded ordinary-session study execution with mandatory review between blocks.

Plans and stage evidence are local files. No task grading or model feedback is performed.
A consumed plan cannot resume, even after a crash with an uncertain provider outcome.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from html import escape
import json
import math
from pathlib import Path
import tempfile

from experiment.inspection import inspect_run_bundle
from experiment.recorder import content_sha256
from village.config import load_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = 'docs/phases/phase5/PHASE5C_REPEATABILITY_PROTOCOL.md'
PROMPTS = 'docs/phases/phase5/repeatability'
BLOCKS = {
    'A-R2': ['A1', 'A2', 'A3'], 'A-R3': ['A1', 'A2', 'A3'],
    'B-R1': ['B1', 'B2', 'B3'], 'B-R2': ['B1', 'B2', 'B3'],
    'B-R3': ['B1', 'B2', 'B3'],
    **{f'AB-R{i}': ['A1', 'A2', 'A3', 'B1', 'B2', 'B3'] for i in range(1, 4)},
}
# Keep the original ordering addressable so historical plans retain their meaning.
STUDY_ORDERS = {
    'repeatability-v1': tuple(BLOCKS),
    'cross-task-v2': tuple(block for i in range(1, 4) for block in (f'AB-R{i}', f'BA-R{i}')),
}
BLOCKS.update({f'BA-R{i}': ['B1', 'B2', 'B3', 'A1', 'A2', 'A3'] for i in range(1, 4)})
TRANSITION_INPUTS = {PROTOCOL, 'experiment/study_runner.py', 'scripts/run_phase5c_study.py'}


def _hash(data: bytes) -> str:
    """Return the SHA-256 identity of exact bytes."""
    return hashlib.sha256(data).hexdigest()


def _json(data: object) -> bytes:
    """Encode stable, readable JSON for local approval and evidence files."""
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + '\n').encode()


def _atomic(path: Path, data: bytes) -> None:
    """Replace a derived file atomically, cleaning temporary files on failure.

    Args:
        path: Existing parent directory's destination file.
        data: Exact bytes to persist.
    Returns:
        None.
    Why:
        Readers must see either the old ledger or the complete new ledger.
    """
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _inputs(root: Path) -> dict[str, bytes]:
    """Read an explicit input allowlist, including untracked runtime source.

    Args:
        root: Repository root, never a credential directory.
    Returns:
        Relative names and exact source, config, prompt, and criteria bytes.
    Why:
        Git HEAD omits uncommitted changes. Credentials must not enter snapshots.
    """
    names = {'main.py', 'config.yaml', 'requirements.txt', PROTOCOL,
             'docs/phases/phase5/PHASE5C_TASK_COVERAGE_SCOPE.md',
             'scripts/run_phase5c_study.py'}
    names.update(f'{PROMPTS}/{stage}.txt' for stage in ['A1', 'A2', 'A3', 'B1', 'B2', 'B3'])
    for directory in ('village', 'experiment'):
        names.update(str(p.relative_to(root)) for p in (root / directory).rglob('*.py'))
    result = {}
    for name in sorted(names):
        path = root / name
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError(f'Input is missing or uses a symlink: {name}')
        result[name] = path.read_bytes()
    return result


def _tree(path: Path) -> dict[str, str]:
    """Hash a tree without following symlinks.

    Args:
        path: Evidence or memory root, possibly absent for a fresh block.
    Returns:
        Relative file paths mapped to exact-byte hashes, empty when absent.
    Why:
        Preserve change detection without loading or modifying memory policies."""
    result = {}
    if path.exists():
        for item in sorted(path.rglob('*')):
            if item.is_symlink():
                raise ValueError('Evidence directories must not contain symlinks.')
            if item.is_file():
                result[str(item.relative_to(path))] = _hash(item.read_bytes())
    return result


def _location(root: Path, study: Path) -> None:
    """Reject output aliases and overlap with source or protected evidence trees.

    Args:
        root: Canonical repository root.
        study: Proposed absolute study output directory.
    Returns:
        None, or raises ValueError before creating files.
    Why:
        Isolated execution must not overwrite ordinary project state."""
    if study.absolute() != study.resolve():
        raise ValueError('Study path must not use symlink aliases.')
    if study.is_relative_to(root) and not study.is_relative_to(root / 'logs/studies'):
        raise ValueError('In-project study output must be under logs/studies.')
    if any((parent / 'plan.json').exists() for parent in study.parents if parent != root):
        raise ValueError('Study output must not be nested in another block.')
    for protected in [root / n for n in ('data', 'village', 'experiment', 'scripts', 'docs', 'tests')]:
        if study == root or root.is_relative_to(study) or study.is_relative_to(protected) or protected.is_relative_to(study):
            raise ValueError('Study output overlaps protected project paths.')


def _conditions(root: Path) -> None:
    """Check the fixed study conditions before provider construction.

    Args:
        root: Repository holding the current configuration.
    Returns:
        None, or raises ValueError on a condition mismatch.
    Why:
        A reviewed plan must still honor the agreed study design."""
    config = load_config(root / 'config.yaml')
    cc = config.cost_controls
    if ([a.model for a in config.agents.values() if a.enabled] != ['claude-haiku-4-5-20251001', 'gpt-5.6-luna', 'gemini-3.6-flash']
        or [a.name for a in config.agents.values() if a.enabled] != ['haiku', 'luna', 'gemini_36_flash']
        or cc.user_input_enabled or cc.web_search_enabled or cc.max_turns_per_session != 10
        or cc.per_agent_token_cap != 40000 or cc.memory_history_window != 3
        or cc.memory_token_budgets != {'personal_summary': 16000, 'decision_extraction': 8000, 'consensus_merge': 8000}
        or config.experiment.memory_policy_name != 'phase2a-structured'
        or config.experiment.memory_policy_version != '1.0'
        or config.experiment.task_semantic != 'produce_new' or config.experiment.prior_references):
        raise ValueError('Configuration differs from the fixed study conditions.')


def _previous(study: Path, block: str, study_version: str = 'repeatability-v1',
              baseline_block: str | Path | None = None) -> dict | None:
    """Require explicit human review of the preceding completed block.

    Args:
        study: Directory containing this study's ordered blocks.
        block: Declared block being prepared or executed.
        study_version: Frozen collection order, separate from plan schema version.
        baseline_block: Reviewed B-R3 anchor, required only for the first v2 block.
    Returns:
        The preceding reviewed ledger identity, or None for the first block.
    Why:
        Completion cannot substitute for a human decision to continue."""
    if study_version not in STUDY_ORDERS or block not in STUDY_ORDERS[study_version]:
        raise ValueError('Block is not part of the declared study version.')
    order = STUDY_ORDERS[study_version]
    index = order.index(block)
    transition = study_version == 'cross-task-v2' and index == 0
    if transition:
        if baseline_block is None:
            raise ValueError('The new study version requires a reviewed B-R3 baseline.')
        previous = Path(baseline_block).absolute()
        if (previous != previous.resolve() or previous.name != 'B-R3'
                or study.is_relative_to(previous.parent) or previous.parent.is_relative_to(study)):
            raise ValueError('Baseline must be B-R3 in a separate non-symlink study root.')
    elif baseline_block is not None:
        raise ValueError('Only the first cross-task block accepts a baseline anchor.')
    elif index == 0:
        return None
    else:
        previous = study / order[index - 1]
    ledger = (previous / 'ledger.json').read_bytes()
    review = json.loads((previous / 'human-review.json').read_bytes())
    if (json.loads(ledger)['status'] != 'awaiting_human_review'
            or review != {'ledger_sha256': _hash(ledger), 'decision': 'continue'}):
        raise ValueError('The previous block requires human review before continuing.')
    prior_raw = (previous / 'plan.json').read_bytes()
    prior = json.loads(prior_raw)
    expected_version = 'repeatability-v1' if transition else study_version
    if prior.get('study_version', 'repeatability-v1') != expected_version:
        raise ValueError('Predecessor belongs to a different study version.')
    identity = {'block': previous.name, 'ledger_sha256': _hash(ledger)}
    if transition:
        stages = json.loads(ledger).get('stages', [])
        if (prior['block'] != 'B-R3' or prior['stages'] != ['B1', 'B2', 'B3']
                or [s['stage'] for s in stages] != ['B1', 'B2', 'B3']
                or any(s['status'] != 'completed' for s in stages)):
            raise ValueError('Baseline must contain all three completed B stages.')
        identity.update(directory=str(previous), plan_sha256=_hash(prior_raw))
    return identity


def _source_transition(previous: dict, inputs: dict[str, str]) -> dict:
    """Bind the new collection version to intact baseline inputs and declared changes.

    Args:
        previous: Reviewed baseline identity with its directory and plan hash.
        inputs: Current frozen-input hashes.
    Returns:
        Changed filenames with before/after hashes, for review in the new plan.
    Why:
        Only scheduling code and this protocol may change at this boundary. Prompts,
        model settings, memory, parsing and session behavior must remain identical.
    """
    baseline = Path(previous['directory'])
    prior = json.loads((baseline / 'plan.json').read_bytes())['inputs']
    if set(prior) != set(inputs):
        raise ValueError('Baseline input inventory differs from the current study.')
    for name, digest in prior.items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Baseline input path is not repository-relative.')
        source = baseline / 'inputs' / relative
        if source.absolute() != source.resolve() or _hash(source.read_bytes()) != digest:
            raise ValueError('Baseline frozen inputs changed.')
    changes = {name: {'before': prior[name], 'after': inputs[name]}
               for name in inputs if prior[name] != inputs[name]}
    if not changes.keys() <= TRANSITION_INPUTS:
        raise ValueError('Transition changes task or runtime conditions beyond the reviewed scope.')
    return changes


def prepare(study: str | Path, block: str, cost_threshold: float | None = None, *,
            root: Path = PROJECT_ROOT, study_version: str = 'repeatability-v1',
            baseline_block: str | Path | None = None) -> Path:
    """Prepare one provider-free plan and reserve its fresh block directory.

    Args:
        study: Study output root, separate from active memory and historical bundles.
        block: One declared block, in study order.
        cost_threshold: Optional estimated USD threshold checked between sessions. Defaults
            to the approved $2 for three stages or $4 for six. Not a hard cap.
        root: Repository containing the frozen inputs.
        study_version: Original collection or the alternating cross-task collection.
        baseline_block: Reviewed B-R3 directory for the first cross-task plan only.
    Returns:
        Path to the reviewable plan. Its exact bytes determine execution approval.
    Why:
        Preparation must be safe to inspect and must not construct providers.
    """
    study = Path(study).absolute()
    root = root.resolve()
    _location(root, study)
    if block not in BLOCKS:
        raise ValueError('A declared study block is required.')
    if cost_threshold is None:
        cost_threshold = 2.0 if len(BLOCKS[block]) == 3 else 4.0
    if type(cost_threshold) not in (int, float) or not math.isfinite(cost_threshold) or cost_threshold <= 0:
        raise ValueError('A declared block and positive finite cost threshold are required.')
    _conditions(root)
    previous = _previous(study, block, study_version, baseline_block)
    inputs = _inputs(root)
    hashes = {n: _hash(v) for n, v in inputs.items()}
    transition = None
    if previous is not None and 'directory' in previous:
        transition = _source_transition(previous, hashes)
    elif previous is not None:
        prior = json.loads((study / previous['block'] / 'plan.json').read_bytes())
        if prior['inputs'] != hashes:
            raise ValueError('Study conditions changed between blocks. Review a new study version.')
    directory = study / block
    directory.mkdir(parents=True, exist_ok=False)
    for name, data in inputs.items():
        target = directory / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    plan = {'version': 1, 'block': block, 'stages': BLOCKS[block], 'directory': str(directory),
            'repository': str(root), 'estimated_cost_stop_usd': cost_threshold,
            'inputs': {n: _hash(v) for n, v in inputs.items()}, 'previous_review': previous,
            'requires_human_review': True, 'max_sessions': len(BLOCKS[block])}
    if study_version != 'repeatability-v1':
        plan.update(version=2, study_version=study_version,
                    baseline_block=previous['directory'] if transition is not None else None,
                    source_transition=transition)
    (directory / 'plan.json').write_bytes(_json(plan))
    digest = _hash((directory / 'plan.json').read_bytes())
    config = load_config(root / 'config.yaml')
    roster = ', '.join(f'{a.name}: {a.model}' for a in config.agents.values() if a.enabled)
    prompt_links = '\n'.join(f'- [{stage}](inputs/{PROMPTS}/{stage}.txt)' for stage in BLOCKS[block])
    transition_text = ''
    if transition is not None:
        changed = ', '.join(sorted(transition)) or 'None'
        transition_text = (f'Baseline: {previous["directory"]}\n\nChanged frozen inputs: {changed}. '
                           'Exact before/after hashes are in plan.json. Historical memory is not imported.\n\n')
    (directory / 'plan.md').write_text(
        f'# Study block {block}\n\nStages: {", ".join(BLOCKS[block])}\n\n'
        f'Study version: {study_version}. Collection order: {", ".join(STUDY_ORDERS[study_version])}.\n\n'
        f'{transition_text}'
        f'Approval SHA-256: `{digest}`\n\nParticipants in order: {roster}\n\n'
        'Limits: 10 rounds per session, 40,000 conversation tokens per participant. '
        'Separate maintenance gates: 16,000 summary, 8,000 extraction per participant, '
        '8,000 shared merge per session. Memory: phase2a-structured 1.0, window 3.\n\n'
        f'Exact prompts:\n{prompt_links}\n\nEstimated-cost stop threshold: ${cost_threshold}. '
        'Checked between sessions only. An ongoing session can exceed it.\n\n'
        'Fresh isolated memory, preserved between stages. Human review is mandatory afterward.\n\n'
        'Exact configuration, prompts, criteria, and runtime source are under `inputs/`.\n\n'
        'Create `STOP` here to prevent the next stage. Ctrl+C interrupts execution. '
        'No automatic retries or resumption.\n', encoding='utf-8')
    return directory / 'plan.json'


def _save(directory: Path, ledger: dict) -> None:
    """Write the authoritative ledger and its readable index.

    Args:
        directory: Reserved block output directory.
        ledger: Current stage states and operational facts.
    Returns:
        None. The ledger is written first so a failed index cannot erase progress.
    Why:
        Human review needs direct transcript links without automatic task grading."""
    _atomic(directory / 'ledger.json', _json(ledger))
    rows = []
    for stage in ledger['stages']:
        links = []
        if stage.get('companion'):
            links.append(f'<a href="{escape(stage["companion"], quote=True)}">Transcript</a>')
        if stage.get('snapshot'):
            location = stage['snapshot']['path'] + '/snapshot.json'
            links.append(f'<a href="{escape(location, quote=True)}">Memory snapshot</a>')
        values = [stage['stage'], stage['status'], stage.get('termination', 'Not recorded'),
                  stage.get('estimated_cost_usd', 'Unknown'), stage.get('run_id', 'Not started')]
        rows.append('<tr>' + ''.join(f'<td>{escape(str(v))}</td>' for v in values)
                    + f'<td>{" · ".join(links)}</td></tr>')
    html = ('<!doctype html><meta charset="utf-8"><title>Study block review</title>'
            '<style>body{font-family:system-ui;max-width:1200px;margin:40px auto;padding:20px}'
            'td,th{padding:12px;text-align:left;border-bottom:1px solid #ddd}table{width:100%}</style>'
            '<h1>Study block review</h1><p>Human review is required before another block.</p>'
            f'<p>Status: {escape(ledger["status"])}</p>'
            f'<p>Stop reason: {escape(ledger.get("stop_reason", "None"))}</p>'
            f'<p>Verified completed-stage estimated cost: ${ledger["estimated_cost_usd"]:.6f}. '
            f'All attempted-stage usage verified: {ledger["usage_complete"]}.</p>'
            '<table><tr><th>Stage</th><th>Status</th><th>Termination</th><th>Estimated USD</th>'
            f'<th>Run ID</th><th>Review</th></tr>{"".join(rows)}</table>'
            '<p>Completion and termination are not task-quality grades.</p>')
    _atomic(directory / 'index.html', html.encode())


def _snapshot(directory: Path, stage: str, memory: Path) -> dict:
    """Preserve exact post-stage memory bytes and hashes.

    Args:
        directory: Block output directory.
        stage: Stage identity used for a never-overwritten snapshot directory.
        memory: Active memory directory for this block only.
    Returns:
        Snapshot location and hashes, including empty state on failed startup.
    Why:
        Preservation runs even on failures. Successful-stage validation separately
        requires the expected persisted memories."""
    hashes = _tree(memory)
    target = directory / 'snapshots' / stage
    target.mkdir(parents=True, exist_ok=False)
    for name, digest in hashes.items():
        data = (memory / name).read_bytes()
        if _hash(data) != digest:
            raise ValueError('Memory changed during snapshot.')
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    (target / 'snapshot.json').write_bytes(_json(hashes))
    return {'path': str(target.relative_to(directory)), 'hashes': hashes}


def _check_stage(bundle: Path, prompt: str, roster: list[str], memory: Path) -> tuple[str, float]:
    """Verify integrity and maintenance independently of task quality.

    Args:
        bundle: Newly completed session's canonical evidence directory.
        prompt: Exact intended prompt.
        roster: Expected personal memory owners.
        memory: Actual block memory to reconcile with recorded writes.
    Returns:
        Termination and recorded estimated cost, or raises on unsafe progression.
    Why:
        Valid logs alone do not prove that memory remains available to the next stage."""
    report = inspect_run_bundle(bundle)
    manifest = json.loads((bundle / 'manifest.json').read_bytes())
    events = [json.loads(line) for line in (bundle / 'events.jsonl').read_text().splitlines() if line.strip()]
    if report.status.value != 'valid' or manifest['task']['prompt'] != prompt:
        raise ValueError('Stage recording or prompt integrity check failed.')
    termination = manifest['lifecycle']['termination_reason']
    if termination not in ('consensus', 'turn_limit', 'budget_exhausted'):
        raise ValueError('Unexpected stage termination.')
    persisted = set()
    memory_states = {}
    for event in events:
        p = event['payload']
        if event['event_type'] == 'model_operation_finished' and p.get('provider') == 'google':
            metadata = p.get('finish_metadata', {})
            if (metadata.get('usage_metadata_present') is not True
                    or any(type(metadata.get(key)) is not int or metadata[key] < 0
                           for key in ('reported_prompt_tokens', 'reported_candidate_tokens'))):
                raise ValueError('Provider usage is unrecorded or unknown.')
        if event['event_type'] == 'model_operation_failed':
            raise ValueError('Recorded provider failure requires review.')
        if event['event_type'] == 'shutdown_stage' and p.get('status') != 'completed':
            raise ValueError('Required shutdown stage did not complete.')
        if event['event_type'] == 'memory_operation' and p.get('operation_type') == 'write':
            if p.get('status') == 'completed' and p.get('persistence') == 'persisted':
                persisted.add((p['scope'], event.get('actor_id')))
                filename = 'shared.json' if p['scope'] == 'shared' else f'{event["actor_id"]}.json'
                memory_states[filename] = p.get('state_hash_after')
            elif p.get('phase') != 'started':
                raise ValueError('Memory write did not persist successfully.')
    if not {('personal', actor) for actor in roster}.union({('shared', None)}).issubset(persisted):
        raise ValueError('Required memory persistence evidence is missing.')
    for filename, expected in memory_states.items():
        path = memory / filename
        if path.is_symlink() or not path.is_file() or content_sha256(json.loads(path.read_bytes())) != expected:
            raise ValueError('Persisted memory differs from recorded write state.')
    final = next(e['payload'] for e in reversed(events) if e['event_type'] == 'run_finished')
    cost = final.get('estimated_cost_usd')
    if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
        raise ValueError('Recorded cost is unknown.')
    return termination, cost


def execute(plan_path: str | Path, confirmed_sha256: str, *, agent_builder=None) -> dict:
    """Execute a reviewed block once, preserving failures and stopping for human review.

    Args:
        plan_path: Prepared plan with immutable input snapshots.
        confirmed_sha256: Explicit operator approval of exact plan bytes.
        agent_builder: Optional external-provider substitute for offline verification.
    Returns:
        Durable ledger ending at human review or stopped. Crashes retain launch intent.
    Why:
        A single-use marker prevents accidental duplicate paid attempts and concurrent use.
    """
    from main import run_session
    path = Path(plan_path).absolute()
    raw = path.read_bytes()
    if _hash(raw) != confirmed_sha256:
        raise ValueError('Plan hash does not match approval.')
    plan = json.loads(raw)
    directory = path.parent
    root = Path(plan['repository'])
    if root.resolve() != PROJECT_ROOT.resolve():
        raise ValueError('Execute using the runtime repository named in the plan.')
    _location(root, directory.parent)
    if directory.absolute() != directory.resolve() or path.is_symlink() or directory.name != plan['block']:
        raise ValueError('Block path must be its original non-symlink location.')
    if (str(directory) != plan['directory'] or plan['stages'] != BLOCKS[plan['block']]
            or plan['requires_human_review'] is not True or plan['max_sessions'] != len(plan['stages'])):
        raise ValueError('Plan structure or location differs from declared study.')
    def verify():
        """Check frozen source, snapshot bytes, config, and predecessor review before calls."""
        if directory.resolve() != directory.absolute() or any((directory / n).is_symlink() for n in ('inputs', 'memory', 'runs', 'logs', 'snapshots')):
            raise ValueError('Execution paths must not become symlinks.')
        current = {n: _hash(v) for n, v in _inputs(root).items()}
        if current != plan['inputs'] or any(_hash((directory / 'inputs' / n).read_bytes()) != h for n, h in current.items()):
            raise ValueError('Frozen inputs changed. Prepare and approve a new plan.')
        _conditions(root)
        previous = _previous(directory.parent, plan['block'],
                             plan.get('study_version', 'repeatability-v1'), plan.get('baseline_block'))
        if previous != plan['previous_review']:
            raise ValueError('Preceding review changed.')
        if previous is not None and 'directory' in previous:
            if _source_transition(previous, current) != plan.get('source_transition'):
                raise ValueError('Source transition differs from the approved plan.')
    verify()
    threshold = plan['estimated_cost_stop_usd']
    if type(threshold) not in (int, float) or not math.isfinite(threshold) or threshold <= 0:
        raise ValueError('Invalid cost threshold.')
    for name in ('memory', 'runs', 'logs', 'snapshots', 'ledger.json', 'index.html'):
        if (directory / name).exists() or (directory / name).is_symlink():
            raise ValueError('Execution roots must be fresh.')
    # Exclusive creation is both the cross-process lock and permanent single-use marker.
    with (directory / 'consumed.json').open('x') as stream:
        json.dump({'approved_sha256': confirmed_sha256}, stream)
    memory = directory / 'memory'
    memory.mkdir()
    protected = {root / n: _tree(root / n) for n in ('data/memory', 'data/runs')}
    ledger = {'started_at': datetime.now(timezone.utc).isoformat(), 'usage_complete': True, 'block': plan['block'], 'status': 'running', 'estimated_cost_usd': 0.0,
              'stages': [{'stage': s, 'status': 'pending'} for s in plan['stages']]}
    _save(directory, ledger)
    try:
        for row in ledger['stages']:
            verify()
            if any(_tree(p) != baseline for p, baseline in protected.items()):
                raise ValueError('Protected project evidence changed.')
            if (directory / 'STOP').exists() or ledger['estimated_cost_usd'] >= threshold:
                raise ValueError('Operator STOP or estimated-cost threshold reached.')
            completed = [s for s in ledger['stages'] if s['status'] == 'completed']
            if completed and _tree(memory) != completed[-1]['snapshot']['hashes']:
                raise ValueError('Memory changed between stages.')
            stage = row['stage']
            run_root = directory / 'runs' / stage
            log_root = directory / 'logs' / stage
            prompt = (directory / 'inputs' / PROMPTS / f'{stage}.txt').read_bytes().decode('utf-8')
            config = load_config(directory / 'inputs/config.yaml')
            config.experiment.run_root = str(run_root)
            row.update(status='started', started_at=datetime.now(timezone.utc).isoformat(), prompt_sha256=_hash(prompt.encode()))
            _save(directory, ledger)
            try:
                result = run_session(config, prompt, memory_root=memory, log_root=log_root,
                                     agent_builder=agent_builder)
            finally:
                bundles = list(run_root.glob('*/manifest.json'))
                if len(bundles) == 1:
                    row['run_id'] = bundles[0].parent.name
                    row['bundle'] = str(bundles[0].parent.relative_to(directory))
                    row['integrity'] = inspect_run_bundle(bundles[0].parent).status.value
                    recorded = json.loads(bundles[0].read_bytes())
                    row['termination'] = recorded['lifecycle'].get('termination_reason')
                row['snapshot'] = _snapshot(directory, stage, memory)
                _save(directory, ledger)
            termination, cost = _check_stage(result.bundle_path, prompt, list(config.agents), memory)
            if _tree(memory) != row['snapshot']['hashes']:
                raise ValueError('Memory changed after its stage snapshot.')
            companion = log_root / 'readable' / f'{result.bundle_path.name}.html'
            if not companion.is_file():
                raise ValueError('Readable companion is missing.')
            row.update(status='completed', termination=termination, estimated_cost_usd=cost,
                       companion=str(companion.relative_to(directory)), finished_at=datetime.now(timezone.utc).isoformat())
            ledger['estimated_cost_usd'] += cost
            _save(directory, ledger)
        verify()
        if any(_tree(p) != baseline for p, baseline in protected.items()):
            raise ValueError('Protected project evidence changed.')
        ledger['status'] = 'awaiting_human_review'
    except (Exception, KeyboardInterrupt) as exc:
        ledger.update(status='stopped', stop_reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
        for row in ledger['stages']:
            if row['status'] == 'started':
                row['status'] = 'uncertain'
                ledger['usage_complete'] = False
                row['estimated_cost_usd'] = None
    ledger['finished_at'] = datetime.now(timezone.utc).isoformat()
    _save(directory, ledger)
    return ledger


def record_review(directory: str | Path, confirmed_sha256: str) -> None:
    """Record an explicit human decision permitting preparation of the next block.

    Args:
        directory: Completed block reviewed by the operator.
        confirmed_sha256: SHA-256 of the exact ledger the human reviewed.
    Returns:
        None. Writes a single immutable local review record.
    Why:
        Finishing a block does not itself authorize proceeding to another block.
    """
    directory = Path(directory)
    raw = (directory / 'ledger.json').read_bytes()
    if _hash(raw) != confirmed_sha256 or json.loads(raw)['status'] != 'awaiting_human_review':
        raise ValueError('Review requires the exact completed ledger.')
    with (directory / 'human-review.json').open('xb') as stream:
        stream.write(_json({'ledger_sha256': confirmed_sha256, 'decision': 'continue'}))
