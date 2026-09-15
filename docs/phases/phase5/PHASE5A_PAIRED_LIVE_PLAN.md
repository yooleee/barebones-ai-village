# Phase 5A paired Gemini live attempts, 2026-09-11

Status: explicitly approved and consumed. Both attempts completed. See the
[paired results](PHASE5A_PAIRED_LIVE_REPORT.md).
The user requested one Phase 5A live attempt with Gemini 2.5 and one with Gemini 3.8.
Both are fresh runs, not resumptions of historical or consumed plans.

## Two attempts and shared controls

Execute Gemini 2.5 first, then Gemini 3.8. Each attempt uses the first three unchanged
garden development tasks: produce_new, continue, and revise. Each starts with empty
isolated structured memory and retains memory only across its own three sessions.
Predecessor artifacts come only from earlier steps in the same attempt.

The roster is Haiku, Mini, and Flash in the existing order. Haiku and Mini keep their
configured models. All personas and action permissions remain equal and unchanged.
The corrected `cooperative-text-v1` Gemini request format is used in both attempts.
No participant is assigned an exclusive proposer, reviewer, or approval role.

| Variable | Attempt A | Attempt B |
|---|---|---|
| Gemini model | `gemini-2.5-flash` | `gemini-3.8-flash` |
| Native thinking | `thinking_budget=-1`, dynamic | `thinking_level=low` |
| Output cap | 1,024 tokens, including thinking | 1,024 tokens, including thinking |
| Input/output prices per million tokens | $0.30 / $2.50 | $0.75 / $3.75 |

The 2.5 setting preserves its historical dynamic native thinking while adapting the
final request turn. The 3.8 setting is the one that passed the isolated six-request
probe. Native reasoning controls differ between model families. This is a comparison
of two declared usable configurations, not perfectly equal reasoning effort or a
model-only causal experiment. The changed model also changes subsequent conversation,
memory, and possibly termination. Report those as observed trajectories.

Prompts, task criteria, memory policy/version, history window, tools-off setting,
prompted rationales off, and runtime limits are otherwise controlled. One attempt per
configuration is exploratory evidence and cannot establish a reliable performance ranking.
Running 2.5 first introduces an order/time limitation. No extra repetition is automatic.

## Budget requiring approval

**Two single-use attempts, at most three sessions each. Estimated-cost ceiling $0.90
per attempt, $1.80 combined.** Unused allowance is not transferred between attempts.

Each session retains the [original live plan's](PHASE5A_LIVE_INTEGRATION_PLAN.md#budget-requiring-approval)
group budget: 12 inference calls, 36,000 inference tokens, $0.20 inference cost gate,
9 shutdown calls, 9,000 shutdown tokens, and $0.05 shutdown cost gate. Four total rounds
and two nonresetting closure rounds after the first candidate remain in force.
Context, selected-memory, and memory-state byte limits remain 32,000, 18,000, and 32,000.
The per-agent 20,000-token cap remains in force. There are no tool or evaluator-provider
allowances. Scheduled cost gates sum to $0.75 per attempt, with the existing headroom
to a $0.90 aggregate ceiling.

These are reported-usage gates, not invoice guarantees. An in-flight call can cross
a threshold, and failed requests can have unknown usage. Existing bounded runtime
retries and SDK behavior are retained, as in the original live integration plan.
There is no third attempt, retry batch, stronger fallback model, or budget extension.
Prices were checked against official documentation on 2026-09-11. The 3.8 introductory
rate expires after December 2026. See [Google pricing](https://ai.google.dev/gemini-api/docs/pricing).

## Stop rules and approval boundary

Each plan freezes source, configuration, identities, condition, task prefix, prices,
and output root. The operator reconstructs these before credential loading and checks
all three provider hostnames before consuming the exclusive claim. Execution requires
sandbox escalation for network access. The DNS check uses no credentials or model calls.

Within each attempt, stop on an unsuccessful evaluated task, existing runtime bounds,
invalid evidence, exception, source drift, user interruption, or the three-step limit.
Protocol coverage failure alone does not stop a task-successful prefix. Both grading
and incomplete cooperation remain visible. A normally recorded task failure or closure
failure in A does not cancel the separately approved B. Stop the pair for user
cancellation, source mutation, invalid evidence, or unresolved infrastructure trouble
that makes B unsafe or uninterpretable. No runtime code or prompts change between A and B.

The second plan must pass its own source check before execution. An execution claim is
never deleted or reused. DNS failure before claim does not consume the attempt.
Ask the assistant to stop calls or terminate the process to cancel. Ctrl-C may invoke
the already-budgeted memory shutdown path. Immediate termination can leave partial
evidence and unknown in-flight usage.

Fresh output roots:

- A: `data/runs/phase5a-paired-20260911/gemini-2.5/`
- B: `data/runs/phase5a-paired-20260911/gemini-3.8/`

Each has its own frozen `live-plan.json`, execution claim, runs, logs, memory, and
execution result. The result now also persists the final source digest. Historical
run bundles and normal project memory are preserved. No commits, pushes, external
reports, or permanent roster change are authorized by this plan.

## Comparison and acceptance

Report per attempt and per task:

- Task outcome and each grading criterion, with exact predecessor lineage.
- Empty model responses, missing-usage failures, finish reasons, and consumed retries.
- Accepted discussion, submission, review, replacement, approval, and rejected controls.
- Final approval quorum, runtime termination, and full cooperative-cycle coverage.
- Calls, visible/thinking usage where reported, and estimated costs by model and purpose.

The existing Phase 5A gate is unchanged: all three task semantics and grading must be
recorded, and at least one session must contain discussion before submission, review
of a subsequently replaced candidate, and final approval by all three participants.
Cross-session task revision does not satisfy within-session candidate replacement.
A correct artifact or a smaller bill alone does not establish better collaboration.

The [operator](../../../scripts/run_phase5a_live.py) accepts `--gemini-variant 2.5` or
`--gemini-variant 3.8` when preparing a plan. Execution reads the frozen variant instead
of a mutable command-line model choice. The 2.5 adapter extension sends an explicit
thinking budget and records it in the condition. It does not send thinking_level.
The 3.8 condition retains the tested low level. The on-disk config is unchanged.

## Offline verification

On 2026-09-11, `.aivillage-venv/bin/python -m pytest -q --tb=short` passed **743 tests
in 15.43s**. The independent checker accepted preparation and reran the focused adapter,
configuration, live-operator, and cooperative-protocol tests: **162 passed in 3.72s**.
Temporary provider-free execution checks for both variants injected DNS failure and
confirmed that credentials were not loaded and no execution claim was created.
Python compilation and `git diff --check` passed. The two final plan hashes are presented
after this source/documentation checkpoint. No paid calls occurred during preparation.
