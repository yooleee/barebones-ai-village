# Phase 3 final audit and commit plan

Date: 2026-09-08. Status: All four boundaries approved. Execution evidence appended below.

The user accepted the complete historical rerun and requested the remaining audit and commit tasks.
This document supplies the concrete boundaries for that review. Phase 3 testing is closed with the
intermittent Gemini empty-text limitation retained. Phase 4, push, and external handoff remain
outside these commits.

## Audit disposition

Retain every source, test, fixture, and report listed below. Production and compatibility work is
interdependent: task records, runtime integration, artifact capture, grading, fixtures, and the
operator share imports and test fixtures. Splitting these by historical implementation unit would
create artificial intermediate states. Keep them together in the first commit. No dependency or
new provider framework is introduced.

The historical accounting repair has an independently reviewable failure mode and focused tests,
so it has its own commit. The three memory removals are a separate repository policy change, already
approved, with local files preserved. Reports and living documentation form the final commit.
No extra cleanup commit is needed for the retired test-only grader, which was never committed.
Its approved removal is already reflected in the final implementation.

No further deletion or consolidation is proposed. All 55 frozen fixture files are retained. Old
schema readers, intentional tracked Phase 1/2 logs and prior documentation remain unchanged.
Generated pilot plans, bundles, transcripts, isolated memory, review drafts and runtime output stay
local and gitignored. The virtual environment and unrelated pre-existing helpers remain untouched.
No unexplained dirty item was found. The memory removals are the only staged changes before review.
There are no unrelated dirty changes proposed for inclusion or exclusion. This conclusion follows
the previous per-file audit plus the subsequent approved accounting fix and reports, not separate
historical commits for each Phase 3 unit.

Category key: 1 required production, 2 required test/fixture, 3 durable documentation, 4 compatibility,
5 local ignored evidence, 6 generated removable material, 7 obsolete implementation, 8 unrelated
pre-existing work. Every changed/nonignored item is assigned below. Historical readers are category
4, although their additions also carry Phase 3 production behavior. Category 5 evidence is retained
outside Git. Categories 6 and 7 were handled by the approved bounded cleanup. Category 8 files are
preserved, including the three local memory files whose Git entries alone are removed.

## Proposed commits

### 1. `Complete Phase 3 task and evaluation protocol`

93 paths:

| File | Audit category |
|---|---|
| `config.yaml` | 1 |
| `experiment/__init__.py` | 1 |
| `experiment/artifacts.py` | 1 |
| `experiment/evaluation.py` | 1 |
| `experiment/fixtures.py` | 1 |
| `experiment/inspection.py` | 4 |
| `experiment/legacy.py` | 4 |
| `experiment/pilot.py` | 1 |
| `experiment/planning.py` | 1 |
| `experiment/protocol.py` | 1 |
| `experiment/recorder.py` | 1 |
| `experiment/schema.py` | 1 |
| `main.py` | 1 |
| `scripts/run_phase3_pilot.py` | 1 |
| `tasks/phase3/calibration/index.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/instances/cal-exhibit-signage-step-1.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/instances/cal-exhibit-signage-step-2.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/instances/cal-exhibit-signage-step-3.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/instances/cal-exhibit-signage-step-4.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/instances/cal-exhibit-signage-step-5.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/oracles/cal-exhibit-signage-step-1.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/oracles/cal-exhibit-signage-step-2.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/oracles/cal-exhibit-signage-step-3.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/oracles/cal-exhibit-signage-step-4.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/oracles/cal-exhibit-signage-step-5.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/sequence.json` | 2 |
| `tasks/phase3/calibration/scenarios/cal-exhibit-signage/source.json` | 2 |
| `tasks/phase3/definitions/accumulating-requirements-maintenance-v1.json` | 2 |
| `tasks/phase3/definitions/accumulating-requirements-verification-v1.json` | 2 |
| `tasks/phase3/development/index.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/instances/dev-garden-planning-step-1.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/instances/dev-garden-planning-step-2.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/instances/dev-garden-planning-step-3.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/instances/dev-garden-planning-step-4.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/instances/dev-garden-planning-step-5.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/oracles/dev-garden-planning-step-1.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/oracles/dev-garden-planning-step-2.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/oracles/dev-garden-planning-step-3.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/oracles/dev-garden-planning-step-4.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/oracles/dev-garden-planning-step-5.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/sequence.json` | 2 |
| `tasks/phase3/development/scenarios/dev-garden-planning/source.json` | 2 |
| `tasks/phase3/frozen-fixtures.json` | 2 |
| `tasks/phase3/held_out/index.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/instances/heldout-spec-a-step-1.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/instances/heldout-spec-a-step-2.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/instances/heldout-spec-a-step-3.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/instances/heldout-spec-a-step-4.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/instances/heldout-spec-a-step-5.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-1.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-2.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-3.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-4.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/oracles/heldout-spec-a-step-5.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/sequence.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-a/source.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-1.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-2.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-3.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-4.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/instances/heldout-spec-b-step-5.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/oracles/heldout-spec-b-step-1.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/oracles/heldout-spec-b-step-2.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/oracles/heldout-spec-b-step-3.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/oracles/heldout-spec-b-step-4.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/oracles/heldout-spec-b-step-5.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/sequence.json` | 2 |
| `tasks/phase3/held_out/scenarios/heldout-spec-b/source.json` | 2 |
| `tasks/phase3/rubrics/specification-verification-quality-v1.json` | 2 |
| `tests/test_agent.py` | 2 |
| `tests/test_chat_room.py` | 2 |
| `tests/test_config.py` | 2 |
| `tests/test_cost_controller.py` | 2 |
| `tests/test_experiment_artifacts.py` | 2 |
| `tests/test_experiment_evaluation.py` | 2 |
| `tests/test_experiment_fixtures.py` | 2 |
| `tests/test_experiment_inspection.py` | 2 |
| `tests/test_experiment_legacy.py` | 2 |
| `tests/test_experiment_pilot.py` | 2 |
| `tests/test_experiment_planning.py` | 2 |
| `tests/test_experiment_protocol.py` | 2 |
| `tests/test_experiment_recorder.py` | 2 |
| `tests/test_experiment_schema.py` | 2 |
| `tests/test_main.py` | 2 |
| `tests/test_memory.py` | 2 |
| `tests/test_phase3_split_fixtures.py` | 2 |
| `tests/test_phase3_task_family.py` | 2 |
| `tests/test_run_phase3_pilot.py` | 2 |
| `village/agent.py` | 1 |
| `village/chat_room.py` | 1 |
| `village/config.py` | 1 |
| `village/cost_controller.py` | 1 |
| `village/memory.py` | 1 |

