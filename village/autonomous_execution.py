"""Single-request execution and explicit reservations for autonomous participants.

Runner and single-step execution share session-owned accounting. Provider selection
remains explicit, and replacing a driver cannot reset resource limits.
"""

from dataclasses import asdict, dataclass
from collections.abc import Mapping
from types import MappingProxyType
from math import isfinite
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from village.autonomous_session import AutonomousSession, SessionRequest


@dataclass(frozen=True)
class ExecutionSettings:
    """Legacy uniform provider settings and enforceable admission limits.

    Completion accounting includes provider-reported completion usage, including
    reasoning where reported within that count. Input bytes are not billable tokens.
    Model/API compatibility and monetary pricing require separate live qualification.
    """
    mode: str
    model: str
    max_completion_tokens: int
    timeout_seconds: float
    max_attempts: int
    max_attempts_per_participant: int
    max_input_bytes: int
    completion_token_budget: int
    reasoning_effort: str | None = None

    def __post_init__(self):
        ParticipantExecutionSettings(self.model, self.max_completion_tokens, self.timeout_seconds,
                                     self.max_attempts_per_participant, self.max_input_bytes, self.reasoning_effort)
        SessionExecutionLimits(self.mode, self.max_attempts, self.completion_token_budget)


@dataclass(frozen=True)
class ParticipantExecutionSettings:
    """Fixed model, transport settings and admission limits for one participant."""
    model: str
    max_completion_tokens: int
    timeout_seconds: float
    max_attempts: int
    max_input_bytes: int
    reasoning_effort: str | None = None

    def __post_init__(self):
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError('Explicit model identity required.')
        for value in (self.max_completion_tokens, self.max_attempts, self.max_input_bytes):
            if type(value) is not int or value < 1:
                raise ValueError('Participant limits must be positive integers.')
        if (type(self.timeout_seconds) not in (int, float) or not isfinite(self.timeout_seconds)
                or self.timeout_seconds <= 0):
            raise ValueError('A finite positive timeout is required.')
        if self.reasoning_effort is not None and (not isinstance(self.reasoning_effort, str) or not self.reasoning_effort.strip()):
            raise ValueError('Reasoning effort must be an explicit string or None.')


@dataclass(frozen=True)
class SessionExecutionLimits:
    """Shared admission limits, separate from any participant's model identity."""
    mode: str
    max_attempts: int
    completion_token_budget: int

    def __post_init__(self):
        if self.mode not in ('simulated', 'live'):
            raise ValueError('Declare simulated or live transport explicitly.')
        for value in (self.max_attempts, self.completion_token_budget):
            if type(value) is not int or value < 1:
                raise ValueError('Session limits must be positive integers.')


@dataclass(frozen=True)
class ExecutionPlan:
    """Immutable participant assignments and shared limits, without credentials.

    The input mapping is copied and made read-only. Model identity never determines
    participant identity, memory ownership, or scheduling priority.
    """
    limits: SessionExecutionLimits
    participants: Mapping[str, ParticipantExecutionSettings]

    def __post_init__(self):
        if not isinstance(self.limits, SessionExecutionLimits) or not isinstance(self.participants, Mapping):
            raise ValueError('Explicit limits and a participant settings mapping are required.')
        copied = dict(self.participants)
        if not copied or any(not isinstance(a, str) or not a.strip()
                             or not isinstance(v, ParticipantExecutionSettings) for a, v in copied.items()):
            raise ValueError('Invalid participant execution assignment.')
        object.__setattr__(self, 'participants', MappingProxyType(copied))

    def to_dict(self) -> dict:
        """Return an independent JSON-ready configuration, excluding runtime clients."""
        return dict(limits=asdict(self.limits), participants={a: asdict(v) for a, v in self.participants.items()})


def resolve_execution(settings: ExecutionSettings | ExecutionPlan, participants) -> ExecutionPlan:
    """Resolve legacy uniform settings or validate an exact participant assignment.

    Args:
        settings: Caller configuration or decoded historical configuration.
        participants: Authorized participant IDs, independent of model identifiers.
    Returns:
        Immutable plan used by both old and new execution paths.
    Why:
        A shared execution path avoids two schedulers and accounting implementations.
    """
    if isinstance(settings, ExecutionSettings):
        participant = ParticipantExecutionSettings(settings.model, settings.max_completion_tokens,
            settings.timeout_seconds, settings.max_attempts_per_participant, settings.max_input_bytes, settings.reasoning_effort)
        return ExecutionPlan(SessionExecutionLimits(settings.mode, settings.max_attempts, settings.completion_token_budget),
                             {a: participant for a in participants})
    if not isinstance(settings, ExecutionPlan) or set(settings.participants) != set(participants):
        raise ValueError('Execution assignments must match the authorized roster exactly.')
    return settings


