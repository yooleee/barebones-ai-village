# Phase 5A addressed-turn live result, 2026-09-11

Status: the approved single attempt is completed and consumed. The final artifact and
reviewed correction passed, but full-roster approval failed. A separate plan-enforcement
mismatch was discovered: the documented per-participant token cap is bypassed in formal
runs. Phase 5A remains open. No additional provider call or implementation is authorized.

## Provenance

The user approved the [bounded plan](PHASE5A_ADDRESSED_TURN_LIVE_PLAN.md).
Plan SHA-256: `2f340df40ea5a945ed19455515f84de567aaa893f8ce6f6a2570d18eb31e643d`.
Frozen and final source SHA-256:
`6add46fe7ccf0a1c3c1630b1a417410af546f1f036595d0ef87993a55d703762`.
No source or prompt changes occurred during execution. Documentation changed afterward.
Root: `data/runs/phase5a-addressed-turn-live-20260911/`.
Run: `55da2cbd-8572-42e7-92ae-a4647e7158fd`.
Task: `dev-workshop-repair-explicit-draft-step-1`.
The root preserves the plan, exclusive claim, result, raw bundle, logs, and isolated memory.

The session ran six rounds and 18 conversation operations, followed by three summaries.
All 21 operations returned nonempty text on recorded retry attempt 1. None failed or
reported truncation. Estimated cost was **$0.05777505**, below the $0.60 approved ceiling.
Inspection is valid with zero issues. Termination is `protocol_repair_exhausted`.
The controller's `complete` status is not cooperative success or plan compliance.

## Acceptance results

| Criterion | Result | Evidence |
|---|---|---|
| Discussion before submission | Passed | Haiku event 16, first selection event 50 |
| Exact supplied provisional draft | Passed | Flash submission selected at event 50 |
| Attributed review before substantive correction | Passed | Haiku review event 58, Flash replacement event 71 |
| Correct final schedule | Passed | All five deterministic grading criteria |
| Entire roster approves final ID and hash | Failed | Haiku event 98 and Flash event 131, no Mini approval |
| Evidence integrity and source consistency | Passed | Valid inspection, matching frozen/final source, one claim and bundle |
| All documented execution bounds | Failed | Per-participant cap not enforced by formal budget mode |

