"""Inspect version-2 evidence without providers, SQLite mutation, or participant content output.

Replays participation transitions and independently checks memory snapshots, ownership,
receipts, delivery, and event ordering. Initial memory is a declared condition, not a
proof of earlier sessions. Hashes detect corruption, not malicious re-signing.
"""

from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from experiment.autonomy_recording import (AUTONOMY_SCHEMA_VERSION, PROVIDER_SCHEMA_VERSION, RUNNER_SCHEMA_VERSION, PARTICIPANT_SCHEMA_VERSION, RUNNER_EVENT_TYPES,
    EVENT_TYPES, PROVIDER_EVENT_TYPES, canonical, validate_manifest)
from experiment.recorder import content_sha256
from village.autonomous_session import ACTION_TYPES, MEMORY_TYPES, Continue, decode_action
from village.participation import Eligibility, Participation
from village.participant_memory import MemoryStoreError


def require(condition: bool, code: str = 'invalid_evidence') -> None:
    """Reject an invariant violation with a bounded code, never private input content."""
    if not condition:
        raise ValueError(code)


def _uuid(value: str) -> bool:
    """Validate a canonical host-generated identity."""
    return isinstance(value, str) and str(UUID(value)) == value


def _record(record: dict) -> None:
    """Validate a complete immutable memory snapshot including its raw-text hash."""
    require(set(record) == {'record_id', 'owner_id', 'visibility', 'kind', 'revision', 'content', 'label', 'content_sha256'})
    require(_uuid(record['record_id']))
    require(isinstance(record['owner_id'], str) and bool(record['owner_id'].strip()))
    require(record['visibility'] in ('personal', 'shared'))
    require(record['kind'] in ('experience', 'principles'))
    require(record['kind'] != 'principles' or record['visibility'] == 'personal')
    require(type(record['revision']) is int and record['revision'] > 0)
    require(isinstance(record['content'], str) and isinstance(record['label'], str))
    require(record['content_sha256'] == sha256(record['content'].encode('utf-8')).hexdigest())


@dataclass(frozen=True)
class AutonomyInspection:
    """Bounded integrity report with honest scripted counts and no fabricated usage."""
    bundle_path: Path
    status: object
    run_id: str | None
    lifecycle_state: str | None
    termination_reason: str | None
    event_count: int
    requests_dispatched: int
    requests_resolved: int
    memory_commits: int
    issues: tuple
    receipt_verification: str = 'unavailable'
    schema_version: str = AUTONOMY_SCHEMA_VERSION
    backend: str = 'scripted'
    execution_mode: str | None = None
    provider_usage: dict | None = None

    @property
    def valid(self) -> bool:
        return self.status.value == 'valid'

    def to_dict(self) -> dict:
        """Return metadata and issue categories without private task or memory contents."""
        report = dict(bundle_path=str(self.bundle_path), status=self.status.value, run_id=self.run_id,
                    backend=self.backend, schema_version=self.schema_version,
                    lifecycle_state=self.lifecycle_state, termination_reason=self.termination_reason,
                    event_count=self.event_count, requests_dispatched=self.requests_dispatched,
                    requests_resolved=self.requests_resolved, memory_commits=self.memory_commits,
                    outcome_status='not_evaluated', receipt_verification=self.receipt_verification, issues=[i.to_dict() for i in self.issues])
        if self.execution_mode is not None:
            report.update(execution_mode=self.execution_mode, provider_usage=self.provider_usage)
        return report

    def format_report(self) -> str:
        """Render operator metadata without describing scripts as model operations."""
        return '\n'.join([
            f'Bundle: {self.bundle_path}', f'Status: {self.status.value}',
            ('Backend: scripted (no provider usage)' if self.backend == 'scripted' else
             f'Backend: {self.backend}, declared transport: {self.execution_mode}'), f'Run ID: {self.run_id}',
            f'Lifecycle: {self.lifecycle_state}', f'Termination: {self.termination_reason}',
            f'Events: {self.event_count}',
            f'Requests: {self.requests_dispatched} dispatched, {self.requests_resolved} resolved',
            f'Memory commits: {self.memory_commits}', f'Receipt comparison: {self.receipt_verification}',
            'Outcome: not evaluated',
            *[f'[{i.severity.value}] {i.code}: {i.message}' for i in self.issues],
        ])