def read_execution_settings(value: dict, *, participant_specific: bool = False):
    """Decode version-selected settings without guessing the historical contract.

    Args:
        value: Recorded settings object.
        participant_specific: True only for the schema 2.3 settings shape.
    Returns:
        Validated configuration. Unknown fields or incomplete assignments are rejected.
    Why:
        Older recordings must not acquire new semantics from a changed default.
    """
    if not participant_specific:
        return ExecutionSettings(**value)
    if not isinstance(value, dict) or set(value) != {'limits', 'participants'} or not isinstance(value['participants'], dict):
        raise ValueError('Invalid participant execution contract.')
    return ExecutionPlan(SessionExecutionLimits(**value['limits']),
        {a: ParticipantExecutionSettings(**v) for a, v in value['participants'].items()})


def bind_adapters(session, adapters) -> Mapping:
    """Snapshot adapters and verify exact roster/settings agreement before execution.

    Args:
        session: Session whose immutable configuration is authoritative.
        adapters: Per-participant adapters for a plan, or one legacy uniform adapter.
    Returns:
        Read-only actor-to-adapter mapping. Clients remain caller-owned.
    Why:
        Routing must come from host identity, never a model-returned ID or mutable map.
    """
    settings = session.execution_settings
    if isinstance(settings, ExecutionPlan):
        if not isinstance(adapters, Mapping) or set(adapters) != set(settings.participants):
            raise ValueError('Adapter bindings must match the authorized roster exactly.')
        bound = dict(adapters)
        if any(getattr(bound[a], 'settings', None) != value for a, value in settings.participants.items()):
            raise ValueError('Adapter settings must match participant execution settings.')
    else:
        if settings is None or getattr(adapters, 'settings', None) != settings:
            raise ValueError('Adapter settings must match the recorded session contract.')
        bound = {a: adapters for a in session.participants}
    if any(not callable(getattr(adapter, 'send', None)) for adapter in bound.values()):
        raise ValueError('Each adapter binding requires a callable send transport.')
    return MappingProxyType(bound)


@dataclass(frozen=True)
class RunnerSettings:
    """Explicit concurrency and active scheduling duration, excluding network drain time."""
    max_concurrent: int
    max_duration_seconds: float

    def __post_init__(self):
        if type(self.max_concurrent) is not int or self.max_concurrent < 1:
            raise ValueError('A positive concurrent request limit is required.')
        if (type(self.max_duration_seconds) not in (int, float)
                or not isfinite(self.max_duration_seconds) or self.max_duration_seconds <= 0):
            raise ValueError('A finite positive scheduling duration is required.')


class ExecutionLedger:
    """Reserve output exposure before submission and never refund unknown usage."""

    def __init__(self, settings: ExecutionSettings | ExecutionPlan, participants):
        """Initialize an empty ledger for settings and the authorized participant roster.

        Why:
            The session retains this instance across individual execution drivers.
        """
        self.plan = resolve_execution(settings, participants)
        self.settings = self.plan.limits
        self._detailed = isinstance(settings, ExecutionPlan)
        self._usage = {a: dict(held_completion_tokens=0, known_input_tokens=0,
            known_completion_tokens=0, unknown_usage_attempts=0) for a in participants}
        self.attempts = {a: 0 for a in participants}
        self.held = self.input_tokens = self.completion_tokens = self.unknown = 0
        self._reservations = {}

    def denial(self, actor: str, input_bytes: int) -> str | None:
        """Return the first failed admission condition, or None without changing usage."""
        config = self.plan.participants[actor]
        if input_bytes > config.max_input_bytes:
            return 'provider_context_limit'
        if sum(self.attempts.values()) >= self.settings.max_attempts:
            return 'provider_attempt_limit'
        if self.attempts[actor] >= config.max_attempts:
            return 'participant_attempt_limit'
        if self.completion_tokens + self.held + config.max_completion_tokens > self.settings.completion_token_budget:
            return 'completion_allowance'
        return None

    def deferred(self, actor: str) -> bool:
        """Return whether active reservations, rather than spent allowance, block admission.

        Args:
            actor: Authorized participant whose attempt allowance is also checked.
        Returns:
            True only if another pending response could release enough allowance.
        Why:
            Waiting for capacity must not consume a request or make an actor unavailable.
        """
        return (self.denial(actor, 0) == 'completion_allowance'
                and any(r['state'] == 'pending' for r in self._reservations.values())
                and self.completion_tokens + sum(r['amount'] for r in self._reservations.values() if r['state'] == 'unknown')
                + self.plan.participants[actor].max_completion_tokens
                <= self.settings.completion_token_budget)

    def reserve(self, actor: str, attempt_id: str) -> None:
        """Reserve a single admitted attempt's entire completion allowance."""
        if attempt_id in self._reservations or self.denial(actor, 0) is not None:
            raise ValueError('Reused or inadmissible provider reservation.')
        amount = self.plan.participants[actor].max_completion_tokens
        self._reservations[attempt_id] = dict(actor=actor, amount=amount, state='pending')
        self.attempts[actor] += 1
        self.held += amount
        self._usage[actor]['held_completion_tokens'] += amount

    def settle(self, attempt_id: str, usage: dict | None) -> None:
        """Replace a reservation with reported usage, retaining unknown exposure in full."""
        reservation = self._reservations.get(attempt_id)
        if reservation is None or reservation['state'] != 'pending':
            raise ValueError('Unknown or already settled provider reservation.')
        reservation['state'] = 'unknown' if usage is None else 'settled'
        actor_usage = self._usage[reservation['actor']]
        if usage is None:
            self.unknown += 1
            actor_usage['unknown_usage_attempts'] += 1
        else:
            self.held -= reservation['amount']
            self.input_tokens += usage['input_tokens']
            self.completion_tokens += usage['completion_tokens']
            actor_usage['held_completion_tokens'] -= reservation['amount']
            actor_usage['known_input_tokens'] += usage['input_tokens']
            actor_usage['known_completion_tokens'] += usage['completion_tokens']

    def for_participant(self, actor: str) -> dict:
        """Expose applicable remaining allowances without another participant's private counts."""
        config = self.plan.participants[actor]
        return dict(max_input_bytes=config.max_input_bytes,
                    max_completion_tokens=config.max_completion_tokens,
                    session_attempts_remaining=max(0, self.settings.max_attempts - sum(self.attempts.values())),
                    participant_attempts_remaining=max(0, config.max_attempts - self.attempts[actor]),
                    completion_allowance_remaining=max(0, self.settings.completion_token_budget - self.completion_tokens - self.held))

    def snapshot(self) -> dict:
        """Return independent accounting data for a durable event or host inspection."""
        result = dict(attempts=dict(self.attempts), held_completion_tokens=self.held,
                    known_input_tokens=self.input_tokens, known_completion_tokens=self.completion_tokens,
                    unknown_usage_attempts=self.unknown)
        if self._detailed:
            result['participants'] = {a: dict(usage) for a, usage in self._usage.items()}
        return result


