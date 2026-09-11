# Post-Phase-3 historical-workload replication

**Date:** 2026-09-08. **Latest status:** Separately approved repeat completed all fifteen sessions.
Three isolated Gemini empty-text responses recurred. The first attempt below stopped after five sessions.

This was the separately approved replay of the end-of-Phase-1/2 workload after bounded cleanup.
It was not a formal Phase 3 five-step pilot, calibration trial, or held-out policy comparison.
The formal Phase 3 experimental certification remains separate. Completion of the requested
historical workload is now verified by the repeat below. The repository stabilization release gate
remains open.

## Approved plan and boundaries

Plan: `data/runs/phase3-end-phase-plans/20260908T201035Z-9fcad52b/replication-plan.json`.
Exact approved SHA-256: `02082f75a791df2fd5c476d7f68ad0d4bf9e6fea93debcb594d5df10d38a099d`.
Source fingerprint: `dd5343bbbadfaf08cf8013999b87ceb384a353e0263cc857548f2ae5c93b512f`.
The dirty worktree, exact configuration/harness hashes, empty output roots, and normal-memory
hashes were verified before credentials were loaded. An execution-time guard checked source state
before and after each returned session. Source state also matched after the stopped process exited.
No source changes occurred during execution. This report is a subsequent documentation change.

Protocol: three empty-memory smoke runs, three independent raven-poem runs, and three separate
three-run cumulative poem sequences. Exact prompts and controls are in the plan and
[PHASE3_STABILIZATION_REPORT.md](PHASE3_STABILIZATION_REPORT.md). Three configured models, thinking enabled, no tools, autonomous
mode, ten-round limits, 20,000-token soft caps per agent, and memory history window three matched
the historical workload. Current semantic prompts differ from the historical runtime.

The $1.25 cumulative estimated-cost threshold was a between-session soft stop, not a hard billing
limit. Cost did not cause this batch to stop. No new execution is authorized by retaining the plan.

## Recorded results

All five finalized bundles passed inspection with zero issues. Every started provider operation
reached a completed terminal event. The absence of provider-operation failures does not mean that
every response contained usable text.

| Position | Session | Run ID | Rounds | Termination | Calls | Tokens | Estimated USD |
|---|---|---|---:|---|---:|---:|---:|
| 1 | Smoke 1 | `8efe70a3-7772-4df9-a053-5ad041de8f3f` | 2 | consensus | 13 | 12,013 | 0.01173705 |
| 2 | Smoke 2 | `6ce3a08a-7f67-4715-9545-5a717d61edfe` | 2 | consensus | 13 | 14,766 | 0.01456675 |
| 3 | Smoke 3 | `b69e71dc-e9eb-4169-9666-ee364f0f20cd` | 1 | consensus | 10 | 7,185 | 0.00753915 |
| 4 | Independent poem 1 | `89840fce-14f9-418b-ab26-3136c8dc23a7` | 8 | budget_exhausted | 24 | 67,865 | 0.04815975 |
| 5 | Independent poem 2 | `74d9dc1d-8334-464c-a0a8-4c4dec7b886a` | 10 | agent_failures | 26 | 58,219 | 0.03898760 |
| Total started | 5 | | 23 | | 86 | 160,048 | 0.12099030 |

Totals comprise 144,879 input and 15,169 output tokens. There were 86 completed provider operations
and zero `model_operation_failed` events. No third independent poem run or cumulative sequence
started. The three smoke runs used five rounds and 36 calls, the same totals as the Phase 2 smoke
segment, but token/cost observations differed. The incomplete batch cannot be compared with a full
15-run historical total as if they represented equal work.

## Why execution stopped

In independent poem 2, Gemini returned three consecutive responses without text. Safe diagnostics
recorded one candidate with `FinishReason.STOP`, no safety ratings, and an empty `content.parts`
list. Each operation reported 2,712 input tokens and zero output tokens. The adapter recorded the
completed usage with malformed/empty-text evidence and then raised `ValueError` because there was
no text to commit as an agent message. After the bounded retries, Gemini was silenced.