class _Replay:
    """Check causal links using recorded input and independently maintained visible memory."""

    def __init__(self, manifest: dict):
        self.manifest = manifest
        self.execution = _ExecutionReplay(manifest) if manifest['schema_version'] != AUTONOMY_SCHEMA_VERSION else None
        self.runner = manifest.get('runner')
        self.runner_started = False
        self.now = 0.0
        self.observations = {}
        self.roster = tuple(manifest['participants'])
        limits = manifest['limits']
        self.runtime = Participation(self.roster, manifest['task'], max_requests=limits['max_requests'],
                                     max_concurrent=limits['max_concurrent'])
        self.catalog = {}
        for record in manifest['initial_records']:
            _record(record)
            require(record['record_id'] not in self.catalog)
            require(record['visibility'] == 'shared' or record['owner_id'] in self.roster)
            self.catalog[record['record_id']] = record
        for actor in self.roster:
            require(sum(r['kind'] == 'principles' and r['owner_id'] == actor for r in self.catalog.values()) <= 1)
        self.ids = {}
        self.requests = {}
        self.results = {a: [] for a in self.roster}
        self.prepared = None
        self.current = None
        self.started = False
        self.finished = False
        self.operations = set()
        self.dispatched = self.resolved = self.commits = 0
        self.retained = manifest['memory']['initial_retained_bytes']
        self.record_ids = set(self.catalog)
        self.sources = {}
        for key, source in manifest['initial_sources'].items():
            require(set(source) == {'source_record_id', 'source_revision'})
            pair = (source['source_record_id'], source['source_revision'])
            require(pair == (None, None) or _uuid(pair[0]) and type(pair[1]) is int and pair[1] > 0)
            self.sources[key] = pair

    def _normalize(self, value: object) -> object:
        """Map replay-generated IDs to evidence IDs while preserving every other field."""
        value = json.loads(canonical(value))
        def visit(item):
            if isinstance(item, list):
                return [visit(v) for v in item]
            if isinstance(item, dict):
                return {k: self.ids.get(v, v) if k in ('message_id', 'source_request_id') else visit(v)
                        for k, v in item.items()}
            return item
        return visit(value)

    def _states(self) -> list:
        return self._normalize([asdict(self.runtime.status(a)) for a in self.roster])

    def _visible(self, actor: str) -> list:
        """Compute active visibility without using memory-store query implementations."""
        return [r for _, r in sorted(self.catalog.items()) if r['owner_id'] == actor or r['visibility'] == 'shared']

    def _observation(self, actor: str) -> dict:
        """Reconstruct exact context from delivery history and current own principles."""
        principles = next((r for r in self._visible(actor) if r['owner_id'] == actor and r['kind'] == 'principles'), None)
        context = dict(participation=self._normalize(asdict(self.runtime.preview(actor))),
                    available_actions=list(ACTION_TYPES),
                    principles=dict(status='found' if principles else 'not_available', record=principles),
                    principles_role='editable_participant_guidance', memory_results=self.results[actor],
                    memory_results_role='historical_deliveries_not_current_memory', limits=self.manifest['limits'])
        if self.execution is not None:
            context['execution_resources'] = self.execution.ledger.for_participant(actor)
        return context

    def event(self, event: dict) -> None:
        """Validate and apply one complete event, rejecting invalid ordering and authority."""
        kind, payload, actor = event['kind'], event['payload'], event['actor_id']
        request_id, operation_id = event['request_id'], event['operation_id']
        require(not self.finished, 'event_after_finish')
        if self.runner is not None:
            if kind == 'runner_started':
                require(self.started and not self.runner_started and event['event_index'] == 1)
                require(payload == {} and actor is None and request_id is None and operation_id is None)
                self.runner_started = True
                return
            if kind not in ('session_started', 'session_stopped', 'session_finished'):
                require(self.runner_started, 'missing_runner_start')
            if self.now >= self.runner['max_duration_seconds'] and self.runtime.termination is None:
                require(kind == 'session_stopped' and payload['reason'] == 'duration_limit')
        if self.execution is not None and self.execution.event(event, self):
            return
        if kind == 'session_started':
            require(not self.started and event['event_index'] == 0)
            require(actor is None and request_id is None and operation_id is None)
            require(payload == {'initial_records_sha256': self.manifest['initial_records_sha256']})
            self.started = True
            return
        require(self.started)
        if kind in ('request_prepared', 'request_dispatched', 'participant_unavailable'):
            require(self.current is None)
            require(actor in self.roster and operation_id is None)
            if kind == 'request_prepared':
                require(self.prepared is None and request_id is None)
                if self.runner is not None:
                    ready = tuple(a for a in self.runtime.ready if not self.execution.ledger.deferred(a))
                    require(ready and actor == ready[0], 'runner_admission_or_fairness')
                require(payload['observation'] == self._observation(actor), 'observation_mismatch')
                size = len(canonical(payload['observation']).encode('utf-8'))
                require(type(payload['context_bytes']) is int and payload['context_bytes'] == size)
                self.prepared = (actor, payload['observation'], size)
            else:
                require(self.prepared is not None and actor == self.prepared[0])
                over = self.prepared[2] > self.manifest['limits']['max_context_bytes']
                if kind == 'request_dispatched':
                    require(not over and _uuid(request_id) and request_id not in self.ids.values(), 'reused_request_identity')
                    require(payload == {'observation': self.prepared[1]}, 'delivery_mismatch')
                    ticket = self.runtime.dispatch(actor)
                    self.ids[ticket.request_id] = request_id
                    self.requests[request_id] = ticket
                    self.observations[request_id] = payload['observation']
                    self.dispatched += 1
                else:
                    require(over and request_id is None and payload['reason'] == 'context_limit')
                    self.runtime.make_unavailable(actor, Eligibility.RESOURCE_EXHAUSTED)
                    require(payload['states'] == self._states())
                self.prepared = None
            return
        if kind in ('clock_advanced', 'session_stopped', 'session_finished'):
            require(actor is None and request_id is None and operation_id is None and self.prepared is None)
            if kind == 'clock_advanced':
                require(self.current is None)
                self.runtime.advance(payload['now'])
                self.now = payload['now']
            elif kind == 'session_stopped':
                allowed = ('operator_stop', 'memory_read_failed', 'memory_storage_failed',
                           'provider_usage_unknown', 'provider_limit_violation')
                if self.runner is not None and self.now >= self.runner['max_duration_seconds']:
                    allowed += ('duration_limit',)
                require(payload['reason'] in allowed
                        and (self.execution is not None or not payload['reason'].startswith('provider_')))
                if self.current is not None:
                    require(self.current['phase'] == 'queued' and self.current['result'].get('outcome') == 'storage_failed')
                    require(payload['reason'] == 'memory_storage_failed')
                self.runtime.stop()
            else:
                require(self.current is None and not self.runtime.outstanding and self.runtime.termination is not None)
                require(payload['termination'] == self.runtime.termination.value)
                self.finished = True
            require(payload['states'] == self._states(), 'state_mismatch')
            return
        require(self.prepared is None and request_id in self.requests)
        ticket = self.requests[request_id]
        require(actor == ticket.actor_id, 'actor_mismatch')
        if kind == 'action_requested':
            require(self.current is None and _uuid(operation_id) and operation_id not in self.operations)
            self.runtime.claim(ticket)
            self.operations.add(operation_id)
            encoded = payload['action']
            require(type(payload['action_bytes']) is int and payload['action_bytes'] > 0)
            if encoded is None:
                require(payload['action_bytes'] > self.manifest['limits']['max_action_bytes'])
                action = None
            else:
                require(payload['action_bytes'] == len(canonical(encoded).encode('utf-8')))
                require(payload['action_bytes'] <= self.manifest['limits']['max_action_bytes'])
                action = decode_action(encoded)
            self.current = dict(request_id=request_id, operation_id=operation_id, action=action,
                                encoded=encoded, phase='requested', notified=False)
            return
        current = self.current
        require(current is not None and current['request_id'] == request_id and current['operation_id'] == operation_id)
        action = current['action']
        is_memory = action is None or isinstance(action, MEMORY_TYPES)
        if kind == 'action_result':
            require(current['phase'] == 'requested')
            result, change = payload['result'], payload['change']
            if action is None:
                require(result == {'outcome': 'action_limit', 'persistence': 'unchanged'} and change is None)
            elif is_memory:
                self._memory_result(actor, current, result, change)
            else:
                expected = asdict(self.runtime.resolve(ticket, action))
                if expected['message'] is not None:
                    actual = result['message']
                    require(_uuid(actual['message_id']) and actual['message_id'] not in self.ids.values())
                    self.ids[expected['message']['message_id']] = actual['message_id']
                require(result == self._normalize(expected) and change is None, 'action_effect_mismatch')
            current.update(result=result, change=change, phase='result')
        elif kind == 'memory_result_queued':
            require(is_memory and current['phase'] == 'result')
            result = current['result']
            if len(canonical(result).encode('utf-8')) > self.manifest['limits']['max_context_bytes']:
                result = {'outcome': 'result_context_limit', 'persistence': result.get('persistence', 'unchanged')}
            require(payload == dict(operation_id=operation_id, request_id=request_id, result=result), 'private_result_mismatch')
            self.results[actor].append(payload)
            current['phase'] = 'queued'
        elif kind == 'shared_change':
            require(is_memory and current['phase'] == 'queued' and not current['notified'])
            change = current['change']
            require(current['result'].get('outcome') == 'completed' and change is not None)
            record = change['record']
            require(record['visibility'] == 'shared')
            require(payload == {'key': record['record_id'], 'revision': record['revision']}, 'notification_mismatch')
            self.runtime.notify_shared_change(payload['key'], payload['revision'])
            current['notified'] = True
        elif kind == 'request_resolved':
            require(current['phase'] == ('queued' if is_memory else 'result'))
            if is_memory:
                if current['result'].get('outcome') == 'storage_failed':
                    require(self.runtime.termination is not None and self.runtime.termination.value == 'stopped')
                change = current['change']
                require(current['notified'] == (change is not None and change['record']['visibility'] == 'shared'))
                self.runtime.resolve(ticket, Continue())
            require(payload['states'] == self._states(), 'state_mismatch')
            require(payload['termination'] == (self.runtime.termination.value if self.runtime.termination else None))
            del self.requests[request_id]
            self.resolved += 1
            self.current = None
        else:
            raise ValueError('unexpected_event')

    def _memory_result(self, actor: str, current: dict, result: dict, change: dict | None) -> None:
        """Check a tool result against visible state and authorized mutation semantics."""
        action = current['encoded']['type'].removesuffix('_memory')
        args = current['encoded']['arguments']
        visible = self._visible(actor)
        by_id = {r['record_id']: r for r in visible}
        persisted_failure = False
        if result.get('outcome') == 'storage_failed':
            require(change is None and result['persistence'] in ('persisted', 'unchanged', 'unknown'))
            receipt = result.get('receipt')
            require((receipt is not None) == (result['persistence'] == 'persisted'))
            if receipt is None:
                return
            persisted_failure = True
        if action == 'list':
            require(result == {'status': 'listed', 'records': visible} and change is None, 'retrieval_mismatch')
            return
        if action == 'read':
            key = args['record_id']
            if not isinstance(key, str) or not key.strip() or len(key) > 256:
                require(result == {'outcome': 'invalid_request', 'persistence': 'unchanged'} and change is None)
            else:
                record = by_id.get(key)
                require(result == dict(status='found' if record else 'not_available', record=record) and change is None,
                        'retrieval_mismatch')
            return
        reason = None
        if action in ('create', 'revise') and (not isinstance(args['content'], str)
                or not isinstance(args['label'], str) and not (action == 'revise' and args['label'] is None)):
            reason = 'invalid_request'
        if action == 'create':
            if (args['visibility'] not in ('personal', 'shared') or args['kind'] not in ('experience', 'principles')
                    or args['kind'] == 'principles' and args['visibility'] != 'personal'):
                reason = 'invalid_request'
            if reason is None and args['kind'] == 'principles' and any(r['kind'] == 'principles' and r['owner_id'] == actor for r in visible):
                reason = 'principles_exist'
            expected = dict(owner_id=actor, visibility=args['visibility'], kind=args['kind'], revision=1,
                            content=args['content'], label=args['label'])
        else:
            key, revision = args['record_id'], args['expected_revision']
            previous = by_id.get(key) if isinstance(key, str) else None
            if not isinstance(key, str) or not key.strip() or len(key) > 256 or type(revision) is not int or revision < 1:
                reason = 'invalid_request'
            if reason is None:
                reason = ('not_available' if previous is None else 'not_owned' if previous['owner_id'] != actor
                          else 'stale_revision' if previous['revision'] != revision
                          else 'already_shared' if action == 'publish' and previous['visibility'] != 'personal' else None)
            expected = dict(previous or {})
            if previous:
                if action == 'publish':
                    expected.update(visibility='shared', kind='experience', revision=1)
                    expected.pop('record_id')
                else:
                    expected.update(revision=previous['revision'] + 1,
                                    content='' if action == 'discard' else args['content'],
                                    label='' if action == 'discard' else previous['label'] if args['label'] is None else args['label'])
                expected.pop('content_sha256')
        if reason:
            require(not persisted_failure, 'impossible_persisted_rejection')
            require(result == dict(outcome=reason, persistence='unchanged', receipt=None) and change is None, 'rejection_mismatch')
            return
        content_bytes = len(expected['content'].encode('utf-8')) + len(expected['label'].encode('utf-8'))
        if result['outcome'] != 'completed' and not persisted_failure:
            # UUIDs and UTC microsecond timestamps have fixed serialized lengths.
            # Placeholders therefore preserve the exact rejected candidate's charge.
            source = ((None, None) if action == 'create' else
                      (args['record_id'], args['expected_revision']) if action == 'publish' else
                      self.sources[args['record_id']])
            candidate = dict(expected,
                             record_id=expected.get('record_id', '00000000-0000-0000-0000-000000000000'),
                             content_sha256=sha256(expected['content'].encode('utf-8')).hexdigest())
            snapshot = dict(record=candidate, active=action != 'discard', action=action,
                            operation=dict(operation_id=current['operation_id'], run_id=self.manifest['run_id'],
                                           request_id=current['request_id']),
                            committed_at='2000-01-01T00:00:00.000000+00:00',
                            source_record_id=source[0], source_revision=source[1])
            candidate_bytes = len(canonical(snapshot).encode('utf-8')) + 64
            reason = ('record_limit' if content_bytes > self.manifest['memory']['limits']['max_record_bytes']
                      else 'retained_limit' if self.retained + candidate_bytes > self.manifest['memory']['limits']['max_retained_bytes']
                      else None)
            require(reason is not None and result == dict(outcome=reason, persistence='unchanged', receipt=None)
                    and change is None, 'quota_rejection_mismatch')
            return
        receipt = result['receipt']
        self._receipt(receipt, actor, current, action)
        if persisted_failure:
            # Reconstruct only what the action and receipt establish. This is never
            # a notification or a replacement for the missing operator snapshot.
            source = ((None, None) if action == 'create' else
                      (args['record_id'], args['expected_revision']) if action == 'publish' else
                      self.sources[args['record_id']])
            record = dict(expected, record_id=receipt['record_id'],
                          content_sha256=receipt['content_sha256'])
            change = dict(record=record, receipt=receipt, active=action != 'discard',
                          source_record_id=source[0], source_revision=source[1])
        require(result['persistence'] == 'persisted' and change is not None)
        require(change['receipt'] == receipt and type(change['active']) is bool)
        require(change['active'] == (action != 'discard'))
        record = change['record']
        _record(record)
        for key, value in expected.items():
            require(record[key] == value, 'memory_revision_mismatch')
        if action in ('create', 'publish'):
            require(record['record_id'] not in self.record_ids)
            self.record_ids.add(record['record_id'])
        require(receipt['record_id'] == record['record_id'] and receipt['revision'] == record['revision']
                and receipt['content_sha256'] == record['content_sha256'], 'receipt_revision_mismatch')
        source = (change['source_record_id'], change['source_revision'])
        if action == 'create':
            require(source == (None, None))
        elif action == 'publish':
            require(source == (args['record_id'], args['expected_revision']))
        elif record['record_id'] in self.sources:
            require(source == self.sources[record['record_id']])
        snapshot = dict(record=record, active=change['active'], action=action,
                        operation=dict(operation_id=current['operation_id'], run_id=self.manifest['run_id'], request_id=current['request_id']),
                        committed_at=receipt['committed_at'], source_record_id=source[0], source_revision=source[1])
        require(receipt['logical_bytes'] == len(canonical(snapshot).encode('utf-8')) + 64, 'journal_charge_mismatch')
        self.retained += receipt['logical_bytes']
        require(content_bytes <= self.manifest['memory']['limits']['max_record_bytes'])
        require(self.retained <= self.manifest['memory']['limits']['max_retained_bytes'])
        self.sources[record['record_id']] = source
        if change['active']:
            self.catalog[record['record_id']] = record
        else:
            self.catalog.pop(record['record_id'])
        self.commits += 1

    def _receipt(self, receipt: dict, actor: str, current: dict, action: str) -> None:
        """Bind a committed receipt to its sole originating actor, run, request and intent."""
        require(set(receipt) == {'actor_id', 'operation_id', 'request_id', 'run_id', 'action',
                                 'record_id', 'revision', 'content_sha256', 'committed_at', 'logical_bytes'})
        require(receipt['actor_id'] == actor and receipt['operation_id'] == current['operation_id']
                and receipt['request_id'] == current['request_id'] and receipt['run_id'] == self.manifest['run_id']
                and receipt['action'] == action, 'receipt_authority_mismatch')
        require(_uuid(receipt['record_id']) and type(receipt['revision']) is int and receipt['revision'] > 0)
        require(datetime.fromisoformat(receipt['committed_at']).tzinfo is not None)
        require(type(receipt['logical_bytes']) is int and receipt['logical_bytes'] > 0)


