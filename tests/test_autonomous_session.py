"""Exercise the session boundary with real SQLite and durable local recording."""

from village.participant_memory import MemoryStore, StoreLimits
from village.participation import Continue, Finish
from village.autonomous_session import AutonomousSession, CreateMemory, ReadMemory, ReviseMemory


def test_retrieval_is_private_and_can_inform_a_later_revision(tmp_path):
    # A scripted participant uses a returned record, not a hidden host-side lookup.
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(10000, 1000000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Investigate', max_requests=12)
        first = session.dispatch('a')
        result = session.complete(first, CreateMemory('initial'))
        key = result['receipt']['record_id']
        session.complete(session.dispatch('a'), ReadMemory(key))
        request = session.dispatch('a')
        retrieved = request.context['memory_results'][-1]['result']['record']
        assert retrieved['content'] == 'initial'
        session.complete(request, ReviseMemory(key, retrieved['revision'], 'revised'))
        b = session.dispatch('b')
        assert b.context['memory_results'] == []
        assert b.context['principles'] == {'status': 'not_available', 'record': None}
        assert 'initial' not in b.observation_json
        session.complete(b, Finish())
        session.complete(session.dispatch('a'), Finish())
        session.finalize()
        assert store.for_participant('a').read(key).record.content == 'revised'
        assert_valid(session)


def test_finished_bundle_is_inspected_without_round_or_provider_claims(tmp_path):
    # Inspect saved files through the same public entry point used by the CLI.
    from experiment.inspection import inspect_run_bundle
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Investigate', max_requests=4)
        session.complete(session.dispatch(), Finish())
        session.finalize()
        report = inspect_run_bundle(session.bundle_path)
        assert report.valid, report.to_dict()
        assert report.to_dict()['backend'] == 'scripted'
        assert 'model_operations' not in report.to_dict()


def assert_valid(session):
    from experiment.inspection import inspect_run_bundle
    report = inspect_run_bundle(session.bundle_path)
    assert report.valid, report.to_dict()


def events(session):
    import json
    return [json.loads(line) for line in (session.bundle_path / 'events.jsonl').read_text().splitlines()]


def test_shared_commits_resume_waiters_before_request_limit_settlement(tmp_path):
    # B waits while A gets two consecutive requests. The shared commit wakes B.
    from village.participation import Wait, State, Termination
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Task', max_requests=3)
        session.complete(session.dispatch('b'), Wait())
        session.complete(session.dispatch('a'), Continue('investigating'))
        session.complete(session.dispatch('a'), CreateMemory('shared conclusion', visibility='shared'))
        assert session.status('b').state is State.READY
        assert session.termination is Termination.REQUEST_LIMIT
        session.finalize()
        kinds = [e['kind'] for e in events(session)]
        assert kinds.index('shared_change') < len(kinds) - 1
        assert_valid(session)


def test_principles_are_current_per_dispatch_and_persist_between_sessions(tmp_path):
    # Empty principles are present. Revising them cannot alter an outstanding ticket.
    from village.participant_memory import Operation
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(1000, 100000)) as store:
        key = store.for_participant('a').create('', Operation('seed', 'earlier', 'r'), kind='principles').receipt.record_id
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Task', max_requests=8)
        a = session.dispatch('a')
        b = session.dispatch('b')
        assert a.context['principles']['record']['content'] == ''
        assert b.context['principles']['status'] == 'not_available'
        session.complete(a, ReviseMemory(key, 1, 'Check claims'))
        a2 = session.dispatch('a')
        assert a.context['principles']['record']['revision'] == 1
        assert a2.context['principles']['record']['revision'] == 2
        session.complete(a2, Finish())
        session.complete(b, Finish())
        session.finalize()
        assert_valid(session)
        later = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Different task', max_requests=1)
        request = later.dispatch()
        assert request.context['principles']['record']['content'] == 'Check claims'
        assert request.context['memory_results'] == []
        later.complete(request, Finish())
        later.finalize()
        assert_valid(later)


def test_duplicate_forged_and_stopped_requests_cannot_write(tmp_path):
    # Authority comes from the issued immutable request, not actor fields in text.
    from dataclasses import replace
    import pytest
    from village.participation import ParticipationError
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Task', max_requests=8)
        request = session.dispatch('a')
        for forged in (replace(request, observation_json='{}'),
                       replace(request, ticket=replace(request.ticket, actor_id='b'))):
            with pytest.raises(ParticipationError):
                session.complete(forged, CreateMemory('forged'))
        session.complete(request, CreateMemory('allowed'))
        with pytest.raises(ParticipationError):
            session.complete(request, CreateMemory('duplicate'))
        late = session.dispatch('a')
        session.stop()
        with pytest.raises(ParticipationError):
            session.complete(late, CreateMemory('late'))
        assert [r.content for r in store.for_participant('a').list_records()] == ['allowed']
        session.close()
        from experiment.inspection import inspect_run_bundle
        assert inspect_run_bundle(session.bundle_path).status.value == 'incomplete'


