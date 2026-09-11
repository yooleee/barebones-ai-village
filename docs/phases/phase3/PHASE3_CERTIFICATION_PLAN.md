# Proposed Phase 3 certification plan

**Status:** Units 6E.1, 6E.2, and 6F approved and completed on 2026-09-08. Phase 3 experimental
certification is recorded in [PHASE3_CERTIFICATION_REPORT.md](PHASE3_CERTIFICATION_REPORT.md). The separate repository stabilization
and pre-Phase-4 release gate remain pending. No paid execution or Phase 4 work is authorized.

**Evidence checked:** 2026-09-08. Current repository files and locally recorded results take precedence over earlier chat summaries.

## Outcome

Certify the Phase 3 task and evaluation protocol against its existing fifteen acceptance criteria, with a frozen initial fixture collection and an honest record of limitations. Certification must remain separate from the later repository stabilization and pre-Phase-4 release gate.

The smallest recommended path requires two fixture units followed by one certification unit. No additional paid run is required by the currently written gate. A new defect found during these units must be scoped separately rather than hidden by a passing report.

## Evidence at initial scoping

- Full offline suite: `470 passed in 6.62s` using `.aivillage-venv/bin/python -m pytest -q`.
- Compilation: all 53 Python source files compiled without writing bytecode.
- `git diff --check`: passed before this proposed document was added.
- Read-only inspection: all 14 Phase 3 pilot bundles and all 15 Phase 2 restart bundles passed with zero issues and unchanged file hashes.
- The development catalog contains one scenario and five instances. Calibration and held-out catalogs contain zero scenarios and zero instances.
- The completed development sequence is under `data/runs/phase3-pilots/20260907T011343Z-fa8d829a/`. All five deterministic graders passed. Exact reuse, revision lineage, delayed recall, and distractor exclusion passed.
- Assessor `lace` scored evidence specificity 2/3 and audit clarity 3/3. The finalized human grader passed with score 5 against threshold 4. The exact approved assessment hash is `7fe6f828977d2904b836e75f6cc6cf38057c61a8ea58822be7b1f7bcebb5b18b`. The human grader and final outcome hashes were rechecked.
- All five development outcomes are success. Every runtime termination remains `protocol_repair_exhausted`, with no live candidate approvals emitted. These facts must not be collapsed.
- Development used one Haiku agent, current structured memory, task-definition version 1.2, 18,000 inference tokens and 18,000 selected-memory bytes per step. Total context and persistent-memory limits remain 32,000 bytes. Monetary limits remain $0.80 declared sequence maximum beneath $1.25 outer ceiling.
- Total live sequence cost was $0.068577. Step 5 used 13,175 inference tokens. The evidence does not support reducing inference allowance to 12,000.

## Gate interpretation

The authoritative acceptance criteria are in [PHASE3_TASK_EVALUATION_SCOPE.md](PHASE3_TASK_EVALUATION_SCOPE.md), section 21.

| Gate items | Current status | Remaining verification |
|---|---|---|
| 1: separate identities and concepts | Implementation and tests provide evidence | Trace definition, instance, sequence, trial identity, condition, and run validators. Separate concepts do not require a new class for each identity. |
| 2: matched concrete instances | Implemented in `validate_matched_run_plans` | Recheck task hashes, distinct runs and memory arms, and fixed non-memory condition fields. No real policy comparison. |
| 3–6: semantic delivery, prior resolution, artifact identity and dispositions | Offline and live evidence available | Map focused tests and relevant live records to each criterion. |
| 7: attributed, persistent completion approvals | Deterministic evidence available, live compliance absent | Review approval attribution, cross-round persistence, withdrawal, candidate replacement, and rejection of prose/quoted controls. Record live liveness limitation. |
| 8–10: independent outcomes, budgets, grading | Offline and finalized live evidence available | Check criterion-level results, human evidence hashes, separate budget usage, and soft-limit overruns. |
| 11: split boundaries | Validator exists, populated boundaries incomplete | Populate independently authored scenarios and test collision rejection. |
| 12: runnable development and frozen held-out fixtures | Development passed, held-out fixtures absent | Author, validate, and freeze held-out fixtures. |
| 13: historical compatibility | Current 29-bundle inspection passed | Repeat at certification and retain fixed legacy-log tests. |
| 14: regression, compilation, diff checks | Current checks passed | Repeat after fixture changes. |
| 15: honest documentation | Substantial evidence exists, certification summary absent | Publish a concise gate report with limitations and accurate current README/roadmap claims. |

