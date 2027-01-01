"""Provider-free acceptance checks for the participant autonomy boundary."""

from dataclasses import FrozenInstanceError, replace

import pytest

from village.participation import (
    Continue, Eligibility, Finish, Participation, ParticipationError, Send, State,
    Termination, Wait,
)


def test_private_work_can_continue_without_a_roster_cycle():
    # Scripted results stand in for providers: B can stay in flight while A works.
    session = Participation(("a", "b", "c"), "Solve the task", max_requests=10)
    a = session.dispatch("a")
    b = session.dispatch("b")
    session.complete(a, Continue("A private draft"))

    next_a = session.dispatch("a")
    assert next_a.observation.private_notes == ("A private draft",)
    assert b.observation.private_notes == ()
    assert session.dispatch("c").observation.private_notes == ()
    with pytest.raises(ParticipationError, match="outstanding"):
        session.dispatch("b")


def test_messages_have_explicit_visibility_and_do_not_change_inflight_observations():
    # Only send publishes prose. B's request predates the delivery and stays frozen.
    session = Participation(("a", "b", "c"), "Task", max_requests=10)
    b = session.dispatch("b")
    sent = session.complete(session.dispatch("a"), Send("For B", ("b",)))
    assert sent.accepted
    assert sent.message.sender == "a"
    assert sent.message.recipients == ("b",)
    assert b.observation.events == ()
    assert session.dispatch("c").observation.events == ()
    session.complete(b, Continue())
    next_b = session.dispatch("b")
    assert next_b.observation.events == (sent.message,)
    assert next_b.observation.new_events == (sent.message,)
    session.complete(next_b, Continue())
    assert session.dispatch("b").observation.new_events == ()


def test_broadcast_reaches_roster_and_invalid_recipient_has_no_message_effect():
    # A rejected action consumes its request, allowing explicit correction next time.
    session = Participation(("a", "b", "c"), "Task", max_requests=10)
    rejected = session.complete(session.dispatch("a"), Send("Bad", ("stranger",)))
    assert not rejected.accepted
    assert rejected.message is None
    sent = session.complete(session.dispatch("a"), Send("Hello everyone"))
    assert sent.message.recipients == ("b", "c")
    for actor in ("a", "b", "c"):
        assert session.dispatch(actor).observation.events == (sent.message,)


def test_reply_arriving_during_request_resolves_wait_without_lost_wakeup():
    # A decides to wait on its old observation while B's reply is already queued.
    session = Participation(("a", "b", "c"), "Task", max_requests=10)
    a = session.dispatch("a")
    message = session.complete(session.dispatch("b"), Send("Answer", ("a",))).message
    assert session.complete(a, Wait(sender="b")).accepted
    assert session.status("a").state is State.READY
    resumed = session.dispatch("a")
    assert resumed.observation.new_events == (message,)
    assert a.observation.events == ()


def test_wait_filters_deliveries_and_multiple_matches_only_enable_one_request():
    # C's unrelated message is retained but does not satisfy A's wait for B.
    session = Participation(("a", "b", "c"), "Task", max_requests=20)
    session.complete(session.dispatch("a"), Wait(sender="b"))
    session.complete(session.dispatch("c"), Send("Unrelated", ("a",)))
    assert session.status("a").state is State.WAITING
    with pytest.raises(ParticipationError, match="ready"):
        session.dispatch("a")
    for text in ("First", "Second"):
        session.complete(session.dispatch("b"), Send(text, ("a",)))
    resumed = session.dispatch("a")
    assert [event.content for event in resumed.observation.new_events] == [
        "Unrelated", "First", "Second",
    ]
    with pytest.raises(ParticipationError, match="outstanding"):
        session.dispatch("a")


def test_wait_timer_uses_explicit_time_without_polling_requests():
    # A timer is an enabled wake source even when every participant is waiting.
    session = Participation(("a",), "Task", max_requests=10)
    session.complete(session.dispatch("a"), Wait(deadline=5))
    session.advance(4)
    assert session.status("a").state is State.WAITING
    session.advance(5)
    assert session.status("a").state is State.READY
    with pytest.raises(ParticipationError, match="time"):
        session.advance(3)


def test_new_input_reopens_finished_participant_before_session_can_close():
    # Finish means participation ceased, not that another participant cannot reply.
    session = Participation(("a", "b"), "Task", max_requests=10)
    session.complete(session.dispatch("a"), Finish("My contribution is done"))
    assert session.status("a").state is State.FINISHED
    assert session.termination is None
    session.complete(session.dispatch("b"), Send("Please check this", ("a",)))
    assert session.status("a").state is State.READY
    a = session.dispatch("a")
    b = session.dispatch("b")
    session.complete(a, Finish())
    assert session.termination is None  # B is still in flight.
    session.complete(b, Finish())
    assert session.termination is Termination.ALL_FINISHED