Haiku and Mini later reached their token caps. With all agents silenced for mixed reasons, the
runtime recorded `agent_failures`. The historical harness treats that as an unsafe termination and
stopped before another session. The terminal UI's generic silencing text mentions a token cap even
for Gemini, whose actual total was 14,400 tokens. The diagnostic errors, not that generic display
label, identify Gemini's reason.

This is not an `APIConnectionError`, and the evidence does not identify why Gemini produced empty
text. It does not establish a provider-policy refusal. Do not loosen output parsing or invent a
successful message from these responses. Recovered/malformed conversational text remains diagnostic
evidence, not clean training data or presumed faithful internal reasoning.

## Historical harness accounting gap

The original `study_manifest.json` reports $0.0820027 and four run-metadata entries. That excludes
the $0.0389876 stopped session. `_run_one` checks unsafe termination before returning its record,
while `run_validation` appends metadata and increments the study cost only after `_run_one` returns.
The final run's bundle, transcript, inspection, and memory snapshot exist, but its per-run metadata
was not published and its cost was omitted from the aggregate study field.

The correct five-session total is $0.1209903, reconciled from the durable `run_finished` ledgers.
The derived `reconciled-result.json` beside the approved plan records both totals and their source.
Original study metadata and historical bundles were not rewritten. Run-level usage accounting and
bundle integrity remained valid. The subsequent approved repair below addresses this gap for
future batches without altering the original evidence.

## Evidence and preservation

- Run bundles: `data/runs/validation/phase3_end_of_phase_replication_20260908T201035Z-9fcad52b/`
- Study, terminal transcripts, logs, snapshots and inspections:
  `logs/validation/phase3_end_of_phase_replication_20260908T201035Z-9fcad52b/`
- Derived reconciliation: `data/runs/phase3-end-phase-plans/20260908T201035Z-9fcad52b/reconciled-result.json`

All these raw artifacts remain local and ignored. Normal project memory is unchanged, including
the three files recently untracked with approval. All 277 preexisting data/log file hashes in the
cleanup baseline remained unchanged. No old bundle or log was modified. No code was changed during
or after the execution in this reporting unit. The last complete offline suite remains 491 passed.

## Approved accounting repair (2026-09-08)

`scripts/run_phase2_live_validation.py` now retains a caller-owned attempt record through failure
paths. It captures the cost controller's recorded usage on exit and adds known cost to the study
before publishing run metadata. New study manifests use schema 1.1, with `run_attempts` summaries
and an explicit `usage_accounting_complete` flag. Unavailable usage remains null rather than being
presented as known zero. Completed and stopped attempts, inspection state, and metadata publication
are recorded separately. A metadata-write failure can retain known usage in the study if the study
file remains writable. A failure that prevents all persistence still requires bundle reconciliation.

The stop conditions remain in force. Ten added provider-free regression cases cover unsafe
termination, runtime exceptions, interruption, memory-boundary and protected-memory failures,
invalid inspection, metadata-write failure, source-guard stops, unavailable usage, and accounting
exactly once before the next cost gate. The focused harness suite passed 15 tests in 0.65 seconds.
The full suite passed 501 tests in 9.26 seconds. All 54 Python files compiled in memory, imports and
the harness help command passed, and all 34 representative bundles passed inspection with zero
issues. Inspection preserved all 503 current data/log files. All 277 pre-cleanup evidence hashes,
normal memory, and the frozen fixture manifest remained unchanged. `git diff --check` passed.

These checks use synthetic provider operations and read-only historical evidence. No paid retry
was performed. The original study and reconciled result remain unchanged. Source changes invalidate
the old execution plan for future use.

## Remaining live-workload limitation

