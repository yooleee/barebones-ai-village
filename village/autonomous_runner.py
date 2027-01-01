"""Bounded concurrent network execution with one owner of all session effects.

Workers receive immutable prepared requests and return transport outcomes. Only the
calling thread touches SQLite, the participation kernel, accounting, and evidence.
Shutdown drains submitted calls. It cannot guarantee remote cancellation or a hard
process-exit deadline. The caller retains ownership of the SDK client and memory store.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, SimpleQueue
import signal
from threading import current_thread, main_thread
from time import monotonic

from village.autonomous_execution import bind_adapters
from village.autonomous_session import AutonomousSession, SessionResourceError


@dataclass(frozen=True)
class RunResult:
    """Host termination and recorded usage, without claiming task quality."""
    termination: str
    bundle_path: Path
    usage: dict


class AutonomousRunner:
    """Run a fresh declared session until termination, then drain and finalize it."""

    def __init__(self, session: AutonomousSession, adapter, *, clock=monotonic, wait_for_outcome=None):
        """Bind a session and matching adapter, with an injectable monotonic clock.

        Args:
            session: Fresh provider session with explicit RunnerSettings.
            adapter: Participant adapter mapping, or one legacy uniform adapter.
                Bound adapters must support overlapping sends when shared.
            clock: Monotonic seconds source. Tests can control elapsed time externally.
            wait_for_outcome: Optional queue/timeout wait function for virtual timer tests.
        Why:
            State stays on the caller's thread, preserving SQLite and recording order.
        """
        if session.runner_settings is None:
            raise ValueError('Runner requires declared scheduling and matching adapter settings.')
        self.session = session
        self._adapters = bind_adapters(session, adapter)
        self._clock = clock
        self._wait = wait_for_outcome or (lambda queue, timeout: queue.get(timeout=timeout))
        self._stop_requested = False
        # CPython's SimpleQueue.put is reentrant. A SIGINT handler may safely
        # wake a get interrupted on this same thread, unlike Queue's mutex.
        self._outcomes = SimpleQueue()
        self._used = False

    def request_stop(self) -> None:
        """Request graceful stop from any thread and wake the coordinator immediately.

        Returns:
            None. The coordinator records the stop before its next submission or effect.
        Why:
            A worker or operator must never mutate session state from another thread.
        """
        if not self._stop_requested:
            self._stop_requested = True
            self._outcomes.put(None)

    def _send(self, prepared) -> None:
        """Send once and queue a bounded outcome, without touching coordinated state."""
        try:
            response = self._adapters[prepared.request.ticket.actor_id].send(prepared.payload)
        except BaseException as exc:
            # Do not leak exception strings, response headers, or credentials into evidence.
            from openai import APITimeoutError
            category = ('interrupted' if isinstance(exc, (KeyboardInterrupt, SystemExit)) else
                        'timeout' if isinstance(exc, APITimeoutError) else 'provider_error')
            self._outcomes.put((prepared, None, category))
        else:
            self._outcomes.put((prepared, response, None))

    def _advance(self, origin: float) -> float:
        """Apply stop or elapsed time before any new submission or participant effect."""
        elapsed = self._clock() - origin
        if self.session.termination is None:
            if self._stop_requested:
                self.session.stop()
            else:
                self.session.advance(elapsed)
        return elapsed

    def _before_action(self, origin: float) -> None:
        """Recheck stop/deadline after durable response recording, before action admission.

        Args:
            origin: Monotonic runner start time.
        Returns:
            None. A newly observed stop is recorded before any action can be authorized.
        Why:
            Recording may take time or receive operator input. Successful response
            recording is not permission to begin a new action after that input.
        """
        if self._stop_requested:
            self.session.stop()
        else:
            elapsed = self._clock() - origin
            if elapsed >= self.session.runner_settings.max_duration_seconds:
                self.session.advance(elapsed)

    @contextmanager
    def _interrupts_as_stop(self):
        """Convert Ctrl+C to a stop request while protecting serialized state transitions.

        Why:
            An asynchronous exception halfway through recording could lose the outcome
            being drained. The main thread latches intent instead. Other threads use
            request_stop(), since Python only permits main-thread signal registration.
        """
        if current_thread() is not main_thread():
            yield
            return
        previous = signal.signal(signal.SIGINT, lambda *_: self.request_stop())
        try:
            yield
        finally:
            signal.signal(signal.SIGINT, previous)

    def run(self) -> RunResult:
        """Execute one bounded session on the calling thread and return final evidence.

        Returns:
            RunResult after all submitted calls drain and evidence is finalized.
        Why:
            Completion arrival order drives effects. There is no round barrier and no
            automatic restart. Storage/recording exceptions propagate with incomplete
            evidence, and workers can never apply late effects themselves.
        """
        if self._used:
            raise ValueError('A runner cannot be reused.')
        self._used = True
        self.session.start_runner()
        origin = self._clock()
        settings = self.session.runner_settings
        pending = {}
        try:
            with self._interrupts_as_stop(), ThreadPoolExecutor(max_workers=settings.max_concurrent) as workers:
                while self.session.termination is None or pending:
                    elapsed = self._advance(origin)
                    # Apply queued outcomes before filling free slots. Arrival order
                    # is serialized here and preserved by the evidence stream.
                    try:
                        outcome = self._outcomes.get_nowait()
                    except Empty:
                        outcome = None
                    if outcome is not None:
                        prepared, response, error = outcome
                        self._advance(origin)
                        self.session.finish_provider_attempt(prepared, response_text=response, error=error,
                                                             before_action=lambda: self._before_action(origin))
                        del pending[prepared.attempt_id]
                        continue
                    if self.session.termination is None and self.session.ready:
                        self._advance(origin)
                        if self.session.termination is not None:
                            continue
                        try:
                            request = self.session.dispatch()
                        except SessionResourceError:
                            continue
                        prepared = self.session.prepare_provider_attempt(request)
                        if prepared is not None:
                            self._advance(origin)
                            if self.session.termination is not None:
                                self.session.cancel_unsubmitted_attempt(prepared)
                                continue
                            pending[prepared.attempt_id] = prepared
                            # Submission follows durable admission. A submission failure
                            # leaves uncertain/incomplete evidence, never a free retry.
                            workers.submit(self._send, prepared)
                        continue
                    if self.session.termination is not None and not pending:
                        break
                    timeout = None
                    if self.session.termination is None:
                        deadline = self.session.next_deadline
                        wake_at = min(settings.max_duration_seconds,
                                      deadline if deadline is not None else settings.max_duration_seconds)
                        timeout = max(0, wake_at - elapsed)
                    try:
                        outcome = self._wait(self._outcomes, timeout)
                    except Empty:
                        continue
                    if outcome is not None:
                        prepared, response, error = outcome
                        self._advance(origin)
                        self.session.finish_provider_attempt(prepared, response_text=response, error=error,
                                                             before_action=lambda: self._before_action(origin))
                        del pending[prepared.attempt_id]
            self.session.finalize()
            return RunResult(self.session.termination.value, self.session.bundle_path, self.session.execution_usage)
        except BaseException:
            self.session.close()
            raise