def test_finish_based_on_stale_observation_requires_delivery_of_pending_input():
    # A finishes before seeing B's message, so the runtime must offer it to A first.
    session = Participation(("a", "b"), "Task", max_requests=10)
    a = session.dispatch("a")
    session.complete(session.dispatch("b"), Send("New evidence", ("a",)))
    session.complete(a, Finish())
    session.complete(session.dispatch("b"), Finish())
    assert session.termination is None
    assert session.status("a").state is State.READY
    session.complete(session.dispatch("a"), Finish())
    assert session.termination is Termination.ALL_FINISHED


def test_waiting_without_future_event_source_is_unresolved_not_complete():
    # No participant or timer can supply the event A awaits after B has finished.
    session = Participation(("a", "b"), "Task", max_requests=10)
    session.complete(session.dispatch("a"), Wait(sender="b"))
    session.complete(session.dispatch("b"), Finish())
    assert session.termination is Termination.QUIESCENT
    assert session.status("a").state is State.WAITING


def test_failure_and_resource_exhaustion_preserve_participation_intent():
    # Infrastructure unavailability cannot silently convert A or C into finish votes.
    session = Participation(("a", "b", "c"), "Task", max_requests=10)
    session.fail(session.dispatch("a"))
    session.make_unavailable("c", Eligibility.RESOURCE_EXHAUSTED)
    session.complete(session.dispatch("b"), Finish())
    assert session.status("a").eligibility is Eligibility.PROVIDER_FAILED
    assert session.status("a").state is State.READY
    assert session.status("c").eligibility is Eligibility.RESOURCE_EXHAUSTED
    assert session.termination is Termination.UNAVAILABLE


def test_shared_change_wakes_only_matching_wait_and_reopens_finished_participant():
    # These are metadata notifications, not memory writes or grants of private access.
    session = Participation(("a", "b", "c"), "Task", max_requests=10)
    session.complete(session.dispatch("a"), Wait(shared_key="draft"))
    session.complete(session.dispatch("b"), Finish())
    session.notify_shared_change("other", 1)
    assert session.status("a").state is State.WAITING
    assert session.status("b").state is State.READY
    event = session.notify_shared_change("draft", 1)
    assert session.status("a").state is State.READY
    assert event in session.dispatch("a").observation.new_events
    with pytest.raises(ParticipationError, match="revision"):
        session.notify_shared_change("draft", 1)


def test_tickets_reject_forgery_duplicates_and_results_from_other_sessions():
    # The executor supplies the ticket. Model content cannot supply an actor override.
    session = Participation(("a", "b"), "Task", max_requests=10)
    a = session.dispatch("a")
    b = session.dispatch("b")
    other = Participation(("a", "b"), "Task", max_requests=10).dispatch("a")
    for invalid in (replace(a, actor_id="b"), other,
                    replace(a, observation=replace(a.observation, cursor=100))):
        with pytest.raises(ParticipationError, match="ticket"):
            session.complete(invalid, Send("Forged"))
    sent = session.complete(a, Send("Authentic", ("b",))).message
    with pytest.raises(ParticipationError, match="ticket"):
        session.complete(a, Send("Duplicate"))
    session.complete(b, Continue())
    assert session.dispatch("b").observation.events == (sent,)
    with pytest.raises(FrozenInstanceError):
        a.observation.task = "Changed task"


def test_request_bound_allows_admitted_results_but_prevents_further_dispatch():
    # Two admitted requests may finish after admission closes. Their effects count once.
    session = Participation(("a", "b"), "Task", max_requests=2)
    a = session.dispatch("a")
    b = session.dispatch("b")
    session.complete(a, Continue())
    assert session.termination is None
    assert session.outstanding == (b,)
    with pytest.raises(ParticipationError, match="limit"):
        session.dispatch("a")
    assert session.complete(b, Send("Last admitted result")).accepted
    assert session.termination is Termination.REQUEST_LIMIT
    assert session.outstanding == ()


def test_stop_preserves_outstanding_requests_but_rejects_their_late_actions():
    # Stop cannot cancel a remote operation, but its late output must not publish.
    session = Participation(("a", "b"), "Task", max_requests=10)
    a = session.dispatch("a")
    b = session.dispatch("b")
    session.stop()
    assert session.termination is Termination.STOPPED
    assert session.outstanding == (a, b)
    with pytest.raises(ParticipationError, match="terminated"):
        session.dispatch("a")
    result = session.complete(a, Send("Too late"))
    assert not result.accepted
    assert result.message is None
    session.fail(b)
    assert session.outstanding == ()
    assert session.termination is Termination.STOPPED


