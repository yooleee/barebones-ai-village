"""Concurrent scheduling through real SQLite, recording, and SDK HTTP boundaries."""

from contextlib import contextmanager
import json
from threading import Event

import httpx
import pytest
from openai import OpenAI

from experiment.inspection import inspect_run_bundle
from village.autonomous_execution import ExecutionSettings, RunnerSettings
from village.autonomous_openai import OpenAIActionAdapter
from village.autonomous_runner import AutonomousRunner
from village.autonomous_session import AutonomousSession
from village.participant_memory import MemoryStore, StoreLimits


def reply(name='finish', arguments=None, *, usage=True):
    """Return a simulated HTTP completion, including provider-reported usage."""
    return dict(id='offline', object='chat.completion', created=1, model='offline',
                choices=[dict(index=0, finish_reason='tool_calls', message=dict(role='assistant', content=None,
                    tool_calls=[dict(id='call', type='function', function=dict(name=name,
                        arguments=json.dumps(arguments if arguments is not None else {'note': None})))]))],
                usage=dict(prompt_tokens=30, completion_tokens=8, total_tokens=38) if usage else None)


@contextmanager
def running(tmp_path, transport, *, participants=('a', 'b'), max_requests=8,
            concurrency=2, duration=60, clock=None, config=None, **session_options):
    """Substitute only the HTTP transport and optional clock at external boundaries."""
    execution = ExecutionSettings(**(dict(mode='simulated', model='offline', max_completion_tokens=128,
        timeout_seconds=5, max_attempts=8, max_attempts_per_participant=6,
        max_input_bytes=100000, completion_token_budget=1024) | (config or {})))
    with MemoryStore.create(tmp_path/'memory.sqlite', lineage_id='test', participants=participants,
                            limits=StoreLimits(10000, 1000000)) as store:
        session = AutonomousSession(tmp_path/'runs', store, participants, 'Task', max_requests=max_requests,
            execution=execution, runner=RunnerSettings(concurrency, duration), **session_options)
        try:
            with OpenAI(api_key='offline-only', http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
                runner = AutonomousRunner(session, OpenAIActionAdapter(client, execution),
                                          **({'clock': clock, 'wait_for_outcome': clock.wait} if clock else {}))
                yield runner, session, store
        finally:
            session.close()


def events(session):
    return [json.loads(line) for line in (session.bundle_path/'events.jsonl').read_text().splitlines()]


def assert_valid(session, store):
    report = inspect_run_bundle(session.bundle_path, memory_store=store)
    assert report.valid, report.to_dict()
    return report


def test_faster_participant_progresses_while_peer_request_is_outstanding(tmp_path):
    # A waits at the HTTP boundary until B reaches its second request. Serial or
    # round-barrier execution fails the event timeout instead of hanging the suite.
    a_started, b_continued = Event(), Event()
    counts = {'a': 0, 'b': 0}
    def transport(request):
        context = json.loads(json.loads(request.content)['messages'][1]['content'])
        actor = context['participant_id']
        counts[actor] += 1
        if actor == 'a':
            a_started.set()
            assert b_continued.wait(5)
        elif counts['b'] == 1:
            assert a_started.wait(5)
            return httpx.Response(200, json=reply('continue'))
        else:
            b_continued.set()
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport) as (runner, session, store):
        result = runner.run()
        assert result.termination == 'all_finished'
        assert counts == {'a': 1, 'b': 2}
        saved = events(session)
        first_a_response = next(e['event_index'] for e in saved if e['kind'] == 'provider_response' and e['actor_id'] == 'a')
        b_starts = [e['event_index'] for e in saved if e['kind'] == 'provider_attempt_started' and e['actor_id'] == 'b']
        assert b_starts[1] < first_a_response
        assert session.execution_usage['held_completion_tokens'] == 0
        assert session.execution_usage['known_completion_tokens'] == 24
        assert assert_valid(session, store).schema_version == '2.2.0'


def test_reserved_allowance_defers_dispatch_without_spending_another_request(tmp_path):
    # Only one reservation fits at a time, but two small actual responses fit.
    # The second actor must retain its sole remaining request until allowance is freed.
    seen = []
    def transport(request):
        actor = json.loads(json.loads(request.content)['messages'][1]['content'])['participant_id']
        seen.append(actor)
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport, max_requests=2,
                 config={'completion_token_budget': 136}) as (runner, session, store):
        assert runner.run().termination == 'all_finished'
        assert seen == ['a', 'b']
        saved = events(session)
        b_dispatch = next(e['event_index'] for e in saved if e['kind'] == 'request_dispatched' and e['actor_id'] == 'b')
        a_response = next(e['event_index'] for e in saved if e['kind'] == 'provider_response' and e['actor_id'] == 'a')
        assert a_response < b_dispatch
        assert not any(e['kind'] == 'provider_admission_denied' for e in saved)
        assert_valid(session, store)


