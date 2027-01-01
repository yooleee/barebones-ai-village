"""Own provider-free participant state and visibility for an independent runtime.

The future executor must call this boundary serially, even when provider requests
overlap. Dispatch tickets bind results to immutable observations. This module does
not call providers, persist memory, or write canonical research records.
"""

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from uuid import uuid4


class ParticipationError(ValueError):
    """Reject an invalid runtime request without changing participant state."""


class State(str, Enum):
    """Participation intent, separate from provider/resource eligibility."""

    READY = "ready"
    RUNNING = "running"
    WAITING = "waiting"
    FINISHED = "finished"


class Eligibility(str, Enum):
    """Whether infrastructure permits another request, independent of intent."""

    AVAILABLE = "available"
    PROVIDER_FAILED = "provider_failed"
    RESOURCE_EXHAUSTED = "resource_exhausted"


class Termination(str, Enum):
    """Execution closure, never an artifact approval or task-quality judgment."""

    ALL_FINISHED = "all_finished"
    QUIESCENT = "quiescent"
    UNAVAILABLE = "unavailable"
    REQUEST_LIMIT = "request_limit"
    STOPPED = "stopped"


@dataclass(frozen=True)
class Status:
    """Public participant state without private notes or wait conditions."""

    actor_id: str
    state: State
    eligibility: Eligibility


@dataclass(frozen=True)
class Continue:
    """Continue private work, optionally retaining a model-authored session note."""

    note: str | None = None


@dataclass(frozen=True)
class Finish:
    """Finish participation, optionally retaining a private assessment, not a vote."""

    note: str | None = None


@dataclass(frozen=True)
class Send:
    """Publish content to named recipients, or broadcast when recipients is None."""

    content: str
    recipients: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Wait:
    """Wait for a sender, a shared key, or any incoming event when neither is set.

    An optional absolute deadline uses the runtime's explicit monotonic time.
    Sender and shared_key are alternatives, not an implicit AND/OR expression.
    """

    sender: str | None = None
    shared_key: str | None = None
    deadline: float | None = None


@dataclass(frozen=True)
class Message:
    """Attributed immutable delivery, also retained in its sender's session context."""

    message_id: str
    sender: str
    recipients: tuple[str, ...]
    content: str
    source_request_id: str


@dataclass(frozen=True)
class SharedChange:
    """Notification of a public revision, without loading or mutating memory."""

    key: str
    revision: int


@dataclass(frozen=True)
class ActionResult:
    """Explicit action acceptance and any published message, not a durable record."""

    accepted: bool
    reason: str | None = None
    message: Message | None = None


@dataclass(frozen=True)
class Observation:
    """Immutable task and private context supplied for one request.

    Events retain the full visible session history. new_events is the suffix since
    the previous dispatch. cursor is a recipient-local delivery count, not a global
    event index that could expose private activity. now uses the runtime clock.
    """

    task: str
    private_notes: tuple[str, ...]
    events: tuple[Message | SharedChange, ...]
    new_events: tuple[Message | SharedChange, ...]
    cursor: int
    feedback: str | None
    roster: tuple[Status, ...]
    remaining_requests: int
    now: float


@dataclass(frozen=True)
class Dispatch:
    """Runtime-issued authority for one participant result, never model-supplied."""

    request_id: str
    actor_id: str
    observation: Observation


@dataclass
class _Participant:
    notes: list[str] = field(default_factory=list)
    outstanding: Dispatch | None = None
    claimed: bool = False
    events: list[Message | SharedChange] = field(default_factory=list)
    seen: int = 0
    feedback: str | None = None
    state: State = State.READY
    wait: Wait | None = None
    eligibility: Eligibility = Eligibility.AVAILABLE
    last_dispatch: int = 0


