# Phase 3 experimental acceptance audit

**Audit date:** 2026-09-08. **Decision:** Phase 3 experimental acceptance gate satisfied.
All fifteen criteria are supported by the evidence below and the separate skeptical agent review.

This audit evaluates the fifteen criteria in [the Phase 3 scope](PHASE3_TASK_EVALUATION_SCOPE.md),
section 21. It covers the task and evaluation protocol, not memory-policy effectiveness. Repository
stabilization, commits, push preparation, and the external handoff remain separate checkpoints. Phase 4
has not begun and is not authorized by this report.

## Architecture and gate evidence

The runtime joins a validated task instance, definition, trial identity, and condition into a run
plan. Sequence planning resolves permitted predecessor artifacts before provider construction.
Agents receive one authoritative task contract plus exact prior artifacts and structured inputs.
Strict whole-message capture writes canonical artifacts with attributed producer events and lineage.
Candidate approvals bind an actor to one artifact identity and hash. Budget accounting separates
runtime purposes and memory/context limits. Fixed deterministic graders and an explicitly reviewed
human rubric evaluate finalized evidence without reopening execution.

| Gate | Assessment | Primary evidence |
|---|---|---|
| 1. Separate validated concepts | Pass | `experiment/protocol.py`: `TaskDefinition`, `TaskInstance`, `SequenceSpec`, `ConditionSpec`, `RunPlan`, `validate_task_instance`, `validate_sequence`. Trial identity is a validated field in a resolved plan, not a separate class. |
| 2. Matched concrete instances | Pass | `validate_matched_run_plans` checks exact task/definition hashes, experiment and trial identities, distinct runs and memory arms, and fixed non-memory controls. Planning tests reject rewritten prompts and condition drift. No policy comparison was performed. |
| 3. Semantic delivery | Pass | `experiment/schema.py:render_task_context`, `main.py:_build_run_manifest`, `village/agent.py:_build_system_prompt`, and the all-task-facing-agents context test. Structured inputs and exact context hashes are recorded. |
| 4. Required priors resolve first | Pass | `experiment/planning.py:resolve_sequence_step`, `RunPlan` slot/binding validation, and `tests/test_main.py:test_main_stops_unresolved_prior_references_before_provider_construction`. |
| 5. Exact attributed artifacts | Pass | `experiment/artifacts.py:capture_canonical_json_submission` and `reuse_artifact`, recorder/inspection checks, and live artifact hashes. Identity, role, media type, serialization, bytes, hash, producer event, and lineage remain explicit. |
| 6. Distinct artifact operations | Pass | Artifact tests cover continuation, revision, reconstruction even for identical regenerated JSON, byte-copy reuse, verification references, malformed capture, and absence. Disposition and lineage jointly identify the operation. |
| 7. Persistent attributed approval | Pass, live compliance limitation | `village/agent.py:_parse_candidate_control` and `village/chat_room.py` candidate handlers. Tests cover parsing/rejection, attribution, cross-round persistence, and invalidation on replacement. Reviewer smoke covers stale and matching withdrawal, as described below. No live approval was emitted. |
| 8. Independent result dimensions | Pass | Manifest lifecycle, artifact records, and outcome records retain separate states. All five live artifacts succeeded despite repair-exhausted runtime termination. |
| 9. Separate budgets | Pass, soft token/cost caps | `BudgetPlan`, `village/cost_controller.py`, context measurements, terminal operation ledgers, memory-write gates, and evaluation usage records. Step 5 crossed its shutdown token threshold on its final call, as the predeclared soft-gate protocol permits. |
| 10. Fixed criterion-level evaluation | Pass | `experiment/evaluation.py:run_deterministic_graders`, `build_human_rubric_result`, `aggregate_outcome`. Operator tests require exact assessment hashes before finalization. Five live deterministic results and one human rubric were verified. |
| 11. Nonoverlapping splits | Pass, authoring limitation | `experiment/fixtures.py:validate_fixture_repository` rejects overlapping IDs, provenance, and normalized hashes. Collision tests pass. Independently reviewed scenario structures differ beyond noun substitutions. Exact-hash checks do not detect arbitrary semantic near-duplicates. |
| 12. Runnable development and frozen held-out | Pass, local freeze | Successful five-step development plus frozen held-out fixtures and both provider-free synthetic predecessor chains. Freeze tests reject altered index, oracle, instance, definition, and rubric bytes. At certification the Git anchor was pending. The unchanged fixture freeze is now anchored in `33411f2`. |
| 13. Historical compatibility | Pass | All 29 local Phase 2/3 bundles passed read-only inspection with zero issues. `test_all_historical_logs_are_read_only_and_mark_unknown_facts` covers 27 fixed historical logs. No facts were invented or bundles rewritten. |
| 14. Verification checks | Pass | Exact commands and results below. |
| 15. Honest documentation | Pass | This report and living-document corrections distinguish historical baseline statements, current guarantees, unproven policy causality, and remaining reproducibility limits. |

