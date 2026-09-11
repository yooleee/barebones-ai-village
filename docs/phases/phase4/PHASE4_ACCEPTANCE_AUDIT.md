# Phase 4 acceptance audit

**Date:** 2026-09-10
**Checkpoint:** Unit 4E
**Result:** PASS for the approved offline memory-policy contract. Phase 4 is technically complete.

This audit evaluates the [accepted scope](PHASE4_MEMORY_POLICY_SCOPE.md#acceptance-matrix), not live
model performance. The primary experimental subject is the cooperating group. Single-model checks
remain diagnostic controls. No additional paid run is required by this gate, and this audit found no
unanswered live-provider question that blocks its interface-correctness requirements.

The result applies to the current dirty worktree. HEAD remains `6383111`, the Phase 3 documentation
commit. Phase 4 code, tests and documentation are not yet a committed, independently checkoutable
baseline. This report does not certify repository cleanup, authorize a commit or push, or begin Phase 5.

## Acceptance evidence

All twelve applicable criteria pass. The table names executable evidence so each conclusion can be
checked without relying on a previous session's narrative.

| Criterion | Verdict | Primary evidence and boundary |
|---|---|---|
| Configuration selects behavior | Pass | `test_matched_formal_two_model_runs_preserve_task_budgets_and_artifacts` in [integration tests](../../../tests/test_memory_policy_integration.py) exercises real `run_session` and two different provider adapters under both policies. Task, execution settings and budgets match, apart from policy identity, fresh condition/run identities and isolated roots |
| Cooperative ownership | Pass | The same integration checks distinct personal records for Haiku and Mini, shared retrieval, personal/shared writes and producer links. Other agents' private records are excluded from retrieval |
| Immutable task protocol | Pass | The matched revision task preserves exact prior-artifact text/bindings, semantic instructions, task inputs, captured artifact hash, revision lineage and attributed approvals from both agents. Grader declarations are held fixed. The test does not assign task-performance scores |
| Selection and attribution agree | Pass | [Memory evidence tests](../../../tests/test_memory_evidence.py), especially `test_provider_and_tool_followup_apply_same_recorded_retrieval`, compare actual SDK request prompts with recorded contributions across all three adapters. [Agent tests](../../../tests/test_agent.py) verify separate reference/rendered-byte measurements |
| Structured adapter compatibility | Pass | [Memory tests](../../../tests/test_memory.py) preserve explicit expected prompt bytes, window/owner ordering, exact serialized writes and legacy wrappers. Structured shutdown retains its established generation path. Compatibility does not mean reproducing nondeterministic historical provider responses |
| Budget rejection precedes mutation | Pass | `test_policy_write_budget_rejection_preserves_disk_and_retrieval` and `test_policy_write_exact_growth_boundary_and_frozen_input` protect storage, cached selection, proposal identity and accounting. Stale-source tests distinguish deletion and changed state |
| Unsupported, absent and failed remain distinct | Pass | Memory inspection/evidence tests and [no-persistence tests](../../../tests/test_no_persistence.py) distinguish missing, empty, invalid, unsupported, declined retention, lifecycle skip, budget rejection and failure. Unknown persistence remains unknown |
| Historical compatibility | Pass | Legacy migration and read-only inspection remain separate. All 49 certified bundles pass unchanged. Four archived diagnostic bundles remain readable with their actual validity states, including one known invalid bundle |
| Isolated reset | Pass within accepted ownership contract | `test_reset_rejects_protected_or_unsuitable_root` and reset tests reject protected, populated, linked and unsuitable roots. Reset deletes nothing. The operator's explicit request supplies ownership of an otherwise eligible empty root. There is no cross-condition ownership registry |
| Recorder independence | Pass | Immutable contribution tests and failure tests preserve selection and known persistence facts. An independent temporary public-API comparison verified that structured recording on/off produces equal contributions, write outcomes, growth accounting and stored bytes. No-persistence parity is covered by `test_fresh_reset_and_recording_independence` |
| Ordinary village retained | Pass | `test_no_persistence_user_participation_remains_available` uses the actual input boundary and delivers the user's contribution to the next model round. Existing structured interactive and legacy-entry tests also pass |
| Bounded experimental scope | Pass | Integration uses synthetic development inputs and mocked SDK responses. No live provider calls, held-out result inspection or tuning, policy-performance comparison, budget increase or new communication protocol was introduced |

## Verification results

Run from the repository root using the existing environment:

```sh
.aivillage-venv/bin/python -m pytest \
  tests/test_memory_policy_integration.py tests/test_no_persistence.py \
  tests/test_memory.py tests/test_memory_evidence.py tests/test_agent.py \
  tests/test_chat_room.py tests/test_main.py tests/test_experiment_schema.py \
  tests/test_experiment_recorder.py tests/test_experiment_inspection.py \
  tests/test_experiment_legacy.py -q
# 424 passed in 2.83s

.aivillage-venv/bin/python -m pytest -q
# 682 passed in 10.94s

git diff --check
# Passed
```

Compilation covers `main.py` and all Python files under `village`, `experiment`, `monitor`, `scripts`
and `tests`: **57 files passed**. Runtime and reader imports passed. The pilot CLI help command passed
without launching a village session. Frozen task files have no changes in the worktree diff.

A separate read-only checker reviewed every criterion and ran memory, memory-evidence, no-persistence,
integration and agent tests: **261 passed in 0.96 seconds**. It also ran the additional public-API
recording-independence comparison. No material blocker remained. The checker identified the reset
ownership wording qualification above, which agrees with the previously accepted detailed scope.
The primary agent performed the full regression, original-bundle inspection and documentation audit.

The historical inventory was inspected with `inspect_run_bundle`, hashing every inspected file before
and after. The 49 certified bundles are valid with zero issues. The additional archived diagnostic
inventory is:

| Archived run ID | Current read-only result |
|---|---|
| `dd56cbd9-5136-441f-bfe9-2bb0558d84ea` | Invalid, existing `open_model_operation` error |
| `6e2dde79-d78e-4478-b1e3-e4ba1e5d949b` | Valid, zero issues |
| `ded70898-7e27-48bb-8fb3-70dab9e407a4` | Valid, zero issues |
| `cd975e5b-7eb1-437b-b27e-bf23d51327b5` | Valid, zero issues |

Across these 53 bundles, 52 are valid and one remains correctly identified as invalid. All inspected
bytes are unchanged. The existing invalid diagnostic is not a newly introduced integrity failure and
was not repaired or excluded from this broader inventory account.

The three normal memory files retain their preceding checkpoint SHA-256 values:

| File under `data/memory` | SHA-256 |
|---|---|
| `gpt4o_mini.json` | `f3c9db4d1c012446f7a94cc21f541093975277045b5fbb493c6cb34a03ca268e` |
| `haiku.json` | `b15ffe5013ed26d79c7d99a31570b9610f15fee26fb5ad067a663feefb02fd53` |
| `shared.json` | `3ada3511abc912cf48ca27142b0a19562e5c7c849284a3c80912c5bc07698879` |

Provider-free planning passed using:

```sh
.aivillage-venv/bin/python scripts/run_phase3_pilot.py plan \
  --agent-id haiku --max-total-cost-usd 1.25 \
  --output-root /private/tmp/4e-provider-free-plan
```

It constructed no provider clients and retained the five-step $0.80 declared maximum with a $1.25
ceiling. The temporary plan is diagnostic only, predates the final report update, and is not approved
for execution. A future live run needs a fresh source-bound plan and separate exact-hash approval.
All **78 local links** across the six audited documents resolve. Final `git diff --check` passed.

## Limits and next boundary

- The two implemented policies are structured recent-history memory and no persistence. Richer memory
  representations, retrieval strategies, backup policies and performance comparisons remain later work.
- No persistence retains current conversation history and authorized task artifacts. It is not
  within-session amnesia. Its lower actual shutdown usage is intentional. Declared budgets stay fixed.
- Exact delivery and provenance do not establish faithful model reasoning or that a model used memory.
  Model-authored rationales remain unsuitable as presumed chain-of-thought or default training targets.
- Memory-byte allowances retain the legacy canonical-reference measurement. Rendered bytes are reported
  separately. Comparability across future representations requires the already planned later review.
- The runtime is sequential. Explicit root ownership, fresh isolation and the current safe reset rules
  are operational requirements, not a concurrency-safe ownership registry or filesystem transaction.
- The successful synthetic formal revision demonstrates the existing artifact protocol with two models.
  It does not validate a live protocol combining extended discussion and strict artifact submissions.
- The audit makes no source-code, configuration or test changes. Documentation corrections remove stale
  scoping-only claims in the index and agent guide and qualify reset ownership. Historical checkpoint
  narratives remain intact.

Phase 4's approved offline acceptance gate is satisfied. The recommended next engineering step is to
scope Phase 5A's cooperative discussion/submission protocol, preserving task semantics, strict artifact
capture and candidate-bound approvals. Long-horizon task coverage and meaningful memory comparisons
remain later milestones. Phase 5 implementation, paid validation, Git publication and external reports
require their own authorization. No unresolved decision blocks this Phase 4 technical checkpoint.

## Subsequent post-phase rerun checkpoint

The initial live rerun stopped after seven completed sessions and an interrupted eighth. A second
attempt stopped after connection timeouts. The final 15-session retry completed and was user-accepted.
The [replication report](PHASE4_LIVE_REPLICATION_REPORT.md) preserves each attempt, the repaired
harness stop check and one unexplained isolated Gemini empty-text response in the accepted batch.
The offline contract verdict is unchanged. Approved bounded cleanup and verification precede
commit planning and Phase 4 closure. See the [cleanup audit](PHASE4_STABILIZATION_AUDIT.md).