def test_discard_removes_fresh_access_without_erasing_delivered_history(tmp_path):
    # A historical result remains labeled historical. Listing cannot recover audit text.
    from village.autonomous_session import DiscardMemory, ListMemory, PublishMemory
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Task', max_requests=15)
        key = session.complete(session.dispatch('a'), CreateMemory('private origin'))['receipt']['record_id']
        session.complete(session.dispatch('a'), ReadMemory(key))
        shared = session.complete(session.dispatch('a'), PublishMemory(key, 1))['receipt']['record_id']
        session.complete(session.dispatch('a'), DiscardMemory(key, 1))
        absent = session.complete(session.dispatch('a'), ReadMemory(key))
        assert absent == {'status': 'not_available', 'record': None}
        a = session.dispatch('a')
        assert a.context['memory_results_role'].startswith('historical')
        assert a.context['memory_results'][1]['result']['record']['content'] == 'private origin'
        session.complete(a, Finish())
        b = session.dispatch('b')
        assert 'source_record_id' not in b.observation_json
        denied = session.complete(b, ReviseMemory(shared, 1, 'take ownership'))
        assert denied['outcome'] == 'not_owned'
        listed = session.complete(session.dispatch('b'), ListMemory())
        assert [r['record_id'] for r in listed['records']] == [shared]
        session.complete(session.dispatch('b'), Finish())
        session.finalize()
        assert len([e for e in events(session) if e['kind'] == 'shared_change']) == 1
        assert_valid(session)


def test_context_limit_records_preparation_without_false_delivery(tmp_path):
    # Required context cannot be silently shortened to fit an undersized budget.
    import pytest
    from village.autonomous_session import SessionResourceError
    from village.participation import Eligibility
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=2, max_context_bytes=10)
        with pytest.raises(SessionResourceError):
            session.dispatch()
        assert session.status('a').eligibility is Eligibility.RESOURCE_EXHAUSTED
        session.finalize()
        assert 'request_dispatched' not in [e['kind'] for e in events(session)]
        assert_valid(session)


def test_action_cap_and_invalid_read_are_private_rejections(tmp_path):
    # Neither an oversized action nor malformed input can mutate memory or wedge a ticket.
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=3, max_action_bytes=160)
        assert session.complete(session.dispatch(), CreateMemory('x' * 1000))['outcome'] == 'action_limit'
        assert session.complete(session.dispatch(), ReadMemory(''))['outcome'] == 'invalid_request'
        session.complete(session.dispatch(), Finish())
        session.finalize()
        assert store.retained_bytes == 0
        assert_valid(session)


def test_saved_message_observations_and_timer_resume(tmp_path):
    # Direct messages are delivered only to the sender and addressed peer.
    from village.participation import Send, Wait
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b', 'c'),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b', 'c'), 'Task', max_requests=12)
        b = session.dispatch('b')
        session.complete(session.dispatch('a'), Send('private message', ('b',)))
        session.complete(b, Wait(sender='a'))  # The reply raced with B's wait decision.
        resumed = session.dispatch('b')
        assert resumed.context['participation']['new_events'][0]['content'] == 'private message'
        session.complete(resumed, Wait(deadline=5))
        c = session.dispatch('c')
        assert 'private message' not in c.observation_json
        session.complete(c, Finish())
        session.advance(5)
        session.complete(session.dispatch('b'), Finish())
        session.complete(session.dispatch('a'), Finish())
        session.finalize()
        assert_valid(session)


import pytest


@pytest.mark.parametrize('fail_sync,committed', [(1, False), (2, True)])
def test_recording_failure_stops_before_more_effects(tmp_path, monkeypatch, fail_sync, committed):
    # Real fsync failure at intent or result tests the database/evidence gap.
    import os
    from experiment.inspection import inspect_run_bundle
    from experiment.recorder import RecorderWriteError
    from village.participation import ParticipationError, Termination
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=3)
        request = session.dispatch()
        original = os.fsync
        count = 0
        def fsync(fd):
            nonlocal count
            count += 1
            if count == fail_sync:
                raise OSError('simulated disk failure')
            return original(fd)
        monkeypatch.setattr(os, 'fsync', fsync)
        with pytest.raises(RecorderWriteError):
            session.complete(request, CreateMemory('committed only after intent'))
        assert len(store.for_participant('a').list_records()) == int(committed)
        assert session.termination is Termination.STOPPED
        with pytest.raises(ParticipationError):
            session.complete(request, CreateMemory('retry must not execute'))
        with pytest.raises(ParticipationError):
            session.finalize()
        session.close()
        assert inspect_run_bundle(session.bundle_path).status.value == 'incomplete'
        assert not any(e['kind'] == 'request_resolved' for e in events(session))


