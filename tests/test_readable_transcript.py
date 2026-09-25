"""Readable exports preserve recorded evidence without activating its content."""

from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from main import run_session
from village.config import load_config


def make_session(tmp_path, text='First line\nSecond line\n[COMPLETE]'):
    """Run real recording with only the external Anthropic client replaced."""
    config = load_config('config.yaml')
    config.agents = {'haiku': config.agents['haiku']}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 1
    config.cost_controls.inter_turn_delay_seconds = 0
    config.cost_controls.thinking_enabled = False
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.return_value = NS(
            content=[NS(type='text', text=text)], stop_reason='end_turn',
            usage=NS(input_tokens=100, output_tokens=20))
        return run_session(config, 'Exact goal <script>bad()</script>',
                           memory_root=tmp_path / 'memory', log_root=tmp_path / 'logs')


def test_export_preserves_conversation_and_escapes_untrusted_text(tmp_path):
    # A real recorded turn includes markup that must remain text in the browser.
    from experiment.readable import export_readable_transcript
    result = make_session(tmp_path, '<img src=x onerror=bad()>\nSecond line\n[COMPLETE]')
    before = {p: p.read_bytes() for p in result.bundle_path.iterdir() if p.is_file()}
    output = export_readable_transcript(result.bundle_path, tmp_path / 'readable')
    html = output.read_text()
    assert 'Exact goal &lt;script&gt;bad()&lt;/script&gt;' in html
    assert '&lt;img src=x onerror=bad()&gt;\nSecond line\n[COMPLETE]' in html
    assert '<img src=x' not in html
    assert 'Round 1' in html and 'haiku' in html
    assert 'Completion vote: yes' in html
    assert '100' in html and '20' in html
    assert 'consensus' in html
    assert 'No prior memory items were supplied.' in html
    assert all(p.read_bytes() == raw for p, raw in before.items())


def test_run_session_saves_companion_under_explicit_log_root(tmp_path):
    # Caller-owned logs keep synthetic/programmatic sessions isolated from project logs.
    result = make_session(tmp_path)
    output = tmp_path / 'logs' / 'readable' / f'{result.bundle_path.name}.html'
    assert output.exists()
    assert 'First line\nSecond line' in output.read_text()


def test_export_io_failure_does_not_change_completed_session(tmp_path, capsys):
    # An unwritable destination is represented portably by a file where a directory belongs.
    from experiment.inspection import inspect_run_bundle
    (tmp_path / 'logs').mkdir()
    (tmp_path / 'logs' / 'readable').write_text('keep this file')
    result = make_session(tmp_path)
    assert inspect_run_bundle(result.bundle_path).termination_reason == 'consensus'
    assert (tmp_path / 'logs' / 'readable').read_text() == 'keep this file'
    assert 'Readable transcript export failed' in capsys.readouterr().out


def test_export_incomplete_prefix_and_reject_invalid_evidence(tmp_path):
    # A recorder opened but not finalized is honest incomplete evidence, not a success.
    import pytest
    from main import _build_run_manifest
    from experiment.recorder import RunBundleRecorder
    from experiment.readable import export_readable_transcript
    config = load_config('config.yaml')
    manifest = _build_run_manifest(config, 'A task before its first call')
    recorder = RunBundleRecorder(tmp_path / 'runs', manifest)
    output = export_readable_transcript(recorder.bundle_path, tmp_path / 'readable')
    previous = output.read_bytes()
    assert 'Incomplete recording' in previous.decode()
    assert 'Memory selections were not recorded' in previous.decode()
    assert 'No committed conversation turns recorded' in previous.decode()
    with (recorder.bundle_path / 'events.jsonl').open('a') as stream:
        stream.write('{broken\n')
    with pytest.raises(ValueError, match='invalid bundle'):
        export_readable_transcript(recorder.bundle_path, tmp_path / 'readable')
    assert output.read_bytes() == previous


