# Phase 5A paired Gemini live results, 2026-09-11

Status: both explicitly approved attempts completed and are consumed. The user accepted
these results on 2026-09-11 as evidence, with the cooperative gate still open. All six task
grades passed, but **neither attempt completed the Phase 5A cooperative gate**.
No empty response occurred in either configuration. Gemini 3.8 produced fewer malformed
controls and no MAX_TOKENS finishes in this small comparison. This does not establish
long-run reliability or authorize a permanent roster change.

## Execution and controls

The [approved plan](PHASE5A_PAIRED_LIVE_PLAN.md) allowed one three-session attempt per
configuration, $0.90 each and $1.80 combined. Gemini 2.5 ran first, then 3.8. Both stopped
at the configured three-step limit, without an execution exception. No additional
provider attempt, commit, push, or external report followed.

Both plans and final results record source digest
`6a538742a69e9da846cb91e9030ed8c0c1db429f51ddccf7edf1a5ed7aa30b5f`.
No source or prompt edits occurred between attempts. This report was written afterward.
Frozen plan hashes:

- 2.5: `24503e88e2dc3d8c32877e96c9ad29d0f9222187e07fa51f8ec38ad109e78640`.
- 3.8: `3509652a65777387fa9480f2a32c31c24a384dbb2761735c701f2ee6c4dc9551`.

Evidence roots are `data/runs/phase5a-paired-20260911/gemini-2.5/` and
`data/runs/phase5a-paired-20260911/gemini-3.8/`, each with its own frozen plan,
execution claim, result, raw bundles, logs, and isolated memory. Both started empty
and retained memory only within their own sequence. Historical evidence and ordinary
project memory were preserved.

Haiku (`claude-haiku-4-5-20251001`), Mini (`gpt-4o-mini`), personas, order, task criteria,
structured memory policy, tools-off setting, prompted rationales off, and runtime
limits were held fixed. All participants retained all action permissions.
Both Gemini variants used `cooperative-text-v1` and a 1,024-token output cap.
Gemini 2.5 Flash used dynamic `thinking_budget=-1`. Gemini 3.8 Flash used
`thinking_level=low`. Prices were frozen as declared in the plan.

## Task and cooperation results

Every row below passed all five criteria: valid specification schema, expected
specification state, forbidden content absent, source task trace, and artifact lineage.
Every session terminated with `protocol_repair_exhausted`, independently of its
successful artifact grade. No accepted attributed review or within-session candidate
replacement occurred. No session obtained approval from all three participants.

| Variant | Task step / semantic | Session ID | Distinct final approvers | Estimated cost |
|---|---|---|---|---:|
| 2.5 | 1 / produce_new | `7a309345-ffc6-4f21-b441-0a2fc94a1185` | gemini_flash | $0.02590600 |
| 2.5 | 2 / continue | `95d88cc5-7ba7-4bdd-94cd-cb78f020902f` | gpt4o_mini | $0.02686660 |
| 2.5 | 3 / revise | `6075d058-2fc9-43f9-a382-db47ceb3a76b` | gemini_flash, gpt4o_mini | $0.02722520 |
| 3.8 | 1 / produce_new | `81bc933f-666d-438f-bf9d-e162dd3ef5b6` | gemini_flash | $0.02705015 |
| 3.8 | 2 / continue | `28d79a44-791d-4aa8-8aa7-2799c93cd354` | gemini_flash, gpt4o_mini | $0.03058695 |
| 3.8 | 3 / revise | `29f7a8c3-c3a7-46df-9680-8e698f484ba0` | gemini_flash, gpt4o_mini | $0.02733250 |

Task IDs are `dev-garden-planning-step-1`, `-2`, and `-3`. In each variant, step 2
references that variant's step 1 artifact, and step 3 references its step 2 artifact.
The resulting canonical artifact hashes match across variants:

- Step 1: `a71d3059c39964f1eb3ece459bc1bfc743e10c84552e2dc6801ac043f0e5c0f7`.
- Step 2: `24020354508a003c59ef324bbe17a6e53d29385c355abdf37fad409624a86f78`.
- Step 3: `c50b9b6263b8fa8344a1559c97ac939301cb5816998753cf357b9402ad91b0e2`.

| Recorded measure | Gemini 2.5 condition | Gemini 3.8 condition |
|---|---:|---:|
| Successful task grades | 3/3 | 3/3 |
| All-provider completed operations | 43 | 44 |
| Empty responses / failed operations / runtime retries | 0 / 0 / 0 | 0 / 0 / 0 |
| Gemini accepted conversation actions | 7/9 | 9/9 |
| Gemini MAX_TOKENS finishes | 4 (3 conversation, 1 summary) | 0 |
| Accepted group discussions | 8 | 7 |
| Accepted group submissions | 3 | 3 |
| Accepted group approval events | 4 | 7 |
| Rejected group controls | 12 | 10 |
| Reviews / within-session replacements | 0 / 0 | 0 / 0 |
| Full cooperative gate | Incomplete | Incomplete |
| Total estimated cost | $0.07999780 | $0.08496960 |

Approval events can repeat the same participant's approval. In particular, 3.8 step 2
has three approval events but only two distinct approvers. Submission does not itself
grant approval. Haiku recorded no accepted approval in either attempt. All rejected
actions have reason `malformed_action`. In the 2.5 condition, rejections were Haiku 3,
Mini 7, Gemini 2. In the 3.8 condition they were Haiku 4, Mini 6, Gemini 0.
The failures therefore persist across the roster even when Gemini emits valid controls.