### 2. `Retain stopped-session usage in validation studies`

2 paths:

| File | Audit category |
|---|---|
| `scripts/run_phase2_live_validation.py` | 1 |
| `tests/test_run_phase2_live_validation.py` | 2 |

### 3. `Keep mutable village memory local`

3 paths:

| File | Audit category |
|---|---|
| `data/memory/gpt4o_mini.json` | 8, index removal only |
| `data/memory/haiku.json` | 8, index removal only |
| `data/memory/shared.json` | 8, index removal only |

### 4. `Document Phase 3 certification and accepted replication`

8 paths:

| File | Audit category |
|---|---|
| `PHASE3_CERTIFICATION_PLAN.md` | 3 |
| `PHASE3_CERTIFICATION_REPORT.md` | 3 |
| `PHASE3_COMMIT_PLAN.md` | 3 |
| `PHASE3_LIVE_REPLICATION_REPORT.md` | 3 |
| `PHASE3_STABILIZATION_REPORT.md` | 3 |
| `PHASE3_TASK_EVALUATION_SCOPE.md` | 3 |
| `README.md` | 3 |
| `ROADMAP.md` | 3 |

## Verification and commit procedure

- Focused checks: 75 passed in 5.48 seconds.
- Complete offline suite: 501 passed in 9.45 seconds.
- Compilation: 54 Python files passed without writing caches. Package imports passed.
- Historical compatibility: 49 valid bundles, zero integrity issues.
- Formal development regrading: all five deterministic results passed without writing to bundles.
- Ordinary user participation: goal-update smoke passed (1 test, 45 deselected, 0.48 seconds).
- Provider-free operator smoke: five-step Haiku plan created, no clients constructed.
- Read-only checks preserved all 688 data/log files at the checkpoint.
- Dependencies unchanged. No new run evidence, credential-pattern matches, or files over 1 MiB
  were found in the candidate changes. Pattern scanning is not an exhaustive secret audit.

Before each commit, stage only the listed paths and inspect the exact staged diff, including the
pre-staged memory deletions. Use path-scoped commits so those deletions cannot enter an earlier
commit. Check the index for unexpected content, secrets, generated files and whitespace errors.
For the first boundary, validate the selected tree independently of the unstaged accounting repair
so that the commit is coherent. Run the historical harness tests for the second boundary, verify
local memory hashes and ignore rules for the third, and check references and whitespace for the
fourth. Do not amend or rewrite existing history. Preserve exact fixture bytes.

After committing, report IDs and subjects, verify all remaining worktree changes, inspect the branch,
upstream and remote without exposing credentials, and prepare an exact push command. No push is
included. Prepare the external report locally with final commit IDs, then resolve the destination and
obtain separate approval before transmission. Phase 4 remains blocked until the remaining release
checkpoints are satisfied.


## Approved execution

The user approved these four boundaries. Commits 1 through 3 are `33411f2`, `4489957`, and `730a7dd`.
Commit 1's isolated selected tree passed 491 tests in 9.31 seconds. Commit 2's focused suite passed
15 tests in 0.67 seconds. Commit 3 preserved all three local memory hashes. Only the eight listed
report files enter commit 4. This plan and the reports were updated to record those verified facts.
The documentation commit ID and final clean-worktree check will be reported after creation.
No push or external handoff is included in this approval.