The empty-text provider behavior is a separate issue from accounting. Review the exact adapter
inputs and diagnostics before proposing any response-handling change. Do not change budgets,
acceptance rules, models, or prompts merely to force completion. Any subsequent paid attempt needs
fresh roots and a new exact-hash plan approved separately. No commit, push, external handoff, or
Phase 4 work has occurred.

## Separately approved repeat completed (2026-09-08)

Plan: `data/runs/phase3-end-phase-plans/20260908T211911Z-6e2fe878/replication-plan.json`.
Exact approved SHA-256: `edd3b8cef9b3a13aad6a8918e115e8fda505ce6a7721b61a534fc6f4882ed7e1`.
Source fingerprint: `d2e431404d5c039164d62c129713f867db74c2cbedb6ffb17453aca3c4617b16`.
The exact plan, source, configuration, harness, fresh roots, and protected memory were checked before
loading credentials. The source guard remained active and the fingerprint matched after exit.
The harness exited zero with study status `complete`. Models, prompts, budgets, and stop rules
matched the prior attempt. Only the previously verified accounting repair changed the harness.
No source change occurred during execution. These report updates followed execution.

### Runtime and accounting evidence

All fifteen new bundles passed read-only inspection with zero issues. Every expected personal-memory
startup and shutdown count matched, including all three independent cumulative sequences. All 299
started provider operations have completed terminal events and none have failed terminal events.
This includes three completed responses that the adapter rejected for containing no text.
The study's fifteen attempt records and bundle ledgers agree on $0.51707505. Accounting completeness
is true. Usage totals are 624,956 input tokens and 66,249 output tokens, or 691,205 tokens, across
76 rounds. Runtime terminations are twelve consensus and three budget-exhausted. The $1.25 soft
between-session threshold was not reached. These are repository-estimated costs, not a billing audit.

| Session | Run ID | Rounds | Termination | Calls | Tokens | Estimated USD |
|---|---|---:|---|---:|---:|---:|
| smoke_run_1 | f8757c07-56bd-4802-9eed-9def9909541c | 3 | consensus | 16 | 17,059 | 0.01610560 |
| smoke_run_2 | c8a21fe3-90c9-4caa-a9b7-8d0b961b507f | 1 | consensus | 10 | 7,410 | 0.00807850 |
| smoke_run_3 | 5abbcf97-c140-4c30-9eb3-35815cb42f87 | 2 | consensus | 13 | 11,531 | 0.01121150 |
| independent_poem_run_1 | 0af7f93e-e1cb-49e9-9656-d917708fb8d4 | 7 | consensus | 23 | 65,958 | 0.04868770 |
| independent_poem_run_2 | 226a04f9-c9b3-4b2f-8478-305bde5e47ee | 4 | consensus | 19 | 41,069 | 0.03342795 |
| independent_poem_run_3 | b715bdca-5229-4475-948c-0b4a24e1d313 | 9 | budget_exhausted | 27 | 65,517 | 0.04339895 |
| cumulative_poem_A_run_1 | 8564b5b2-d2c4-4c61-ba1c-b92537b38f16 | 5 | consensus | 22 | 49,185 | 0.03965145 |
| cumulative_poem_A_run_2 | 8edbd3c5-e9bb-4eda-bb00-0d7cc9bd357c | 7 | budget_exhausted | 20 | 67,386 | 0.04824345 |
| cumulative_poem_A_run_3 | 4ff13ce3-a037-410d-9e7a-4289144b60cd | 5 | consensus | 22 | 55,065 | 0.04381775 |
| cumulative_poem_B_run_1 | f88c059b-042a-40e2-96ef-fa44d19da186 | 2 | consensus | 13 | 25,309 | 0.02297065 |
| cumulative_poem_B_run_2 | 03783e53-0512-42af-addc-ab21c6ca7dd3 | 7 | consensus | 24 | 65,964 | 0.04483710 |
| cumulative_poem_B_run_3 | c1a8195d-344e-40a4-b360-c5c85198c933 | 6 | consensus | 22 | 67,316 | 0.04514775 |
| cumulative_poem_C_run_1 | 897bc614-8370-46fe-9d43-e535abefa79c | 6 | consensus | 26 | 56,186 | 0.04113315 |
| cumulative_poem_C_run_2 | e02892b7-9b44-4f8c-bb32-b49176a68037 | 9 | budget_exhausted | 26 | 65,127 | 0.04415610 |
| cumulative_poem_C_run_3 | 387a1a22-68f3-47d0-a2ef-cda0db810669 | 3 | consensus | 16 | 31,123 | 0.02620745 |

