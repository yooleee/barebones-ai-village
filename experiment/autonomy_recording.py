"""Version 2 evidence for scripted autonomous sessions, separate from round records.

The recorder persists caller decisions, never invents provider usage or grades.
Operator evidence includes private observations and must not become participant tools.
"""

from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

from experiment.recorder import (
    RecorderStateError, RecorderWriteError, _atomic_write_text, content_sha256,
)
from experiment.schema import EXPERIMENT_SCHEMA_NAME

AUTONOMY_SCHEMA_VERSION = '2.0.0'
PROVIDER_SCHEMA_VERSION = '2.1.0'
RUNNER_SCHEMA_VERSION = '2.2.0'
PARTICIPANT_SCHEMA_VERSION = '2.3.0'
RUNNER_EVENT_TYPES = frozenset({'runner_started', 'provider_not_submitted'})
EVENT_TYPES = frozenset({
    'session_started', 'request_prepared', 'request_dispatched', 'action_requested',
    'action_result', 'memory_result_queued', 'shared_change', 'request_resolved',
    'participant_unavailable', 'clock_advanced', 'session_stopped', 'session_finished',
})
PROVIDER_EVENT_TYPES = frozenset({
    'provider_request_prepared', 'provider_admission_denied', 'provider_attempt_started',
    'provider_response', 'provider_failed', 'request_without_action',
})


