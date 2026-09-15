# Phase 5A cooperative protocol, first unit

Status: implementation authorized on 2026-09-11 after scope review. The first offline
unit is implemented in the worktree, with final offline verification and independent
code checking complete. Phase 5A's separately approved live integration gate remains open.

Current disposition: the [2026-09-11 acceptance realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md)
supersedes the open live gate as a prerequisite for memory research. The implementation
and dated evidence below remain unchanged. Formal protocol reliability was not established.

## Approved decisions and boundary

Every participant has the same action permissions. Personas can influence approaches
and contributions, but never assign an exclusive proposer, reviewer, or approver role.
Participants select their actions on their ordinary sequential turns.

The user accepted these choices:

1. Constrained participant-selected actions rather than scheduled discussion/submission turns.
2. Review and replacement are separate turns. Review text can suggest changes but has no
   submission, approval, or withdrawal effects.
3. Evaluation grades the final selected candidate even without runtime consensus.
4. The existing closure allowance remains fixed and does not restart on replacement.

This unit adds no memory policy, provider, model judge, framework, task family, or budget
increase. The configured Haiku 4.5, GPT-4o-mini, and Gemini 2.5 Flash roster is retained.
Provider runs, commits, pushes, and external reports require separate explicit approval.
Existing worktree documentation edits, historical bundles, and local memory are preserved.

## Verified starting gap

Before this unit, `ChatRoom._formal_response_instruction` demanded an immediate artifact,
then approval, withdrawal, or replacement. It offered no formal discussion or attributed
review action. The artifact parser was already strict, and candidate approvals already
persisted across rounds and were invalidated on changed content.

`_family_artifact_evidence` required exactly one captured artifact of the expected role.
A valid first submission and valid replacement therefore failed cardinality checks.
Simply changing prompts could not establish a graded revision workflow.

The closure counter starts with the first valid candidate and counts every subsequent
round, including substantive review and revision. The default remains two additional
rounds. Historical Phase 3 success with zero live approvals remains a limitation, not
proof that this protocol resolves provider compliance.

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
  The [approved feedback patch](PHASE5A_CONTROL_REPAIR_PROPOSAL.md#implementation-checkpoint)
  keeps feedback with its participant until that participant performs an accepted action.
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

## Acceptance evidence and limits

Live-gate preparation is documented in the [bounded live plan](PHASE5A_LIVE_INTEGRATION_PLAN.md).
It proposes explicit group-budget overrides and includes a follow-up resolver correction so
a revised predecessor supplies its final selected candidate. No live execution is approved
by the offline implementation checkpoint below.

Current deterministic verification:

- `.aivillage-venv/bin/python -m pytest -q --tb=short`: 713 passed in 12.19 seconds.
- `.aivillage-venv/bin/python -m compileall -q main.py village experiment scripts tests`:
  exit 0. These commands used the pinned macOS environment.
- Local Markdown link check: 80 checked, zero broken. `git diff --check`: exit 0.
- Inspection CLI on the three-participant fixture: valid, zero issues, nine completed
  model operations, two captures, consensus. Python emitted the existing runpy module
  import warning before the valid report.
- Provider-free pilot planning CLI completed without constructing clients. Its temporary
  single-agent smoke plan is not an approved live integration plan.
- The protocol tests exercise three real adapters with mocked external SDK clients,
  discussion and review bodies, stale approvals, revision, identical resubmission,
  withdrawal, malformed submissions, role flexibility, and budget exhaustion.
- Development specification grading covers corrected final content with earlier captures
  preserved, correct unapproved content, and incorrect unanimously approved content.
- Tampering checks cover review targets, actors, candidate selection, approval provenance,
  final target substitution, whole-provider-output agreement, and capture-before-selection
  ordering. Every interrupted prefix of the cooperative event stream is also checked.
- Existing offline pilot checks continue through all five task semantics and human review.

Independent Codex checker review accepted the implementation after two integrity repairs.
The checker identified that an interruption after a committed submission but before capture
must preserve an unknown result. The maker also found that selection must follow durable
capture. Both have regression tests. The checker independently reran all 29 protocol tests
(29 passed in 1.32 seconds) and probed completed-state strictness and late provider completion.
The final 713-test full suite was run by the implementing agent after those repairs.

All provider outputs in these checks are scripted. They establish runtime and evidence
contracts, not live cooperation, model performance, or memory-policy superiority.
A separately scoped and approved bounded live integration is still required to complete
Phase 5A. Historical poem runs and previously approved plans do not satisfy or authorize it.


### Request-clarity follow-up, 2026-09-11

The [approved request-clarity unit](PHASE5A_REQUEST_CLARITY_SCOPE.md#unit-1-implementation-checkpoint)
adds neutral formal round transitions, specific feedback for copied speaker labels,
and recorded group approval lists. Grammar, action effects, personas, budgets, and
historical gates are unchanged. The 770-test offline suite passed. Live effects remain
unverified and any new provider attempt needs a separate bounded approval.