### Empty-text recurrence

Three of 96 completed Gemini operations recorded `empty_text: true`, malformed response format,
and zero output tokens. They were isolated incidents, not three consecutive failures in one run.
Each next completed Gemini operation contained text.

| Session | Empty operation ID | Input tokens | Estimated USD | Next Gemini output tokens |
|---|---|---:|---:|---:|
| Cumulative B run 2 | `6e0c350f-2069-401f-8661-06c33091e567` | 3,667 | 0.0011001 | 181 |
| Cumulative C run 1 | `e9499db1-498b-4509-a2af-f7276f03ac25` | 2,579 | 0.0007737 | 152 |
| Cumulative C run 2 | `5b7633e2-deee-4417-aa2c-3801975657fd` | 1,172 | 0.0003516 | 236 |

All three terminal diagnostics showed one candidate, `FinishReason.STOP`, no safety ratings, and
empty `content.parts`. This reproduces the empty-text symptom. It does not identify its cause or
establish a policy refusal. The earlier Phase 3 `APIConnectionError` evidence remains a separate
observation. B run 2 and C run 1 later reached consensus. C run 2 ended with budget exhaustion.
No session in this repeat ended with `agent_failures`.

### Evidence paths and limitations

- Derived reconciliation: `data/runs/phase3-end-phase-plans/20260908T211911Z-6e2fe878/replication-result.json`
- Bundles: `data/runs/validation/phase3_end_of_phase_replication_20260908T211911Z-6e2fe878/`
- Study, per-run metadata, transcripts, memory snapshots and inspections:
  `logs/validation/phase3_end_of_phase_replication_20260908T211911Z-6e2fe878/`
- Empty-text diagnostics are in `terminal_transcripts/cumulative_poem_B_run_2.txt:418`,
  `terminal_transcripts/cumulative_poem_C_run_1.txt:278`, and
  `terminal_transcripts/cumulative_poem_C_run_2.txt:80` beneath that study root.

Read-only reinspection passed 49 bundles in total, including the prior 34, with zero issues.
Inspection preserved all 687 data/log files present before the derived result was written.
All 277 pre-cleanup evidence hashes and protected normal-memory hashes match. Raw evidence stays
local and gitignored. No historical study, bundle, or approved plan was rewritten.

This completed the requested historical workload, not a deterministic poem-quality evaluation.
Runtime consensus is not task success. Provider response formats include 84 structured, 98 recovered,
and 117 malformed operations across conversation and shutdown. Those categories are not quality
scores, and malformed/recovered output is not clean training data. The formal Phase 3 artifact,
lineage, and grading gate remains separate. One repeat does not estimate a reliable failure rate
or establish memory-policy performance. The dirty source fingerprint detects drift but does not
archive a reproducible checkout. The last offline suite remains 501 passed with 54 Python files
compiled. Only reports changed after this live execution, and `git diff --check` passed.
No commit, push, external handoff, or Phase 4 work occurred.


## User acceptance (2026-09-08)

The user accepted the completed repeat and chose to close Phase 3 testing and proceed with the
remaining audit and commit tasks. Three isolated empty-text responses remain a documented issue
with unknown cause. This sample does not establish or exclude an architectural cause. Additional
paid replication is outside the accepted testing scope unless separately proposed and approved.
