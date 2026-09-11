# Phase 4 repository stabilization audit

Status: bounded cleanup approved, implemented and verified. Commit planning remains pending.
The user accepted the final live rerun and requested this audit. No deletion, consolidation, staging,
commit, provider call or external transmission occurred in the audit. The accepted Phase 4 offline
contract and live compatibility evidence remain distinct from repository stabilization.

## Evidence and scope

At the initial audit snapshot, HEAD is `6383111b602063ccbc34f4a2cdcdcce63792aa2b`. There are no staged changes.
There are 55 tracked changed paths and 29 visible untracked files. Of the tracked changes, 22 are
root Markdown deletions with corresponding destinations under `docs/`. The new audit itself is an
additional durable documentation file. No Phase 4 unit has a separate Git commit, so unit provenance
comes from the approved unit records in the memory-policy scope, not invented per-unit commit history.

The inventory below maps every initially changed or untracked path. Review covered the Git diff,
current runtime and evidence boundaries, new test contracts, document moves, dependency/configuration
changes, imports and exports, helper references, historical compatibility branches, ignored outputs,
file sizes and current status claims. This is a cleanup audit, not a new independent security review
or a second proof of every behavioral invariant. Unit 4E remains the acceptance review.

Current verification during this audit:

- Full offline regression: 684 passed in 11.09 seconds.
- Read-only bundle inspection: 87 inspected unchanged, 85 valid and two known invalid.
  Invalid IDs are `dd56cbd9-5136-441f-bfe9-2bb0558d84ea` and
  `b0cabfb9-8f05-4b55-8be1-1c6d95cb6356`, both with `open_model_operation`.
- Before this audit's documentation updates, 172 local Markdown path links resolved, with none broken.
  This check validates file targets, not heading anchors or external URLs.
- The previous repair checkpoint compiled 57 Python files. Compilation is not claimed as rerun here.
- No changes to dependency pins, `.gitignore`, public export modules or frozen task files.
  `config.yaml` changes only the pricing-document path comment.
- No files are staged. `.env` and normal memory are not tracked. Secret contents were not opened.

## Provenance and retention decisions

All 22 root document deletions are relocations. Seven destinations are byte-identical to HEAD,
including `TESTING_LOG.md`. Fourteen other documents contain link/path repairs. The roadmap also
contains the approved cooperative-memory realignment and later status updates. Preserve the moves
as one coherent documentation change when preparing commits. Do not restore duplicate root copies.

Units 4C.1 through 4C.6B account for contribution selection, policy startup and ownership, guarded
writes, operator controls and versioned evidence. Units 4D.A and 4D.B account for no persistence and
matched cooperative integration tests. Unit 4E adds the acceptance report. The later live-rerun unit
adds the enum-based historical harness stop repair and its two regression cases. The scope document
contains the unit-specific expected files and verification history.

The new `tests/test_memory_evidence.py`, `tests/test_no_persistence.py` and
`tests/test_memory_policy_integration.py` protect different contracts. Retain all three.
Schema 1.7/evidence 1.0 and schema 1.8/evidence 1.1 are distinct historical contracts, not duplicate
versions to collapse. Keep earlier schema readers and artifact/grader/operator paths.

Reference review found uses of every newly introduced top-level production helper. This is supporting
static evidence, not proof against dynamic dead code. Existing `experiment/__init__.py` imports are
public re-exports and must not be removed as unused imports. Compatibility wrappers such as
`load_all`, `save_personal`, `save_shared` and `_render_structured_memory` still have callers.

Live recorder checks and read-only inspector checks intentionally operate at separate boundaries.
Their overlap supports independent evidence validation. The two policies explicitly share safe root
initialization and observation helpers already. Further unification would add risk with little gain.
No additional abstract policy base class, registry, module split or directory reorganization is proposed.
No Phase 5 implementation was identified among the Phase 4 additions. Future designs remain documents.

## Proposed bounded cleanup

1. Remove the unused `Path` import at line 6 of `tests/test_memory_evidence.py`. It has no uses in that
   file. Keep the tests. Other unused-import candidates in older monitor/test files predate Phase 4
   and are outside this cleanup.
2. Correct the header and provisional wording in `village/memory.py` to describe current policy-owned
   startup/write behavior. Correct `_observe_control`'s diagnostic that says only evidence 1.0 is
   supported even though strict evidence includes 1.1. Keep accepted behavior unchanged.
3. Correct the schema diagnostic in `experiment/schema.py` that says structured inputs require
   exactly 1.6.0 even though 1.6.0 and later supported versions accept them. This is message accuracy,
   not a change to accepted versions or validation rules.
4. Reconcile current-status sections in `docs/README.md`, `docs/ROADMAP.md` section 13,
   `docs/phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md` and the acceptance audit's subsequent checkpoint.
   They still include immediate Phase 5 design or interrupted-only status. Record accepted reruns,
   pending stabilization and the unexplained Gemini limitation. Preserve dated unit results.
5. Optionally remove only the generated project caches listed below. Do not remove environments,
   normal memory, plans, run bundles, transcripts, local instructions or historical logs.