class Participation:
    """Serialize participant transitions independently of provider scheduling."""

    def __init__(self, participants: tuple[str, ...], task: str, *, max_requests: int,
                 max_concurrent: int | None = None, external_wakeups: bool = False):
        """Create session state for a roster and task under a request-count bound.

        Args:
            participants: Distinct runtime-owned participant identities.
            task: Authoritative task text delivered unchanged.
            max_requests: Maximum number of dispatches, including future retries.
            max_concurrent: Maximum outstanding requests, defaulting to roster size.
            external_wakeups: Whether a declared external source can deliver shared
                changes. Without it, only participants and wait timers can progress.

        Why:
            Explicit inputs keep this boundary independent of configuration and SDKs.
        """
        if (not isinstance(participants, tuple) or not participants
                or any(not isinstance(actor, str) or not actor.strip() for actor in participants)
                or len(set(participants)) != len(participants)):
            raise ParticipationError("A nonempty, distinct roster is required.")
        if not isinstance(task, str) or not task.strip():
            raise ParticipationError("Task must be nonempty text.")
        if type(max_requests) is not int or max_requests < 1:
            raise ParticipationError("Request limit must be a positive integer.")
        if max_concurrent is not None and (type(max_concurrent) is not int or max_concurrent < 1):
            raise ParticipationError("Concurrency limit must be a positive integer.")
        if type(external_wakeups) is not bool:
            raise ParticipationError("External wakeups must be an explicit boolean.")
        self._participants = {actor: _Participant() for actor in participants}
        self._task = task
        self._max_requests = max_requests
        self._max_concurrent = len(participants) if max_concurrent is None else max_concurrent
        self._request_count = 0
        self._now = 0.0
        self._external_wakeups = external_wakeups
        self._termination: Termination | None = None
        self._shared_revisions: dict[str, int] = {}

    @property
    def termination(self) -> Termination | None:
        return self._termination

    @property
    def outstanding(self) -> tuple[Dispatch, ...]:
        return tuple(p.outstanding for p in self._participants.values() if p.outstanding is not None)

    @property
    def next_deadline(self) -> float | None:
        """Return the next available participant's absolute wake time, or None.

        Why:
            A host can block until useful work without polling or inspecting private state.
        """
        return min((p.wait.deadline for p in self._participants.values()
                    if p.eligibility is Eligibility.AVAILABLE and p.wait is not None
                    and p.wait.deadline is not None), default=None)

    @property
    def ready(self) -> tuple[str, ...]:
        """Return admissible actors in least-recently-dispatched order, roster-tied.

        Why:
            Default scheduling prevents starvation without waiting for a full roster
            cycle. Explicit dispatch(actor_id) lets a future executor replay a schedule.
        """
        if (self._termination is not None or self._request_count >= self._max_requests
                or len(self.outstanding) >= self._max_concurrent):
            return ()
        actors = [actor for actor, p in self._participants.items()
                  if p.state is State.READY and p.eligibility is Eligibility.AVAILABLE]
        return tuple(sorted(actors, key=lambda actor: self._participants[actor].last_dispatch))

    def status(self, actor_id: str) -> Status:
        """Return actor_id's public immutable state without revealing private context."""
        participant = self._participant(actor_id)
        return Status(actor_id, participant.state, participant.eligibility)

    def preview(self, actor_id: str | None = None) -> Observation:
        """Return the exact next observation without reserving or consuming context.

        Args:
            actor_id: Explicit ready actor, or the current fair scheduling choice.
        Returns:
            Immutable observation, subject to the same admission checks as dispatch.
        Why:
            Executors must measure and record context before claiming it was delivered.
        """
        if self._termination is not None:
            raise ParticipationError("Session is terminated.")
        if actor_id is None:
            if not self.ready:
                raise ParticipationError("No ready participant within request/concurrency limits.")
            actor_id = self.ready[0]
        participant = self._participant(actor_id)
        if participant.outstanding is not None:
            raise ParticipationError("Participant already has an outstanding request.")
        if participant.state is not State.READY:
            raise ParticipationError("Participant is not ready.")
        if participant.eligibility is not Eligibility.AVAILABLE:
            raise ParticipationError("Participant is unavailable.")
        if self._request_count >= self._max_requests:
            raise ParticipationError("Request limit reached.")
        if len(self.outstanding) >= self._max_concurrent:
            raise ParticipationError("Global concurrency limit reached.")
        observation = Observation(
            self._task, tuple(participant.notes), tuple(participant.events),
            tuple(participant.events[participant.seen:]), len(participant.events),
            participant.feedback, tuple(self.status(actor) for actor in self._participants),
            self._max_requests - self._request_count - 1, self._now,
        )
        return observation

    def dispatch(self, actor_id: str | None = None) -> Dispatch:
        """Reserve actor_id's request and return its immutable runtime-issued ticket.

        Why:
            Reservation precedes execution so overlapping calls cannot reuse a slot.
        """
        observation = self.preview(actor_id)
        actor_id = self.ready[0] if actor_id is None else actor_id
        participant = self._participant(actor_id)
        ticket = Dispatch(str(uuid4()), actor_id, observation)
        participant.outstanding = ticket
        participant.state = State.RUNNING
        participant.seen = len(participant.events)
        self._request_count += 1
        participant.last_dispatch = self._request_count
        return ticket

    def claim(self, ticket: Dispatch) -> None:
        """Claim an outstanding ticket once, before an executor performs external effects.

        Args:
            ticket: Exact host-issued request authority.
        Why:
            Claiming holds settlement open while storage and notification complete.
            A failed executor must stop, leaving the unresolved request observable.
        """
        participant = self._resolve_ticket(ticket)
        if self._termination is not None or participant.claimed:
            raise ParticipationError("Stopped or already claimed request.")
        participant.claimed = True

    def resolve(self, ticket: Dispatch, action: Continue | Send | Wait | Finish) -> ActionResult:
        """Resolve a claimed ticket after its external effects have been recorded.

        Returns:
            Action acceptance and in-memory effects, followed by terminal settlement.
        """
        participant = self._resolve_ticket(ticket)
        if not participant.claimed:
            raise ParticipationError("Request must be claimed before resolution.")
        participant.claimed = False
        return self._complete(ticket, action)

    def complete(self, ticket: Dispatch, action: Continue | Send | Wait | Finish) -> ActionResult:
        """Apply action from an outstanding ticket and return its acceptance/effects.

        Args:
            ticket: Exact runtime-issued dispatch, not an actor claimed in model text.
            action: Participant's requested next operation.

        Why:
            Matching the whole ticket rejects forged, stale, and duplicate results.
        """
        participant = self._resolve_ticket(ticket)
        if participant.claimed:
            raise ParticipationError("Claimed request requires explicit resolution.")
        return self._complete(ticket, action)

    def _complete(self, ticket: Dispatch, action: Continue | Send | Wait | Finish) -> ActionResult:
        """Apply a validated ticket's action and settle only after all effects are queued."""
        participant = self._resolve_ticket(ticket)
        participant.outstanding = None
        participant.state = State.READY
        if self._termination is not None:
            result = ActionResult(False, "Session stopped before the result could be applied.")
        elif isinstance(action, (Continue, Finish)):
            if action.note is not None and not isinstance(action.note, str):
                result = ActionResult(False, "Private notes must be text.")
            else:
                if action.note is not None:
                    participant.notes.append(action.note)
                if isinstance(action, Finish) and len(participant.events) == ticket.observation.cursor:
                    participant.state = State.FINISHED
                result = ActionResult(True)
        elif isinstance(action, Send):
            recipients = action.recipients
            if recipients is None:
                recipients = tuple(actor for actor in self._participants if actor != ticket.actor_id)
            if (not isinstance(action.content, str) or not action.content.strip()
                    or not isinstance(recipients, tuple)
                    or any(not isinstance(actor, str) or actor not in self._participants
                           for actor in recipients)
                    or len(set(recipients)) != len(recipients)
                    or (action.recipients is not None and not recipients)):
                result = ActionResult(False, "Message requires text and valid distinct recipients.")
            else:
                message = Message(str(uuid4()), ticket.actor_id, recipients,
                                  action.content, ticket.request_id)
                for actor in dict.fromkeys((ticket.actor_id, *recipients)):
                    self._deliver(actor, message)
                result = ActionResult(True, message=message)
        elif isinstance(action, Wait):
            if (action.sender is not None and (
                        not isinstance(action.sender, str) or action.sender not in self._participants
                        or action.sender == ticket.actor_id)
                    or action.shared_key is not None and (
                        not isinstance(action.shared_key, str) or not action.shared_key.strip()
                        or action.sender is not None)
                    or action.deadline is not None and not self._valid_time(action.deadline)):
                result = ActionResult(False, "Invalid wait condition.")
            else:
                # Match against the dispatch cursor, not arrival time at completion.
                # A reply may already be queued while the model is choosing to wait.
                pending = participant.events[ticket.observation.cursor:]
                expired = action.deadline is not None and action.deadline <= self._now
                if not expired and not any(self._matches(action, event, ticket.actor_id)
                                           for event in pending):
                    participant.state = State.WAITING
                    participant.wait = action
                result = ActionResult(True)
        else:
            result = ActionResult(False, "Unsupported participant action.")
        participant.feedback = result.reason
        self._settle()
        return result

    def stop(self) -> None:
        """Stop admission and future action effects, retaining outstanding request tickets.

        Why:
            Local stopping cannot establish cancellation or usage of remote requests.
            Their late success/failure can still resolve tickets without new effects.
        """
        if self._termination is None:
            self._termination = Termination.STOPPED

    def resolve_without_action(self, ticket: Dispatch, feedback: str,
                               eligibility: Eligibility = Eligibility.AVAILABLE) -> None:
        """Resolve a host-side failure or rejection without inventing participant intent.

        Args:
            ticket: Exact outstanding unclaimed request, including a late stopped one.
            feedback: Bounded host category supplied on the next observation.
            eligibility: Infrastructure availability after resolution.
        Why:
            Invalid responses, admission rejection and cancellation are not Continue
            or Finish actions. Resolution must also drain stopped network attempts.
        """
        participant = self._resolve_ticket(ticket)
        if participant.claimed or not isinstance(feedback, str) or not isinstance(eligibility, Eligibility):
            raise ParticipationError("Invalid non-action resolution.")
        participant.outstanding = None
        participant.state = State.READY
        participant.feedback = feedback
        participant.eligibility = eligibility
        self._settle()

    def fail(self, ticket: Dispatch) -> None:
        """Resolve ticket as provider failure, preserving unfinished participation.

        Why:
            Failure is not a model action or a completion declaration. Retry policy
            and recovery are intentionally outside this first execution boundary.
        """
        participant = self._resolve_ticket(ticket)
        participant.outstanding = None
        participant.state = State.READY
        participant.eligibility = Eligibility.PROVIDER_FAILED
        self._settle()

    def make_unavailable(self, actor_id: str, reason: Eligibility) -> None:
        """Mark idle actor_id unavailable for reason, retaining its participation state.

        Why:
            In-flight failures must resolve their ticket explicitly through fail().
        """
        participant = self._participant(actor_id)
        if self._termination is not None or participant.outstanding is not None:
            raise ParticipationError("Cannot change eligibility after termination or during a request.")
        if not isinstance(reason, Eligibility) or reason is Eligibility.AVAILABLE:
            raise ParticipationError("An unavailability reason is required.")
        participant.eligibility = reason
        self._settle()

    def notify_shared_change(self, key: str, revision: int) -> SharedChange:
        """Deliver a newer public key revision to the roster and return the notification.

        Args:
            key: Runtime-validated shared resource identity, never a private record.
            revision: Strictly increasing positive revision for this key.

        Why:
            The future storage boundary validates the mutation and permissions. This
            method only delivers its notification and cannot grant access to content.
        """
        if self._termination is not None:
            raise ParticipationError("Session is terminated.")
        if (not isinstance(key, str) or not key.strip() or type(revision) is not int
                or revision <= self._shared_revisions.get(key, 0)):
            raise ParticipationError("Invalid or stale shared revision.")
        event = SharedChange(key, revision)
        self._shared_revisions[key] = revision
        for actor in self._participants:
            self._deliver(actor, event)
        return event

    def advance(self, now: float) -> None:
        """Advance monotonic time to now and wake expired waits, without model calls.

        Why:
            An executor supplies time so timers can be tested without real sleeps.
        """
        if not self._valid_time(now) or now < self._now:
            raise ParticipationError("Invalid or decreasing runtime time.")
        if self._termination is not None:
            raise ParticipationError("Session is terminated.")
        self._now = now
        for participant in self._participants.values():
            if (participant.wait is not None and participant.wait.deadline is not None
                    and participant.wait.deadline <= now
                    and participant.eligibility is Eligibility.AVAILABLE):
                participant.state = State.READY
                participant.wait = None

    @staticmethod
    def _valid_time(value: float) -> bool:
        """Return whether value is finite nonnegative runtime time, excluding booleans."""
        try:
            return type(value) in (int, float) and isfinite(value) and value >= 0
        except OverflowError:
            return False

    @staticmethod
    def _matches(wait: Wait, event: Message | SharedChange, actor_id: str) -> bool:
        """Return whether an incoming event satisfies actor_id's wait predicate."""
        if isinstance(event, SharedChange):
            return wait.sender is None and (wait.shared_key is None or wait.shared_key == event.key)
        if wait.shared_key is not None:
            return False
        return event.sender != actor_id and (wait.sender is None or wait.sender == event.sender)

    def _deliver(self, actor_id: str, event: Message | SharedChange) -> None:
        """Queue event for actor_id and resolve a matching wait without dispatching."""
        participant = self._participants[actor_id]
        participant.events.append(event)
        if (participant.state is State.FINISHED or participant.wait is not None
                and self._matches(participant.wait, event, actor_id)):
            participant.state = State.READY
            participant.wait = None

    def _settle(self) -> None:
        """Latch closure only after in-flight work drains, preserving unresolved states."""
        participants = tuple(self._participants.values())
        if self._termination is not None or any(p.outstanding is not None for p in participants):
            return
        if all(p.state is State.FINISHED for p in participants):
            self._termination = Termination.ALL_FINISHED
        elif self._request_count >= self._max_requests:
            self._termination = Termination.REQUEST_LIMIT
        elif not any(p.state is State.READY and p.eligibility is Eligibility.AVAILABLE
                     for p in participants):
            waiting = [p for p in participants if p.state is State.WAITING
                       and p.eligibility is Eligibility.AVAILABLE]
            if any(p.wait.deadline is not None for p in waiting):
                return
            # Shared changes cannot satisfy a sender-only wait directly, but can
            # reopen a finished, available participant who may subsequently reply.
            external_can_wake = self._external_wakeups and any(
                p.eligibility is Eligibility.AVAILABLE and (
                    p.state is State.FINISHED
                    or p.state is State.WAITING and p.wait.sender is None
                ) for p in participants
            )
            if external_can_wake:
                return
            self._termination = (Termination.UNAVAILABLE
                                 if any(p.eligibility is not Eligibility.AVAILABLE for p in participants)
                                 else Termination.QUIESCENT)

    def _participant(self, actor_id: str) -> _Participant:
        """Resolve actor_id to owned state, rejecting unknown actors before mutation."""
        if not isinstance(actor_id, str) or actor_id not in self._participants:
            raise ParticipationError("Unknown participant.")
        return self._participants[actor_id]

    def _resolve_ticket(self, ticket: Dispatch) -> _Participant:
        """Return ticket's owner only if the entire runtime-issued request still matches."""
        if not isinstance(ticket, Dispatch):
            raise ParticipationError("Invalid dispatch ticket.")
        participant = self._participant(ticket.actor_id)
        if participant.outstanding != ticket:
            raise ParticipationError("Unknown or stale dispatch ticket.")
        return participant