@pytest.mark.parametrize('failure,persistence', [('before', 'unchanged'), ('after', 'persisted'), ('probe', 'unknown')])
def test_storage_failure_records_disposition_and_stops(tmp_path, monkeypatch, failure, persistence):
    # SQLite really commits in the latter cases. A failed probe cannot claim rollback.
    import sqlite3
    from village.participation import Termination, ParticipationError
    path = tmp_path / 'memory.sqlite'
    with MemoryStore.create(path, lineage_id='test', participants=('a',), limits=StoreLimits(1000, 100000)):
        pass
    connect = sqlite3.connect
    attempted = False
    class FailingConnection(sqlite3.Connection):
        def commit(self):
            nonlocal attempted
            attempted = True
            if failure != 'before':
                super().commit()
            raise sqlite3.OperationalError('simulated commit interruption')
    def faulty_connect(database, **kwargs):
        if attempted and failure == 'probe' and 'mode=ro' in str(database):
            raise sqlite3.OperationalError('receipt inaccessible')
        return connect(database, factory=FailingConnection, **kwargs)
    monkeypatch.setattr(sqlite3, 'connect', faulty_connect)
    with MemoryStore.open(path, lineage_id='test', participants=('a',)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=3)
        result = session.complete(session.dispatch(), CreateMemory('possibly saved', visibility='shared'))
        assert result['outcome'] == 'storage_failed'
        assert result['persistence'] == persistence
        assert session.termination is Termination.STOPPED
        with pytest.raises(ParticipationError):
            session.dispatch()
        session.finalize()
        assert not any(e['kind'] == 'shared_change' for e in events(session))
        assert_valid(session)
        if persistence == 'persisted':
            import json
            from experiment.recorder import content_sha256
            from experiment.inspection import inspect_run_bundle
            saved = events(session)
            for event in saved:
                if event['kind'] in ('action_result', 'memory_result_queued'):
                    receipt = event['payload']['result']['receipt']
                    receipt.update(revision=999, content_sha256='not-even-a-hash', logical_bytes=999999999)
            previous = None
            for event in saved:
                event.pop('sha256')
                event['previous_sha256'] = previous
                event['sha256'] = content_sha256(event)
                previous = event['sha256']
            (session.bundle_path / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in saved))
            path = session.bundle_path / 'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['lifecycle']['last_event_sha256'] = previous
            path.write_text(json.dumps(manifest))
            assert inspect_run_bundle(session.bundle_path).status.value == 'invalid'


def test_large_memory_result_has_explicit_delivery_failure(tmp_path):
    # The full retrieval is operator evidence. The tool receives explicit bounded feedback.
    from village.autonomous_session import ListMemory
    from village.participant_memory import Operation
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(20000, 100000)) as store:
        store.for_participant('a').create('x' * 6000, Operation('seed', 'prior', 'r'))
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=3, max_context_bytes=3000)
        result = session.complete(session.dispatch(), ListMemory())
        assert len(result['records'][0]['content']) == 6000
        request = session.dispatch()
        assert request.context['memory_results'][0]['result']['outcome'] == 'result_context_limit'
        assert 'x' * 6000 not in request.observation_json
        session.complete(request, Finish())
        session.finalize()
        assert_valid(session)


@pytest.mark.parametrize('tamper', ['actor', 'revision', 'delivery', 'operation', 'notification', 'request_reuse'])
def test_inspector_rejects_semantic_tampering_even_after_hashes_are_recomputed(tmp_path, tamper):
    # Re-signing checksums cannot disguise a mismatch between action and delivered evidence.
    import json
    from experiment.inspection import inspect_run_bundle
    from experiment.recorder import content_sha256
    from uuid import uuid4
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a', 'b'),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a', 'b'), 'Task', max_requests=8)
        session.complete(session.dispatch('a'), CreateMemory('original', visibility='shared'))
        session.complete(session.dispatch('a'), Finish())
        session.complete(session.dispatch('b'), Finish())
        session.finalize()
        assert_valid(session)
        saved = events(session)
        mutation = next(e for e in saved if e['kind'] == 'action_result')
        if tamper == 'actor':
            mutation['actor_id'] = 'b'
        elif tamper == 'revision':
            mutation['payload']['change']['record']['revision'] = 2
        elif tamper == 'delivery':
            dispatch = next(e for e in saved if e['kind'] == 'request_dispatched')
            dispatch['payload']['observation']['principles']['status'] = 'found'
        elif tamper == 'operation':
            mutation['payload']['result']['receipt']['operation_id'] = str(uuid4())
        elif tamper == 'notification':
            saved = [e for e in saved if e['kind'] != 'shared_change']
        else:
            dispatched = [e['request_id'] for e in saved if e['kind'] == 'request_dispatched']
            for event in saved:
                if event['request_id'] == dispatched[1]:
                    event['request_id'] = dispatched[0]
        previous = None
        for index, event in enumerate(saved):
            event.pop('sha256')
            event['event_index'] = index
            event['previous_sha256'] = previous
            event['sha256'] = content_sha256(event)
            previous = event['sha256']
        (session.bundle_path / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in saved))
        path = session.bundle_path / 'manifest.json'
        data = json.loads(path.read_text())
        data['lifecycle']['event_count'] = len(saved)
        data['lifecycle']['last_event_sha256'] = previous
        path.write_text(json.dumps(data))
        assert inspect_run_bundle(session.bundle_path).status.value == 'invalid'


