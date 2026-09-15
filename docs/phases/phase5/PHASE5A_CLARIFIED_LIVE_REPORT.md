# Phase 5A clarified-request live result, 2026-09-11

Status: the explicitly approved one-session attempt completed and is consumed.
**All supplemental cycle criteria passed except full-roster approval.** The final
schedule passed all five grading criteria. Phase 5A remains open and no rerun is authorized.

## Provenance and limits

The user approved the [bounded clarified-request plan](PHASE5A_CLARIFIED_LIVE_PLAN.md).
Plan SHA-256: `cf677e3ddd133d4f0ec20f623526697dcb414c82c3801bc61452e8709517700f`.
Frozen and final source SHA-256:
`2a9f39d8e644a31cb8abed6655c82565c4b2cb0f5a454660a16e2acd7373d32c`.
No source or prompt edit occurred during execution. Documentation changed afterward.

Root: `data/runs/phase5a-clarified-live-20260911/`.
Run: `30bce538-d576-4020-9cb0-55b6283124d3`.
Task: `dev-workshop-repair-explicit-draft-step-1`.
The root preserves the frozen plan, exclusive claim, execution result, raw bundle,
logs, and fresh isolated structured memory. Historical attempts remain unchanged.

The session used five rounds, 15 inference operations, and three shutdown operations,
for **$0.04787905 estimated cost**, below the $0.60 approved ceiling. No execution
exception or model-operation failure occurred. All 18 recorded operations used retry
attempt 1 and returned nonempty text. One Gemini response ended MAX_TOKENS.

## Outcome and cycle evidence

| Criterion | Result | Primary evidence |
|---|---|---|
| Discussion before first candidate | Passed | Haiku discussion event 16, first candidate event 23 |
| Exact supplied provisional draft | Passed | Mini submission, selected at event 23 |
| Reviewed substantive final correction | Passed | Gemini review event 30, Haiku replacement event 38 |
| Correct final artifact | Passed | All five deterministic grading criteria |
| Entire roster approves final candidate | Failed | Gemini event 70 and Haiku event 97, no accepted Mini approval |

Inspection returned valid with zero issues. Termination was `protocol_repair_exhausted`.
The controller's `complete` status records completion of its one-task sequence, not
cooperative success. No accepted approval was inferred from prose or a rejected control.

Initial candidate: `52a57b7d-7bda-4ab2-930c-b93dfa03de70`, SHA-256
`b6882c100109d8b3d0b60f8b31333d74e5a25a7c057fe6f482c6e9cb9e59cfbd`.
It exactly contains the supplied provisional schedule, without the input wrapper.

Final candidate: `3a1fb304-794a-4112-a195-e4fdda618525`, SHA-256
`c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
It changes practical to [555,585] and cleanup to [585,600], keeps welcome [540,555],
and changes stage to final. Schema, final stage, duration, activity order, and deadline
all pass. The final artifact bytes match the correct final artifact from the previous run.

Accepted actions: three discussions, two submissions, one review, and two approvals.
Rejected actions: four Mini responses, two Haiku controls, and one Gemini response.

## Why approval failed

At event 43, Mini's raw response first introduced candidate
`e82279f7-1644-4224-8036-61de52357e8b` and hash
`c450e91ed4b36307a594af6fdb2de378368b570b391b0efd4bc1a43b49cdc5e4`.
Neither reference occurs earlier in the recorded events. They do not identify either
captured artifact. The response also starts with `[Flash]:`, despite being Mini's turn.
The runtime rejected it as malformed rather than assigning Flash any action.

Haiku subsequently emitted an otherwise well-formed approval and review for that same
unsupported reference, rejected as `stale_candidate` at events 58 and 78. Mini repeated
it in prefixed approvals at events 64 and 84. The shared history exposed this reference
to subsequent participants, but the trace does not establish hidden reasoning or exactly
why the models preferred it over the authoritative candidate state.

Haiku recovered to the correct reference and approved at event 97. Mini's last response,
rejected at event 104, also used the correct ID/hash but began with `[Mini]: `. Its request
at event 101 contained the exact current approval command, the speaker-prefix rejection
hint, and a list identifying Mini as the sole missing approver. Thus the immediate final
blocker was a persistent speaker prefix, not a missing candidate instruction or hint.

A provider-free parser replay rejects the recorded final Mini response. Removing only
that prefix from a temporary string yields a valid approval for the final candidate.
This explains the syntax rejection and does not alter evidence or authorize normalization.
Why the model retained the prefix despite the hint remains unestablished.

## Truncation and request delivery

Gemini's event 49 response ended at `[REVIEW candidate=... sha2`, with finish reason
MAX_TOKENS. It reported 1,020 output tokens including 981 thinking tokens and retained
nonempty text. This explains that malformed control. The next Gemini response returned
STOP and recorded a valid approval. Its other five operations ended STOP.
Thinking-token counts were absent on those five responses, not proven zero.

Mini received the prefix hint at requests 61, 81, and 101. Haiku received stale-candidate
feedback at 75 and 94. Group approval lists at request 101 showed Haiku and Gemini as
recorded and Mini as missing. The neutral runtime transitions and explicit-draft wording
are preserved in the request record. These observations validate delivery of the new
request content, not a causal claim about its effectiveness.

## Usage

| Participant | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 6 | 17,355 | 887 | $0.02179000 |
| Mini | 6 | 16,407 | 550 | $0.00279105 |
| Gemini 3.8 | 6 | 20,369 | 2,139 | $0.02329800 |
| Total | 18 | 54,131 | 3,576 | $0.04787905 |

Inference: 45,367 input and 3,169 output tokens, $0.04066865.
Shutdown: 8,764 input and 407 output tokens, $0.00721040.
The last summary crossed the 9,000-token shutdown gate to 9,171 total tokens. The runner
then declined all three decision-extraction operations. This is the declared pre-call
usage-gate behavior, not extra approved work or a provider failure. No tools or evaluator
providers ran. Costs are estimates, not invoices.

## Interpretation and disposition

Compared with the previous supplemental session, exact draft capture and the required
reviewed correction now pass, and recorded final approval increased from one participant
to two. Both request wording and conversation trajectory changed. One run per condition
cannot isolate a causal effect or establish reliability.

Do not close 5A, relax the approved criteria retrospectively, or rerun unchanged prompts
automatically. The remaining observed boundary is explicit final approval, with persistent
speaker-prefix errors and unsupported candidate references propagated in conversation.
The next focused design discussion should consider this evidence, including whether
further prompt-only fixes are sufficient and how transcript attribution can coexist with
reliable controls without unnecessarily restricting expressive content. This is separate
from adding models or the roster-flexibility architecture review.

## Verification

Primary inspection and an independent checker both found one valid bundle with zero
issues. The checker verified plan/claim/final-source hashes, the one-session bound,
all grading and cycle criteria, exact usage totals, the origin of the unsupported
candidate reference, and Mini's final prefixed approval. It accepted evidence integrity
and rejected full-cycle completion. Its parser counterfactual operated in memory only.
Neither review made provider calls or changed raw evidence.