Both gates recorded discussion, submission, all three task semantics, and grading.
Both lacked attributed review, within-session replacement, final three-participant
quorum, and a complete cycle within one session. Cross-session revision is not evidence
of the missing within-session review and replacement behavior.

## Usage and bounded shutdown

Costs below include conversation and memory shutdown. Output counts include reported
native thinking tokens where applicable. They are provider-usage estimates, not invoices.

| Variant | Participant | Purpose | Calls | Input tokens | Output tokens | Estimated cost |
|---|---|---|---:|---:|---:|---:|
| 2.5 | haiku | conversation | 9 | 20625 | 1666 | $0.02895500 |
| 2.5 | gpt4o_mini | conversation | 9 | 19547 | 819 | $0.00342345 |
| 2.5 | gemini_flash | conversation | 9 | 23954 | 5942 | $0.02204120 |
| 2.5 | haiku | personal_summary | 3 | 5073 | 589 | $0.00801800 |
| 2.5 | gpt4o_mini | personal_summary | 3 | 4448 | 304 | $0.00084960 |
| 2.5 | gemini_flash | personal_summary | 3 | 5253 | 2005 | $0.00658840 |
| 2.5 | haiku | decision_extraction | 3 | 5031 | 463 | $0.00734600 |
| 2.5 | gpt4o_mini | decision_extraction | 3 | 4421 | 312 | $0.00085035 |
| 2.5 | gemini_flash | decision_extraction | 1 | 1661 | 571 | $0.00192580 |
| 3.8 | haiku | conversation | 9 | 20421 | 1617 | $0.02850600 |
| 3.8 | gpt4o_mini | conversation | 9 | 19808 | 986 | $0.00356280 |
| 3.8 | gemini_flash | conversation | 9 | 24696 | 2111 | $0.02643825 |
| 3.8 | haiku | personal_summary | 3 | 5274 | 459 | $0.00756900 |
| 3.8 | gpt4o_mini | personal_summary | 3 | 4644 | 321 | $0.00088920 |
| 3.8 | gemini_flash | personal_summary | 3 | 5499 | 410 | $0.00566175 |
| 3.8 | haiku | decision_extraction | 3 | 5232 | 510 | $0.00778200 |
| 3.8 | gpt4o_mini | decision_extraction | 3 | 4617 | 318 | $0.00088335 |
| 3.8 | gemini_flash | decision_extraction | 2 | 3338 | 313 | $0.00367725 |

Combined estimated cost was **$0.16496740**, below the $1.80 approved ceiling.
Gemini's total cost rose from $0.03055540 to $0.03577725, despite lower output usage,
under the declared higher 3.8 prices and differing trajectories. Haiku remained the
largest cost contributor in both attempts.

Gemini 2.5 reported 7,167 thinking tokens across all 13 calls, leaving 1,351 other
output tokens. Gemini 3.8 reported 945 thinking tokens on two of 14 calls. The other
12 omit the thinking count, so the remaining 1,889 output tokens are not a fully
verified visible-token total. Missing thinking metadata is not a missing-usage failure.
All operations recorded usable input/output usage. All recorded retry attempts were 1.
Haiku finished with end_turn and Mini with stop throughout. Gemini 2.5 had nine STOP
finishes and four MAX_TOKENS finishes. All 14 Gemini 3.8 finishes were STOP.

The shutdown token gate declined Gemini decision extraction in 2.5 steps 1 and 3 and
3.8 step 1. This explains the differing operation totals and means retained memory
contents also differ. The gate checks reported usage before another call and can be
crossed by an in-flight call, as declared in the plan. A rejected extraction is not
an empty model response or a provider failure. No extra shutdown allowance was added.

## Interpretation and next decision

Under these settings, 3.8 showed cleaner Gemini control compliance and fewer output-cap
finishes. The lack of empty responses in both attempts is encouraging but cannot
identify the cause of earlier intermittent failures. The request format changed from
the original historical 2.5 run. These are single sequential trajectories with different
native reasoning settings, conversation histories, and resulting memory. They do not
establish a model-only effect or a reliable ranking.

The remaining gate gap concerns group control compliance and coverage of review,
replacement, and unanimous approval. These artifact tasks can be solved correctly on
the first submission, so spontaneous review and replacement are not guaranteed.
A next scope proposal should separate malformed-control diagnosis from a development
scenario that exercises revision, while preserving equal action permissions and
candidate-hash approval invariants. Neither a roster replacement nor a new live run
is implemented or authorized by this report.

## Verification

The primary agent ran `experiment.inspection.inspect_run_bundle` on all six bundles:
**6 valid, 0 issues**. It counted actions, finish metadata, retry numbers, grading
criteria, approval identities, and per-purpose usage from raw events and outcomes.
The preparation checkpoint's full offline suite passed 743 tests. That is historical
pre-execution verification, not a new test-suite run for this documentation update.

The independent checker separately inspected all six bundles, verified frozen
plan/claim/result hashes, matching final source digests, bounds, isolated memory,
lineage, action counts, and costs. It accepted evidence integrity and rejected gate
completion for both attempts. It made no provider calls or edits.

Documentation checks passed: 91 local file links resolved across the five updated
pages, and `git diff --check` reported no whitespace errors.