def test_interrupted_tail_is_incomplete_and_legacy_consumers_reject_v2(tmp_path):
    # Round-based tools must reject this schema rather than produce empty round results.
    from experiment.inspection import inspect_run_bundle
    from experiment.readable import export_readable_transcript
    from experiment.legacy import load_compatible_run
    from experiment.schema import SchemaValidationError
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=1)
        session.complete(session.dispatch(), Finish())
        session.finalize()
        with pytest.raises(ValueError, match='not supported'):
            export_readable_transcript(session.bundle_path, tmp_path / 'html')
        with pytest.raises((SchemaValidationError, ValueError)):
            load_compatible_run(session.bundle_path)
        running = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=1)
        running.dispatch()
        running.close()
        with (running.bundle_path / 'events.jsonl').open('a') as file:
            file.write('{"truncated":')
        assert inspect_run_bundle(running.bundle_path).status.value == 'incomplete'


def test_operator_can_compare_sqlite_receipts_without_replaying_mutations(tmp_path):
    # A missing result remains incomplete even when a surviving receipt proves commitment.
    import json
    from experiment.inspection import inspect_run_bundle
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=2)
        session.complete(session.dispatch(), CreateMemory('committed'))
        session.close()
        saved = events(session)
        (session.bundle_path / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in saved[:4]))
        before = store.retained_bytes
        report = inspect_run_bundle(session.bundle_path, memory_store=store)
        assert report.status.value == 'incomplete'
        assert report.receipt_verification == 'additional_commit_evidence'
        assert any(i.code == 'commit_without_recorded_confirmation' for i in report.issues)
        assert store.retained_bytes == before


@pytest.mark.parametrize('action_name', ['revise', 'discard', 'publish'])
def test_persisted_failure_receipts_are_verified_for_each_lifecycle_action(tmp_path, monkeypatch, action_name):
    # A commit-error receipt must still match the exact action and prior revision.
    import sqlite3
    from village.participant_memory import Operation
    from village.autonomous_session import DiscardMemory, PublishMemory
    connect = sqlite3.connect
    fail = False
    class AfterCommit(sqlite3.Connection):
        def commit(self):
            super().commit()
            if fail:
                raise sqlite3.OperationalError('reply lost after commit')
    monkeypatch.setattr(sqlite3, 'connect', lambda *a, **kw: connect(*a, factory=AfterCommit, **kw))
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',),
                            limits=StoreLimits(1000, 100000)) as store:
        key = store.for_participant('a').create('source', Operation('seed', 'prior', 'r')).receipt.record_id
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=3)
        action = {'revise': ReviseMemory(key, 1, 'changed'), 'discard': DiscardMemory(key, 1),
                  'publish': PublishMemory(key, 1)}[action_name]
        fail = True
        result = session.complete(session.dispatch(), action)
        assert result['persistence'] == 'persisted'
        session.finalize()
        assert_valid(session)


@pytest.mark.parametrize('limits,outcome', [(StoreLimits(2, 100000), 'record_limit'),
                                            (StoreLimits(1000, 1), 'retained_limit')])
def test_quota_rejections_can_be_verified_without_saved_candidate(tmp_path, limits, outcome):
    # Fixed-length host IDs/timestamps permit checking the admission byte charge.
    with MemoryStore.create(tmp_path / 'memory.sqlite', lineage_id='test', participants=('a',), limits=limits) as store:
        session = AutonomousSession(tmp_path / 'runs', store, ('a',), 'Task', max_requests=1)
        assert session.complete(session.dispatch(), CreateMemory('three'))['outcome'] == outcome
        session.finalize()
        assert_valid(session)
