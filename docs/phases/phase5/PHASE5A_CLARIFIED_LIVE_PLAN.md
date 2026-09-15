# Phase 5A clarified-request live validation plan

Status: explicitly approved and consumed on 2026-09-11. See the
[live result](PHASE5A_CLARIFIED_LIVE_REPORT.md): all cycle criteria passed except
full-roster approval. This attempt used both
[verified clarification units](PHASE5A_REQUEST_CLARITY_SCOPE.md).

## Objective and interpretation

Validate the full cooperative path under clarified requests: discussion, exact
provisional submission, attributed review, substantive correction, and final approval
by every participant. Independently grade the final schedule and inspect the bundle.
Keep task outcome, runtime termination, and cycle coverage distinct.

The [previous supplemental attempt](PHASE5A_SUPPLEMENT_LIVE_REPORT.md) passed final
grading but failed exact initial-draft capture, the required correction chain, and
full-roster approval. It cost $0.04370455. Preserve its raw evidence and failed gate.
This new attempt tests the combined current configuration. It is not a matched causal
experiment, a model ranking, or a demonstration of general collaboration quality.

A successful new cycle can support a Phase 5A acceptance review together with the
accepted produce_new/continue/revise evidence listed in the
[original supplemental plan](PHASE5A_SUPPLEMENT_LIVE_PLAN.md#purpose-and-accepted-design).
Do not retroactively upgrade old gates or imply those observations share one source
snapshot. Phase closure follows evidence inspection and an explicit acceptance decision.
The separate Luna and roster-flexibility review remains outside this attempt.

## Changes and controlled factors

Changes since the previous supplemental run:

- Cooperative round transitions use neutral runtime guidance.
- Copied speaker labels receive specific, participant-owned rejection feedback.
- Candidate context shows recorded approvers and missing approvals.
- The new task prompt explicitly selects `inputs.draft`, excluding the input wrapper
  and `inputs.constraints` from the initial artifact.

The task variant is `explicit-draft`, instance
`dev-workshop-repair-explicit-draft-step-1`. Its frozen catalog index is
`c427c4137907fa7710ed5b97e2596175820578116d8a394f9cdd6025cfa8e7d2`.
The original schedule inputs, source scenario, grading constraints, and cycle checks
are unchanged. This is revised wording of the same development problem, not independent
new data. Original fixture bytes and the consumed plan remain intact.

Use Haiku (`claude-haiku-4-5-20251001`), Mini (`gpt-4o-mini`), and Flash
(`gemini-3.8-flash`) in the same order and with the same personas and action permissions.
Gemini retains `cooperative-text-v1`, low native thinking, and a 1,024-token output cap.
Fresh isolated structured memory starts empty. Tools, evaluator providers, prompted
rationales, and interactive human input are off. No source or prompt edits occur during
execution. The run-specific model override does not alter the configured default roster.

## Newly requested bounds

**One session only, aggregate estimated-cost ceiling $0.60.**

| Bound | Limit |
|---|---:|
| Total rounds | 6 |
| Inference calls / tokens / cost gate | 18 / 72,000 / $0.40 |
| Nonresetting closure rounds after first candidate | 4 |
| Shutdown calls / tokens / cost gate | 9 / 9,000 / $0.05 |
| Per-participant token cap across purposes | 20,000 |
| Context / selected memory / stored memory bytes | 32,000 / 18,000 / 32,000 |
| Tools / evaluator provider calls | 0 / 0 |

The purpose cost gates sum to $0.45. The $0.60 aggregate ceiling retains the existing
headroom, not an extra allocation to extend the run. Limits use reported usage and may
be crossed by an in-flight call. They are not invoice guarantees. Existing runtime and
SDK retry behavior remains unchanged, so budgeted operation counts are not a promise
about every underlying network request. The earlier run's shutdown overshoot shows
why this distinction matters.

Frozen standard synchronous prices per million input/output tokens:
Haiku $1.00/$5.00, Mini $0.15/$0.60, Gemini 3.8 $0.75/$3.75.
These retain the snapshots used in the accepted preparation and earlier same-day run.
Report actual usage and estimates, including missing-usage uncertainty if it occurs.

## Stop conditions and isolation

Use a fresh root: `data/runs/phase5a-clarified-live-20260911/`.
The plan freezes source, variant, catalog hash, condition, prices, budgets, output root,
and run identity. `check` reconstructs the actual contract without credentials.
`execute` requires the exact approved digest, credential-free DNS checks, and an
exclusive execution claim before loading credentials or constructing providers.

Stop after the one session, any existing runtime bound or termination, unsuccessful
task grade, invalid evidence, source drift, infrastructure exception, or user
cancellation. A failed gate consumes the attempt. No automatic rerun, fallback model,
budget increase, or comparison batch is included. Ask to stop to cancel further calls.
An interrupt can invoke the already-budgeted shutdown path. Immediate termination can
leave partial evidence and unknown in-flight usage.

Historical bundles and ordinary memory are preserved. The existing runner checks
protected paths for mutation, which is detection rather than isolation for future file
editing tools. No model file tools run here. No commit, push, external report, or roster
migration is authorized.

## Acceptance and diagnostic report

Required for supplemental success:

1. Discussion occurs before the first candidate.
2. The first captured artifact equals the supplied provisional draft.
3. An attributed review targets the candidate actually replaced.
4. The final replacement changes the activity schedule and resolves its defects.
   A stage-only change does not count.
5. All five final grading criteria pass: schema, final stage, durations, order, deadline.
6. Every declared participant records approval of the final ID and hash. Repeated
   approvals do not replace missing participants' votes.
7. Inspection is valid and frozen-plan, source, cost, and single-use evidence agree.

The report should enumerate every criterion and exact candidate transition even if the
aggregate gate fails. Report prefix-related rejections, other rejected actions, whether
feedback reached its owner, recorded approval lists versus later completion claims,
empty responses, finish reasons, recorded retries, and usage/cost by participant and
purpose. Check review claims against schedule data rather than treating prose as proof.
Independent review will verify primary evidence without further provider calls.

If the cycle fails, stop and analyze the exact unresolved behavior. If it succeeds,
prepare the phase-level acceptance summary using the already agreed evidence composition.
Neither result automatically authorizes another experiment or implementation unit.

## Preparation evidence

No runtime code change is needed for this plan. The clarification checkpoint's full
suite passed **773 tests in 17.69s**. Independent Unit 2 review reran **19 focused tests
in 2.22s**, including both variants through mocked SDK boundaries, actual recording,
grading, inspection, and shutdown. Unit 1 independently passed its request/state checks.
These are recorded preparation results, not new paid validation or fresh full-suite runs.
The final frozen plan and CLI check are produced after this documentation checkpoint.
