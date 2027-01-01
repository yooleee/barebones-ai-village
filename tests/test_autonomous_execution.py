"""Provider execution checked through real SDK serialization and isolated durable state."""

import json

import httpx
import pytest
from contextlib import contextmanager
from openai import OpenAI

from village.autonomous_openai import OpenAIActionAdapter, prepare_payload
from village.autonomous_execution import ExecutionSettings


def settings(**overrides):
    values = dict(mode='simulated', model='offline-test-model', max_completion_tokens=128, timeout_seconds=5,
                  max_attempts=8, max_attempts_per_participant=6,
                  max_input_bytes=100000, completion_token_budget=1024)
    return ExecutionSettings(**(values | overrides))


def reply(name='continue', arguments=None, *, usage=True):
    # Synthetic server output enters the real SDK at the HTTP boundary.
    return dict(id='chatcmpl-offline', object='chat.completion', created=1, model='offline-test-model',
                choices=[dict(index=0, finish_reason='tool_calls', message=dict(role='assistant', content=None,
                              tool_calls=[dict(id='call-offline', type='function',
                                               function=dict(name=name, arguments=json.dumps(arguments or {'note': None})))]))],
                usage=dict(prompt_tokens=30, completion_tokens=8, total_tokens=38) if usage else None)


def test_sdk_sends_exact_prepared_action_payload_without_legacy_prompts():
    # SDK formatting and defaults cannot silently change the recorded application body.
    observed = []
    def transport(request):
        observed.append(json.loads(request.content))
        return httpx.Response(200, json=reply())
    with OpenAI(api_key='offline-only', http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
        adapter = OpenAIActionAdapter(client, settings())
        payload = prepare_payload({'task': 'Test observation'}, 'a', settings())
        response = adapter.send(payload)
    assert observed == [payload]
    assert json.loads(response)['choices'][0]['message']['tool_calls'][0]['function']['name'] == 'continue'
    assert payload['parallel_tool_calls'] is False
    assert payload['tool_choice'] == 'required'
    assert all(t['function']['strict'] for t in payload['tools'])
    assert '[THINKING]' not in json.dumps(payload)


def test_model_selected_memory_action_reaches_next_exact_request(tmp_path):
    # HTTP output drives real memory and recording. The next call sees its private receipt.
    from village.autonomous_session import AutonomousSession
    from village.autonomous_execution import ProviderExecution
    from village.participant_memory import MemoryStore, StoreLimits
    sent = []
    def transport(request):
        body = json.loads(request.content)
        context = json.loads(body['messages'][1]['content'])['observation']
        sent.append(body)
        if len(sent) == 1:
            return httpx.Response(200, json=reply('create_memory', dict(content='remember', label='', visibility='personal', kind='experience')))
        key = context['memory_results'][0]['result']['receipt']['record_id']
        if len(sent) == 2:
            return httpx.Response(200, json=reply('read_memory', {'record_id': key}))
        if len(sent) == 3:
            record = context['memory_results'][-1]['result']['record']
            assert record['content'] == 'remember'
            return httpx.Response(200, json=reply('revise_memory', dict(record_id=key, expected_revision=record['revision'], content='revised', label=None)))
        return httpx.Response(200, json=reply('finish'))
    with MemoryStore.create(tmp_path/'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path/'runs', store, ('a',), 'Task', max_requests=5, execution=settings())
        with OpenAI(api_key='offline-only', http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
            driver = ProviderExecution(session, OpenAIActionAdapter(client, settings()))
            for _ in range(4):
                assert driver.step()['outcome'] == 'action'
        session.finalize()
        assert store.for_participant('a').list_records()[0].content == 'revised'
        recorded = [json.loads(line) for line in (session.bundle_path/'events.jsonl').read_text().splitlines()]
        assert [e['payload']['body'] for e in recorded if e['kind'] == 'provider_request_prepared'] == sent
        from experiment.inspection import inspect_run_bundle
        report = inspect_run_bundle(session.bundle_path)
        assert report.valid, report.to_dict()
        assert report.to_dict()['backend'] == 'openai_chat'
        assert report.to_dict()['execution_mode'] == 'simulated'


@contextmanager
def running(tmp_path, transport, *, config=None, participants=('a',), max_requests=1):
    """Provide the real session/store/SDK stack, substituting only HTTP transport."""
    from village.autonomous_session import AutonomousSession
    from village.autonomous_execution import ProviderExecution
    from village.participant_memory import MemoryStore, StoreLimits
    config = config or settings()
    with MemoryStore.create(tmp_path/'memory.sqlite', lineage_id='test', participants=participants,
                            limits=StoreLimits(10000, 1000000)) as store:
        session = AutonomousSession(tmp_path/'runs', store, participants, 'Task', max_requests=max_requests, execution=config)
        try:
            with OpenAI(api_key='offline-only', http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
                yield session, store, ProviderExecution(session, OpenAIActionAdapter(client, config))
        finally:
            session.close()


def events(session):
    return [json.loads(line) for line in (session.bundle_path/'events.jsonl').read_text().splitlines()]


def assert_valid(session, store=None):
    from experiment.inspection import inspect_run_bundle
    report = inspect_run_bundle(session.bundle_path, memory_store=store)
    assert report.valid, report.to_dict()
    return report


@pytest.mark.parametrize('scenario,expected', [
    ('multiple', 'invalid_response'), ('extra_authority', 'invalid_response'),
    ('duplicate_argument', 'invalid_response'), ('unicode', 'invalid_response'), ('refusal', 'refused'), ('truncated', 'truncated'),
])
def test_unusable_responses_resolve_without_actions_or_hidden_repair(tmp_path, scenario, expected):
    # These completed requests have usage, but no valid authority for a partial effect.
    body = reply('create_memory', dict(content='unexecuted', label='', visibility='personal', kind='experience'))
    message = body['choices'][0]['message']
    if scenario == 'multiple':
        message['tool_calls'] *= 2
    elif scenario == 'extra_authority':
        args = json.loads(message['tool_calls'][0]['function']['arguments'])
        args['actor_id'] = 'someone_else'
        message['tool_calls'][0]['function']['arguments'] = json.dumps(args)
    elif scenario == 'duplicate_argument':
        message['tool_calls'][0]['function']['arguments'] = '{"content":"one","content":"two"}'
    elif scenario == 'unicode':
        args = json.loads(message['tool_calls'][0]['function']['arguments'])
        args['content'] = chr(0xd800)
        message['tool_calls'][0]['function']['arguments'] = json.dumps(args)
    elif scenario == 'refusal':
        message['refusal'] = 'Declined'
    else:
        body['choices'][0]['finish_reason'] = 'length'
    calls = []
    def transport(request):
        calls.append(request)
        return httpx.Response(200, json=body)
    with running(tmp_path, transport) as (session, store, driver):
        assert driver.step()['outcome'] == expected
        assert len(calls) == 1
        assert store.retained_bytes == 0
        assert session.execution_usage['known_completion_tokens'] == 8
        assert not any(e['kind'] == 'action_requested' for e in events(session))
        session.finalize()
        assert_valid(session, store)


@pytest.mark.parametrize('overrides', [dict(max_input_bytes=1), dict(completion_token_budget=127)])
def test_complete_input_and_output_allowance_are_gated_before_submission(tmp_path, overrides):
    # These gates include instructions and schemas, rather than just observation text.
    def transport(_request):
        pytest.fail('A denied request reached HTTP.')
    with running(tmp_path, transport, config=settings(**overrides)) as (session, store, driver):
        assert driver.step()['outcome'] == 'admission_denied'
        assert session.execution_usage['attempts'] == {'a': 0}
        session.finalize()
        assert_valid(session)


def test_attempt_allowance_survives_driver_replacement_and_is_per_participant(tmp_path):
    # Replacing a driver cannot reset the session-owned ledger. B retains its own slot.
    from village.autonomous_execution import ProviderExecution
    calls = []
    def transport(request):
        calls.append(request)
        return httpx.Response(200, json=reply())
    with running(tmp_path, transport, config=settings(max_attempts=2, max_attempts_per_participant=1),
                 participants=('a', 'b'), max_requests=6) as (session, store, driver):
        assert driver.step('a')['outcome'] == 'action'
        replacement = ProviderExecution(session, driver.adapter)
        assert replacement.step('a')['outcome'] == 'admission_denied'
        assert replacement.step('b')['outcome'] == 'action'
        assert replacement.step('b')['outcome'] == 'admission_denied'
        assert len(calls) == 2
        assert session.execution_usage['held_completion_tokens'] == 0
        assert session.execution_usage['known_completion_tokens'] == 16
        session.finalize()
        assert_valid(session)


@pytest.mark.parametrize('failure', ['http_error', 'timeout', 'missing_usage', 'over_cap'])
def test_uncertain_or_excess_usage_stops_and_never_retries(tmp_path, failure):
    # Unknown external usage retains the full allowance. Error diagnostics stay out of evidence.
    calls = []
    def transport(request):
        calls.append(request)
        if failure == 'http_error':
            return httpx.Response(500, json={'error': {'message': 'DO_NOT_RECORD_DIAGNOSTIC'}})
        if failure == 'timeout':
            raise httpx.ReadTimeout('DO_NOT_RECORD_DIAGNOSTIC', request=request)
        body = reply('create_memory', dict(content='not applied', label='', visibility='personal', kind='experience'),
                     usage=failure != 'missing_usage')
        if failure == 'over_cap':
            body['usage'].update(completion_tokens=129, total_tokens=159)
        return httpx.Response(200, json=body)
    with running(tmp_path, transport, max_requests=5) as (session, store, driver):
        result = driver.step()
        assert result['outcome'] == ('provider_limit_violation' if failure == 'over_cap' else 'usage_unknown')
        assert len(calls) == 1
        assert store.retained_bytes == 0
        assert session.execution_usage['held_completion_tokens'] == (0 if failure == 'over_cap' else 128)
        assert 'DO_NOT_RECORD_DIAGNOSTIC' not in (session.bundle_path/'events.jsonl').read_text()
        session.finalize()
        assert_valid(session)


def test_late_success_records_usage_but_cannot_act_after_stop(tmp_path):
    # The callback represents an operator stop while the external request is in flight.
    def transport(_request):
        session.stop()
        return httpx.Response(200, json=reply('create_memory', dict(content='too late', label='', visibility='shared', kind='experience')))
    with running(tmp_path, transport, max_requests=3) as (session, store, driver):
        assert driver.step()['outcome'] == 'stopped'
        assert store.retained_bytes == 0
        assert session.execution_usage['known_completion_tokens'] == 8
        session.finalize()
        assert_valid(session)


@pytest.mark.parametrize('failed_kind,expected_calls', [
    ('provider_attempt_started', 0), ('provider_response', 1),
])
def test_recording_failure_prevents_submission_or_response_effects(tmp_path, monkeypatch, failed_kind, expected_calls):
    # Fsync is the actual durability boundary. No internal coordinator method is mocked.
    import os
    from experiment.inspection import inspect_run_bundle
    from experiment.recorder import RecorderWriteError
    calls = []
    def transport(request):
        calls.append(request)
        return httpx.Response(200, json=reply('create_memory', dict(content='not applied', label='', visibility='personal', kind='experience')))
    with running(tmp_path, transport) as (session, store, driver):
        original = os.fsync
        def fsync(fd):
            if events(session)[-1]['kind'] == failed_kind:
                raise OSError('simulated evidence disk failure')
            original(fd)
        monkeypatch.setattr(os, 'fsync', fsync)
        with pytest.raises(RecorderWriteError):
            driver.step()
        assert len(calls) == expected_calls
        assert store.retained_bytes == 0
        assert inspect_run_bundle(session.bundle_path).status.value == 'incomplete'


def test_provider_response_authority_cannot_be_forged_or_reused(tmp_path):
    # A script cannot bypass the provider path or resubmit an already reserved attempt.
    from dataclasses import replace
    from village.participation import Finish, ParticipationError
    def transport(_request):
        return httpx.Response(200, json=reply('finish'))
    with running(tmp_path, transport) as (session, store, driver):
        request = session.dispatch()
        with pytest.raises(ParticipationError):
            session.complete(request, Finish())
        prepared = session.prepare_provider_attempt(request)
        with pytest.raises(ParticipationError):
            session.prepare_provider_attempt(request)
        response = driver.adapter.send(prepared.payload)
        with pytest.raises(ParticipationError):
            session.finish_provider_attempt(replace(prepared, payload_json='{}'), response_text=response)
        assert session.finish_provider_attempt(prepared, response_text=response)['outcome'] == 'action'
        with pytest.raises(ParticipationError):
            session.finish_provider_attempt(prepared, response_text=response)
        session.finalize()
        assert_valid(session)


def test_principles_and_unaddressed_prose_do_not_leak_into_another_sdk_request(tmp_path):
    # The adapter receives per-participant context, not a combined provider conversation.
    sent = []
    def transport(request):
        body = json.loads(request.content)
        sent.append(body)
        if len(sent) == 1:
            response = reply('create_memory', dict(content='A_ONLY_GUIDANCE', label='', visibility='personal', kind='principles'))
            response['choices'][0]['message']['content'] = 'UNADDRESSED_PROSE'
            return httpx.Response(200, json=response)
        return httpx.Response(200, json=reply('finish'))
    with running(tmp_path, transport, participants=('a', 'b'), max_requests=4) as (session, store, driver):
        driver.step('a')
        driver.step('a')
        driver.step('b')
        assert 'A_ONLY_GUIDANCE' in json.dumps(sent[1])
        assert 'A_ONLY_GUIDANCE' not in json.dumps(sent[2])
        assert all('UNADDRESSED_PROSE' not in json.dumps(body) for body in sent)
        session.finalize()
        assert_valid(session, store)


@pytest.mark.parametrize('tamper', ['prepared_body', 'usage', 'action', 'missing_response', 'reservation'])
def test_saved_provider_evidence_rejects_rehashed_causal_contradictions(tmp_path, tamper):
    # Checksums alone cannot validate attribution, admission, or model-selected actions.
    from experiment.inspection import inspect_run_bundle
    from experiment.recorder import content_sha256
    def transport(_request):
        return httpx.Response(200, json=reply('finish'))
    with running(tmp_path, transport) as (session, store, driver):
        driver.step()
        session.finalize()
        assert_valid(session)
        saved = events(session)
        if tamper == 'prepared_body':
            target = next(e for e in saved if e['kind'] == 'provider_request_prepared')
            target['payload']['body']['messages'][1]['content'] += 'unobserved information'
        elif tamper == 'usage':
            target = next(e for e in saved if e['kind'] == 'provider_response')
            target['payload']['usage']['known_completion_tokens'] = 0
        elif tamper == 'action':
            target = next(e for e in saved if e['kind'] == 'action_requested')
            target['payload']['action']['type'] = 'continue'
        elif tamper == 'missing_response':
            saved = [e for e in saved if e['kind'] != 'provider_response']
        else:
            target = next(e for e in saved if e['kind'] == 'provider_attempt_started')
            target['payload']['usage']['held_completion_tokens'] = 0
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


def test_interruption_preserves_unknown_usage_and_drains_the_local_ticket(tmp_path):
    # Ctrl+C does not prove that the remote request was cancelled or free.
    def transport(_request):
        raise KeyboardInterrupt()
    with running(tmp_path, transport, max_requests=3) as (session, store, driver):
        with pytest.raises(KeyboardInterrupt):
            driver.step()
        assert session.execution_usage['unknown_usage_attempts'] == 1
        assert session.execution_usage['held_completion_tokens'] == 128
        session.finalize()
        assert_valid(session)
