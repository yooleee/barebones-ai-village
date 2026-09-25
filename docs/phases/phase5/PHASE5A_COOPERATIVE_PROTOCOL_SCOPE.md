# Phase 5A cooperative protocol

Phase 5A implemented an optional formal artifact protocol on September 11, 2026.
The [acceptance realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md) concluded the phase
without claiming reliable live protocol compliance. Ordinary model collaboration and
memory research do not require a successful formal cycle. This document owns the
protocol contract and implemented design decisions. The [live report](PHASE5A_LIVE_INTEGRATION_REPORT.md)
owns the dated results and failures.

## Decisions and boundary

Every participant has equal action permissions and chooses actions on its ordinary
sequential turn. Personas do not assign exclusive proposer, reviewer or approver roles.
Review and replacement are separate actions. Evaluation grades the final selected
candidate even without consensus. The closure allowance starts at the first candidate
and does not restart when it is replaced.

The original unit added discussion and attributed review to the existing artifact path.
It also removed the grading assumption that exactly one artifact could be captured,
which had rejected valid within-session replacements. These are runtime capabilities,
not evidence that models reliably use them.


## Communication contract

Schema `1.9.0` formal artifact runs use cooperative protocol `1.0`.

| Action | Whole response | Effect |
|---|---|---|
| Discussion | `[DISCUSS]` first line, then nonempty prose | Shared conversation only |
| Submission or revision | Existing complete `[ARTIFACT_SUBMISSION]` JSON envelope | Capture and select candidate |
| Review | `[REVIEW candidate=<UUID> sha256=<hash>]` first line, then nonempty prose | Attributed review of the current exact candidate |
| Approval | Existing exact `[APPROVE candidate=... sha256=...]` | Record the generating participant's approval |
| Withdrawal | Existing exact `[WITHDRAW candidate=... sha256=...]` | Remove that participant's approval |
| Reuse | Existing source-bound `[REUSE_ARTIFACT reference=... artifact=... sha256=...]` | Validated source copy when the task permits it |

Discussion and review bodies are opaque. Embedded envelopes and controls remain text.
Formal adapters preserve complete provider text, ignoring boundary whitespace only.
Legacy THINKING/MESSAGE recovery cannot remove a formal prefix. Ordinary village
conversation retains its existing response parsing and completion behavior.

A submission preserves the existing canonical-JSON parser and optional trailing standalone
`[COMPLETE]` compatibility. That marker does not grant artifact approval. Review is optional
before approval. A critical review also does not implicitly withdraw a prior approval.

## State and evidence

The state remains the current candidate or none, attributed approvals, and lifecycle
counters. Review adds evidence without imposing another mandatory workflow stage.

- Valid first capture selects a candidate without approving it.
- Changed content selects a replacement and invalidates all previous approvals.
- Same-content capture preserves the original selected candidate and its approvals.
  Every capture still has its own durable artifact identity.
- Stale review, approval, or withdrawal is rejected without state mutation.
- Malformed actions receive bounded feedback and retain the current candidate and votes.
  Feedback stays with its participant until that participant performs an accepted action.
  Participants remain free to choose their next valid action.
- Budget, turn, and closure exhaustion preserve the candidate or explicit absence.
  Neither exhaustion nor consensus determines the evaluated outcome.

`task_action_recorded` joins action kind, acceptance/rejection reason, participant, and
source turn. Reviews carry their target ID and hash in this event. Their exact prose
remains in the source turn. Existing capture, selection, invalidation, and approval
events retain their meanings.

`evaluation_target_selected` identifies the final candidate ID and hash, or explicit
nulls when no candidate exists. The inspector replays source turns, checks whole provider
output and capture provenance, and validates candidate effects and the final target.
Grader and outcome persistence reject substitution of an earlier candidate.

Within-session replacement is distinct from task-semantic lineage. For example, replacing
one candidate during `produce_new` does not change the task to `revise`. Declared prior
sources and lineage continue to follow the authoritative task contract.

Historical schema versions remain readable with their original evaluation selection
rules. No historical records are migrated or relabeled.

## Concrete offline example

The three-provider adapter test executes this sequence with scripted SDK responses:

1. Haiku discusses an example containing inert artifact and MESSAGE markers.
2. Mini submits A.
3. Flash reviews A and requests a correction.
4. Haiku approves A.
5. Mini submits B, invalidating Haiku's approval of A.
6. Flash attempts to approve A. The runtime records a stale-candidate rejection.
7. Haiku, Mini, and Flash each approve B.

This sequence fits the existing three rounds from first capture through the end of the
closure allowance. Other scripts change which participants discuss, submit, review,
revise, or withdraw. The implementation has no action-permission distinction by model.

## Components and alternatives

- `experiment/cooperation.py` owns the provider-free action grammar and independent
  evidence replay. Runtime dispatch and replay use distinct state-transition code.
- `village/agent.py` preserves formal response boundaries through all three adapters.
- `village/chat_room.py` renders equal-action guidance, dispatches actions, supplies
  feedback, and records the final target using the existing loop and budgets.
- `experiment/schema.py`, `recorder.py`, and `inspection.py` own versioned evidence,
  persistence validation, and read-only integrity checks.