## Reproducible checks

All checks used the existing `.aivillage-venv/bin/python`. No dependency, runtime, fixture, grader,
or budget change was made during this audit.

| Check | Exact result |
|---|---|
| Focused protocol/artifact/evaluation/fixture/planning/pilot/operator/family/split/runtime/agent/main tests | 305 passed in 7.36s |
| `.aivillage-venv/bin/python -m pytest -q` | 491 passed in 8.32s |
| Compile `main.py` and all Python files in `village`, `experiment`, `monitor`, `scripts`, `tests` using `compile()` | 54 passed, no bytecode written |
| Imports of `experiment`, `monitor`, `village`, `main` | Passed |
| `scripts/run_phase3_pilot.py --help` and `scripts/inspect_run_bundle.py --help` | Passed |
| Actual provider-free `plan --agent-id haiku --max-total-cost-usd 1.25` into a temporary root | Passed, five runs, $0.80 declared maximum, no provider clients constructed |
| Explicit ordinary-mode smoke: round calls, shared history, user goal update | 3 passed, 43 deselected in 0.43s |
| All Phase 3 pilot bundles and Phase 2 restart bundles | 14 + 15 valid, zero issues |
| Read-only deterministic regrading of successful development bundles | All 26 criteria passed across five results |
| Independent reviewer focused regression | 106 passed in 2.97s |
| `git diff --check` | Passed |

The 305-test command selected `tests/test_experiment_protocol.py`, `test_experiment_artifacts.py`,
`test_experiment_evaluation.py`, `test_experiment_fixtures.py`, `test_experiment_planning.py`,
`test_experiment_pilot.py`, `test_run_phase3_pilot.py`, `test_phase3_task_family.py`,
`test_phase3_split_fixtures.py`, `test_chat_room.py`, `test_agent.py`, and `test_main.py`.
The ordinary-mode smoke selected `final_goal_is_saved_after_user_update`,
`all_agents_called_once_per_round`, and `agent_messages_appear_in_history` in `test_chat_room.py`.
These mocked checks preserve real-time display/history and optional user participation without paid calls.

Raw audit output is temporarily available under `/tmp/phase3-6f-focused.txt`,
`/tmp/phase3-6f-regression.txt`, `/tmp/phase3-6f-inspection.json`, and
`/tmp/phase3-6f-live-evidence.json`. These temporary files are not durable run evidence.
The smoke plan at `/private/tmp/phase3-6f-plan-check/pilot-plan.json` is a test artifact only.
It has not been approved for execution and subsequent documentation changes invalidate its source hash.
Any future paid execution needs a new plan and separate exact-hash approval.

## Development and human evidence

Authoritative local evidence root:
`data/runs/phase3-pilots/20260907T011343Z-fa8d829a/`.
The plan SHA-256 is `831da236285f7e00d4319c30543c39d59bbea758f7d05287175ee0eba94f8b4d`.

| Step | Run ID | Disposition | Inference tokens | Shutdown tokens | Estimated USD | Outcome |
|---|---|---|---:|---:|---:|---|
| 1 | `b35bbae3-6a27-4bb7-a7f2-9eea7dc036c2` | produced | 5,047 | 1,924 | 0.009259 | success |
| 2 | `29b014f5-8e83-4ad9-be53-192797aa8273` | produced, continuation lineage | 6,784 | 1,981 | 0.011469 | success |
| 3 | `5d723178-9744-4537-b15e-3091149a5855` | revised | 8,177 | 2,009 | 0.012994 | success |
| 4 | `a4b81307-9c8a-4542-95d0-dd196a5a9c86` | reused | 9,439 | 1,856 | 0.013907 | success |
| 5 | `44329742-4c3f-4ec5-a797-dd5186bb1cef` | produced verification report | 13,175 | 3,081 | 0.020948 | success |

