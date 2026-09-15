# Phase 5A addressed-turn live validation plan

Status: explicitly approved and consumed on 2026-09-11. The
[live report](PHASE5A_ADDRESSED_TURN_LIVE_REPORT.md) records successful artifact grading,
failed full-roster approval, and a per-participant-cap enforcement mismatch.
The bounds below preserve the approved plan, including that inaccurate cap claim.
This is a new single-use attempt following the
[approved request-boundary patch](PHASE5A_APPROVAL_FAILURE_REVIEW.md#approved-request-boundary-patch).

## Objective and interpretation

Run one complete schedule-repair session to test whether the current configuration
records discussion, provisional submission, review, substantive revision, and approval
by all three participants. Check whether Mini receives the new addressed final user
turn and whether its response still copies transcript labels. A correct artifact alone
is insufficient for the Phase 5A gate.

The [last clarified attempt](PHASE5A_CLARIFIED_LIVE_REPORT.md) passed exact draft capture,
reviewed correction, and all five final grading criteria, but lacked Mini's approval.
It cost $0.04787905. Its evidence and failed approval criterion remain unchanged.

The only intended runtime change from that attempt is OpenAI's final addressed user
turn, including its measured and recorded request bytes. This is full-cycle validation,
not a controlled causal experiment or reliability estimate. Histories will diverge and
provider sampling is not controlled. A passing attempt establishes one observed cycle,
not that the patch alone caused success or that all future tasks will succeed.

A single Mini replay probe would cost less but could not satisfy the cooperative gate.
A repeated old/new comparison could test the hypothesis more directly but adds paid
calls and is unnecessary for this acceptance objective. Neither is included.

## Frozen condition

Use `scripts/run_phase5a_supplement.py` with `--task-variant explicit-draft`.
Task instance: `dev-workshop-repair-explicit-draft-step-1`.
Catalog index SHA-256:
`c427c4137907fa7710ed5b97e2596175820578116d8a394f9cdd6025cfa8e7d2`.
The supplied schedule, grading rules, and cycle checks are unchanged.

Retain Haiku (`claude-haiku-4-5-20251001`), Mini (`gpt-4o-mini`), and Flash
(`gemini-3.8-flash`) in that order, with unchanged personas and all action permissions.
Each participant may discuss, submit, review, revise, or approve. Gemini retains
`cooperative-text-v1` with low native thinking. All output caps remain 1,024 tokens.
Fresh isolated `phase2a-structured` memory starts empty, with history window 3.
Tools, evaluator providers, prompted rationales, and interactive human input are off.
No source, prompt, roster, or budget edits occur during the session.

## Bounds and enforcement

**One session, at most six rounds, aggregate estimated-cost ceiling $0.60.**

| Bound | Limit |
|---|---:|
| Inference calls / tokens / cost gate | 18 / 72,000 / $0.40 |
| Nonresetting closure rounds after first candidate | 4 |
| Shutdown calls / tokens / cost gate | 9 / 9,000 / $0.05 |
| Per-participant tokens across purposes | 20,000 |
| Context / selected memory / stored memory bytes | 32,000 / 18,000 / 32,000 |
| Tools / evaluator provider calls | 0 / 0 |

The purpose cost gates total $0.45. The aggregate $0.60 is planning headroom, checked
before execution against declared allocations and after the session against observed
cost. It is not an instantaneous billing cutoff. Runtime gates use reported usage, and
an in-flight call can cross a token or cost limit. Existing runtime and SDK retries are
unchanged. Logical operation limits do not bound every underlying network request.
No additional session, retry batch, budget extension, or fallback model is included.

Use the same frozen cost-estimation snapshots as the previous attempt, per million
input/output tokens: Haiku $1.00/$5.00, Mini $0.15/$0.60, Flash $0.75/$3.75.
These are retained experimental accounting rates, not a fresh verification of billing
prices. Report usage and estimated cost by participant and purpose, with any missing
usage or in-flight uncertainty made explicit.

## Execution and stop conditions

Fresh root: `data/runs/phase5a-addressed-turn-live-20260911/`.
Prepare `live-plan.json` after documentation is finalized. It freezes the dirty source
snapshot, identities, task variant, condition, prices, limits, and output root. Present
its exact SHA-256 for approval. A credential-free `check` must reconstruct the contract
successfully. Any source drift, including documentation edits, invalidates this plan.

Only after approval, invoke `execute` with that exact digest. It performs DNS checks
before claiming execution and loading credentials. The exclusive claim makes the
attempt single-use. Preserve raw logs, isolated memory, artifacts, and derived evidence.
Protected-path mutation checks detect changes but are not a file-tool sandbox. No model
file tools are enabled, and historical runs and ordinary memory remain untouched.

Stop after the session or an existing runtime limit, infrastructure exception, source
drift, or user cancellation. Grading, inspection, and cycle checks run afterward. A
failed gate consumes the attempt. Do not resume or rerun it automatically. The user can
say “stop” to cancel further calls. An interrupt may invoke the budgeted shutdown path.
Immediate termination can leave partial evidence and unknown in-flight usage.

## Acceptance and diagnostic review

Success requires all of the following, without relaxing the existing gate:

1. Discussion precedes the first candidate.
2. The first captured artifact equals the supplied provisional draft.
3. An attributed review targets the candidate actually replaced.
4. The replacement substantively changes the schedule and resolves its defects.
5. All five final grading criteria pass: schema, final stage, durations, order, deadline.
6. Haiku, Mini, and Flash each record approval of the final candidate ID and hash.
7. Bundle inspection is valid, source is unchanged, and plan, usage, and single-use
   evidence agree.

Report each criterion independently from runtime termination and controller status.
For every Mini conversation request, verify the final addressed user turn is present
in recorded input. Inspect raw responses for copied labels, candidate-reference errors,
finish reasons, and rejection outcomes. Track approvals invalidated by replacements,
feedback delivered to its owner, empty responses, retries, and shutdown usage. Check
review claims against actual schedule data. No parser recovery or retrospective approval
may turn a rejected response into accepted evidence.

An independent offline review will inspect the primary evidence. On success, prepare
a Phase 5A acceptance summary combining this cycle with the already accepted
produce_new/continue/revise evidence under the
[agreed composition](PHASE5A_SUPPLEMENT_LIVE_PLAN.md#purpose-and-accepted-design).
Keep the source snapshots and historical failures distinct. Phase closure requires an
explicit acceptance decision. On failure, report the remaining cause and stop.
Phase 5B implementation, roster migration, commits, pushes, and external reports are
outside this approval.

## Preparation evidence

The patch checkpoint passed 779 offline tests in 17.88 seconds. Independent review
accepted request construction and preservation checks and reran 198 focused tests in
2.57 seconds. These are prior checkpoint results, not new tests in this scoping turn.
No runtime changes are needed for the plan. Planning and checking are credential-free
and make no provider calls. The exact frozen plan and fresh CLI-check result will be
presented with the approval request.