Deletion candidates are `.pytest_cache/`, root `__pycache__/`, and `__pycache__/` directly under
`village`, `experiment`, `scripts`, `tests`, `monitor`, and `monitor/detectors`.
They are gitignored generated files. Caches may be recreated by verification.
No source file, test file, historical report or experimental-evidence file is proposed for deletion.
No file consolidation is proposed.

The legacy harness's direct-script import limitation remains documented. Its supported module
invocation and approved wrapper work. Changing entry-point behavior is not necessary for cleanup.

## Size and local evidence

Initial logical file sizes, excluding this audit's later documentation edits:

| Area | Bytes | Decision |
|---|---:|---|
| Existing Git HEAD tree | 2,600,512 | Retain history |
| Current tracked plus visible untracked files | 2,913,157 | Required work, about 305 KiB net growth |
| `data/runs/` | 22,342,014 | Retain local, gitignored plans and evidence |
| `logs/` | 6,398,324 | Preserve historical and local evidence |
| Historical logs already tracked | 648,137 | Retain, no policy retroactively removing them |
| `data/memory/` | 2,373 | Preserve all three local untracked memory files |
| `.aivillage-venv/` | 85,487,400 | Retain working dependency environment |
| Listed Python caches plus pytest cache | 3,557,999 | Optional generated cleanup, about 3.39 MiB |

The largest Git-visible file is the Phase 3 scope at 133,534 bytes, followed by schema code at
113,699 bytes. No current Git-visible file exceeds 1 MiB. Git object storage is about 10 MiB allocated.
Cache deletion does not reduce committed repository size. Removing one import is negligible, and
new audit/acceptance documentation will add a small amount. Large architectural cleanup is not
justified by repository size.

The ignore rules preserve selected historical Phase 1 logs already in Git, while newer run bundles,
plans, memory roots and transcript output remain local. Preserve failed diagnostic runs as well as
successful runs. None is obsolete merely because a later retry succeeded.

## Approval and post-cleanup checks

Approval is requested only for the five bounded items above, including optional cache removal.
The audit recommends retaining all experimental evidence and all other source/test files.
No unrelated pre-existing dirty file was identified among the visible changes. That statement is
limited by the uncommitted unit history. Any subsequently ambiguous hunk must be excluded rather
than guessed into a commit. Ignored local instructions and environment configuration are user state.

After approval: run focused memory/schema/harness checks, the complete suite, compilation, import
and module CLI smoke checks, ordinary interactive-mode offline coverage, read-only historical
inspection, documentation path checks, size check and `git diff --check`. A provider-free preflight
may be used if the operator path changes. No new paid run is needed for these cosmetic changes.
Then present exact commit boundaries and inspect staged content only under a separately approved
commit plan. Push and external reporting remain separate permissions. Phase 4 closure is not claimed
by this audit alone.

## Complete initial changed-file classification

Categories: 1 required production code, 2 required test/fixture, 3 durable documentation,
4 compatibility support, 5 local ignored evidence, 6 generated cleanup candidate,
7 obsolete/unnecessary implementation, 8 unrelated or private user state.
Whole files receive their primary category below. The one unused import is category 7 within an
otherwise required category 2 file. Category 5 covers run/plan/log/memory evidence above. Category 6
covers only the listed caches. Category 8 includes ignored `.env`, `.claude/`, `.cursorrules` and the
working environment, which are preserved. Their secret/private contents were not reviewed.

