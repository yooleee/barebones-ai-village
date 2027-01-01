"""Participant configuration verified at the HTTP and durable evidence boundaries."""

from contextlib import contextmanager
from dataclasses import replace
import json
from threading import Event

import httpx
from openai import OpenAI
import pytest

from experiment.inspection import inspect_run_bundle
from village.autonomous_execution import (
    ExecutionPlan, ParticipantExecutionSettings, SessionExecutionLimits, RunnerSettings,
)
from village.autonomous_openai import OpenAIActionAdapter
from village.autonomous_runner import AutonomousRunner
from village.autonomous_session import AutonomousSession
from village.participant_memory import MemoryStore, StoreLimits


def configuration():
    """Use deliberately unequal offline settings to expose accidental uniform accounting."""
    return ExecutionPlan(SessionExecutionLimits('simulated', 8, 1024), {
        'a': ParticipantExecutionSettings('offline-a', 128, 5, 4, 100000),
        'b': ParticipantExecutionSettings('offline-b', 256, 9, 4, 100000, 'low'),
    })


def reply(name='finish', arguments=None, *, tokens=8, usage=True, model='reported-snapshot'):
    """Return a simulated completion, with an independently declared reported model."""
    return dict(id='offline', object='chat.completion', created=1, model=model,
        choices=[dict(index=0, finish_reason='tool_calls', message=dict(role='assistant', content=None,
            tool_calls=[dict(id='call', type='function', function=dict(name=name,
                arguments=json.dumps(arguments if arguments is not None else {'note': None})))]))],
        usage=dict(prompt_tokens=30, completion_tokens=tokens, total_tokens=30+tokens) if usage else None)