@dataclass(frozen=True)
class PreparedAttempt:
    """Host-bound authority for one prepared submission, separate from a model tool ID."""
    request: 'SessionRequest'
    attempt_id: str
    payload_json: str

    @property
    def payload(self):
        return json.loads(self.payload_json)


class ProviderExecution:
    """Execute one ready participant request without hidden retries or a session loop."""

    def __init__(self, session: 'AutonomousSession', adapter):
        """Bind session and adapter only when their declared execution settings agree."""
        self._adapters = bind_adapters(session, adapter)
        self.session = session
        self.adapter = adapter

    def step(self, actor_id: str | None = None) -> dict:
        """Run one admitted request and return its host-visible disposition.

        Args:
            actor_id: Explicit ready participant, or the session's fair default.
        Returns:
            Attempt disposition and any applied action result.
        Why:
            Only the session can authorize side effects. Recording errors are never
            caught as provider failures and cannot trigger a retry or a paid successor.
        """
        request = self.session.dispatch(actor_id)
        prepared = self.session.prepare_provider_attempt(request)
        if prepared is None:
            return {'outcome': 'admission_denied', 'request_id': request.ticket.request_id}
        try:
            response = self._adapters[request.ticket.actor_id].send(prepared.payload)
        except KeyboardInterrupt:
            self.session.finish_provider_attempt(prepared, error='interrupted')
            raise
        except Exception as exc:
            # Exception strings and HTTP error bodies can contain credentials or
            # unrelated private data. Persist only a bounded operational category.
            from openai import APITimeoutError
            category = 'timeout' if isinstance(exc, APITimeoutError) else 'provider_error'
            return self.session.finish_provider_attempt(prepared, error=category)
        return self.session.finish_provider_attempt(prepared, response_text=response)


def execution_contract(settings: ExecutionSettings | ExecutionPlan) -> dict:
    """Capture transport, SDK and capability identities without credentials or a model default."""
    import openai
    from experiment.recorder import content_sha256
    from village.autonomous_openai import ADAPTER_VERSION, CAPABILITY_INSTRUCTIONS, action_tools
    return dict(settings=settings.to_dict() if isinstance(settings, ExecutionPlan) else asdict(settings), adapter_version=ADAPTER_VERSION,
                sdk_version=openai.__version__, sdk_retries=0,
                instructions_sha256=content_sha256(CAPABILITY_INSTRUCTIONS),
                tools_sha256=content_sha256(action_tools()))


def validate_execution_contract(value: dict, *, participant_specific: bool = False) -> None:
    """Validate the versioned execution declaration independently of installed SDK version."""
    from experiment.recorder import content_sha256
    from village.autonomous_openai import ADAPTER_VERSION, CAPABILITY_INSTRUCTIONS, action_tools
    expected = {'settings', 'adapter_version', 'sdk_version', 'sdk_retries', 'instructions_sha256', 'tools_sha256'}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError('Invalid execution contract.')
    read_execution_settings(value['settings'], participant_specific=participant_specific)
    if (value['adapter_version'] != ADAPTER_VERSION or type(value['sdk_retries']) is not int
            or value['sdk_retries'] != 0 or not isinstance(value['sdk_version'], str) or not value['sdk_version']
            or value['instructions_sha256'] != content_sha256(CAPABILITY_INSTRUCTIONS)
            or value['tools_sha256'] != content_sha256(action_tools())):
        raise ValueError('Unsupported execution contract.')