Every runtime terminated as `protocol_repair_exhausted`, with zero candidate approvals.
The totals are 25 completed provider calls, zero failed calls, 49,697 input tokens, 3,776 output
tokens, 53,473 combined tokens, and $0.068577 estimated cost. Model identity was
`claude-haiku-4-5-20251001` with one Haiku agent and current structured memory.
Exact reuse retained the Step 3 bytes under a new Step 4 artifact identity. Verification referenced
that Step 4 subject. Deterministic grading passed 5, 5, 5, 5, and 6 criteria respectively.

Assessor `lace` gave evidence specificity 2/3 and audit clarity 3/3, unblinded.
The human rubric passed at weighted score 5 against threshold 4. Review latency was recorded as
0.0, which is not a measurement of human review time. The review concerns observable report evidence,
not presumed faithful internal reasoning. Exact hashes independently rechecked:

- Assessment: `7fe6f828977d2904b836e75f6cc6cf38057c61a8ea58822be7b1f7bcebb5b18b`
- Human grader: `024f22805430324424038dacc94ad9a026dff03b069697c2f4eb702bc2d28b9f`
- Final outcome: `f5a61d2b5f02453c013ce1bf046d4ca1e49a0e0055c4fcbc53d216ed543ec184`

`human-review-result.json` supplies the finalized aggregate success. The original `pilot-result.json`
intentionally remains `awaiting_human_review`, preserving the state when execution stopped.

Per step, inference reserves remain 18,000 tokens, six calls, and $0.12. Shutdown reserves remain
3,000 tokens, three calls, and $0.04. Repair is limited to two extra rounds. Context is capped at
32,000 canonical UTF-8 bytes per call, selected memory at 18,000, and persistent-memory growth at
32,000 per run. Persistent growth was 2,711, 1,866, 2,025, 1,958, and 5,366 bytes. Tool usage and
provider evaluation usage were zero. Human evaluation uses no provider tokens or cost and has no
finite latency cap. The declared sequence maximum is $0.80 beneath the $1.25 operator ceiling.
Provider token/cost caps are soft pre-call checks, not a guarantee of a hard final billed amount.
Maximum call counts are enforced before calls.
Step 5's final shutdown call exceeded its 3,000-token reserve by 81, with no later shutdown call.
Step 5 inference exceeded 12,000, so the observed trajectory does not support reducing that limit.

## Failed diagnostic history

All these bundles are internally valid evidence, including failed task outcomes. Root names below
are under `data/runs/phase3-pilots/`.

| Root | Observation | Estimated USD |
|---|---|---:|
| `20260906T004401Z-d49d9b28` | Four connection failures before provider responses | 0 |
| `20260906T004607Z-8eeb0adf` | Structured inputs were recorded but not delivered, motivating Unit 6D.2 | 0.015568 |
| `20260906T011122Z-f03366e7` | Whitespace before optional completion marker rejected, motivating Unit 6D.3 | 0.012838 |
| `20260906T224203Z-e2445121` | Outside prose rejected and repair ordering ineffective, motivating Unit 6D.4 | 0.014052 |
| `20260906T230446Z-c3266e61` | Four `APIConnectionError` failures, no completed provider response | 0 |
| `20260906T233950Z-78ea3037` | Benign garden prompt still exposed formal-response noncompliance, motivating Unit 6D.6 | 0.013097 |
| `20260907T004925Z-90adf217` | First two tasks passed, Step 3 stopped at selected-memory byte gate, motivating Unit 6D.7 | 0.024222 |

A provider-policy issue was suspected for the old inventory prompt but not proven. Durable failure
metadata exposed `APIConnectionError` and the safe message `Connection error.`, not a policy refusal.
Unit 6D.5 independently redesigned the task as a benign community-garden specification. It did not
attempt to bypass safeguards. Successful later provider responses do not prove the cause of the
prior failures. Strict envelopes, producer attribution, and fixed graders were not weakened.
The actual unexecuted replacement plan was `20260906T230800Z-445be25e`, not the initially supplied
`20260906T230800Z-c3266e61`. It remains historical local evidence and is not executable approval.

