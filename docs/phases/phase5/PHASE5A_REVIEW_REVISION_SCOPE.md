# Phase 5A supplemental review and revision scope

Status: design approved on 2026-09-11 and implemented offline. The text below preserves
the reviewed design. See the [supplemental live plan](PHASE5A_SUPPLEMENT_LIVE_PLAN.md)
for implementation evidence and the consumed provider approval. The
[live result](PHASE5A_SUPPLEMENT_LIVE_REPORT.md) records the incomplete cycle. The user requested progress
toward the remaining cooperative gate while a separate subagent assesses Luna.

## Outcome and evidence boundary

Demonstrate one live session containing discussion, an initial candidate, an attributed
review of that candidate, a substantive replacement, and approval of the final candidate
by every roster participant. Independently grade the final artifact and inspect the
recorded transitions. The [paired attempts](PHASE5A_PAIRED_LIVE_REPORT.md) already
provide accepted produce_new, continue, and revise task evidence, but not this cycle.

Recommendation: one supplemental session using the feedback patch, combined explicitly
with the accepted earlier task-semantic evidence for a phase-level acceptance decision.
Do not rewrite the earlier failed gate results or claim the combined evidence came from
one configuration. The current three-step `gate_evidence` operator should retain its
original meaning. A separate supplemental result identifies its own coverage. The phase-level acceptance
report references historical evidence by run IDs and hashes, as listed in the live plan.

Alternative: repeat all three task semantics in one new condition. That offers a single
configuration acceptance bundle but adds calls on behavior already exercised. The
supplemental option requires explicit agreement on this evidence composition before
implementation. Phase 5A remains open until the new evidence is reviewed.

## Scenario: repair a provisional workshop schedule

Use a new development-only task, separate from frozen Phase 3 fixtures. A fictional
workshop has three activities and one room. Its supplied provisional schedule contains
an overlap. The group is asked to discuss the draft, submit it as a provisional
candidate, review the conflict, replace it with a feasible schedule, and approve the
final candidate. All constraints and this workflow are visible from the beginning.

Concrete task data:

- Welcome: 09:00 to 09:15.
- Practical session: 30 minutes, after Welcome.
- Cleanup: 15 minutes, after the practical session.
- One room, no overlap, everything finished by 10:00.
- Supplied draft: Welcome 09:00 to 09:15, practical 09:10 to 09:40, cleanup 09:40 to 09:55.
- A valid correction: practical 09:15 to 09:45 and cleanup 09:45 to 10:00.

The provisional artifact is explicitly allowed as an intermediate state. Final grading
requires a final-stage artifact satisfying the schedule constraints. The artifact is
small JSON with stage and named activity intervals. Review and discussion bodies remain
free prose. No word counts, prescribed arguments, fixed personas, or exclusive roles
are added. Any participant may submit, review, replace, or approve. The operator does
not inject model responses, manufacture approvals, or repair generated text.

This is a seeded-defect integration exercise. It tests whether models can carry out a
requested review workflow and correct a real conflict. It does not measure spontaneous
error discovery, natural collaboration quality, or whether review was necessary for
models to solve the schedule. A first-turn final answer could be correct yet fail the
workflow coverage check, and that distinction must remain visible.

An alternative is a naturally ambiguous static task, which permits more emergence but
may again lack a replacement. Another is revealing a new requirement mid-session.
`TaskInstance` currently records fixed inputs and prompt, so the latter would require
an authoritative update contract, new recording evidence, and additional replay rules.
Recommend the fixed, declared exercise for this integration unit. Defer dynamic task
updates and the separate expressive-content/action-metadata design review.

## Components and data flow

- New task fixtures under `tasks/phase5/development/`, with their own definition,
  instance, source, oracle, and hashes. Preserve every existing Phase 3 fixture byte.
- A small deterministic schedule grader, registered through `experiment/evaluation.py`,
  checks schema, durations, ordering, room conflicts, deadline, and final stage. It
  grades the actual selected final artifact, not a hidden assumed replacement.
- The existing chat room owns action execution, participant-specific repair feedback,
  candidate replacement, approval invalidation, and termination. No new scheduler,
  participant-role mechanism, or dynamic task-state engine is needed.
- A supplemental planning/execution CLI freezes source, task, condition, output root,
  prices, and a single-use execution claim. Reuse existing run-session and inspection
  entry points. Keep the original three-step operator and results intact.
- A provider-free coverage check reads ordered raw events. It verifies review of the
  candidate actually replaced, substantive schedule correction, final distinct-person
  approvals, and task grading. It reports missing coverage rather than inferring it.

Expected implementation groups: task/grade contract and tests, then supplemental
operator and tests, then documentation and frozen live plan. Review each group against
this scope. No framework or new dependency is proposed.

## Acceptance checks before a live run

1. A scripted three-participant session demonstrates the whole cycle through real
   adapters with mocked SDK responses and produces an independently valid bundle.
2. The grader rejects overlap, wrong durations/order, deadline violations, malformed
   fields, and an unrevised provisional artifact. It accepts a feasible final schedule.
3. A stage-only replacement does not count as substantive correction. Review of another
   candidate, repeated approvals by one person, stale approvals, and missing reviews
   cannot satisfy the cycle check. A correct artifact alone cannot satisfy it.
4. Replacement invalidates prior approvals. Final quorum requires the entire declared
   roster, even if a participant is silenced. Ordinary termination remains separately
   recorded, and premature consensus cannot be reported as successful cycle coverage.
5. Planning uses no credentials. Execution rejects changed source/contracts and repeat
   claims. No provider call occurs after a stop condition, aside from any declared
   bounded shutdown already in progress.
6. Full offline suite and relevant CLI/inspection checks pass. Independent review checks
   evidence and acceptance criteria before claiming readiness.

## Proposed live bounds, not yet a frozen approval request

One session, Haiku and Mini unchanged, Gemini 3.8 Flash with the already tested text
profile and low native thinking. This is a declared run-specific override, not a
permanent roster change. Keep Luna migration separate from this condition.
Use fresh isolated structured memory, tools off, and prompted rationales off.

Propose six total rounds, 18 inference calls, 72,000 inference tokens, and a $0.40
inference cost gate. Allow four nonresetting closure rounds after the first candidate
so review and replacement have room before all three approvals. Retain 9 shutdown
calls, 9,000 shutdown tokens, and a $0.05 shutdown cost gate. Proposed aggregate
estimated-cost ceiling: $0.60. Keep the existing context and memory byte limits.

These are reported-usage gates, with in-flight overshoot possible. Prices and executable
bounds must be checked and frozen after offline implementation, then presented for
specific user approval. Stop after the one session, failure, invalid evidence, source
drift, infrastructure error, or user cancellation. No automatic retry, roster fallback,
budget extension, or comparative batch is included. No commits, pushes, or external
reports are authorized.

## Decisions to resolve

Recommend approving the seeded, fully declared schedule-repair exercise and one
supplemental session whose evidence is combined transparently with accepted historical
semantics. This preserves the missing full-cycle requirement while avoiding repeat
Gemini comparisons. If the user prefers a single-condition three-task gate or a
mid-session update experiment, revise scope and bounds before implementation.

The user selected the recommended supplemental schedule-repair exercise. Neither a
new three-task batch nor a mid-session task-contract update was implemented.