def test_output_cannot_be_inside_source_bundle(tmp_path):
    # An export is a derived view and must never add files to the source evidence directory.
    import pytest
    from experiment.readable import export_readable_transcript
    result = make_session(tmp_path)
    with pytest.raises(ValueError, match='outside the source bundle'):
        export_readable_transcript(result.bundle_path, result.bundle_path / 'readable')
    assert not (result.bundle_path / 'readable').exists()


def test_export_records_rationales_memory_and_separate_maintenance_usage(tmp_path):
    # Actual policy maintenance and recording run against scripted external responses.
    import json
    from experiment.readable import export_readable_transcript
    config = load_config('config.yaml')
    config.agents = {'haiku': config.agents['haiku']}
    config.experiment.run_root = str(tmp_path / 'runs')
    config.cost_controls.max_turns_per_session = 2
    config.cost_controls.inter_turn_delay_seconds = 0
    root = tmp_path / 'memory'
    root.mkdir()
    (root / 'haiku.json').write_text(json.dumps({'session_count': 1, 'reflections': [
        {'session': 1, 'goal': 'Earlier task', 'summary': 'Retained <decision>',
         'my_contributions': 'Proposed something', 'open_questions': ['Still unknown']},
    ]}))
    replies = [
        '[THINKING]A recorded rationale.\n[MESSAGE]First proposal.',
        '[THINKING]A recorded rationale.\n[MESSAGE]First proposal.\n[COMPLETE]',
        'SUMMARY: New saved summary\nMY_CONTRIBUTIONS: Revised proposal\nOPEN_QUESTIONS: Still unknown',
        '- Use the revised proposal.',
        '- Use the revised proposal.',
    ]
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.side_effect = [NS(
            content=[NS(type='text', text=text)], stop_reason='end_turn',
            usage=NS(input_tokens=100, output_tokens=20)) for text in replies]
        result = run_session(config, 'Current task', memory_root=root, log_root=tmp_path / 'logs')
    output = export_readable_transcript(result.bundle_path, tmp_path / 'readable')
    html = output.read_text()
    assert 'A recorded rationale.' in html
    assert 'Model-written rationale (not verified hidden reasoning)' in html
    assert 'Retained &lt;decision&gt;' in html and 'Still unknown' in html
    assert 'New saved summary' in html and 'Memory saved afterward' in html
    assert 'Memory carried in' in html
    assert html.count('Retained &lt;decision&gt;') == 1
    for label in ('records_written', 'Exact operation record', 'Complete event stream',
                  'Source hashes', 'Memory supplied to this request', 'Recorded conditions'):
        assert label not in html
    assert '<td>conversation</td><td>2</td><td>200</td><td>40</td>' in html
    assert '<td>personal_summary</td><td>1</td><td>100</td><td>20</td>' in html


def test_cli_exports_existing_bundle(tmp_path):
    # Exercise the operator entry point in a fresh process without provider credentials.
    import subprocess
    import sys
    result = make_session(tmp_path)
    command = subprocess.run([
        sys.executable, 'scripts/export_readable_transcript.py', str(result.bundle_path),
        '--output-dir', str(tmp_path / 'export'),
    ], capture_output=True, text=True)
    assert command.returncode == 0, command.stderr
    assert (tmp_path / 'export' / f'{result.bundle_path.name}.html').exists()


def test_interrupted_invalid_record_preserves_exception_and_warns(tmp_path, capsys):
    # The existing recorder leaves an open operation on cancellation. Do not repair it.
    import pytest
    config = load_config('config.yaml')
    config.agents = {'haiku': config.agents['haiku']}
    config.experiment.memory_policy_name = 'no-persistence'
    config.experiment.run_root = str(tmp_path / 'runs')
    with patch('village.agent.anthropic.Anthropic') as client:
        client.return_value.messages.create.side_effect = KeyboardInterrupt
        with pytest.raises(KeyboardInterrupt):
            run_session(config, 'Interrupt this request', memory_root=tmp_path / 'memory',
                        log_root=tmp_path / 'logs')
    assert not list((tmp_path / 'logs' / 'readable').glob('*.html'))
    assert 'Readable transcript export failed' in capsys.readouterr().out
    bundle, = (tmp_path / 'runs').iterdir()
    assert (bundle / 'events.jsonl').exists()
