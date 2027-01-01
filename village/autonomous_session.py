"""Coordinate independent participation, participant memory, and durable evidence.

One synchronous host owns this object and the memory store for the session. Requests
may overlap, but every API call is serialized. No provider or normal memory root is
selected here. This is a trusted-host interface, not a sandbox for Python callers.
"""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Callable
from uuid import uuid4

from experiment.autonomy_recording import AutonomyRecorder, canonical, make_manifest
from experiment.recorder import RecorderError
from village.autonomous_execution import ExecutionSettings, ExecutionPlan, ExecutionLedger, PreparedAttempt, RunnerSettings, execution_contract
from village.autonomous_openai import prepare_payload, parse_response
from village.participant_memory import MemoryStore, MemoryStoreError, Operation
from village.participation import (
    Continue, Dispatch, Eligibility, Finish, Participation, ParticipationError, Send, Wait,
)


@dataclass(frozen=True)
class ListMemory:
    """List full active snapshots visible to the bound participant."""


@dataclass(frozen=True)
class ReadMemory:
    """Retrieve a current visible record, never an audit revision."""
    record_id: str


@dataclass(frozen=True)
class CreateMemory:
    """Create free-form experience or personal working principles."""
    content: str
    label: str = ''
    visibility: str = 'personal'
    kind: str = 'experience'


@dataclass(frozen=True)
class ReviseMemory:
    """Replace owned content only if the observed revision is still current."""
    record_id: str
    expected_revision: int
    content: str
    label: str | None = None


@dataclass(frozen=True)
class DiscardMemory:
    """Remove an owned record from active retrieval, preserving operator evidence."""
    record_id: str
    expected_revision: int


@dataclass(frozen=True)
class PublishMemory:
    """Copy an owned personal revision to a separately owned shared experience."""
    record_id: str
    expected_revision: int


ACTION_TYPES = {
    'continue': Continue, 'send': Send, 'wait': Wait, 'finish': Finish,
    'list_memory': ListMemory, 'read_memory': ReadMemory, 'create_memory': CreateMemory,
    'revise_memory': ReviseMemory, 'discard_memory': DiscardMemory, 'publish_memory': PublishMemory,
}
MEMORY_TYPES = (ListMemory, ReadMemory, CreateMemory, ReviseMemory, DiscardMemory, PublishMemory)


def encode_action(action: object) -> dict:
    """Encode a supported typed action without accepting actor or operation authority.

    Returns:
        A JSON-compatible action. Invalid fields remain visible for bounded rejection.
    """
    for name, cls in ACTION_TYPES.items():
        if type(action) is cls:
            return json.loads(canonical({'type': name, 'arguments': asdict(action)}))
    raise ParticipationError('Unsupported typed action.')


def decode_action(value: dict) -> object:
    """Decode recorded action data for verification, without performing any effects."""
    args = dict(value['arguments'])
    if value['type'] == 'send' and isinstance(args.get('recipients'), list):
        args['recipients'] = tuple(args['recipients'])
    return ACTION_TYPES[value['type']](**args)


@dataclass(frozen=True)
class SessionRequest:
    """Opaque host authority plus the exact immutable observation delivered to an executor."""
    ticket: Dispatch
    observation_json: str

    @property
    def context(self) -> dict:
        """Return a fresh decoded observation so callers cannot mutate retained evidence."""
        return json.loads(self.observation_json)


class SessionResourceError(RuntimeError):
    """A required complete observation cannot be delivered within the declared cap."""