class _ExecutionReplay:
    """Verify the provider causal chain and admission against a saved declared contract."""

    def __init__(self, manifest: dict):
        from village.autonomous_execution import read_execution_settings, ExecutionLedger
        self.settings = read_execution_settings(manifest['execution']['settings'],
            participant_specific=manifest['schema_version'] == PARTICIPANT_SCHEMA_VERSION)
        self.ledger = ExecutionLedger(self.settings, manifest['participants'])
        self.pending = {}
        self.active = None

    def event(self, event: dict, replay: _Replay) -> bool:
        """Handle execution events or constrain ordinary action/stop events before replay.

        Returns:
            True when this event is fully handled. False delegates ordinary state
            transitions to the existing participation and memory verifier.
        Why:
            A syntactically valid action cannot substitute for a recorded provider
            decision, and a successful HTTP response is not permission to act after stop.
        """
        from village.autonomous_openai import prepare_payload, parse_response
        kind, payload = event['kind'], event['payload']
        actor, request_id, operation_id = event['actor_id'], event['request_id'], event['operation_id']
        if replay.runner is not None and self.active is not None:
            # Workers may overlap, but request admission and action application
            # stay serialized. A response may be followed by a stop checkpoint.
            phase = self.pending[self.active]['phase']
            allowed = {
                'prepared': ('provider_admission_denied', 'provider_attempt_started'),
                'denied': ('request_without_action',),
                'responded': ('action_requested', 'request_without_action', 'session_stopped'),
                'action': ('action_result', 'memory_result_queued', 'shared_change',
                           'request_resolved', 'session_stopped'),
            }
            if (phase == 'responded' and kind == 'clock_advanced'
                    and payload['now'] >= replay.runner['max_duration_seconds']):
                # A deadline reached during response fsync must stop before action
                # admission. The ordinary replay requires duration_limit immediately.
                allowed[phase] += ('clock_advanced',)
            require(kind in allowed[phase], 'interleaved_coordinator_operation')
            require(kind in ('session_stopped', 'clock_advanced') or request_id == self.active)
        if kind == 'session_finished':
            require(not self.pending, 'unfinished_provider_attempt')
        if kind == 'session_stopped' and payload['reason'].startswith('provider_'):
            responded = [p for p in self.pending.values() if p['phase'] == 'responded']
            require(len(responded) == 1)
            usage = responded[0]['parsed']['usage']
            require(payload['reason'] == ('provider_usage_unknown' if usage is None else 'provider_limit_violation'))
            require(usage is None or usage['completion_tokens'] > self.ledger.plan.participants[responded[0]['actor']].max_completion_tokens)
        if kind == 'action_requested':
            pending = self.pending.get(request_id)
            require(pending is not None and pending['phase'] == 'responded' and pending['request_id'] == request_id)
            parsed = pending['parsed']
            require(parsed['outcome'] == 'action' and parsed['usage'] is not None and replay.runtime.termination is None)
            require(parsed['usage']['completion_tokens'] <= self.ledger.plan.participants[actor].max_completion_tokens)
            size = len(canonical(parsed['action']).encode('utf-8'))
            expected = parsed['action'] if size <= replay.manifest['limits']['max_action_bytes'] else None
            require(payload == dict(action=expected, action_bytes=size), 'provider_action_mismatch')
            pending['phase'] = 'action'
        if kind == 'request_resolved':
            require(request_id in self.pending and self.pending[request_id]['phase'] == 'action')
            del self.pending[request_id]
            self.active = None
        if kind not in PROVIDER_EVENT_TYPES and kind != 'provider_not_submitted':
            return False
        require(replay.started and replay.prepared is None and replay.current is None)
        require(request_id in replay.requests and actor == replay.requests[request_id].actor_id)
        if kind == 'provider_request_prepared':
            require(request_id not in self.pending and operation_id is None and replay.runtime.termination is None)
            expected = prepare_payload(replay.observations[request_id], actor, self.ledger.plan.participants[actor])
            size = len(canonical(expected).encode('utf-8'))
            require(payload == {'body': expected, 'input_bytes': size}, 'provider_input_mismatch')
            self.pending[request_id] = dict(request_id=request_id, actor=actor, phase='prepared', attempt_id=None,
                                denial=self.ledger.denial(actor, size))
            self.active = request_id
            return True
        pending = self.pending.get(request_id)
        require(pending is not None and pending['request_id'] == request_id and pending['actor'] == actor)
        if kind == 'provider_admission_denied':
            require(pending['phase'] == 'prepared' and pending['denial'] is not None and operation_id is None)
            require(payload == {'reason': pending['denial'], 'usage': self.ledger.snapshot()})
            pending['phase'] = 'denied'
        elif kind == 'provider_attempt_started':
            require(pending['phase'] == 'prepared' and pending['denial'] is None and replay.runtime.termination is None)
            require(_uuid(operation_id) and operation_id not in replay.operations and operation_id not in replay.ids.values())
            replay.operations.add(operation_id)
            self.ledger.reserve(actor, operation_id)
            require(payload == {'usage': self.ledger.snapshot()}, 'reservation_mismatch')
            pending.update(phase='submitted', attempt_id=operation_id)
            self.active = None
        elif kind == 'provider_not_submitted':
            require(replay.runner is not None and replay.runtime.termination is not None)
            require(pending['phase'] == 'submitted' and operation_id == pending['attempt_id'])
            usage = {'input_tokens': 0, 'completion_tokens': 0}
            self.ledger.settle(operation_id, usage)
            require(payload == {'usage': self.ledger.snapshot()}, 'unsent_accounting_mismatch')
            pending.update(phase='responded', parsed=dict(outcome='not_submitted', usage=usage, action=None))
            self.active = request_id
        elif kind in ('provider_response', 'provider_failed'):
            require(pending['phase'] == 'submitted' and operation_id == pending['attempt_id'])
            if kind == 'provider_response':
                require(set(payload) == {'response_text', 'interpretation', 'usage'} and isinstance(payload['response_text'], str))
                parsed = parse_response(payload['response_text'])
                require(payload['interpretation'] == parsed, 'response_interpretation_mismatch')
            else:
                require(set(payload) == {'category', 'usage'} and payload['category'] in ('timeout', 'provider_error', 'interrupted'))
                parsed = dict(outcome=payload['category'], usage=None, action=None)
            self.ledger.settle(operation_id, parsed['usage'])
            require(payload['usage'] == self.ledger.snapshot(), 'usage_accounting_mismatch')
            pending.update(phase='responded', parsed=parsed)
            self.active = request_id
        elif kind == 'request_without_action':
            require(operation_id == pending['attempt_id'])
            if pending['phase'] == 'denied':
                reason, eligibility = pending['denial'], Eligibility.RESOURCE_EXHAUSTED
            else:
                require(pending['phase'] == 'responded')
                parsed = pending['parsed']
                if parsed['usage'] is None:
                    reason, eligibility = 'usage_unknown', Eligibility.PROVIDER_FAILED
                    require(replay.runtime.termination is not None and replay.runtime.termination.value == 'stopped')
                elif parsed['usage']['completion_tokens'] > self.ledger.plan.participants[actor].max_completion_tokens:
                    reason, eligibility = 'provider_limit_violation', Eligibility.AVAILABLE
                    require(replay.runtime.termination is not None and replay.runtime.termination.value == 'stopped')
                elif replay.runtime.termination is not None:
                    reason, eligibility = 'stopped', Eligibility.AVAILABLE
                else:
                    reason, eligibility = parsed['outcome'], Eligibility.AVAILABLE
                    require(reason != 'action')
            replay.runtime.resolve_without_action(replay.requests[request_id], reason, eligibility)
            require(payload == dict(reason=reason, eligibility=eligibility.value, states=replay._states(),
                                    termination=replay.runtime.termination.value if replay.runtime.termination else None),
                    'non_action_resolution_mismatch')
            del replay.requests[request_id]
            replay.resolved += 1
            del self.pending[request_id]
            self.active = None
        return True