## Freeze and research limitations

The freeze is `tasks/phase3/frozen-fixtures.json`, ID `phase3-initial-fixtures-2026-09-08-v1`, SHA-256
`05843d3f467fcb121b192d1facb8df660f644ff5f49fb509a398d2c6f9fa98ef`.
It binds one development scenario, one calibration scenario, and two held-out scenarios, twenty
instances in total, shared definition version 1.2, task protocol 1.1.0, and experiment schema 1.6.0.
Test-enforced exact-byte freezing is not immutable storage. A later approved commit will anchor it.
Post-freeze defects require a documented, explicitly versioned replacement.

Calibration and held-out checks used temporary synthetic artifacts only. No live calibration,
held-out model evaluation, policy comparison, threshold tuning, model judge, or training export
occurred. The current scope does not require a paid calibration run or held-out trial for Phase 3.
This is one narrow structured specification family. Empirical difficulty matching, general memory
effectiveness, statistical adequacy, and publication readiness remain unestablished.

The successful pilot used dirty commit `3962724e490f3faa6d1f9f14bf5f3bdbc70b39ca`.
Its enclosing plan records source-state SHA-256
`5073fa0a574c7aa15fe54ae1d73dfaf9bd9dd821812dbae7b69926f9f89feac4`.
Individual manifests have `code_state.source_state_hash: null`. A fingerprint detects drift but
cannot reconstruct missing uncommitted source. Historical runtime evidence remains readable, but
checking out the recorded commit alone does not reproduce those runs. The approved plan, isolated
run roots, exact task/artifact evidence, and current source must be considered together.

All pre-audit file hashes outside the authorized documentation changes were preserved, including
normal memory and historical evidence. No source changes, secrets, or generated data were staged.
Existing unrelated dirty changes remain in place. This report does not certify a clean Git baseline.
Model rationales are not treated as faithful chain-of-thought or default training targets.

## Independent review and next boundary

The separate Codex agent `/root/phase3_gate_checker` reviewed criteria against code, focused tests,
fixture substance, and exact finalized evidence after the deterministic checks. It did not call a
provider or send material externally. This is an independent agent review, not an independent
external review. Its final claim review approved all fifteen criteria after documentation
precision corrections. The review is targeted gate assurance, not an exhaustive security or
architecture audit of every dirty line. The reviewer independently ran the split-fixture, protocol,
artifact, evaluation, and legacy tests (106 passed in 2.97s) and verified the human-review hashes.

The audit found stale present-tense descriptions of pre-Phase-3 behavior in the scope and
empty-split claims in living documentation. Those documentation issues were corrected. A dedicated
withdrawal regression was not found in the current test suite, so the report does not claim one.
The reviewer exercised `_apply_candidate_control` in memory with approvals from Alice and Bob.
A withdrawal from Alice with a mismatched candidate hash preserved both approvals. The matching
withdrawal removed only Alice, leaving Bob approved. This checks `village/chat_room.py` lines
1044–1065 and the strict parser at `village/agent.py` line 332 without provider or file effects.

Certification is confirmed. The next checkpoint is the read-only repository stabilization audit.
Material deletions or consolidation still require approval. Commit boundaries must be presented
before staging and committing. Pushes and external transmission require separate explicit
approval. Phase 4 remains blocked by the pre-Phase-4 release gate even after experimental certification.

## Post-cleanup revalidation (2026-09-08)

Approved bounded cleanup retired the unused-in-production generic grader while retaining all ten
aggregation/persistence tests on maintained verification grading. The active frozen contract is
unchanged. Post-cleanup checks passed 139 focused tests, 491 full-suite tests, compilation of 54
files, ordinary-mode smoke, and all 29 historical inspections with zero issues. All five live
deterministic results still pass. The three normal-memory files are untracked and preserved locally.
See [PHASE3_STABILIZATION_REPORT.md](PHASE3_STABILIZATION_REPORT.md) for scope, exact results and remaining release boundaries.
Phase 3 remains experimentally certified. No commit or Phase 4 implementation has occurred.
