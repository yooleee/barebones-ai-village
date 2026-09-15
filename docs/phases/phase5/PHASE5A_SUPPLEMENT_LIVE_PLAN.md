# Phase 5A supplemental live plan

Status: explicitly approved and consumed. The final artifact passed grading, but the
cooperative gate failed. See the [live result](PHASE5A_SUPPLEMENT_LIVE_REPORT.md).

## Purpose and accepted design

The user approved the [schedule-repair scope](PHASE5A_REVIEW_REVISION_SCOPE.md): one
supplemental session testing the missing full cooperative cycle. Combine its evidence
transparently with the already accepted three-task [paired results](PHASE5A_PAIRED_LIVE_REPORT.md)
when deciding phase acceptance. Earlier gates remain incomplete historical results.
This is an integration exercise with a declared provisional defect, not a measure of
spontaneous error discovery or general collaboration quality.

The baseline task-semantic evidence is preserved in the Gemini 3.8 attempt under
`data/runs/phase5a-paired-20260911/gemini-3.8/`, with source digest
`6a538742a69e9da846cb91e9030ed8c0c1db429f51ddccf7edf1a5ed7aa30b5f`:

| Semantic | Run ID | Artifact SHA-256 |
|---|---|---|
| produce_new | `81bc933f-666d-438f-bf9d-e162dd3ef5b6` | `a71d3059c39964f1eb3ece459bc1bfc743e10c84552e2dc6801ac043f0e5c0f7` |
| continue | `28d79a44-791d-4aa8-8aa7-2799c93cd354` | `24020354508a003c59ef324bbe17a6e53d29385c355abdf37fad409624a86f78` |
| revise | `29f7a8c3-c3a7-46df-9680-8e698f484ba0` | `c50b9b6263b8fa8344a1559c97ac939301cb5816998753cf357b9402ad91b0e2` |

These bundles are not inputs or predecessor artifacts for the supplemental session.
The phase-level decision will cite both evidence sets with their different source,
task, and budget contracts. The new operator reports only its own session's criteria.

## One bounded attempt

- One session, task `dev-workshop-repair-step-1`, no successor or automatic retry.
- Haiku and Mini retain configured models/personas. Flash uses `gemini-3.8-flash`,
  `cooperative-text-v1`, native thinking low, and a 1,024-token output cap.
- Gemini's frozen prices are $0.75 input and $3.75 output per million tokens, as checked
  for the accepted paired plan on 2026-09-11. Other provider prices remain configured.
- Fresh isolated structured memory, no tools, no evaluator provider, no user turns,
  and prompted rationales off. All participants retain all action permissions.
- Six total rounds, 18 inference calls, 72,000 inference tokens, $0.40 inference gate.
- Four nonresetting closure rounds after initial candidate capture.
- Nine shutdown calls, 9,000 shutdown tokens, $0.05 shutdown gate.
- Context 32,000 bytes, selected memory 18,000 bytes, stored memory 32,000 bytes.
  The configured per-participant token cap remains in force.
- **Aggregate estimated-cost ceiling: $0.60.** Scheduled purpose cost gates sum to $0.45.
  Reported-usage gates may be crossed by an in-flight call and are not invoice guarantees.
  Existing bounded runtime and SDK retries remain unchanged.

Stop on the session limit, ordinary runtime termination, task failure, invalid evidence,
source mutation, exception, or user cancellation. A failed gate consumes the attempt.
No fallback model, extension, new comparison batch, commit, push, or external report
is authorized. Say stop to cancel calls. Interrupting may invoke the already-budgeted
shutdown path. Immediate process termination can leave partial evidence and unknown
in-flight usage.

## Operator and acceptance

[The operator](../../../scripts/run_phase5a_supplement.py) separates `plan`, `check`,
and `execute`. Plan/check do not load credentials or create provider clients.
Execution requires exact plan hash confirmation and credential-free DNS checks before
an exclusive execution claim. It uses the existing pilot runner's isolated roots,
protected-path checks, grading, and inspection. Protected-path checks are mutation
detection, not a filesystem sandbox for future model file tools.

The proposed output root is `data/runs/phase5a-supplement-20260911/`.
The frozen plan contains source digest, task fixture index hash, roster and generation
settings, pricing, budget, output paths, and preassigned run identity. Changed inputs
or existing execution state invalidate launch. A final source digest is recorded.

A passing supplemental result requires discussion before first submission, capture
of the supplied provisional draft, review of the candidate actually replaced,
a changed activity schedule that resolves the defect, a feasible final-stage artifact,
and final approval by all three distinct participants. Grading, termination, and cycle
coverage remain separate. A correct artifact alone or a draft-to-final label change
cannot pass. Earlier task results are not recomputed or relabeled.

## Offline evidence

The schedule constraint tests, real-adapter scripted sessions, negative cycle checks,
and operator safety tests passed: **51 focused tests in 2.75s**. The full offline suite
passed **763 tests in 16.92s**. The operator's full offline execution test replaces only
external SDK replies and DNS. It runs actual session recording, isolated memory shutdown,
final grading, and bundle inspection, and verifies the claim cannot be reused.
No live improvement or response-quality claim follows from these checks.

Independent preparation review accepted the fixed-roster scope and reran the focused
checks: **51 passed in 2.65s**. It found no confirmed defects within this scope and
made no edits or provider calls. Live cycle coverage remains unverified.