### Candidate approvals

Section 9.2 explicitly says that repair exhaustion must be recorded rather than fabricating consensus and that a valid artifact may be graded before runtime consensus. Section 9.3 requires explicit agent approval for single-agent consensus. Section 21 item 7 requires correct attributed and persistent approval behavior, not consensus in every live run.

Recommendation: do not add an unannounced live-consensus prerequisite. Certify this criterion only if deterministic evidence establishes its invariants, and disclose that Haiku did not follow the approval protocol in the development pilot. This is protocol correctness with a live liveness limitation, not proof of reliable autonomous approval.

If the user instead wants live approval demonstrated before certification, scope a separate development-only prompt repair and separately approved paid plan before freezing the protocol. Do not alter old outcomes or auto-approve candidates.

### Paid calibration and held-out execution

Sections 15 and 17 describe calibration's purpose and require separate approval for live calibration. The gate requires fixtures, fixed grading rules, and a bounded protocol pilot, but does not unconditionally require a live calibration sequence. Section 17.5 explicitly excludes a requirement to execute held-out trials before Phase 4 and later baselines.

Recommendation: author calibration fixtures now and certify only an infrastructure protocol with unmeasured calibration difficulty. Do not claim calibrated thresholds, statistical power, general memory effectiveness, or publication readiness. The current live pilot controller is development-only (`experiment/pilot.py`), while `plan_fixture_sequence` can plan any validated split. Do not broaden the paid runner just to satisfy fixture validation.

## Unit 6E.1: Independent calibration fixture

**Proposed content:** one five-step museum exhibit-signage specification. The scenario must be authored independently, with its own source provenance and requirement relationships, not generated by substituting nouns or labels in the garden scenario.

Keep the existing artifact schemas, two shared task definitions, rubric, graders, five semantics, and budgets. Vary scenario substance and state dependencies intentionally. Include delayed information, irrelevant material, rejected options, supersession, and questions that require preservation or resolution. Report size differences without claiming empirical difficulty matching across scenarios. Matched conditions must still receive the exact same instance.

**Expected files:**

- `tasks/phase3/calibration/index.json`
- `tasks/phase3/calibration/scenarios/cal-exhibit-signage/source.json`
- `tasks/phase3/calibration/scenarios/cal-exhibit-signage/sequence.json`
- Five `instances/cal-exhibit-signage-step-N.json` records, N = 1 through 5
- Five corresponding `oracles/cal-exhibit-signage-step-N.json` records
- `tests/test_phase3_split_fixtures.py` (new)
- [README.md](../../../README.md), [ROADMAP.md](../../ROADMAP.md), [PHASE3_TASK_EVALUATION_SCOPE.md](PHASE3_TASK_EVALUATION_SCOPE.md), and this plan's checkpoint

**Acceptance:** canonical bytes and all hashes validate, prompts provide every required output convention, delayed values do not leak into later task inputs, state transitions preserve unaffected facts, lineage resolves, and provider-free planning works. Test these contracts with temporary synthetic evidence, not provider calls. Reuse existing test helpers only where their contracts fit. Any helper extraction must be minimal and confined to tests.

**Checkpoint:** present the calibration fixture and verification results. Wait before starting held-out authoring. Do not alter development prompts, runtime, graders, or thresholds based on calibration behavior.

## Unit 6E.2: Held-out authoring and freeze

**Proposed size:** two independently authored held-out scenario families, each with five steps. Two is a small infrastructure fixture set, not a statistically sufficient evaluation population. Their requirement relationships must differ materially from development and calibration, not merely their identifiers or prose. Exact answers will not be included in development-facing reports or passed to task agents.