- `experiment/evaluation.py` selects the verified final candidate for grading while
  retaining all captured artifacts in its evidence bundle.
- `main.py`, `village/memory.py`, and `experiment/legacy.py` accept the new experiment
  version while preserving memory-evidence `1.1` and historical compatibility.

Scheduled discussion/submission turns would simplify each prompt but constrain model
collaboration and consume turns on a fixed schedule. A universal JSON message envelope
would unify syntax but require escaping artifact content and replace the established
submission interface. The accepted grammar keeps artifact capture unchanged and makes
participant choice explicit. Separate review and revision consume more turns in exchange
for unambiguous attribution and approval effects.

## Request preparation and feedback

The September 11 repairs keep rejection feedback by participant. It survives another
participant's successful turn and clears only after its owner performs an accepted
action. Legacy artifact feedback remains separate. Authoritative feedback uses fixed
explanations, not copied untrusted response bodies.

Cooperative autonomous transitions and empty interactive turns use neutral runtime
wording rather than asking models to continue discussion. Actual human text and ordinary
chat retain their own paths. Requests include the exact candidate reference, personal
approval state, and recorded/missing approvers in roster order, including silenced
participants. Lists are recomputed after approvals, withdrawals and replacements.
Capture and review prose do not imply approval or a correctness grade.

Known display-name prefixes at the start of rejected responses produce an owner-specific
hint. The runtime does not strip them into executable controls. Labels inside opaque
review/discussion bodies remain inert. The hint does not assert that a prefix is the
response's only defect.

For formal cooperative conversation, the OpenAI adapter appends an addressed user turn
referring to authoritative task and approval state. The same preparation supplies
measurement, initial request recording and sending. Tool follow-ups extend that prepared
request without adding another addressed turn. Ordinary chat, legacy task and lifecycle
calls were outside this patch. The addressed-turn live attempt still produced copied
labels and failed approval, so request delivery is verified but a reliable behavioral
remedy is not.

### Gemini compatibility profile

The opt-in `cooperative-text-v1` profile adapts the final turn to nonempty user text,
records explicit native reasoning/output settings and keeps strict formal response
parsing. The September 11 audit found that changing the model name alone retained a
model-prefill request. Local SDK schema support did not establish server compatibility.
The historical six-request probe and subsequent paired attempts are in the live report.

Native thinking differs from the application's prompted rationale setting. Output limits
include provider-reported thinking where applicable. Missing thinking metadata remains
unknown. A small output allowance can truncate controls, but this did not establish the
cause of historical empty STOP responses. Tool-call ID and thought-signature handling
were separate compatibility gaps, outside the tools-disabled checks.

## Development review and revision exercise

The garden tasks can be correct on their first submission, so lack of replacement is
not itself poor collaboration. The supplemental workshop exercise supplied a declared
provisional schedule with welcome [540,555], practical [550,580] and cleanup [580,595].
Practical overlaps welcome. A valid final schedule moves practical to [555,585] and
cleanup to [585,600]. The grader checks schema, final stage, durations, order and deadline.
The original practical and cleanup intervals abut rather than overlap. Ending at 595
already satisfies the deadline. Some live review claims were therefore incorrect even
when the final correction was valid.

The exercise asks for discussion, exact initial-draft capture, attributed review,
substantive replacement and full-roster final approval. It is a seeded-defect integration
exercise, not a measure of spontaneous error discovery. A correct first-turn answer can
fail that workflow test. Combining it with earlier task-semantic evidence was explicit,
not a claim that every criterion passed in one condition.

The additive catalog `tasks/phase5/explicit-draft/` clarifies that artifact content is
`inputs.draft`, not its wrapper or constraints. It keeps the same problem and grader,
with new task/sequence identities and unchanged source/definition copies. It is revised
wording, not independent development data. Original fixture bytes remain preserved.
Historical supplemental plan version 2 freezes the selected variant and rejects an
execution override. Dynamic mid-session task updates and a separate action-metadata
channel were deferred, not implemented as part of this work.

## Verification and limits

The initial September 11 offline checkpoint passed 713 tests, including real adapters
with scripted SDK replies, strict provenance/tampering checks, legacy compatibility and
all five pilot task semantics. A checker identified that interruption between a committed
submission and durable capture must retain an unknown result. Capture-before-selection
ordering was also repaired and regression-tested.

Subsequent feedback, request-clarity, explicit-draft and addressed-turn checkpoints
reached 747, 770, 773 and 779 full-suite passes respectively. These are dated results,
not a current test run. Checks covered owner-only feedback, neutral transitions,
approval-list changes, measured/recorded/sent request agreement, strict prefix rejection,
variant freezing and unchanged ordinary/legacy behavior. Independent reviews examined
those contracts. Scripted output verifies runtime and evidence behavior, not live model
quality, cooperation reliability or memory benefit.

The live report retains the formal budget discrepancy: purpose budgets did not also
enforce the per-participant cap promised by historical prose. Resolve and test the
intended contract before another formal paid run. Future file-editing tools also require
the separately recorded sandbox design. Existing plans are consumed historical records.