| Status | Path | Category | Rationale |
|---|---|---:|---|
| D | `AIVillage_ClaudeCode_Handoff.md` | 3 | Approved document relocation to `docs/archive/monitoring/AIVillage_ClaudeCode_Handoff.md`, retain destination. |
| D | `AIVillage_Monitoring_Schema.md` | 3 | Approved document relocation to `docs/archive/monitoring/AIVillage_Monitoring_Schema.md`, retain destination. |
| M | `CLAUDE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| D | `PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md` | 3 | Approved document relocation to `docs/archive/phase1/PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md`, retain destination. |
| D | `PHASE1_STABILIZATION_SCOPE.md` | 3 | Approved document relocation to `docs/archive/phase1/PHASE1_STABILIZATION_SCOPE.md`, retain destination. |
| D | `PHASE2_LIVE_REPLICATION_REPORT.md` | 3 | Approved document relocation to `docs/archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md`, retain destination. |
| D | `PHASE2_SESSION_TRAJECTORY_SCOPE.md` | 3 | Approved document relocation to `docs/archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md`, retain destination. |
| D | `PHASE3_CERTIFICATION_PLAN.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_CERTIFICATION_PLAN.md`, retain destination. |
| D | `PHASE3_CERTIFICATION_REPORT.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md`, retain destination. |
| D | `PHASE3_COMMIT_PLAN.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_COMMIT_PLAN.md`, retain destination. |
| D | `PHASE3_LIVE_REPLICATION_REPORT.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md`, retain destination. |
| D | `PHASE3_STABILIZATION_REPORT.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_STABILIZATION_REPORT.md`, retain destination. |
| D | `PHASE3_TASK_EVALUATION_SCOPE.md` | 3 | Approved document relocation to `docs/phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md`, retain destination. |
| D | `PHASE_1_RETROSPECTIVE.md` | 3 | Approved document relocation to `docs/archive/phase1/PHASE_1_RETROSPECTIVE.md`, retain destination. |
| D | `POEM_MEMORY_SEQUENCE_REPORT.md` | 3 | Approved document relocation to `docs/archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md`, retain destination. |
| D | `POEM_REPLICATION_REPORT.md` | 3 | Approved document relocation to `docs/archive/phase1/POEM_REPLICATION_REPORT.md`, retain destination. |
| D | `PRICING.md` | 3 | Approved document relocation to `docs/reference/PRICING.md`, retain destination. |
| M | `README.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| D | `RECONCILIATION.md` | 3 | Approved document relocation to `docs/archive/monitoring/RECONCILIATION.md`, retain destination. |
| D | `ROADMAP.md` | 3 | Approved document relocation to `docs/ROADMAP.md`, retain destination. |
| D | `STEP2_SCOPE.md` | 3 | Approved document relocation to `docs/archive/monitoring/STEP2_SCOPE.md`, retain destination. |
| D | `STEP3_SCOPE.md` | 3 | Approved document relocation to `docs/archive/monitoring/STEP3_SCOPE.md`, retain destination. |
| D | `STEP4_KICKOFF.md` | 3 | Approved document relocation to `docs/archive/monitoring/STEP4_KICKOFF.md`, retain destination. |
| D | `TESTING_LOG.md` | 3 | Approved document relocation to `docs/archive/phase1/TESTING_LOG.md`, retain destination. |
| M | `config.yaml` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `experiment/inspection.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `experiment/legacy.py` | 4 | Historical reader support for current schemas. |
| M | `experiment/recorder.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `experiment/schema.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `main.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `monitor/detectors/structural.py` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `monitor/records.py` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `monitor/run_offline.py` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `scripts/run_phase2_live_validation.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `scripts/run_phase3_pilot.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `tests/test_agent.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_chat_room.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_detectors_structural.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_inspection.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_legacy.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_pilot.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_planning.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_recorder.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_experiment_schema.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_main.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_memory.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_phase3_split_fixtures.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_phase3_task_family.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_run_phase2_live_validation.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `tests/test_run_phase3_pilot.py` | 2 | Contract/regression coverage or updated documentation paths. |
| M | `village/agent.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `village/chat_room.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| M | `village/config.py` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `village/cost_controller.py` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| M | `village/memory.py` | 1 | Phase 4 runtime, evidence validation or approved operator repair. |
| ? | `docs/README.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/ROADMAP.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/AIVillage_ClaudeCode_Handoff.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/AIVillage_Monitoring_Schema.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/RECONCILIATION.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/STEP2_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/STEP3_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/monitoring/STEP4_KICKOFF.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/PHASE1_STABILIZATION_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/PHASE_1_RETROSPECTIVE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/POEM_REPLICATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase1/TESTING_LOG.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_CERTIFICATION_PLAN.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_COMMIT_PLAN.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_STABILIZATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase4/PHASE4_LIVE_REPLICATION_REPORT.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `docs/reference/PRICING.md` | 3 | Required documentation, status or path references. Config executable values unchanged. |
| ? | `tests/test_memory_evidence.py` | 2 | Contract/regression coverage or updated documentation paths. |
| ? | `tests/test_memory_policy_integration.py` | 2 | Contract/regression coverage or updated documentation paths. |
| ? | `tests/test_no_persistence.py` | 2 | Contract/regression coverage or updated documentation paths. |

## Approved cleanup completion

The user approved all five bounded items, including removal of the eight listed cache directories.
The unused test import, memory module description, two version diagnostics and current-status sections
were corrected. No runtime semantics, budgets, fixture bytes, provider behavior or compatibility
reader was changed. No source/test file or experimental evidence was deleted. Verification disabled
bytecode and pytest cache creation, and compilation used a temporary output directory.

Post-cleanup results:

- Focused memory, evidence, schema, harness and integration tests: 237 passed in 1.38 seconds.
  Integration includes the actual user-input boundary with mocked SDK responses.
- Complete offline suite: 684 passed in 11.56 seconds.
- Compilation: 57 Python files passed. Runtime and reader imports passed.
- Historical read-only inspection: 87 bundles unchanged, 85 valid and the same two known invalid.
- Historical harness and Phase 3 pilot module CLI help passed without provider calls.
- Normal memory retained all three approved hashes. No files staged.
- All 177 local Markdown file links resolved. `git diff --check` passed.
- All eight approved cache paths remained absent after verification. Git-visible files totaled
  about 2.80 MiB, with the largest file still 133,534 bytes. Documentation accounts for the increase.

A new paid run or provider-free plan was unnecessary because operator behavior did not change.
The accepted live rerun still has one unexplained isolated Gemini empty-text response.
Commit boundaries and staging remain a separate checkpoint.