@contextmanager
def running(tmp_path, transport, *, plan=None, roster=('a', 'b'), max_requests=8, runner=True):
    """Provide real storage, coordinator and SDK clients, replacing only HTTP transport."""
    plan = plan or configuration()
    with MemoryStore.create(tmp_path/'memory.sqlite', lineage_id='test', participants=roster,
                            limits=StoreLimits(10000, 1000000)) as store:
        session = AutonomousSession(tmp_path/'runs', store, roster, 'Task', max_requests=max_requests,
            execution=plan, runner=RunnerSettings(2, 60) if runner else None)
        try:
            with OpenAI(api_key='offline-only', http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
                adapters = {actor: OpenAIActionAdapter(client, settings) for actor, settings in plan.participants.items()}
                yield session, store, adapters
        finally:
            session.close()


def events(session):
    return [json.loads(line) for line in (session.bundle_path/'events.jsonl').read_text().splitlines()]


def assert_valid(session, store):
    report = inspect_run_bundle(session.bundle_path, memory_store=store)
    assert report.valid, report.to_dict()
    return report


def test_concurrent_participants_route_frozen_settings_and_settle_unequal_reservations(tmp_path):
    # A's HTTP call stays open until B sends a second request. B's first settlement
    # must release 256, not A's 128, and caller map mutations must not change routing.
    a_started, b_again = Event(), Event()
    sent = {'a': [], 'b': []}
    def transport(request):
        body = json.loads(request.content)
        actor = json.loads(body['messages'][1]['content'])['participant_id']
        sent[actor].append((body, request.extensions['timeout']))
        if actor == 'a':
            a_started.set()
            assert b_again.wait(5)
            result = reply()
        elif len(sent['b']) == 1:
            assert a_started.wait(5)
            result = reply('continue', tokens=20)
        else:
            b_again.set()
            result = reply(tokens=20)
        return httpx.Response(200, json=result)
    source = dict(configuration().participants)
    plan = ExecutionPlan(configuration().limits, source)
    source['a'] = source['b']
    with running(tmp_path, transport, plan=plan) as (session, store, adapters):
        driver = AutonomousRunner(session, adapters)
        adapters['a'] = adapters['b']
        assert driver.run().termination == 'all_finished'
        for actor, model, cap, timeout in [('a', 'offline-a', 128, 5), ('b', 'offline-b', 256, 9)]:
            for body, network_timeout in sent[actor]:
                assert (body['model'], body['max_completion_tokens'], network_timeout['read']) == (model, cap, timeout)
                assert body.get('reasoning_effort') == ('low' if actor == 'b' else None)
        first = next(e for e in events(session) if e['kind'] == 'provider_response')
        assert first['actor_id'] == 'b'
        assert first['payload']['usage']['held_completion_tokens'] == 128
        usage = session.execution_usage
        assert usage['known_completion_tokens'] == 48
        assert usage['participants']['a']['known_completion_tokens'] == 8
        assert usage['participants']['b']['known_completion_tokens'] == 40
        assert usage['held_completion_tokens'] == 0
        assert assert_valid(session, store).schema_version == '2.3.0'


@pytest.mark.parametrize('keys', [('a',), ('a', 'b', 'extra')])
def test_execution_assignments_must_exactly_cover_the_authorized_roster(tmp_path, keys):
    # A typo must not silently inherit defaults or create a participant with memory access.
    base = configuration()
    plan = ExecutionPlan(base.limits, {a: base.participants['a'] for a in keys})
    with MemoryStore.create(tmp_path/'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(10000, 1000000)) as store:
        with pytest.raises(ValueError, match='roster'):
            AutonomousSession(tmp_path/'runs', store, ('a', 'b'), 'Task', max_requests=4, execution=plan)
        assert not (tmp_path/'runs').exists()
        assert store.retained_bytes == 0


@pytest.mark.parametrize('mismatch', ['missing', 'extra', 'settings', 'transport'])
def test_adapter_bindings_fail_before_runner_start_or_submission(tmp_path, mismatch):
    # Configuration equality includes model, timeout and limits, not just the adapter type.
    def transport(_request):
        pytest.fail('Invalid binding reached HTTP.')
    with running(tmp_path, transport) as (session, store, adapters):
        if mismatch == 'missing':
            del adapters['b']
        elif mismatch == 'extra':
            adapters['extra'] = adapters['a']
        elif mismatch == 'transport':
            # An independent reviewer found that matching settings alone admitted
            # an object unable to send, consuming a reservation before it failed.
            from types import SimpleNamespace
            adapters['a'] = SimpleNamespace(settings=session.participant_execution('a'))
        else:
            adapters['a'] = adapters['b']
        with pytest.raises(ValueError):
            AutonomousRunner(session, adapters)
        assert [e['kind'] for e in events(session)] == ['session_started']
        assert session.execution_usage['attempts'] == {'a': 0, 'b': 0}
        assert store.retained_bytes == 0


def test_unequal_reservation_pressure_defers_without_spending_a_request(tmp_path):
    # The shared 264 allowance cannot reserve 128+256 together, but after A spends
    # 8 it can reserve B's 256. Deferral must preserve B's only remaining request.
    plan = replace(configuration(), limits=SessionExecutionLimits('simulated', 2, 264))
    seen = []
    def transport(request):
        seen.append(json.loads(request.content)['model'])
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport, plan=plan, max_requests=2) as (session, store, adapters):
        assert AutonomousRunner(session, adapters).run().termination == 'all_finished'
        assert seen == ['offline-a', 'offline-b']
        saved = events(session)
        b_dispatch = next(e['event_index'] for e in saved if e['kind'] == 'request_dispatched' and e['actor_id'] == 'b')
        a_response = next(e['event_index'] for e in saved if e['kind'] == 'provider_response' and e['actor_id'] == 'a')
        assert b_dispatch > a_response
        assert not any(e['kind'] == 'provider_admission_denied' for e in saved)
        assert session.execution_usage['known_completion_tokens'] == 16
        assert_valid(session, store)


def test_each_participant_hits_its_own_attempt_limit_in_single_step_execution(tmp_path):
    # The new plan also works without the concurrent runner. A's exhausted allowance
    # must not prevent B from consuming its independently declared second attempt.
    from village.autonomous_execution import ProviderExecution
    base = configuration()
    plan = replace(base, participants={'a': replace(base.participants['a'], max_attempts=1),
                                      'b': replace(base.participants['b'], max_attempts=2)})
    calls = []
    def transport(request):
        calls.append(json.loads(request.content)['model'])
        return httpx.Response(200, json=reply('continue'))
    with running(tmp_path, transport, plan=plan, runner=False) as (session, store, adapters):
        driver = ProviderExecution(session, adapters)
        assert driver.step('a')['outcome'] == 'action'
        assert driver.step('a')['outcome'] == 'admission_denied'
        assert driver.step('b')['outcome'] == 'action'
        assert driver.step('b')['outcome'] == 'action'
        assert driver.step('b')['outcome'] == 'admission_denied'
        assert session.termination.value == 'unavailable'
        assert calls == ['offline-a', 'offline-b', 'offline-b']
        session.finalize()
        assert_valid(session, store)


def test_unknown_usage_keeps_the_affected_participants_actual_reservation(tmp_path):
    # The larger reservation is unknown after a completed HTTP response. It must
    # retain 256, not a uniform cap, while the late smaller call still reports usage.
    from threading import Barrier
    both = Barrier(2, timeout=5)
    def transport(request):
        model = json.loads(request.content)['model']
        both.wait()
        return httpx.Response(200, json=reply(usage=model != 'offline-b'))
    with running(tmp_path, transport) as (session, store, adapters):
        assert AutonomousRunner(session, adapters).run().termination == 'stopped'
        usage = session.execution_usage
        assert usage['held_completion_tokens'] == 256
        assert usage['unknown_usage_attempts'] == 1
        assert usage['participants']['b']['held_completion_tokens'] == 256
        assert usage['participants']['a']['held_completion_tokens'] == 0
        assert usage['participants']['a']['known_completion_tokens'] == 8
        assert_valid(session, store)


def test_same_model_participants_keep_distinct_principles_memory_and_usage(tmp_path):
    # Reusing a model or client must not merge participant-owned memory or contexts.
    base = configuration()
    plan = replace(base, participants={a: replace(c, model='same-model') for a, c in base.participants.items()})
    seen = {'a': [], 'b': []}
    def transport(request):
        context = json.loads(json.loads(request.content)['messages'][1]['content'])
        actor, observation = context['participant_id'], context['observation']
        seen[actor].append(observation)
        if len(seen[actor]) == 1:
            result = reply('create_memory', dict(content=f'{actor}_PRIVATE', label='', visibility='personal', kind='principles'))
        else:
            assert observation['principles']['record']['content'] == f'{actor}_PRIVATE'
            other = 'b' if actor == 'a' else 'a'
            assert f'{other}_PRIVATE' not in json.dumps(observation)
            result = reply()
        return httpx.Response(200, json=result)
    with running(tmp_path, transport, plan=plan) as (session, store, adapters):
        assert AutonomousRunner(session, adapters).run().termination == 'all_finished'
        records = [store.for_participant(a).list_records() for a in ('a', 'b')]
        assert [len(r) for r in records] == [1, 1]
        assert [r[0].owner_id for r in records] == ['a', 'b']
        assert records[0][0].record_id != records[1][0].record_id
        assert session.execution_usage['attempts'] == {'a': 2, 'b': 2}
        assert session.execution_usage['participants']['a']['known_completion_tokens'] == 16
        assert session.execution_usage['participants']['b']['known_completion_tokens'] == 16
        assert_valid(session, store)


def test_participant_input_limit_does_not_apply_to_peers(tmp_path):
    # Full prepared request bytes are checked against A's cap, not B's larger cap.
    base = configuration()
    plan = replace(base, participants=dict(base.participants) | {'a': replace(base.participants['a'], max_input_bytes=1)})
    calls = []
    def transport(request):
        calls.append(json.loads(request.content)['model'])
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport, plan=plan) as (session, store, adapters):
        assert AutonomousRunner(session, adapters).run().termination == 'unavailable'
        assert calls == ['offline-b']
        assert session.execution_usage['attempts'] == {'a': 0, 'b': 1}
        assert_valid(session, store)