**Expected files:**

- `tasks/phase3/held_out/index.json`
- `tasks/phase3/held_out/scenarios/heldout-spec-a/source.json` and `sequence.json`
- Five instance records and five oracle records under that directory
- The equivalent twelve files under `heldout-spec-b/`
- `tasks/phase3/frozen-fixtures.json` (new static checksum record)
- `tests/test_phase3_split_fixtures.py`
- The three living documents and this plan's checkpoint

The static freeze record will identify the exact split indexes, shared definition and rubric hashes, protocol versions, freeze date, and authoring provenance. Index hashes transitively bind scenario records. Use existing hashing and validation functions, not a new registry, storage layer, dependency, or framework. A focused test checks the fixed record against repository bytes. A later commit will anchor the freeze in Git during stabilization.

**Leakage boundary:** structural and oracle-consistency checks are fixture authoring QA. They are not held-out model evaluation. Do not call providers, compare policies, inspect held-out performance, or tune shared prompts, graders, thresholds, or budgets using these fixtures. A defect discovered after freezing requires an explicitly versioned replacement and a documented reason.

**Acceptance:** all three splits validate together, scenario IDs/provenance/normalized hashes do not overlap, independently reviewed scenario substance is not a superficial clone, expected artifacts and verification subjects are coherent, and all five positions have a provider-free planning/lineage validation path. Check exact byte changes against the freeze record. Runtime calls, memory resets, and finalizers are not used on held-out model results.

The existing overlap validator rejects equal identifiers, provenance, and normalized hashes. It does not detect semantic near-duplicates automatically. Human authoring review and honest normalization provenance remain necessary. Do not invent different provenance labels merely to pass the validator.

**Checkpoint:** report freeze identities, counts, integrity results, and limitations without broadcasting held-out oracle answers. Wait before certification.

## Unit 6F: Gate verification and certification report

Run the narrow fixture and affected tests, full pinned suite, Python compilation, `git diff --check`, import/CLI smoke checks, mocked ordinary interactive-mode checks, and read-only historical inspections. Confirm that normal memory, old pilot evidence, and unrelated source changes are preserved. If needed, use a temporary provider-free preflight rather than creating another live plan.

Use the maker-checker pattern for the final gate decision: deterministic checks first, then a separate skeptical review of the fifteen criteria, relevant diff, freeze record, and raw evidence. This review must not call providers or transmit material externally. It may use an available independent agent if authorized with this unit. Do not claim independent review until it occurs. external transmission still requires explicit separate approval.

**Expected files:** [PHASE3_CERTIFICATION_REPORT.md](PHASE3_CERTIFICATION_REPORT.md) (new), the three living documents, and this plan's checkpoint. Fixes are not implicitly authorized by the report scope. If verification exposes a real gap, stop certification and propose the smallest repair unit.

The report must distinguish passing invariants, limitations, and unmet requirements. Include exact test and inspection results, pilot and human-review references, task-definition and freeze identities, budgets and overruns, the failed diagnostic history, dirty-worktree limitations, unproven provider-policy causality, and the absence of live approval controls. Certify only after every applicable item is supported.

## Separate post-certification checkpoint

After certification, perform the requested repository/worktree audit before deleting or consolidating anything. Present retention, deletion, consolidation, local evidence, size, and compatibility decisions for approval. Then implement approved cleanup, reverify certification, and present commit boundaries before committing. Do not start cleanup during fixture work or certification.

The original task contains both later commit-preparation instructions and a blanket no-commit non-goal. Resolve that ambiguity at the concrete staged commit-plan checkpoint, not by assuming permission now. No commit is part of this proposed scope.

Push preparation and the locally prepared external handoff follow approved commits. No push, external report transmission, or Phase 4 implementation is authorized here.

## Decisions requested

1. Accept certification against the existing approval-safety gate with the live no-approval limitation disclosed, rather than requiring another paid consensus demonstration.
2. Use one calibration and two held-out five-step scenarios as the minimal initial fixture set, with no paid calibration or held-out execution for certification.
3. Approve Unit 6E.1 first. Units 6E.2 and 6F retain separate checkpoints and implementation approval.