def inspect_autonomy_bundle(bundle: Path, *, memory_store=None) -> AutonomyInspection:
    """Read and replay saved evidence, classifying missing tails separately from contradictions.

    Args:
        bundle: Existing version-2 bundle directory.
        memory_store: Optional operator-owned matching store for read-only receipt comparison.
    Returns:
        Bounded report. Running or interrupted evidence is incomplete, never a success.
    Why:
        An independent reader must verify what was delivered and committed without
        relying on the coordinator's in-memory conclusions or rerunning a provider.
    """
    from experiment.inspection import InspectionIssue, InspectionStatus, IssueSeverity
    manifest = None
    replay = None
    count = 0
    issues = []
    compared = 'unavailable'
    intents = {}
    results = {}
    status = InspectionStatus.INCOMPLETE
    try:
        manifest_text = (bundle / 'manifest.json').read_text(encoding='utf-8')
        manifest = json.loads(manifest_text)
        validate_manifest(manifest)
        replay = _Replay(manifest)
        events_text = (bundle / 'events.jsonl').read_text(encoding='utf-8')
        lines = events_text.splitlines()
        previous = None
        for index, line in enumerate(lines):
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                if index == len(lines) - 1 and manifest['lifecycle']['state'] == 'running':
                    issues.append(InspectionIssue(IssueSeverity.WARNING, 'partial_tail', 'The last event was not fully recorded.'))
                    break
                raise ValueError('event_unreadable') from None
            require(set(event) == {'schema_version', 'run_id', 'event_index', 'timestamp', 'kind', 'actor_id',
                                   'request_id', 'operation_id', 'payload', 'previous_sha256', 'sha256'})
            require(event['schema_version'] == manifest['schema_version'] and event['run_id'] == manifest['run_id'])
            require(type(event['event_index']) is int and event['event_index'] == index)
            allowed = EVENT_TYPES | (PROVIDER_EVENT_TYPES if replay.execution else frozenset())
            if replay.runner is not None:
                allowed |= RUNNER_EVENT_TYPES
            require(event['kind'] in allowed and isinstance(event['payload'], dict))
            require(datetime.fromisoformat(event['timestamp']).tzinfo is not None)
            require(event['previous_sha256'] == previous)
            digest = event.pop('sha256')
            require(digest == content_sha256(event), 'event_hash_mismatch')
            previous = digest
            replay.event(event)
            if event['kind'] == 'action_requested' and event['payload']['action'] is not None:
                if event['payload']['action']['type'] in ('create_memory', 'revise_memory', 'discard_memory', 'publish_memory'):
                    intents[event['operation_id']] = event
            elif event['kind'] == 'action_result':
                results[event['operation_id']] = event['payload']['result']
            count += 1
        lifecycle = manifest['lifecycle']
        if lifecycle['state'] == 'finished':
            require(replay.finished, 'missing_terminal_evidence')
            require(lifecycle['event_count'] == count and lifecycle['last_event_sha256'] == previous)
            require(lifecycle['termination'] == replay.runtime.termination.value)
            status = InspectionStatus.VALID
        else:
            issues.append(InspectionIssue(IssueSeverity.WARNING, 'unfinished_session',
                                         'The manifest is not finalized. Missing results or deliveries remain unknown.'))
        require((bundle / 'manifest.json').read_text(encoding='utf-8') == manifest_text
                and (bundle / 'events.jsonl').read_text(encoding='utf-8') == events_text, 'evidence_changed')
        if memory_store is not None:
            require(memory_store.store_id == manifest['memory']['store_id']
                    and memory_store.lineage_id == manifest['memory']['lineage_id'], 'wrong_memory_store')
            compared = 'matched'
            for operation_id, intent in intents.items():
                receipt = memory_store.receipt(operation_id)
                actual = asdict(receipt) if receipt else None
                result = results.get(operation_id)
                expected = result.get('receipt') if result else None
                if expected is not None:
                    require(actual == expected, 'sqlite_receipt_mismatch')
                elif result and result.get('persistence') == 'unchanged':
                    require(actual is None, 'unexpected_sqlite_commit')
                elif actual is not None:
                    require(actual['actor_id'] == intent['actor_id'] and actual['run_id'] == manifest['run_id']
                            and actual['request_id'] == intent['request_id'], 'sqlite_receipt_authority_mismatch')
                    compared = 'additional_commit_evidence'
                    issues.append(InspectionIssue(IssueSeverity.WARNING, 'commit_without_recorded_confirmation',
                                                 'SQLite confirms a commit whose recorded result is missing or uncertain.'))
    except MemoryStoreError:
        compared = 'unreadable'
        issues.append(InspectionIssue(IssueSeverity.WARNING, 'receipt_store_unreadable',
                                     'SQLite receipts could not be compared. Recorded evidence was not changed.'))
    except (OSError, UnicodeError) as exc:
        issues.append(InspectionIssue(IssueSeverity.WARNING, 'evidence_unreadable',
                                     f'Evidence could not be read ({type(exc).__name__}).'))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
        status = InspectionStatus.INVALID
        issues.append(InspectionIssue(IssueSeverity.ERROR, 'autonomy_contract_violation',
                                     f'Evidence violates the autonomy contract at event {count}.'))
    lifecycle = manifest.get('lifecycle', {}) if isinstance(manifest, dict) else {}
    return AutonomyInspection(bundle, status, manifest.get('run_id') if isinstance(manifest, dict) else None,
                              lifecycle.get('state'), lifecycle.get('termination'), count,
                              replay.dispatched if replay else 0, replay.resolved if replay else 0,
                              replay.commits if replay else 0, tuple(issues), compared,
                              manifest.get('schema_version', AUTONOMY_SCHEMA_VERSION) if isinstance(manifest, dict) else AUTONOMY_SCHEMA_VERSION,
                              manifest.get('backend', 'scripted') if isinstance(manifest, dict) else 'scripted',
                              replay.execution.ledger.plan.limits.mode if replay and replay.execution else None,
                              replay.execution.ledger.snapshot() if replay and replay.execution else None)