def test_default_dispatch_is_fair_without_requiring_a_round_barrier():
    # Ready participants get priority over one that just ran. Busy peers do not block.
    session = Participation(("a", "b", "c"), "Task", max_requests=10, max_concurrent=2)
    a = session.dispatch()
    b = session.dispatch()
    assert (a.actor_id, b.actor_id) == ("a", "b")
    with pytest.raises(ParticipationError, match="concurrency"):
        session.dispatch("c")
    session.complete(a, Continue())
    c = session.dispatch()
    assert c.actor_id == "c"
    session.complete(c, Continue())
    assert session.dispatch().actor_id == "a"


def test_declared_external_wake_source_prevents_premature_quiescence():
    # The host must declare its event source rather than silently keep a dead session alive.
    session = Participation(("a",), "Task", max_requests=10, external_wakeups=True)
    session.complete(session.dispatch("a"), Wait(shared_key="input"))
    assert session.termination is None
    session.notify_shared_change("input", 1)
    assert session.dispatch().actor_id == "a"


def test_external_shared_updates_cannot_replace_an_unavailable_sender():
    # Neither A's sender-only wait nor failed B can resume from a shared update.
    session = Participation(("a", "b"), "Task", max_requests=10, external_wakeups=True)
    session.complete(session.dispatch("a"), Wait(sender="b"))
    session.fail(session.dispatch("b"))
    assert session.termination is Termination.UNAVAILABLE


def test_external_shared_update_can_reopen_finished_sender_to_reply():
    # Finished differs from failed: B can reopen on a shared change, then answer A.
    session = Participation(("a", "b"), "Task", max_requests=10, external_wakeups=True)
    session.complete(session.dispatch("a"), Wait(sender="b"))
    session.complete(session.dispatch("b"), Finish())
    assert session.termination is None
    session.notify_shared_change("draft", 1)
    session.complete(session.dispatch("b"), Send("Updated answer", ("a",)))
    assert session.status("a").state is State.READY


@pytest.mark.parametrize("options", [
    {"participants": ()}, {"participants": ("a", "a")},
    {"participants": ("a", "")}, {"participants": ("a", [])},
    {"task": []}, {"max_requests": 0}, {"max_requests": True},
    {"max_concurrent": 0}, {"max_concurrent": 1.5}, {"external_wakeups": "yes"},
])
def test_invalid_configuration_cannot_disable_bounds_or_mutate_observations(options):
    # Validate runtime inputs before retaining references or admitting any request.
    config = {"participants": ("a", "b"), "task": "Task", "max_requests": 10}
    config.update(options)
    with pytest.raises(ParticipationError):
        Participation(**config)


@pytest.mark.parametrize("action", [
    Continue([]), Finish([]), Send(""), Send("text", ()),
    Send("text", ("b", "b")), Send("text", ["b"]),
    Wait(sender="missing"), Wait(sender="a"),
    Wait(sender="b", shared_key="draft"), Wait(shared_key=""),
    Wait(deadline=float("nan")), Wait(deadline=float("inf")),
    Wait(deadline=True), Wait(deadline=-1), Wait(deadline=10**1000),
    {"actor_id": "b", "content": "Unparsed action"},
])
def test_invalid_action_preserves_visibility_and_supplies_feedback(action):
    # Invalid model arguments must be rejected, not become partial publications.
    session = Participation(("a", "b"), "Task", max_requests=10)
    result = session.complete(session.dispatch("a"), action)
    assert not result.accepted
    assert result.reason
    observation = session.dispatch("a").observation
    assert observation.feedback == result.reason
    assert observation.events == ()
    assert observation.private_notes == ()
    assert session.dispatch("b").observation.events == ()


def test_unknown_actor_and_invalid_ticket_leave_valid_request_outstanding():
    # Runtime misuse is distinct from a rejected participant action and consumes nothing.
    session = Participation(("a", "b"), "Task", max_requests=10)
    ticket = session.dispatch("a")
    with pytest.raises(ParticipationError):
        session.dispatch([])
    with pytest.raises(ParticipationError):
        session.complete(None, Continue())
    with pytest.raises(ParticipationError):
        session.fail(replace(ticket, actor_id="b"))
    with pytest.raises(ParticipationError):
        session.make_unavailable("b", "provider_failed")
    assert session.outstanding == (ticket,)
    assert session.complete(ticket, Continue()).accepted


def test_claim_holds_request_open_until_shared_effects_are_delivered():
    # A memory commit must notify a waiting peer before terminal settlement.
    room = Participation(('a', 'b'), 'Task', max_requests=2)
    a = room.dispatch('a')
    b = room.dispatch('b')
    room.complete(b, Wait(shared_key='r'))
    room.claim(a)
    with pytest.raises(ParticipationError):
        room.claim(a)
    with pytest.raises(ParticipationError):
        room.complete(a, Finish())
    assert room.termination is None
    room.notify_shared_change('r', 1)
    room.resolve(a, Continue())
    assert room.status('b').state is State.READY
    assert room.termination is Termination.REQUEST_LIMIT
