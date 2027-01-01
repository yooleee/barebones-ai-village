"""Render local run bundles as inert, self-contained human-readable companions.

Bundles remain authoritative. Rendering uses recorded events, never reconstructs votes
or memory from current runtime state, and never modifies the source bundle.
"""

from __future__ import annotations

import argparse
from html import escape
import json
from pathlib import Path
import tempfile

from experiment.inspection import InspectionStatus, inspect_run_bundle


_STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #243046;
 background: #f2f4f7; line-height: 1.6; }
body { max-width: 1050px; margin: auto; padding: 32px 22px 80px; }
h1 { font-size: 2.1rem; margin-bottom: .2em; } h2 { margin-top: 2em; }
h3 { margin: 0; } a { color: #275da1; } nav a { margin-right: 20px; }
.panel, article { background: white; padding: 20px 24px; margin: 18px 0;
 border: 1px solid #dce2ea; border-radius: 12px; }
article { border-left: 5px solid #487fa8; }
article.user { border-left-color: #8c93a1; background: #f9fafc; }
.meta { color: #596579; font-size: .88rem; overflow-wrap: anywhere; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; margin: .7em 0; }
.message { font-size: 1rem; } details { margin-top: 14px; }
summary { cursor: pointer; color: #375a7a; font-weight: 600; }
details pre { background: #f4f6f9; padding: 14px; border-radius: 6px; }
.warning { border-left: 5px solid #b57914; background: #fff6dd; padding: 16px; }
table { width: 100%; border-collapse: collapse; } th, td { text-align: left;
 padding: 9px; border-bottom: 1px solid #dce2ea; overflow-wrap: anywhere; }
.scroll { overflow-x: auto; } .badge { font-size: .8rem; padding: 3px 9px;
 background: #edf1f6; border-radius: 12px; }
@media(max-width: 600px) { body { padding: 15px 10px; } article,.panel { padding: 15px; } }
@media print { body { max-width: none; background: white; } nav { display: none; }
 article { break-inside: avoid; } }
"""


def _text(value: object) -> str:
    """Escape a recorded value for HTML text, retaining unknown as distinct from empty."""
    return escape('Not recorded' if value is None else str(value), quote=True)


def _details(label: str, value: object) -> str:
    """Wrap exact text or structured evidence in a closed disclosure for readable flow."""
    content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
    return f'<details><summary>{_text(label)}</summary><pre>{_text(content)}</pre></details>'


def _memory_records(records: list[dict]) -> str:
    """Render memory content without storage metadata.

    Args:
        records: Recorded selections or successfully persisted items.

    Returns:
        Escaped HTML retaining memory content and ownership.

    Why:
        Readers need the remembered decisions, not hashes or storage operations.
    """
    parts = []
    labels = {'summary': 'Summary', 'my_contributions': 'Personal contributions',
              'open_questions': 'Open questions', 'items': 'Shared decisions'}
    for record in records:
        scope = record.get('scope')
        title = 'Shared memory' if scope == 'shared' else f'Personal memory: {record.get("owner_id") or "owner not recorded"}'
        content = record.get('content', {})
        parts.append(f'<article><h4>{_text(title)}</h4>')
        if isinstance(content, dict):
            if content.get('session') is not None:
                parts.append(f'<p class="meta">Session {_text(content["session"])}</p>')
            for key, value in content.items():
                if key == 'session':
                    continue
                if key == 'goal':
                    parts.append(_details('Associated task', value))
                    continue
                readable = '\n'.join(str(v) for v in value) if isinstance(value, list) else value
                if value == []:
                    readable = '(empty list)'
                parts.append(f'<strong>{_text(labels.get(key, key.replace("_", " ").capitalize()))}</strong>'
                             f'<pre>{_text(readable)}</pre>')
        else:
            parts.append(f'<pre>{_text(content)}</pre>')
        parts.append('</article>')
    return ''.join(parts)


def _memory_sections(manifest: dict, events: list[dict]) -> str:
    """Show distinct conversation memories and successful saves from recorded events.

    Args:
        manifest: Roster used to attribute selections to participants.
        events: Durable events in their recorded order.

    Returns:
        Two readable sections, with absent evidence distinguished from empty selections.

    Why:
        Loading a file does not establish that its contents reached a model. Request
        records identify supplied memory, while completed writes establish saved memory.
    """
    parts = ['<section id="memory"><h2>Memory carried in</h2>',
             '<p>Each distinct item supplied to a participant is shown once. '
             'Later additions are labeled by conversation request. These are recorded '
             'memories, not a verification that their claims are correct.</p>']
    for agent in manifest['execution']['agents']:
        actor = agent['agent_id']
        requests = [e for e in events if e['event_type'] == 'model_operation_started'
                    and e.get('actor_id') == actor and e['payload'].get('purpose') == 'conversation']
        parts.append(f'<details><summary>{_text(actor)}</summary>')
        seen = set()
        unknown = False
        for number, event in enumerate(requests, 1):
            refs = event['payload'].get('memory_item_references')
            if refs is None:
                unknown = True
                continue
            fresh = []
            for record in refs:
                # Include identity and content so revisions and different source sessions survive.
                key = json.dumps(record, sort_keys=True, ensure_ascii=False)
                if key not in seen:
                    seen.add(key)
                    fresh.append(record)
            if fresh:
                if number > 1:
                    parts.append(f'<p>First supplied at conversation request {number}:</p>')
                parts.append(_memory_records(fresh))
        if not requests or unknown:
            parts.append('<p>Memory selections were not recorded for some or all conversation requests.</p>')
        elif not seen:
            parts.append('<p>No prior memory items were supplied.</p>')
        parts.append('</details>')
    parts.append('</section><section id="saved-memory"><h2>Memory saved afterward</h2>')
    writes = [e for e in events if e['event_type'] == 'memory_operation'
              and e['payload'].get('operation_type') == 'write']
    saved_records = []
    seen = set()
    for event in writes:
        payload = event['payload']
        if payload.get('status') != 'completed':
            continue
        for record in payload.get('records_written', []):
            key = json.dumps(record, sort_keys=True, ensure_ascii=False)
            if key not in seen:
                seen.add(key)
                saved_records.append(record)
    if saved_records:
        parts.append(_memory_records(saved_records))
    else:
        parts.append('<p>No successfully saved memory content is recorded.</p>')
    parts.append('</section>')
    return ''.join(parts)


def _render(manifest: dict, events: list[dict], inspection: dict, source: str) -> str:
    """Build a static review page from already inspected manifest and event snapshots.

    Args:
        manifest: Recorded run metadata and lifecycle.
        events: Events in durable recording order.
        inspection: Integrity report for the same source bytes.
        source: Location of the authoritative bundle for detailed inspection.

    Returns:
        Standalone HTML with no scripts or external resource dependencies.

    Why:
        Rendering recorded facts avoids silently reclassifying historical behavior.
    """
    lifecycle = manifest['lifecycle']
    starts = {e['operation_id']: e for e in events if e['event_type'] == 'model_operation_started'}
    finishes = {e['operation_id']: e for e in events if e['event_type'] == 'model_operation_finished'}
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
             'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             f'<title>AI Village · {_text(manifest["run_id"])}</title>',
             f'<style>{_STYLE}</style></head><body>',
             '<header><p class="meta">AI VILLAGE / READABLE SESSION</p><h1>Session transcript</h1>',
             f'<p class="meta">Run {_text(manifest["run_id"])} · '
             f'{_text(lifecycle.get("started_at") or manifest.get("created_at"))}</p>',
             f'<p><span class="badge">Integrity: {_text(inspection["status"])}</span> '
             f'<span class="badge">Termination: {_text(lifecycle.get("termination_reason"))}</span></p>',
             '<p>Recorded conversation, not an evaluation of task success. '
             'Memory and rationales are available below.</p></header>',
             '<nav><a href="#conversation">Conversation</a><a href="#memory">Memory</a>'
             '<a href="#saved-memory">Saved memory</a><a href="#summary">Summary</a></nav>']
    if inspection['status'] != 'valid':
        parts.append('<p class="warning">Incomplete recording. This page shows only the '
                     'durable evidence available at export. It does not establish a final outcome.</p>')
    if inspection['issues']:
        parts.extend(f'<p class="warning">{_text(issue.get("message"))}</p>'
                     for issue in inspection['issues'])
    roster = ', '.join(f'{a["agent_id"]} ({a["model_id"]})' for a in manifest['execution']['agents'])
    parts.extend(['<section class="panel"><h2>Task</h2>',
                  f'<pre>{_text(manifest["task"]["prompt"])}</pre>',
                  f'<p class="meta">Participants: {_text(roster)}</p>',
                  '</section><section id="conversation"><h2>Conversation</h2>'])
    turns = [e for e in events if e['event_type'] == 'turn_committed']
    if not turns:
        parts.append('<p>No committed conversation turns recorded.</p>')
    last_round = None
    for event in turns:
        p = event['payload']
        number = p.get('round')
        if number != last_round:
            parts.append(f'<h2>{"Opening context" if number == 0 else "Round " + str(number)}</h2>')
            last_round = number
        actor = event.get('actor_id') or p.get('role')
        operation = p.get('producing_model_operation_id')
        start = starts.get(operation, {}).get('payload', {})
        user = p.get('role') == 'user'
        parts.append(f'<article class="{"user" if user else "assistant"}" id="event-{event["event_index"]}">')
        parts.append(f'<h3>{_text(actor)}</h3><p class="meta">'
                     f'Turn {_text(p.get("turn"))}</p>')
        if user:
            parts.append('<p class="meta">User-role message. This may be runtime-generated context '
                         'or a transition, rather than human input.</p>')
        parts.append(f'<pre class="message">{_text(p.get("content"))}</pre>')
        if not user:
            vote = p.get('completion_vote')
            vote_label = 'Not recorded' if vote is None else ('yes' if vote else 'no')
            parts.append(f'<p class="meta">Model: {_text(start.get("model_id"))} · '
                         f'{_text(p.get("input_tokens"))} input / {_text(p.get("output_tokens"))} output tokens · '
                         f'Completion vote: {vote_label}</p>')
        if p.get('rationale') is not None:
            parts.append(_details('Model-written rationale (not verified hidden reasoning)', p['rationale']))
        parts.append('</article>')
    parts.append('</section>')
    parts.append(_memory_sections(manifest, events))
    parts.append('<section id="summary"><h2>Session summary</h2>')
    final = next((e['payload'] for e in reversed(events) if e['event_type'] == 'run_finished'), {})
    parts.append(f'<p>Stopping reason: {_text(lifecycle.get("termination_reason"))} · '
                 f'Completed rounds: {_text(final.get("completed_rounds"))}</p>')
    # Sum completed provider operations, never committed turns (which omit maintenance).
    totals: dict[str, list] = {}
    for event in finishes.values():
        p = event['payload']
        purpose = starts.get(event['operation_id'], {}).get('payload', {}).get('purpose', 'not recorded')
        row = totals.setdefault(purpose, [0, 0, 0, 0.0])
        row[0] += 1
        for i, key in enumerate(('input_tokens', 'output_tokens', 'estimated_cost_usd'), 1):
            value = p.get(key)
            row[i] = None if value is None or row[i] is None else row[i] + value
    parts.append('<div class="scroll"><table><thead><tr><th>Purpose</th><th>Completed calls</th>'
                 '<th>Input tokens</th><th>Output tokens</th><th>Estimated USD</th></tr></thead><tbody>')
    for purpose, row in totals.items():
        cost = 'Not fully recorded' if row[3] is None else f'{row[3]:.8f}'
        parts.append('<tr>' + ''.join(f'<td>{_text(v)}</td>' for v in [purpose, *row[:3], cost]) + '</tr>')
    parts.append('</tbody></table></div><p class="meta">Usage above covers recorded completed '
                 'provider calls. Missing values remain unknown. Failed or unfinished attempts '
                 'are listed below. Estimates use the recorded pricing, not a billing invoice.</p>')
    for event in events:
        payload = event['payload']
        kind = event['event_type']
        if kind == 'model_operation_failed':
            parts.append(f'<p class="warning">{_text(event.get("actor_id") or "Session")}: '
                         f'provider request failed. {_text(payload.get("error_type") or payload.get("reason"))}</p>')
        elif kind == 'shutdown_stage' and payload.get('status') != 'completed':
            parts.append(f'<p class="warning">{_text(event.get("actor_id") or "Session")}: '
                         f'{_text(payload.get("stage", "shutdown").replace("_", " "))} '
                         f'{_text(payload.get("status"))}. {_text(payload.get("reason"))}</p>')
        elif kind == 'memory_operation' and payload.get('status') in ('failed', 'rejected'):
            parts.append(f'<p class="warning">{_text(event.get("actor_id") or "Shared memory")}: '
                         f'memory {_text(payload.get("operation_type"))} '
                         f'{_text(payload.get("status"))}. See the source bundle for details.</p>')
    terminal_ids = {e['operation_id'] for e in events
                    if e['event_type'] in ('model_operation_finished', 'model_operation_failed')}
    pending = [operation for operation in starts if operation not in terminal_ids]
    if pending:
        parts.append('<p class="warning">Provider operations without a recorded terminal result: '
                     f'{len(pending)}. Their external outcome is unknown.</p>')
    parts.append('</section><section><h2>Source</h2>'
                 '<p>Detailed operations and raw evidence remain in the original bundle:</p>'
                 f'<p class="meta">{_text(source)}</p>')
    parts.append('</section></body></html>')
    return '\n'.join(parts)


def export_readable_transcript(bundle_path: str | Path, output_dir: str | Path) -> Path:
    """Atomically export a valid or incomplete bundle to an HTML companion.

    Args:
        bundle_path: Existing run directory, manifest path, or event-stream path.
        output_dir: Destination outside the source bundle, usually logs/readable.

    Returns:
        The generated file path, named by the validated run UUID.

    Why:
        The same read-only path supports historical exports and automatic shutdown
        exports. Invalid or changing evidence is rejected rather than silently repaired.
    """
    bundle = Path(bundle_path).resolve()
    if bundle.is_file():
        bundle = bundle.parent
    destination = Path(output_dir).resolve()
    if destination == bundle or destination.is_relative_to(bundle):
        raise ValueError('Readable output must be outside the source bundle.')
    sources = {name: (bundle / name).read_bytes() for name in ('manifest.json', 'events.jsonl')}
    inspection = inspect_run_bundle(bundle)
    if inspection.status is InspectionStatus.INVALID:
        raise ValueError('Cannot export an invalid bundle; inspect it for integrity findings.')
    if any((bundle / name).read_bytes() != raw for name, raw in sources.items()):
        raise ValueError('Bundle changed during inspection; retry after recording stops.')
    manifest = json.loads(sources['manifest.json'])
    if manifest.get('schema_version') in ('2.0.0', '2.1.0', '2.2.0', '2.3.0'):
        raise ValueError('Autonomy schema 2 is not supported by the round transcript exporter.')
    events = [json.loads(line) for line in sources['events.jsonl'].decode('utf-8').splitlines() if line.strip()]
    document = _render(manifest, events, inspection.to_dict(), str(bundle))
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / f'{inspection.run_id}.html'
    if output.is_symlink():
        raise ValueError('Refusing to replace a symlink with a readable export.')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination,
                                         prefix='.transcript-', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(document)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return output


def cli_main(argv: list[str] | None = None) -> int:
    """Export a bundle without provider calls, returning zero only when export succeeds.

    Args:
        argv: Optional command-line arguments for embedding or tests.

    Returns:
        Zero for a generated HTML file, one for invalid input or an I/O failure.

    Why:
        Historical sessions should use the same renderer as new session companions.
    """
    parser = argparse.ArgumentParser(description='Export a run bundle as a readable HTML transcript.')
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--output-dir', type=Path, default=Path('logs/readable'))
    args = parser.parse_args(argv)
    try:
        output = export_readable_transcript(args.bundle, args.output_dir)
    except (OSError, ValueError, UnicodeError) as exc:
        print(f'Export failed ({type(exc).__name__}). Inspect the bundle and output location.')
        return 1
    print(f'Readable transcript saved to {output}')
    return 0