def test_response_is_checked_against_its_own_completion_cap(tmp_path):
    # A's 129 tokens exceed its 128 cap even though B allows 256. The selected
    # memory action must never execute and inspection must use A's bound settings.
    def transport(request):
        if json.loads(request.content)['model'] == 'offline-a':
            return httpx.Response(200, json=reply('create_memory', dict(content='Forbidden', label='',
                visibility='personal', kind='experience'), tokens=129))
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport) as (session, store, adapters):
        assert AutonomousRunner(session, adapters).run().termination == 'stopped'
        assert store.retained_bytes == 0
        assert any(e['kind'] == 'session_stopped' and e['payload']['reason'] == 'provider_limit_violation' for e in events(session))
        assert_valid(session, store)


@pytest.mark.parametrize('cause', ['operator', 'duration'])
def test_stop_during_response_recording_preserves_participant_usage_without_effects(tmp_path, monkeypatch, cause):
    # Carry forward the independently discovered stop race at the new configuration
    # boundary. No action may begin after a stop/deadline arrives during response fsync.
    import os
    now = [100.0]
    def transport(_request):
        return httpx.Response(200, json=reply('create_memory', dict(content='After stop', label='',
            visibility='personal', kind='experience')))
    base = configuration()
    plan = replace(base, participants={'a': base.participants['a']})
    with running(tmp_path, transport, plan=plan, roster=('a',)) as (session, store, adapters):
        driver = AutonomousRunner(session, adapters, clock=lambda: now[0])
        fsync = os.fsync
        def stop_on_response(fd):
            fsync(fd)
            if events(session)[-1]['kind'] == 'provider_response':
                if cause == 'operator':
                    driver.request_stop()
                else:
                    now[0] = 160
        monkeypatch.setattr(os, 'fsync', stop_on_response)
        assert driver.run().termination == 'stopped'
        assert store.retained_bytes == 0
        assert not any(e['kind'] == 'action_requested' for e in events(session))
        assert session.execution_usage['participants']['a'] == dict(held_completion_tokens=0,
            known_input_tokens=30, known_completion_tokens=8, unknown_usage_attempts=0)
        assert_valid(session, store)


