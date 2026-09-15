# Phase 5A control repair and coverage proposal

Status: proposed and approved on 2026-09-11. The participant-specific feedback unit
is implemented. The proposal below preserves its reviewed scope. The user accepted the paired live
results as evidence. Phase 5A's live cooperative gate remains open. Acceptance does
not authorize further provider calls or a permanent model roster change.

## Evidence and current gap

The primary agent replayed the 22 rejected responses from the
[paired attempts](PHASE5A_PAIRED_LIVE_REPORT.md) through
`experiment.cooperation.parse_task_action`. All 22 reproduced as invalid.
Nineteen contain leading speaker labels, one uses the unsupported SUBMISSION envelope,
and two are unmarked prose. One of those prose responses was truncated. The parser
is enforcing the declared whole-message contract rather than rejecting valid syntax.
A labeled REVIEW appears in the raw record but has no accepted review effect.

`village/chat_room.py` stores shared assistant history with display-name prefixes.
Its cooperative instructions prohibit those prefixes in generated responses.
`_apply_task_action` also writes rejection feedback into one shared
`_artifact_submission_feedback` field, which a subsequent valid action clears.
`_conversation_task_context` shows the current participant's approval state but does
not enumerate the group's missing approvals. These are verified implementation facts.
Their causal contribution to model behavior remains unverified.

Ranked hypotheses for a later bounded diagnosis:

1. Participants imitate labeled assistant history. A request presentation that clearly
   separates transcript attribution from the next response should reduce prefix errors.
2. Shared, transient feedback fails to reach the participant that needs repair. Keeping
   feedback by participant should make the next request retain its own rejection.
3. Participants infer group completion from prose instead of recorded approvals.
   Showing the actual missing approvers should reduce false completion claims.
4. Some Gemini 2.5 malformed output reflects output-budget pressure. The observed
   truncation supports examining this separately, but does not explain the label errors.

The replay establishes symptoms, not these causal explanations. No provider experiment
or response normalization was used during this diagnosis.

## Recommended first unit: participant-specific repair feedback

Implement the smallest deterministic improvement first. Store formal cooperative
rejection feedback by participant. A participant sees its own latest rejection on
its next request, even if another participant succeeds in between. Its next accepted
action clears its own feedback. Include a short reminder that transcript speaker
labels are attribution and must not be copied into the response. Do not reproduce
untrusted response bodies inside authoritative feedback.

The chat room owns feedback state and request instructions. The existing action parser
continues to own strict syntax. Provider adapters continue to send prepared requests,
and the recorder continues to retain exact inputs and outputs. Artifact capture,
approval identity, candidate-hash invalidation, and evaluation rules remain intact.
Use a small dictionary keyed by existing participant identity, rather than a new class
or dependency. Keep legacy artifact feedback behavior separate where it is still used.

Expected files: `village/chat_room.py`, `tests/test_cooperative_protocol.py`, and the
scope/status documentation. Inspect existing legacy feedback consumers before editing.
No provider adapter change is part of this first unit.

Acceptance checks:

- A rejected participant receives its own feedback after another participant succeeds.
- Feedback is not attributed to another participant and clears after its owner succeeds.
- Exact recorded request text includes the feedback and attribution reminder.
- Labeled controls, quoted controls, and alternative submission tags remain rejected.
- Candidate replacement still invalidates earlier approvals, and ordinary chat and
  legacy artifact behavior retain their existing contracts.
- Focused tests pass, followed by the full offline suite because shared runtime changes.

Alternatives include normalizing speaker prefixes, redesigning provider history, or
replacing a model. Prefix normalization would weaken the deliberate whole-message
contract. History redesign may be appropriate later but affects provider behavior and
request accounting. A model replacement would not resolve the verified shared-feedback
behavior. The recommended unit is smaller and can be verified without paid calls.
Its limitation is explicit: offline checks cannot prove improved model compliance.

## Subsequent review and revision coverage

The garden tasks often yield a correct first artifact. Requiring an unnecessary rewrite
would manufacture coverage rather than test useful collaboration. A separate development
scenario should make revision meaningful, such as a declared requirement update after
an initial candidate. Every participant should still be free to discuss, review,
revise, or approve. Do not assign exclusive roles or weaken candidate-hash checks.

Before implementing that scenario, review how the update becomes authoritative,
when it is revealed, how it is recorded, and whether the existing closure allowance
can accommodate review, replacement, and three distinct approvals. An authoritative
mid-session update may need a task-contract extension and deserves its own scope.
An alternative is a naturally ambiguous static task, which is simpler but does not
guarantee review and replacement coverage in a bounded run.

The offline feedback unit is approved and implemented. Resolve the scenario's task
contract separately before implementation. No next live run, increased budget, commit,
push, or external report is included in this proposal.


## Implementation checkpoint

`ChatRoom` now keeps the latest cooperative rejection by participant identity and
includes it only in that participant's next formal request. An accepted action clears
only its owner's feedback. The request adds one transcript-attribution reminder.
Legacy artifact feedback remains separate. No parser, action permissions, persona,
provider adapter, artifact contract, approval rule, or runtime budget changed.

A scripted session through the three real adapters, with SDK responses mocked,
reproduced the old misrouting before the patch. The same check now verifies isolation,
persistence across other participants' actions, clearing, exact recorded prompt content,
and a valid consensus bundle. Literal parser cases preserve rejection of speaker
prefixes and unsupported submission tags. No raw rejected response is inserted into
authoritative feedback.

The user requested that a separate design review consider collecting action metadata
without unnecessarily restricting expressive content. That review is deferred, with
no response-format redesign implemented here. Offline verification establishes request
routing behavior, not improved live model compliance or response quality.

Verification on 2026-09-11: the regression failed before the patch, then the focused
protocol suite passed 32 tests. After adding three explicit strict-syntax cases,
`.aivillage-venv/bin/python -m pytest -q --tb=short` passed **747 tests in 15.38s**.
No provider calls, commits, pushes, or external reports were performed.