Initial candidate: `6e5813f8-3099-4985-8f71-d0dde83425db`, SHA-256
`b6882c100109d8b3d0b60f8b31333d74e5a25a7c057fe6f482c6e9cb9e59cfbd`.
Final selected candidate: `008f240c-65e8-446a-a7b0-399cfa35e582`, SHA-256
`c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
It has welcome [540,555], practical [555,585], cleanup [585,600], and stage final.
Schema, final stage, durations, activity order, and deadline pass.

Flash submitted identical final bytes again at event 110. The recorder captured artifact
`313ad56c-4dc3-468a-b265-565d900eec89`, but the selected candidate did not change and
Haiku's existing approval remained valid. There was no approval invalidation on the
earlier provisional-to-final replacement because no approvals had yet been recorded.

Accepted actions: three discussions, three submissions, one review, two approvals.
Rejected actions: all six Mini turns and three Haiku turns. All Flash actions were accepted.

## What failed and what the patch established

All six Mini requests (19, 39, 61, 82, 102, 122) end with the addressed user turn.
Raw provider text matches normalized text. The new request layout was delivered, but
speaker labels and incorrect controls persisted:

| Mini response event | Observed output | Runtime result |
|---|---|---|
| 20 | Provisional submission with markers and JSON on one line | Rejected at 23, malformed_submission |
| 40 | `[Mini]:` prefix plus one-line final submission | Rejected at 43, malformed_submission |
| 62 | Unprefixed withdrawal for the actual provisional candidate | Rejected at 64, not_approved |
| 83 | `[Flash]:` withdrawal with an unsupported candidate and non-hex hash | Rejected at 85, malformed_action |
| 103 | Unprefixed withdrawal for the actual final candidate | Rejected at 105, not_approved |
| 123 | `[Mini]:` withdrawal with another unsupported candidate and non-hex hash | Rejected at 125, malformed_action |

The submission parser requires marker lines separate from JSON. The first rejection
therefore does not depend on a speaker prefix. The two well-formed withdrawals target
real candidates, but Mini had no recorded approval to withdraw. State explicitly says
“Your recorded approval: not approved.” Prefix feedback reached requests 61 and 102.
The final request contained not_approved feedback, the correct candidate, exact controls,
and the runtime approval list. Missing delivery does not explain these failures.

Haiku first introduced unsupported references at responses 77 and 117, which Mini then
repeated at 83 and 123. Neither reference appears earlier in the event stream. Both
hash-like strings contain non-hex characters. Authoritative candidate state continued
to supply the real ID and hash. The observations are consistent with transcript copying
and weak separation between conversational content and executable controls. They do not
reveal internal model reasoning or establish why Mini selected withdrawal.

Haiku's first rejected review used the task-instance name in the candidate field before
any candidate was captured. Its later valid provisional review included an embedded
submission and COMPLETE marker. These remained opaque review prose and did not submit
or approve anything. Flash subsequently made the actual final submission. This confirms
why process claims must follow recorded effects rather than prose declarations.

Review quality also had limits: the provisional practical and cleanup intervals meet
at 580, so they do not overlap each other. Ending at 595 satisfies a “by 600” deadline.
Claims to the contrary in Haiku's reviews were incorrect. The real schedule defect was
practical overlapping welcome. Moving practical later requires moving cleanup later to
retain ordering and duration. The actual final correction satisfies all constraints.

This run falsifies any claim that the addressed turn reliably eliminates label copying.
It does not isolate a causal effect of the patch or justify comparing model quality from
one stochastic run. More copies of prompt warnings or an unchanged rerun are not the
recommended next step. A focused protocol design review should consider separating
machine-action metadata from freely expressed discussion, retaining participant identity,
strict candidate-hash approvals, and equal action permissions. No such redesign is
implemented or approved here.

## Usage and the plan-enforcement mismatch

| Participant | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 7 | 22,591 | 1,729 | $0.03123600 |
| Mini | 7 | 22,267 | 525 | $0.00365505 |
| Flash | 7 | 25,882 | 926 | $0.02288400 |
| Total | 21 | 70,740 | 3,180 | $0.05777505 |

Conversation: 59,922 input + 2,828 output = 62,750 tokens, $0.04948375.
Shutdown: 10,818 input + 352 output = 11,170 tokens, $0.00829130.
The final summary crossed the 9,000-token shutdown allowance. Three subsequent decision
extractions were denied at events 151, 153, and 155. This is the declared reported-usage
overshoot behavior. No tools or evaluator providers ran.

The 20,000-token per-participant row in the approved plan was inaccurate for this runtime
mode. `CostController.budget_remaining` delegates to purpose budgets when a formal
`BudgetPlan` is present. `record` silences participants at the legacy cap only when no
formal plan exists. Thus formal runs do not enforce both limits. Haiku and Flash already
had 20,537 and 22,769 conversation tokens before their summaries were allowed. Final
participant totals were 24,320, 22,792, and 26,808. This cannot be described solely as a
single in-flight call crossing an enforced per-participant cap.

An offline reproduction using the actual condition records 20,001 Haiku tokens and
finds both conversation and summary calls still allowed. The configured cap is 20,000.
The operator's frozen condition includes purpose budgets but does not include this
legacy cap as an enforced per-participant contract. The approved prose overstated the
runtime guarantee. This finding is an additive correction, not a rewrite of earlier plans.

The total cost, inference calls/tokens, session count, and round limits remained within
bounds. The cap mismatch still fails the plan-compliance criterion. Before any further
paid run, explicitly resolve whether formal runs should enforce a per-participant cap
as well as purpose budgets or whether plans should declare only the intended formal
limits. No budget behavior was changed during or after this attempt.

## Verification and disposition

The execution command exited 0. Offline inspection returned valid with 160 events,
21 started and finished model operations, zero failed operations, and zero issues.
The cycle checker returned four passing criteria and full_roster_approval=false.
The frozen plan digest, execution claim, final source, raw outputs, and usage were
checked directly. No full test suite was rerun for this evidence and documentation turn.

Phase 5A cannot close under the existing gate. Preserve the successful artifact and
reviewed correction as evidence, record the unresolved approval failure and budget-plan
mismatch, and stop. No repeat attempt, Phase 5B implementation, commit, push, external
report, roster change, or runtime patch is included in this completed authorization.

Independent review accepted evidence integrity and independently reproduced the grading,
cycle, request-delivery, source/claim, and usage results. It rejected overall acceptance
for missing Mini approval and the unenforced per-participant cap. It also confirmed
that Flash's discussion at event 89 described the already-final candidate as provisional.
No checker edits or provider calls occurred.