class ManualClock:
    """Control elapsed time and idle timer sleeps without delaying the test process."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def wait(self, queue, timeout):
        from queue import Empty
        # Positive timer waits are only virtualized after the provider's wait
        # response has been applied. Other waits use the real outcome queue.
        if timeout is not None and timeout <= 10:
            self.sleeps.append(timeout)
            self.now += timeout
            raise Empty
        return queue.get(timeout=timeout)


def test_timed_wait_sleeps_until_deadline_then_resumes_with_elapsed_time(tmp_path):
    # A waiting participant remains eligible. An idle session must wake its timer
    # rather than declare quiescence or repeatedly dispatch it before the deadline.
    clock = ManualClock()
    seen = []
    def transport(request):
        observation = json.loads(json.loads(request.content)['messages'][1]['content'])['observation']
        seen.append(observation['participation']['now'])
        action = reply('wait', dict(sender=None, shared_key=None, deadline=10)) if len(seen) == 1 else reply()
        return httpx.Response(200, json=action)
    with running(tmp_path, transport, participants=('a',), clock=clock) as (runner, session, store):
        assert runner.run().termination == 'all_finished'
        assert seen == [0, 10]
        assert clock.sleeps == [10]
        assert_valid(session, store)


@pytest.mark.parametrize('cause', ['operator', 'duration', 'unknown_usage', 'interrupt'])
def test_stop_drains_overlapping_calls_without_applying_late_memory_actions(tmp_path, cause):
    # Both calls have been sent. A's failure/stop cannot discard B's usage or let
    # B's late valid tool call mutate memory. A barrier makes overlap deterministic.
    from threading import Barrier
    barrier = Barrier(2, timeout=5)
    clock = ManualClock()
    def transport(request):
        actor = json.loads(json.loads(request.content)['messages'][1]['content'])['participant_id']
        barrier.wait()
        if cause == 'operator':
            runner.request_stop()
        elif cause == 'duration':
            clock.now = 1060
        elif cause == 'interrupt':
            raise KeyboardInterrupt()
        # Either response stops the unknown-usage case, so arrival order is irrelevant.
        return httpx.Response(200, json=reply('create_memory', dict(content=actor, label='',
            visibility='personal', kind='experience'), usage=cause != 'unknown_usage'))
    with running(tmp_path, transport, clock=clock) as (runner, session, store):
        result = runner.run()
        assert result.termination == 'stopped'
        assert store.retained_bytes == 0
        assert not any(e['kind'] == 'action_requested' for e in events(session))
        unknown = cause in ('unknown_usage', 'interrupt')
        assert result.usage['held_completion_tokens'] == (256 if unknown else 0)
        assert result.usage['known_completion_tokens'] == (0 if unknown else 16)
        assert result.usage['unknown_usage_attempts'] == (2 if unknown else 0)
        assert_valid(session, store)


def test_idle_duration_limit_stops_without_waiting_for_a_later_participant_deadline(tmp_path):
    # Timer waits are participant choices, but cannot extend the host's active duration.
    clock = ManualClock()
    def transport(_request):
        return httpx.Response(200, json=reply('wait', dict(sender=None, shared_key=None, deadline=20)))
    with running(tmp_path, transport, participants=('a',), clock=clock, duration=10) as (runner, session, store):
        assert runner.run().termination == 'stopped'
        assert clock.sleeps == [10]
        assert session.execution_usage['attempts'] == {'a': 1}
        assert any(e['kind'] == 'session_stopped' and e['payload']['reason'] == 'duration_limit' for e in events(session))
        assert_valid(session, store)


@pytest.mark.parametrize('action,arguments,termination', [
    ('continue', {'note': None}, 'request_limit'),
    ('wait', {'sender': None, 'shared_key': None, 'deadline': None}, 'quiescent'),
])
def test_runner_closes_when_requests_end_or_all_participants_wait_without_a_trigger(tmp_path, action, arguments, termination):
    # The runner must not hang when there is no future event capable of useful work.
    def transport(_request):
        return httpx.Response(200, json=reply(action, arguments))
    with running(tmp_path, transport, max_requests=4) as (runner, session, store):
        assert runner.run().termination == termination
        assert_valid(session, store)


def test_stop_before_start_and_repeated_start_cannot_restart_a_session(tmp_path):
    # Neither the runner nor its session can be reused to restore spent allowances.
    def transport(_request):
        pytest.fail('Stopped session reached HTTP.')
    with running(tmp_path, transport) as (runner, session, store):
        runner.request_stop()
        assert runner.run().termination == 'stopped'
        assert session.execution_usage['attempts'] == {'a': 0, 'b': 0}
        with pytest.raises(ValueError):
            runner.run()
        from village.participation import ParticipationError
        with pytest.raises(ParticipationError):
            session.start_runner()
        assert_valid(session, store)


@pytest.mark.parametrize('stop', ['request', 'sigint'])
def test_stop_during_admission_records_unsent_attempt_without_network_or_unknown_usage(tmp_path, monkeypatch, stop):
    # Stop can arrive while durable admission is being written. A reservation is
    # not proof of HTTP submission, so this known-unsent attempt must be distinct.
    import os
    import signal
    original_handler = signal.getsignal(signal.SIGINT)
    calls = []
    def transport(request):
        calls.append(request)
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport, participants=('a',)) as (runner, session, store):
        fsync = os.fsync
        def stop_on_admission(fd):
            fsync(fd)
            if events(session)[-1]['kind'] == 'provider_attempt_started':
                if stop == 'request':
                    runner.request_stop()
                else:
                    signal.raise_signal(signal.SIGINT)
        monkeypatch.setattr(os, 'fsync', stop_on_admission)
        assert runner.run().termination == 'stopped'
        assert calls == []
        assert session.execution_usage['held_completion_tokens'] == 0
        assert session.execution_usage['unknown_usage_attempts'] == 0
        assert session.execution_usage['attempts'] == {'a': 1}
        assert any(e['kind'] == 'provider_not_submitted' for e in events(session))
        assert signal.getsignal(signal.SIGINT) is original_handler
        assert_valid(session, store)


def test_message_arriving_during_a_request_prevents_a_lost_wait_wakeup(tmp_path):
    # B's next HTTP call proves its send was applied while A was still running.
    # A's subsequent wait must notice that unread message and resume immediately.
    from threading import Barrier
    first_calls = Barrier(2, timeout=5)
    delivered = Event()
    counts = {'a': 0, 'b': 0}
    received = []
    def transport(request):
        context = json.loads(json.loads(request.content)['messages'][1]['content'])
        actor = context['participant_id']
        counts[actor] += 1
        if counts[actor] == 1:
            first_calls.wait()
            if actor == 'a':
                assert delivered.wait(5)
                return httpx.Response(200, json=reply('wait', dict(sender='b', shared_key=None, deadline=None)))
            return httpx.Response(200, json=reply('send', dict(content='For A', recipients=['a'])))
        if actor == 'b':
            delivered.set()
        else:
            received.extend(context['observation']['participation']['new_events'])
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport) as (runner, session, store):
        assert runner.run().termination == 'all_finished'
        assert counts == {'a': 2, 'b': 2}
        assert [event['content'] for event in received] == ['For A']
        assert_valid(session, store)


def test_shared_memory_wakes_inflight_wait_without_weakening_ownership_or_revisions(tmp_path):
    # A's shared commit happens during B's first request. Neither a stale owner
    # write nor a peer's write may replace it when the participants continue.
    from threading import Barrier
    first_calls = Barrier(2, timeout=5)
    committed = Event()
    counts = {'a': 0, 'b': 0}
    results = {}
    def transport(request):
        context = json.loads(json.loads(request.content)['messages'][1]['content'])
        actor, observation = context['participant_id'], context['observation']
        counts[actor] += 1
        count = counts[actor]
        if count == 1:
            first_calls.wait()
            if actor == 'a':
                action = reply('create_memory', dict(content='Shared fact', label='', visibility='shared', kind='experience'))
            else:
                assert committed.wait(5)
                action = reply('wait', dict(sender=None, shared_key=None, deadline=None))
        elif actor == 'a' and count == 2:
            committed.set()
            key = observation['memory_results'][-1]['result']['receipt']['record_id']
            action = reply('revise_memory', dict(record_id=key, expected_revision=2, content='Stale', label=None))
        elif actor == 'b' and count == 2:
            assert observation['participation']['new_events']
            action = reply('list_memory', {})
        elif actor == 'b' and count == 3:
            key = observation['memory_results'][-1]['result']['records'][0]['record_id']
            action = reply('revise_memory', dict(record_id=key, expected_revision=1, content='Not mine', label=None))
        else:
            results[actor] = observation['memory_results'][-1]['result']['outcome']
            action = reply()
        return httpx.Response(200, json=action)
    with running(tmp_path, transport) as (runner, session, store):
        assert runner.run().termination == 'all_finished'
        record = store.for_participant('a').list_records()[0]
        assert (record.content, record.revision, record.owner_id) == ('Shared fact', 1, 'a')
        assert results == {'a': 'stale_revision', 'b': 'not_owned'}
        assert_valid(session, store)


def test_recording_failure_during_overlapping_responses_leaves_incomplete_evidence(tmp_path, monkeypatch):
    # Real fsync failure is injected at the filesystem boundary. No response can
    # authorize a memory effect once its durable recording becomes uncertain.
    import os
    from threading import Barrier
    from experiment.recorder import RecorderWriteError
    calls = Barrier(2, timeout=5)
    def transport(_request):
        calls.wait()
        return httpx.Response(200, json=reply('create_memory', dict(content='No commit', label='', visibility='personal', kind='experience')))
    with running(tmp_path, transport) as (runner, session, store):
        fsync = os.fsync
        def fail_on_response(fd):
            if events(session)[-1]['kind'] == 'provider_response':
                raise OSError('Simulated storage failure')
            fsync(fd)
        monkeypatch.setattr(os, 'fsync', fail_on_response)
        with pytest.raises(RecorderWriteError):
            runner.run()
        assert store.retained_bytes == 0
        assert session.termination.value == 'stopped'
        assert not any(e['kind'] == 'action_requested' for e in events(session))
        assert inspect_run_bundle(session.bundle_path).status.value == 'incomplete'


@pytest.mark.parametrize('tamper', ['response_identity', 'reservation', 'duplicate_response',
                                  'missing_start', 'interrupted_application'])
def test_concurrent_evidence_rejects_rehashed_attribution_and_ordering_changes(tmp_path, tamper):
    # Re-signing a modified bundle bypasses checksum-only detection. The inspector
    # must still enforce the causal contract and serialized response application.
    from copy import deepcopy
    from threading import Barrier
    from experiment.recorder import content_sha256
    calls = Barrier(2, timeout=5)
    def transport(_request):
        calls.wait()
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport) as (runner, session, store):
        runner.run()
        assert_valid(session, store)
        saved = events(session)
        responses = [e for e in saved if e['kind'] == 'provider_response']
        if tamper == 'response_identity':
            responses[0]['operation_id'] = responses[1]['operation_id']
        elif tamper == 'reservation':
            started = [e for e in saved if e['kind'] == 'provider_attempt_started']
            started[1]['payload']['usage']['held_completion_tokens'] = 128
        elif tamper == 'duplicate_response':
            index = saved.index(responses[0])
            saved.insert(index + 1, deepcopy(responses[0]))
        elif tamper == 'missing_start':
            saved = [e for e in saved if e['kind'] != 'runner_started']
        else:
            index = saved.index(responses[0])
            clock = next(e for e in reversed(saved[:index]) if e['kind'] == 'clock_advanced')
            saved.insert(index + 1, deepcopy(clock))
        previous = None
        for index, event in enumerate(saved):
            event.pop('sha256')
            event.update(event_index=index, previous_sha256=previous)
            event['sha256'] = content_sha256(event)
            previous = event['sha256']
        (session.bundle_path/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in saved))
        path = session.bundle_path/'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['lifecycle'].update(event_count=len(saved), last_event_sha256=previous)
        path.write_text(json.dumps(manifest))
        assert inspect_run_bundle(session.bundle_path).status.value == 'invalid'


@pytest.mark.parametrize('cause', ['operator', 'duration'])
def test_stop_during_response_recording_prevents_action_authorization(tmp_path, monkeypatch, cause):
    # The independent review reproduced stop intent arriving during response fsync,
    # before action admission. Recording a response must not hide that stop boundary.
    import os
    clock = ManualClock()
    def transport(_request):
        return httpx.Response(200, json=reply('create_memory', dict(content='After stop', label='',
            visibility='personal', kind='experience')))
    with running(tmp_path, transport, participants=('a',), clock=clock) as (runner, session, store):
        fsync = os.fsync
        def stop_on_response(fd):
            fsync(fd)
            if events(session)[-1]['kind'] == 'provider_response':
                if cause == 'operator':
                    runner.request_stop()
                else:
                    clock.now = 1060
        monkeypatch.setattr(os, 'fsync', stop_on_response)
        assert runner.run().termination == 'stopped'
        assert store.retained_bytes == 0
        assert not any(e['kind'] == 'action_requested' for e in events(session))
        assert session.execution_usage['known_completion_tokens'] == 8
        assert session.execution_usage['held_completion_tokens'] == 0
        assert_valid(session, store)
