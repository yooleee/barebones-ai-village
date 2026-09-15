# Phase 5A request-clarity scope

Status: Units 1 and 2 approved and implemented on 2026-09-11. The reviewed design below
is preserved, followed by implementation evidence. Unit 2 adds a separate wording
variant. Original fixture bytes, grading, and gate criteria are unchanged. No provider
call occurred in either unit.

## Outcome and evidence

Make formal-session requests consistent with the action protocol and recorded state,
without prescribing contribution style or assigning model roles. The
[supplemental failure analysis](PHASE5A_SUPPLEMENT_LIVE_REPORT.md#follow-up-failure-analysis)
identifies three verified presentation weaknesses:

- `ChatRoom.run` inserts an observer message asking participants to continue discussion
  at autonomous round boundaries, even when candidate approval remains outstanding.
- `_apply_task_action` reports generic rejection categories despite visible copied
  speaker prefixes in several rejected responses.
- `_conversation_task_context` supplies the participant's own approval state and exact
  control, but not the identities of the group's recorded or missing approvals.

All participants already receive the grammar and the feedback patch reaches its owner.
The new scope therefore addresses request clarity, not feedback delivery. It cannot
establish why a model ignored instructions or promise better live compliance. Preserve
all original run results and the existing Phase 5A acceptance requirements.

## Unit 1: formal-session request clarity

### Neutral round transitions

For cooperative formal sessions, replace the synthetic observer/discussion message with:

> Runtime turn transition. Continue the current task using its authoritative candidate
> and approval state. Choose your next permitted action. This message supplies no new
> task requirements or participant approval.

Use the same text for autonomous transitions and an empty interactive user turn in a
cooperative session. Keep ordinary chat and legacy artifact-session behavior intact.
Preserve the user-role message at the provider boundary and record its exact content,
so this does not depend on a new provider-history layout. Actual human input remains
unchanged. Do not add a current candidate ID to the transition message because that
message persists in history and could become stale.

### Specific feedback for a detected speaker prefix

Keep the existing reason codes and rejection effects. When a rejected whole response
starts with a known participant display-name label, append a fixed explanatory sentence:

> Your response began with a transcript speaker label. Start with the action itself,
> without a speaker label. No action from that rejected response was applied.

Recognition is bounded to the roster's known labels at the beginning of the response,
including a label naming another participant. Do not strip labels for action dispatch,
extract embedded controls, echo the rejected prose into authoritative feedback, or
claim that a prefix is the only defect. Discussion/review bodies remain opaque text.
Other malformed content retains the existing generic feedback in this unit. Avoid a
large error-taxonomy redesign before evidence justifies it.

### Recorded group approval state

In cooperative candidate context, retain the exact ID/hash, personal approval state,
and exact controls. Add recorded approvers and participants without recorded approval,
using the declared session roster in stable order. Also clarify:

> Artifact capture is not a correctness grade. Reviews and prose completion claims
> do not record approval. These approval lists come from runtime records.

For example, the failed live session should have shown Flash as recorded and Haiku/Mini
as missing. Never infer these lists from conversation. Recompute them for each request
so replacement invalidation and withdrawals are reflected immediately. Do not change
runtime termination, silencing, quorum computation, candidate selection, or grading.
The full-roster list describes recorded approval, not a promise about how termination
will behave if a participant becomes unavailable.

### Responsibilities and affected files

`village/chat_room.py` owns these three request changes. Small named helpers may centralize
transition text and feedback construction when needed to avoid duplicate branches.
Use the existing participant-specific feedback dictionary and current candidate state.
Do not add a state machine, new dependency, provider layer, or schema version.

`tests/test_cooperative_protocol.py` exercises recorded requests and effects through
real adapters with external SDK replies mocked. Relevant `tests/test_chat_room.py`
checks protect ordinary and legacy behavior. Scope and status documentation accompany
verified implementation. No changes to `village/agent.py`, the parser, evaluator, live
operator, or fixtures are expected for this unit.

### Acceptance checks

- Cooperative autonomous and empty-user transitions contain the neutral runtime message,
  with exact recording and no claim of human participation or approval.
- Ordinary chat retains its existing continuation behavior, and actual user text is
  passed through unchanged.
- Prefix errors generate the fixed hint only for their owner, survive other participants'
  turns, and clear after the owner's accepted action. Prefixes inside discussion/review
  bodies do not generate rejection hints.
- Prefixed approvals remain rejected and have no approval effect. Accepted unprefixed
  controls retain their exact attribution and candidate-hash checks.
- Recorded approval lists change after approval, withdrawal, and replacement. A repeated
  approval cannot fill another participant's missing approval. Silenced participants
  are not silently removed from the displayed declared roster.
- Discussion/review bodies and all participant action permissions remain unrestricted
  within the existing grammar. No persona, response-length, or content template is added.
- A full offline regression run passes after focused tests. Independent review checks
  exact request evidence and state effects before any new paid plan is proposed.

## Unit 2: separate development-task clarification

The input-wrapper error is distinct from the approval failure. A later, versioned task
revision should say explicitly:

> The first artifact content is the JSON object at inputs.draft. Do not submit the outer
> input object or include inputs.constraints in the artifact. The constraints are context
> for review. Only the final corrected artifact is graded for task success.

This clarifies the existing requested output rather than weakening the gate or forcing
particular review prose. Preserve the frozen original fixture bytes and run evidence.
Prepare the exact additive fixture/version and loader/operator changes as a separate
small unit after Unit 1, rather than silently repointing the consumed live plan.
The original initial-draft and substantive-correction checks remain required.

## Alternatives and decisions

Recommend Unit 1 first. It is locally testable and keeps protocol behavior stable.
The accepted target is clearer inputs and feedback, not demonstrated live improvement.
A later paid check would test the combined revised configuration if Unit 2 is included.
It could validate integration, but could not isolate which clarification improved behavior.
A causal comparison would require a separately approved experimental design.

Removing speaker attribution from history is not recommended here because attribution
still matters in a shared conversation. A different provider-history representation or
separate action-metadata channel is a larger design review with request/accounting and
compatibility implications. Permissively stripping prefixes would change the accepted
whole-message contract. Neither is part of this patch.

No unresolved architectural choice is necessary for Unit 1. Acknowledgment authorizes
only its runtime/tests/documentation changes. Unit 2's concrete fixture revision and
any subsequent provider plan return for separate review. No automatic rerun, roster
migration, commit, push, or external report is included.


## Unit 1 implementation checkpoint

`ChatRoom._round_transition_message` supplies neutral runtime wording only for
cooperative sessions. Both autonomous and empty-user branches record that exact text.
Actual human text and ordinary/legacy continuation behavior retain their prior paths.

Rejected responses beginning with a known display-name label receive the fixed prefix
hint in their owner's feedback. The recorded rejection reason and strict action effects
are unchanged. No stripped control is parsed or applied, and no response body is copied
into authoritative feedback. Candidate context lists approved and missing participant
identities from the declared agents, without filtering by silence or conversational
claims. Lists are recalculated for each request.

Regression checks failed under the earlier behavior, then passed after each change:
neutral transitions, prefix-specific feedback, and approval lists. Tests inspect real
adapter request records with SDK replies mocked, including unchanged real user input,
owner-only hints, inert labels inside discussion, zero effects from prefixed approvals,
withdrawal, repeated approval, and replacement invalidation. An ordinary-chat test
confirms the existing observer transition remains available.

Verification: `.aivillage-venv/bin/python -m pytest -q --tb=short` passed **770 tests
in 16.99s**. `git diff --check` passed. This establishes request construction and
state presentation, not live model compliance or improved collaboration quality.
No provider calls, commits, pushes, or external reports were performed. The consumed
supplemental plan remains historical and cannot authorize a rerun of changed source.

Independent review accepted Unit 1 and reran the cooperative/chat-room checks:
**105 passed in 2.54s**. It also checked the legacy branch and verified that a silenced
Flash remained listed as missing approval. Documentation validation resolved 81 local
file links. The checker made no edits or provider calls.


## Unit 2 implementation checkpoint

The user requested the separate draft clarification after Unit 1. The new catalog at
`tasks/phase5/explicit-draft/` appends the reviewed `inputs.draft` instruction to the
prompt and assigns new task-instance and sequence identities. It retains the same
scenario/source identity, inputs, definition, oracle expectations, grader, and budget.
The definition and source copies are byte-identical to the originals. This is the same
problem under revised wording, not independent development data. Separate self-contained
catalogs allow the loader to validate each revision without changing old fixture bytes
or introducing references outside a catalog root.

The original catalog at `tasks/phase5/` remains unchanged and is still the operator's
default. Its index SHA-256 remains
`734ea8527cb3abee2a6e8b8e614c02fafdf7bd3ffaebb75480f352057ff50257`.
The consumed live plan and recorded results were not edited.

To prepare a new provider-free plan for the clarified variant, use:

```sh
python -m scripts.run_phase5a_supplement plan --output-root <fresh-output-root> --task-variant explicit-draft
```

New plans use `phase5a-supplement-plan-2` and freeze `task_variant` with the selected
catalog hash and current source. Check and execute reconstruct the frozen variant,
and reject a command-line variant override. Historical plans remain historical and
cannot be reused to approve changed source. No new live attempt was prepared for
execution in this unit. CLI verification used a temporary directory only.

Verification: **19 focused tests passed in 2.24s**, and the full offline suite passed
**773 tests in 17.69s**. Both variants exercised the actual operator, adapters, recording,
grading, inspection, and shutdown with external SDK responses mocked. Tests confirm
that only the clarified variant's recorded prompts contain the added sentence and
that changing a frozen variant invalidates its contract, even with a recomputed hash.
Provider-free CLI plan/check succeeded and check rejected a variant override.

Independent review accepted Unit 2 and reran **19 tests in 2.22s**. It confirmed original
catalog integrity, unchanged schedule and evaluation contracts, additive identity,
and actual request selection. No live benefit is claimed. No provider calls, commits,
pushes, or external reports were performed. A future attempt needs a new frozen plan
and explicit bounded approval, and would test both request-clarity changes together.