@pytest.mark.parametrize('tamper', ['assignment', 'requested_model', 'reservation', 'participant_usage', 'response_identity'])
def test_inspector_rejects_rehashed_participant_configuration_contradictions(tmp_path, tamper):
    # Checksums alone do not prove that a request used its participant's contract.
    # Raw reported model identifiers are evidence, not aliases silently substituted
    # for the configured request model.
    from threading import Barrier
    from experiment.recorder import content_sha256
    both = Barrier(2, timeout=5)
    def transport(_request):
        both.wait()
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport) as (session, store, adapters):
        AutonomousRunner(session, adapters).run()
        assert_valid(session, store)
        saved = events(session)
        manifest_path = session.bundle_path/'manifest.json'
        manifest = json.loads(manifest_path.read_text())
        responses = [e for e in saved if e['kind'] == 'provider_response']
        assert all(json.loads(e['payload']['response_text'])['model'] == 'reported-snapshot' for e in responses)
        if tamper == 'assignment':
            manifest['execution']['settings']['participants']['a']['model'] = 'other-model'
        elif tamper == 'requested_model':
            prepared = next(e for e in saved if e['kind'] == 'provider_request_prepared')
            prepared['payload']['body']['model'] = 'other-model'
        elif tamper == 'reservation':
            started = next(e for e in saved if e['kind'] == 'provider_attempt_started' and e['actor_id'] == 'b')
            started['payload']['usage']['held_completion_tokens'] = 128
        elif tamper == 'participant_usage':
            responses[0]['payload']['usage']['participants'][responses[0]['actor_id']]['known_completion_tokens'] = 0
        else:
            responses[0]['operation_id'] = responses[1]['operation_id']
        previous = None
        for index, event in enumerate(saved):
            event.pop('sha256')
            event.update(event_index=index, previous_sha256=previous)
            event['sha256'] = content_sha256(event)
            previous = event['sha256']
        (session.bundle_path/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in saved))
        manifest['lifecycle'].update(event_count=len(saved), last_event_sha256=previous)
        manifest_path.write_text(json.dumps(manifest))
        assert inspect_run_bundle(session.bundle_path).status.value == 'invalid'