## Unit 6E.1 completed checkpoint

The calibration catalog now contains one independently authored scenario, five instances, and five
oracles. Its shared controls are unchanged. Eleven new tests cover fixture joins, canonical bytes,
state transitions, delayed visibility, exact reuse, and deterministic rejection of targeted errors.
Existing empty-catalog assumptions in `tests/test_experiment_fixtures.py` and
`tests/test_experiment_protocol.py` were updated while retaining legacy readability coverage.

Focused tests: 100 passed in 2.55s. Full suite: 481 passed in 7.65s. Compilation and diff checks
passed. All 29 historical bundles passed inspection with zero issues and unchanged bytes.
No runtime files or normal project memory changed. Calibration was not executed against a model.
The final expected specification is 816 bytes, compared with 570 for development. Equivalent
empirical difficulty is unverified. The earlier current-evidence section records the pre-unit baseline.

Next approval: Unit 6E.2 only, as scoped above. Certification and stabilization remain later checkpoints.

## Unit 6E.2 completed checkpoint

Two held-out scenarios and their ten instances/oracles now pass provider-free authoring checks.
All three split catalogs are locally frozen in `tasks/phase3/frozen-fixtures.json`, with ID
`phase3-initial-fixtures-2026-09-08-v1`. Exact file SHA-256:
`05843d3f467fcb121b192d1facb8df660f644ff5f49fb509a398d2c6f9fa98ef`.

The freeze binds shared controls and indexes transitively to every scenario record. Tests reject
changed index, oracle, instance, definition, and rubric bytes. The existing protocol test was
updated to replace its now-obsolete empty-held-out assumption. No runtime changes were needed.
Focused checks passed 110 in 3.12s. The full suite passed 491 in 8.40s. Compilation passed for
54 files and `git diff --check` passed. All 29 historical bundles remained valid with zero issues.
The baseline hash comparison confirms unrelated files and local evidence are preserved.

These are authoring checks, not held-out model evaluation. No shared controls were tuned.
The author reviewed scenario substance, but independent skeptical review remains pending.
The freeze has no Git anchor yet. Phase 3 is not certified. No cleanup or commits occurred.

Next approval: Unit 6F acceptance-gate audit and certification report, including the separate
skeptical review described above. Any defect requires its own scoped repair before certification.

## Unit 6F completed checkpoint

All fifteen experimental gate criteria are satisfied, with the limits recorded in
[PHASE3_CERTIFICATION_REPORT.md](PHASE3_CERTIFICATION_REPORT.md). The independent skeptical agent approved the code/evidence and
final report after documentation precision corrections. It did not perform an external review.
No runtime or fixture defect required repair.

Primary checks: 305 focused tests in 7.36s, 491 full-suite tests in 8.32s, 54 compiled files,
imports and CLI smoke checks, an actual provider-free temporary plan, and three ordinary-mode
smoke tests in 0.43s. All 29 historical bundles passed inspection with zero issues. All 26 live
deterministic criteria passed read-only regrading and exact human-review hashes were verified.
Reviewer checks: 106 tests in 2.97s and an in-memory stale/matching withdrawal smoke.
`git diff --check` passed. Non-documentation baseline hashes remain unchanged.

The next checkpoint is the read-only repository/worktree stabilization audit. Cleanup proposals,
commits, push preparation, and external review remain separate boundaries. Phase 4 has not begun.

## Approved bounded cleanup completed

The cleanup described in [PHASE3_STABILIZATION_REPORT.md](PHASE3_STABILIZATION_REPORT.md) is complete. Post-cleanup regression
remains 491 passing tests, with frozen fixtures and historical evidence unchanged. Only the three
explicitly approved memory-file index deletions are staged, with their local bytes preserved.
The user requested the historical end-of-phase experiment rerun before commit preparation.
Its paid execution requires a separately approved bounded plan after provider-free inspection.