def canonical(value: object) -> str:
    """Return canonical JSON for value, rejecting nonfinite numbers and non-JSON input."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def now() -> str:
    """Return an aware UTC evidence timestamp, independent of the scheduler clock."""
    return datetime.now(timezone.utc).isoformat()


def make_manifest(*, task: str, participants: tuple[str, ...], max_requests: int,
                  max_concurrent: int, max_context_bytes: int, max_action_bytes: int,
                  store_id: str, lineage_id: str, memory_limits: dict,
                  initial_records: list, initial_retained_bytes: int, initial_sources: dict | None = None, execution: dict | None = None, runner: dict | None = None, participant_specific: bool = False) -> dict:
    """Build an explicit initial condition for a scripted session.

    Args:
        task: Authoritative unchanged task text.
        participants: Authorized ordered roster.
        max_requests: Total request reservations allowed.
        max_concurrent: Outstanding reservation cap.
        max_context_bytes: Exact canonical observation UTF-8 byte cap.
        max_action_bytes: Exact canonical action UTF-8 byte cap.
        store_id: SQLite store identity, not its local path.
        lineage_id: Authorized memory namespace.
        memory_limits: Store's declared logical storage limits.
        initial_records: Active accessible snapshots for operator evidence.
        initial_retained_bytes: Journal usage, including inaccessible/discarded history.
        initial_sources: Operator-only copy lineage for the initial active records.
        execution: Optional declared provider contract.
        runner: Optional scheduling contract.
        participant_specific: Whether execution declares per-participant settings (2.3).
    Returns:
        Validated independent manifest dictionary.
    Why:
        This contract has no round, provider, token, or task-grade placeholders.
    """
    result = {
        'schema_name': EXPERIMENT_SCHEMA_NAME, 'schema_version': AUTONOMY_SCHEMA_VERSION,
        'run_id': str(uuid4()), 'created_at': now(), 'backend': 'scripted',
        'task': task, 'participants': list(participants),
        'limits': dict(max_requests=max_requests, max_concurrent=max_concurrent,
                       max_context_bytes=max_context_bytes, max_action_bytes=max_action_bytes),
        'scheduling': 'least_recently_dispatched_or_explicit',
        'principles_delivery': 'current_own_active_snapshot_each_dispatch',
        'memory': dict(store_id=store_id, lineage_id=lineage_id, limits=memory_limits,
                       initial_retained_bytes=initial_retained_bytes),
        'initial_records': deepcopy(initial_records),
        'initial_records_sha256': content_sha256(initial_records),
        'initial_sources': deepcopy(initial_sources or {}),
        'lifecycle': {'state': 'running', 'termination': None, 'event_count': None,
                      'last_event_sha256': None},
    }
    if execution is not None:
        result.update(schema_version=PROVIDER_SCHEMA_VERSION, backend='openai_chat', execution=deepcopy(execution))
    if runner is not None:
        result.update(schema_version=RUNNER_SCHEMA_VERSION, runner=deepcopy(runner))
    if participant_specific:
        result.update(schema_version=PARTICIPANT_SCHEMA_VERSION)
    validate_manifest(result)
    return result


def _require(condition: bool) -> None:
    """Validate input even when Python optimization disables assertion statements."""
    if not condition:
        raise ValueError('Invalid autonomy manifest.')


def validate_manifest(value: dict) -> None:
    """Reject malformed version-2 manifests before writing or interpreting them.

    Args:
        value: Decoded JSON manifest.
    Returns:
        None, or ValueError for invalid identity, limits, or initial conditions.
    Why:
        Version 1 validators retain their round-specific guarantees unchanged.
    """
    try:
        _require(value['schema_name'] == EXPERIMENT_SCHEMA_NAME)
        _require(value['schema_version'] in (AUTONOMY_SCHEMA_VERSION, PROVIDER_SCHEMA_VERSION, RUNNER_SCHEMA_VERSION, PARTICIPANT_SCHEMA_VERSION))
        _require(str(UUID(value['run_id'])) == value['run_id'])
        _require(datetime.fromisoformat(value['created_at']).tzinfo is not None)
        if value['schema_version'] == AUTONOMY_SCHEMA_VERSION:
            _require(value['backend'] == 'scripted' and 'execution' not in value)
        else:
            from village.autonomous_execution import validate_execution_contract
            _require(value['backend'] == 'openai_chat')
            if value['schema_version'] == PROVIDER_SCHEMA_VERSION:
                _require(value['limits']['max_concurrent'] == 1)
            specific = value['schema_version'] == PARTICIPANT_SCHEMA_VERSION
            validate_execution_contract(value['execution'], participant_specific=specific)
            if specific:
                _require(set(value['execution']['settings']['participants']) == set(value['participants']))
                if 'runner' not in value:
                    _require(value['limits']['max_concurrent'] == 1)
        if value['schema_version'] == RUNNER_SCHEMA_VERSION or (value['schema_version'] == PARTICIPANT_SCHEMA_VERSION and 'runner' in value):
            from village.autonomous_execution import RunnerSettings
            runner = RunnerSettings(**value['runner'])
            _require(runner.max_concurrent == value['limits']['max_concurrent'])
        else:
            _require('runner' not in value)
        _require(isinstance(value['task'], str) and value['task'].strip())
        roster = value['participants']
        _require(isinstance(roster, list) and roster)
        _require(all(isinstance(a, str) and a.strip() for a in roster))
        _require(len(set(roster)) == len(roster))
        _require(set(value['limits']) == {'max_requests', 'max_concurrent', 'max_context_bytes', 'max_action_bytes'})
        _require(all(type(n) is int and n > 0 for n in value['limits'].values()))
        _require(value['scheduling'] == 'least_recently_dispatched_or_explicit')
        _require(value['principles_delivery'] == 'current_own_active_snapshot_each_dispatch')
        memory = value['memory']
        _require(str(UUID(memory['store_id'])) == memory['store_id'])
        _require(isinstance(memory['lineage_id'], str) and memory['lineage_id'].strip())
        _require(set(memory['limits']) == {'max_record_bytes', 'max_retained_bytes'})
        _require(all(type(n) is int and n > 0 for n in memory['limits'].values()))
        _require(type(memory['initial_retained_bytes']) is int
                 and 0 <= memory['initial_retained_bytes'] <= memory['limits']['max_retained_bytes'])
        _require(isinstance(value['initial_records'], list))
        _require(isinstance(value['initial_sources'], dict))
        _require(set(value['initial_sources']) == {r['record_id'] for r in value['initial_records']})
        _require(content_sha256(value['initial_records']) == value['initial_records_sha256'])
        life = value['lifecycle']
        _require(set(life) == {'state', 'termination', 'event_count', 'last_event_sha256'})
        _require(life['state'] in ('running', 'finished'))
        if life['state'] == 'running':
            _require(all(life[k] is None for k in ('termination', 'event_count', 'last_event_sha256')))
        else:
            _require(life['termination'] in ('all_finished', 'quiescent', 'unavailable', 'request_limit', 'stopped'))
            _require(type(life['event_count']) is int and life['event_count'] > 0)
            _require(isinstance(life['last_event_sha256'], str) and len(life['last_event_sha256']) == 64)
    except (AssertionError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError('Invalid autonomy manifest.') from None


class AutonomyRecorder:
    """Append durable evidence and finalize only after a recorded terminal event."""

    def __init__(self, root: str | Path, manifest: dict):
        """Create an exclusive run directory under root for a running manifest.

        Returns:
            A recorder whose manifest is a private snapshot of the supplied value.
        Why:
            Reusing an identity must fail rather than overwrite earlier evidence.
        """
        validate_manifest(manifest)
        if manifest['lifecycle']['state'] != 'running':
            raise RecorderStateError('A new recorder requires a running manifest.')
        self._manifest = deepcopy(manifest)
        self.bundle_path = Path(root) / manifest['run_id']
        self.bundle_path.mkdir(parents=True, exist_ok=False)
        self._file = None
        self._failed = False
        self._count = 0
        self._last_hash = None
        self._last_kind = None
        _atomic_write_text(self.bundle_path / 'manifest.json', canonical(self._manifest) + '\n')
        self._file = (self.bundle_path / 'events.jsonl').open('x', encoding='utf-8', newline='\n')

    @property
    def manifest(self) -> dict:
        return deepcopy(self._manifest)

    def append(self, kind: str, payload: dict, *, actor_id: str | None = None,
               request_id: str | None = None, operation_id: str | None = None) -> dict:
        """Synchronize one attributed event and return its independent JSON snapshot.

        Args:
            kind: Versioned event type.
            payload: Exact observation, action, result, or transition evidence.
            actor_id: Trusted actor, absent for session events.
            request_id: Trusted request identity when applicable.
            operation_id: Trusted action identity when applicable.
        Why:
            Returning only after fsync makes the intent-before-effect boundary real.
        """
        if self._failed or self._file is None or self._file.closed or self._last_kind == 'session_finished':
            raise RecorderStateError('Recorder is closed, failed, or finalized.')
        allowed = EVENT_TYPES | (PROVIDER_EVENT_TYPES if self._manifest['schema_version'] != AUTONOMY_SCHEMA_VERSION else frozenset())
        if 'runner' in self._manifest:
            allowed |= RUNNER_EVENT_TYPES
        if kind not in allowed or not isinstance(payload, dict):
            raise ValueError('Invalid autonomy event.')
        event = dict(schema_version=self._manifest['schema_version'], run_id=self._manifest['run_id'],
                     event_index=self._count, timestamp=now(), kind=kind, actor_id=actor_id,
                     request_id=request_id, operation_id=operation_id,
                     payload=deepcopy(payload), previous_sha256=self._last_hash)
        event['sha256'] = content_sha256(event)
        try:
            self._file.write(canonical(event) + '\n')
            self._file.flush()
            os.fsync(self._file.fileno())
        except (OSError, UnicodeError) as exc:
            self._failed = True
            raise RecorderWriteError('Autonomy event persistence failed.') from exc
        self._count += 1
        self._last_hash = event['sha256']
        self._last_kind = kind
        return event

    def finalize(self, termination: str) -> None:
        """Publish terminal manifest after session_finished, without changing event history."""
        if self._failed or self._file is None or self._file.closed or self._last_kind != 'session_finished':
            raise RecorderStateError('Finalization requires durable terminal evidence.')
        updated = self.manifest
        updated['lifecycle'] = dict(state='finished', termination=termination,
                                    event_count=self._count, last_event_sha256=self._last_hash)
        validate_manifest(updated)
        try:
            _atomic_write_text(self.bundle_path / 'manifest.json', canonical(updated) + '\n')
        except RecorderWriteError:
            self._failed = True
            raise
        self._manifest = updated
        self.close()

    def close(self) -> None:
        """Release the event handle without claiming that an unfinished session completed."""
        if self._file is not None:
            self._file.close()