class AutonomousSession:
    """Own action ordering and stop on any uncertain storage or recording boundary."""

    def __init__(self, root: str | Path, store: MemoryStore, participants: tuple[str, ...],
                 task: str, *, max_requests: int, max_concurrent: int | None = None,
                 max_context_bytes: int = 1000000, max_action_bytes: int = 100000,
                 execution: ExecutionSettings | ExecutionPlan | None = None, runner: RunnerSettings | None = None):
        """Create a recorded session over an explicitly supplied memory store.

        Args:
            root: New evidence bundles are created here under fresh run identities.
            store: Exclusively coordinated existing memory, retained across sessions.
            participants: Host-authorized roster for this task.
            task: Exact task text, without imposed personas or summaries.
            max_requests: Total request reservations, not an API-token budget.
            max_concurrent: Scripted limit, or the limit declared in runner settings.
            max_context_bytes: Canonical UTF-8 cap, never silently truncated.
            max_action_bytes: Canonical UTF-8 action cap before effects.
            execution: Optional explicit provider contract. None retains scripted behavior.
            runner: Optional concurrent runner contract, requiring execution settings.
        Why:
            One owner makes memory commitment, recording, and notification ordering
            explicit while preserving the independent participation state machine.
        """
        if runner is not None and (not isinstance(runner, RunnerSettings) or execution is None):
            raise ValueError('Runner settings require a provider execution contract.')
        if execution is not None:
            limit = runner.max_concurrent if runner else 1
            if not isinstance(execution, (ExecutionSettings, ExecutionPlan)) or max_concurrent not in (None, limit):
                raise ValueError('Concurrency must match the declared execution mode.')
            max_concurrent = limit
        self._execution_settings = execution
        self._runner_settings = runner
        self._runner_started = False
        self._now = 0.0
        self._ledger = ExecutionLedger(execution, participants) if execution else None
        self._execution_plan = self._ledger.plan if self._ledger else None
        self._provider_attempts = {}
        self._runtime = Participation(participants, task, max_requests=max_requests,
                                      max_concurrent=max_concurrent)
        self._store = store
        self._participants = participants
        self._memory = {actor: store.for_participant(actor) for actor in participants}
        initial = {r.record_id: asdict(r) for view in self._memory.values() for r in view.list_records()}
        sources = {}
        for key in initial:
            audit = store.inspect(key)[-1]
            sources[key] = dict(source_record_id=audit.source_record_id, source_revision=audit.source_revision)
        manifest = make_manifest(task=task, participants=participants, max_requests=max_requests,
                                 max_concurrent=len(participants) if max_concurrent is None else max_concurrent,
                                 max_context_bytes=max_context_bytes, max_action_bytes=max_action_bytes,
                                 store_id=store.store_id, lineage_id=store.lineage_id,
                                 memory_limits=asdict(store.limits),
                                 initial_records=[initial[k] for k in sorted(initial)],
                                 initial_retained_bytes=store.retained_bytes, initial_sources=sources,
                                 execution=execution_contract(execution) if execution else None,
                                 runner=asdict(runner) if runner else None,
                                 participant_specific=isinstance(execution, ExecutionPlan))
        self._recorder = AutonomyRecorder(root, manifest)
        self._manifest = manifest
        self._requests: dict[str, SessionRequest] = {}
        self._results: dict[str, list[dict]] = {actor: [] for actor in participants}
        self._broken = False
        self._append('session_started', {'initial_records_sha256': manifest['initial_records_sha256']})

    @property
    def execution_settings(self) -> ExecutionSettings | ExecutionPlan | None:
        return self._execution_settings

    @property
    def participants(self) -> tuple[str, ...]:
        return self._participants

    def participant_execution(self, actor_id: str):
        """Return immutable model settings for a host-authorized participant.

        Why:
            Preparation and response limits must resolve the same participant identity.
        """
        if self._execution_plan is None:
            raise ParticipationError('Scripted sessions have no execution configuration.')
        return self._execution_plan.participants[actor_id]

    @property
    def runner_settings(self) -> RunnerSettings | None:
        return self._runner_settings

    @property
    def next_deadline(self) -> float | None:
        return self._runtime.next_deadline

    def start_runner(self) -> None:
        """Record the single fresh runner start before permitting concurrent dispatch.

        Returns:
            None. Reusing a runner session is rejected without restoring any budget.
        Why:
            Interrupted sessions are evidence, not implicitly resumable provider work.
        """
        if self._runner_settings is None or self._runner_started or self.termination is not None:
            raise ParticipationError('Runner requires a fresh declared session.')
        self._append('runner_started', {})
        self._runner_started = True

    @property
    def bundle_path(self) -> Path:
        return self._recorder.bundle_path

    @property
    def termination(self):
        return self._runtime.termination

    @property
    def ready(self) -> tuple[str, ...]:
        return tuple(actor for actor in self._runtime.ready
                     if self._runner_settings is None or not self._ledger.deferred(actor))

    def status(self, actor_id: str):
        """Return public participation and eligibility, excluding private context."""
        return self._runtime.status(actor_id)

    def _append(self, kind: str, payload: dict, request: SessionRequest | None = None,
                operation_id: str | None = None, actor_id: str | None = None) -> None:
        """Persist evidence or latch an unrecoverable stop before returning to a caller."""
        try:
            self._recorder.append(kind, payload,
                                  actor_id=request.ticket.actor_id if request else actor_id,
                                  request_id=request.ticket.request_id if request else None,
                                  operation_id=operation_id)
        except (RecorderError, OSError, UnicodeError, ValueError):
            self._broken = True
            self._runtime.stop()
            raise

    def _states(self) -> list[dict]:
        """Return only public states for exact transition evidence."""
        return [asdict(self._runtime.status(a)) for a in self._participants]

    def dispatch(self, actor_id: str | None = None) -> SessionRequest:
        """Prepare, bound, record, then deliver one immutable executor observation.

        Args:
            actor_id: Controlled actor choice, or None for fair scheduling.
        Returns:
            Host-issued request carrying current principles and historical tool results.
        Why:
            Memory retrieval is opt-in except current own principles. Neither a failed
            preparation nor an oversized context is mislabeled as delivered.
        """
        if self._runner_settings is not None:
            if not self._runner_started or not self.ready or actor_id is not None and actor_id != self.ready[0]:
                raise ParticipationError('Runner dispatch requires the next admitted fair participant.')
            actor_id = self.ready[0]
        base = self._runtime.preview(actor_id)
        actor_id = self.ready[0] if actor_id is None else actor_id
        try:
            principles = asdict(self._memory[actor_id].principles())
        except MemoryStoreError:
            self.stop('memory_read_failed')
            raise
        context = dict(participation=asdict(base), available_actions=list(ACTION_TYPES),
                       principles=principles, principles_role='editable_participant_guidance',
                       memory_results=self._results[actor_id],
                       memory_results_role='historical_deliveries_not_current_memory',
                       limits=self._manifest['limits'])
        if self._ledger is not None:
            context['execution_resources'] = self._ledger.for_participant(actor_id)
        serialized = canonical(context)
        size = len(serialized.encode('utf-8'))
        self._append('request_prepared', {'observation': json.loads(serialized), 'context_bytes': size},
                     actor_id=actor_id)
        if size > self._manifest['limits']['max_context_bytes']:
            self._runtime.make_unavailable(actor_id, Eligibility.RESOURCE_EXHAUSTED)
            self._append('participant_unavailable', {'reason': 'context_limit', 'states': self._states()},
                         actor_id=actor_id)
            raise SessionResourceError('Complete context exceeds the declared byte limit.')
        ticket = self._runtime.dispatch(actor_id)
        request = SessionRequest(ticket, serialized)
        self._append('request_dispatched', {'observation': request.context}, request)
        self._requests[ticket.request_id] = request
        return request

    def complete(self, request: SessionRequest, action: object) -> dict:
        """Apply one typed action after durable intent and return its host-side outcome.

        Args:
            request: Exact outstanding session-issued ticket and observation.
            action: One participant-selected action without host identity fields.
        Returns:
            Independent host outcome. Participant exposure occurs only through a later
            recorded observation, which may instead contain bounded resource feedback.
        Why:
            Claims reject duplicates before storage. Confirmed shared commits notify
            peers before the claimed request is resolved and termination is considered.
        """
        if (not isinstance(request, SessionRequest)
                or self._requests.get(request.ticket.request_id) != request):
            raise ParticipationError('Unknown or altered session request.')
        encoded = encode_action(action)
        if self.execution_settings is not None:
            pending = self._provider_attempts.get(request.ticket.request_id)
            if pending is None or pending['stage'] != 'authorized' or encoded != pending['action']:
                raise ParticipationError('Provider action lacks recorded response authority.')
        action = decode_action(encoded)
        self._runtime.claim(request.ticket)
        operation_id = str(uuid4())
        size = len(canonical(encoded).encode('utf-8'))
        # Oversized inputs are rejected without retaining unbounded private content.
        intent = encoded if size <= self._manifest['limits']['max_action_bytes'] else None
        self._append('action_requested', {'action': intent, 'action_bytes': size}, request, operation_id)
        change = None
        if intent is None:
            result = {'outcome': 'action_limit', 'persistence': 'unchanged'}
        elif isinstance(action, MEMORY_TYPES):
            result, change = self._memory_action(request, action, operation_id)
        else:
            result = asdict(self._runtime.resolve(request.ticket, action))
        self._append('action_result', {'result': result, 'change': change}, request, operation_id)
        if intent is None or isinstance(action, MEMORY_TYPES):
            delivery = result
            if len(canonical(delivery).encode('utf-8')) > self._manifest['limits']['max_context_bytes']:
                delivery = {'outcome': 'result_context_limit', 'persistence': result.get('persistence', 'unchanged')}
            queued = dict(operation_id=operation_id, request_id=request.ticket.request_id, result=delivery)
            self._append('memory_result_queued', queued, request, operation_id)
            self._results[request.ticket.actor_id].append(queued)
            if result.get('outcome') == 'storage_failed':
                self.stop('memory_storage_failed')
            elif change is not None and change['record']['visibility'] == 'shared':
                record = change['record']
                self._append('shared_change', {'key': record['record_id'], 'revision': record['revision']},
                             request, operation_id)
                self._runtime.notify_shared_change(record['record_id'], record['revision'])
            self._runtime.resolve(request.ticket, Continue())
        del self._requests[request.ticket.request_id]
        self._append('request_resolved', {'states': self._states(),
                     'termination': self.termination.value if self.termination else None}, request, operation_id)
        if self.execution_settings is not None:
            del self._provider_attempts[request.ticket.request_id]
        return json.loads(canonical(result))

    @property
    def execution_usage(self) -> dict | None:
        """Return recorded execution accounting without granting authority to reset it."""
        return self._ledger.snapshot() if self._ledger else None

    def _check_provider_request(self, request: SessionRequest) -> None:
        """Validate session-owned request identity before provider events or resolution."""
        if (self.execution_settings is None or not isinstance(request, SessionRequest)
                or self._requests.get(request.ticket.request_id) != request):
            raise ParticipationError('Unknown provider request.')

    def prepare_provider_attempt(self, request: SessionRequest) -> PreparedAttempt | None:
        """Record complete input and reserve resources before permitting one SDK submission.

        Returns:
            An immutable attempt, or None after recorded admission denial and resolution.
        Why:
            The session owns accounting and identities so replacing a driver cannot
            restore exhausted allowances or execute an already submitted request twice.
        """
        self._check_provider_request(request)
        if self.termination is not None or request.ticket.request_id in self._provider_attempts:
            raise ParticipationError('Stopped or already prepared request.')
        body = prepare_payload(request.context, request.ticket.actor_id, self.participant_execution(request.ticket.actor_id))
        serialized = canonical(body)
        size = len(serialized.encode('utf-8'))
        self._append('provider_request_prepared', {'body': body, 'input_bytes': size}, request)
        reason = self._ledger.denial(request.ticket.actor_id, size)
        if reason:
            self._append('provider_admission_denied', {'reason': reason, 'usage': self.execution_usage}, request)
            self._resolve_without_action(request, reason, Eligibility.RESOURCE_EXHAUSTED)
            return None
        prepared = PreparedAttempt(request, str(uuid4()), serialized)
        self._ledger.reserve(request.ticket.actor_id, prepared.attempt_id)
        self._provider_attempts[request.ticket.request_id] = dict(prepared=prepared, stage='submitted')
        self._append('provider_attempt_started', {'usage': self.execution_usage}, request, prepared.attempt_id)
        return prepared

    def finish_provider_attempt(self, prepared: PreparedAttempt, *, response_text: str | None = None,
                                error: str | None = None, before_action: Callable[[], None] | None = None) -> dict:
        """Record a provider terminal outcome before authorizing an action or non-action.

        Args:
            prepared: Exact outstanding attempt authority, never a provider tool-call ID.
            response_text: Complete successful HTTP response body, including malformed JSON.
            error: Bounded transport failure category when no complete response was received.
            before_action: Optional coordinator stop/deadline check after response recording.
        Returns:
            Host disposition and any applied action result. No provider retry is initiated.
        Why:
            Usage evidence and side effects are distinct. Late responses can account
            usage but cannot act after stopping, and unknown usage retains its reservation.
        """
        if not isinstance(prepared, PreparedAttempt):
            raise ParticipationError('Invalid provider attempt.')
        request = prepared.request
        self._check_provider_request(request)
        pending = self._provider_attempts.get(request.ticket.request_id)
        if pending is None or prepared != pending['prepared'] or pending['stage'] != 'submitted':
            raise ParticipationError('Unknown or already settled provider attempt.')
        if ((response_text is None) == (error is None) or response_text is not None and not isinstance(response_text, str)
                or error is not None and error not in ('timeout', 'provider_error', 'interrupted')):
            raise ValueError('Exactly one bounded provider outcome is required.')
        parsed = parse_response(response_text) if error is None else dict(outcome=error, usage=None, action=None)
        self._ledger.settle(prepared.attempt_id, parsed['usage'])
        if error is None:
            self._append('provider_response', {'response_text': response_text, 'interpretation': parsed,
                         'usage': self.execution_usage}, request, prepared.attempt_id)
        else:
            self._append('provider_failed', {'category': error, 'usage': self.execution_usage}, request, prepared.attempt_id)
        pending['stage'] = 'responded'
        if parsed['usage'] is None:
            self.stop('provider_usage_unknown')
            outcome = 'usage_unknown'
        elif parsed['usage']['completion_tokens'] > self.participant_execution(request.ticket.actor_id).max_completion_tokens:
            self.stop('provider_limit_violation')
            outcome = 'provider_limit_violation'
        else:
            if before_action is not None and self.termination is None:
                before_action()
            outcome = 'stopped' if self.termination is not None else parsed['outcome']
        if outcome == 'action':
            pending.update(stage='authorized', action=parsed['action'])
            result = self.complete(request, decode_action(parsed['action']))
        else:
            eligibility = Eligibility.PROVIDER_FAILED if parsed['usage'] is None else Eligibility.AVAILABLE
            self._resolve_without_action(request, outcome, eligibility, prepared.attempt_id)
            result = None
        return {'outcome': outcome, 'request_id': request.ticket.request_id, 'action_result': result}

    def cancel_unsubmitted_attempt(self, prepared: PreparedAttempt) -> None:
        """Drain a stopped runner's admitted attempt that never reached a worker.

        Args:
            prepared: Exact host authority retained before network worker submission.
        Returns:
            None. Attempt counts stay consumed, but known-unsent exposure is released.
        Why:
            A stop during durable preparation differs from uncertain remote cancellation.
            Only the trusted coordinator can assert that no worker received this attempt.
        """
        self._check_provider_request(prepared.request)
        pending = self._provider_attempts.get(prepared.request.ticket.request_id)
        if (self._runner_settings is None or self.termination is None or pending is None
                or pending['prepared'] != prepared or pending['stage'] != 'submitted'):
            raise ParticipationError('Only a stopped, unsubmitted runner attempt can be cancelled.')
        self._ledger.settle(prepared.attempt_id, {'input_tokens': 0, 'completion_tokens': 0})
        pending['stage'] = 'responded'
        self._append('provider_not_submitted', {'usage': self.execution_usage}, prepared.request, prepared.attempt_id)
        self._resolve_without_action(prepared.request, 'stopped', Eligibility.AVAILABLE, prepared.attempt_id)

    def _resolve_without_action(self, request: SessionRequest, reason: str,
                                eligibility: Eligibility, attempt_id: str | None = None) -> None:
        """Drain a request without inventing model intent, preserving operational feedback."""
        self._runtime.resolve_without_action(request.ticket, reason, eligibility)
        self._append('request_without_action', {'reason': reason, 'eligibility': eligibility.value,
                     'states': self._states(), 'termination': self.termination.value if self.termination else None},
                     request, attempt_id)
        del self._requests[request.ticket.request_id]
        self._provider_attempts.pop(request.ticket.request_id, None)

    def _memory_action(self, request: SessionRequest, action: object, operation_id: str) -> tuple[dict, dict | None]:
        """Execute through the bound memory interface and retain any confirmed audit change.

        Returns:
            Private tool result plus operator-only mutation evidence, or explicit failure.
        Why:
            Audit snapshots explain discard and publication but never enter tool results.
        """
        view = self._memory[request.ticket.actor_id]
        operation = Operation(operation_id, self._manifest['run_id'], request.ticket.request_id)
        result = None
        try:
            if isinstance(action, ListMemory):
                return {'status': 'listed', 'records': [asdict(r) for r in view.list_records()]}, None
            if isinstance(action, ReadMemory):
                return asdict(view.read(action.record_id)), None
            args = asdict(action)
            if isinstance(action, CreateMemory):
                result = view.create(operation=operation, **args)
            elif isinstance(action, ReviseMemory):
                result = view.revise(operation=operation, **args)
            elif isinstance(action, DiscardMemory):
                result = view.discard(operation=operation, **args)
            else:
                result = view.publish(operation=operation, **args)
            change = None
            if result.outcome == 'completed':
                change = asdict(self._store.inspect(result.receipt.record_id)[-1])
            return asdict(result), change
        except ValueError:
            return dict(outcome='invalid_request', persistence='unchanged'), None
        except MemoryStoreError:
            return dict(outcome='storage_failed', persistence=result.persistence if result else 'unchanged',
                        receipt=asdict(result.receipt) if result and result.receipt else None), None

    def advance(self, now: float) -> None:
        """Advance explicit scheduler time and record any resulting public state change."""
        if self._runner_settings is not None and not self._runner_started:
            raise ParticipationError('Runner clock requires a recorded start.')
        self._runtime.advance(now)
        self._now = now
        self._append('clock_advanced', {'now': now, 'states': self._states()})
        if self._runner_settings is not None and now >= self._runner_settings.max_duration_seconds:
            self.stop('duration_limit')

    def stop(self, reason: str = 'operator_stop') -> None:
        """Stop future effects with a bounded operational category, preserving open requests."""
        allowed = ('operator_stop', 'memory_read_failed', 'memory_storage_failed',
                   'provider_usage_unknown', 'provider_limit_violation')
        if self._runner_settings is not None and self._now >= self._runner_settings.max_duration_seconds:
            allowed += ('duration_limit',)
        if reason not in allowed:
            raise ValueError('Unsupported stop reason.')
        self._runtime.stop()
        self._append('session_stopped', {'reason': reason, 'states': self._states()})

    def finalize(self) -> None:
        """Finalize drained terminated evidence, separately from any task-quality outcome."""
        if self._broken or self.termination is None or self._runtime.outstanding:
            raise ParticipationError('Finalization requires a healthy, drained terminal session.')
        self._append('session_finished', {'termination': self.termination.value, 'states': self._states()})
        self._recorder.finalize(self.termination.value)

    def close(self) -> None:
        """Close evidence without finalizing or closing the caller-owned memory store."""
        self._recorder.close()
