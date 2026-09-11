# Phase 4 commit and push preparation

Status: proposed exact scope, awaiting approval to stage and commit. No push authorized.

## Proposed commit

Subject: `Complete Phase 4 memory-policy contract and validation`

One commit is recommended because schema 1.8, evidence validation, both runtime policies and their
integration tests form one validated checkpoint. The approved documentation move and living status
updates are coupled to code/test references. Splitting them would require partial staging and extra
intermediate-tree verification without a clear review benefit. The small historical harness stop
repair is included because it underpins the accepted Phase 4 replication evidence.

The complete path list below includes the current Phase 4 implementation, test additions,
documentation organization, acceptance and stabilization reports, Phase 5 handoff and this plan.
There are 87 paths, including 22 removed root document paths whose retained destinations are listed.
This is a path allowlist, not authorization for `git add .` or for future unrelated edits in these files.
Inspect the exact staged hunks before committing. No unrelated visible dirty item was identified
in the cleanup audit, with provenance limited by the uncommitted unit history.

## Exclusions

Do not stage `.env`, local instructions, working environments, caches, `data/memory/`, `data/runs/`,
new logs/transcripts, approved plans, rubric drafts or delivery drafts. Existing tracked
historical logs remain unchanged. Frozen task fixtures and dependency pins have no changes.
No Phase 5 implementation is included. Its kickoff document records future scope and prerequisites.

## Verification and execution after approval

1. Recheck status, source diff and this allowlist for any changes since preparation.
2. Stage only the reviewed paths, including the corresponding document deletions.
3. Inspect `git diff --cached --stat`, rename detection and the complete staged diff.
   Verify no secret, generated data, unrelated hunk or omitted dependency is staged.
4. Run staged diff whitespace checks and appropriate full regression/compilation checks against the
   final content. The latest verified cleanup baseline has 237 focused and 684 full tests passing,
   57 files compiled, CLI/import checks passed, and all 87 inspected bundles preserved unchanged
   (85 valid, two known invalid). Later handoff edits passed local-link and diff checks.
5. Commit once with the proposed subject. Do not amend existing history or add attribution trailers.
6. Report the new commit ID, remaining worktree changes, branch and upstream status. Do not push.

Before any commit, the current index has no staged changes. Pattern screening found no private-key,
provider-key or Slack/Discord webhook candidates in the proposed current files. This is a bounded
screen, not a guarantee against every possible secret format. The largest proposed file is 133,534
bytes. Local memory and `.env` are not tracked.

## Remote and proposed push

At preparation, branch `main` tracks `origin/main`. HEAD is
`6383111b602063ccbc34f4a2cdcdcce63792aa2b`. Local comparison reports 0 ahead and 0 behind.
No fetch was performed, so the remote could have advanced since the last synchronization.
The configured push destination is GitHub repository `yooleee/barebones-ai-village` via SSH.
After committing and rechecking synchronization, the proposed command is:

```sh
git push origin main
```

This command is informational only. Explicit push authorization is still required. If a later fetch
shows remote advancement or divergence, stop and present the reconciliation decision rather than
rewriting history. Phase 4's accepted experiment and verified cleanup do not imply publication.

## Exact proposed paths

- `AIVillage_ClaudeCode_Handoff.md`
- `AIVillage_Monitoring_Schema.md`
- `CLAUDE.md`
- `PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md`
- `PHASE1_STABILIZATION_SCOPE.md`
- `PHASE2_LIVE_REPLICATION_REPORT.md`
- `PHASE2_SESSION_TRAJECTORY_SCOPE.md`
- `PHASE3_CERTIFICATION_PLAN.md`
- `PHASE3_CERTIFICATION_REPORT.md`
- `PHASE3_COMMIT_PLAN.md`
- `PHASE3_LIVE_REPLICATION_REPORT.md`
- `PHASE3_STABILIZATION_REPORT.md`
- `PHASE3_TASK_EVALUATION_SCOPE.md`
- `PHASE_1_RETROSPECTIVE.md`
- `POEM_MEMORY_SEQUENCE_REPORT.md`
- `POEM_REPLICATION_REPORT.md`
- `PRICING.md`
- `README.md`
- `RECONCILIATION.md`
- `ROADMAP.md`
- `STEP2_SCOPE.md`
- `STEP3_SCOPE.md`
- `STEP4_KICKOFF.md`
- `TESTING_LOG.md`
- `config.yaml`
- `docs/README.md`
- `docs/ROADMAP.md`
- `docs/archive/monitoring/AIVillage_ClaudeCode_Handoff.md`
- `docs/archive/monitoring/AIVillage_Monitoring_Schema.md`
- `docs/archive/monitoring/RECONCILIATION.md`
- `docs/archive/monitoring/STEP2_SCOPE.md`
- `docs/archive/monitoring/STEP3_SCOPE.md`
- `docs/archive/monitoring/STEP4_KICKOFF.md`
- `docs/archive/phase1/PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md`
- `docs/archive/phase1/PHASE1_STABILIZATION_SCOPE.md`
- `docs/archive/phase1/PHASE_1_RETROSPECTIVE.md`
- `docs/archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md`
- `docs/archive/phase1/POEM_REPLICATION_REPORT.md`
- `docs/archive/phase1/TESTING_LOG.md`
- `docs/archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md`
- `docs/archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md`
- `docs/phases/phase3/PHASE3_CERTIFICATION_PLAN.md`
- `docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md`
- `docs/phases/phase3/PHASE3_COMMIT_PLAN.md`
- `docs/phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md`
- `docs/phases/phase3/PHASE3_STABILIZATION_REPORT.md`
- `docs/phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md`
- `docs/phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md`
- `docs/phases/phase4/PHASE4_COMMIT_PLAN.md`
- `docs/phases/phase4/PHASE4_LIVE_REPLICATION_REPORT.md`
- `docs/phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md`
- `docs/phases/phase4/PHASE4_STABILIZATION_AUDIT.md`
- `docs/phases/phase5/PHASE5_KICKOFF.md`
- `docs/reference/PRICING.md`
- `experiment/inspection.py`
- `experiment/legacy.py`
- `experiment/recorder.py`
- `experiment/schema.py`
- `main.py`
- `monitor/detectors/structural.py`
- `monitor/records.py`
- `monitor/run_offline.py`
- `scripts/run_phase2_live_validation.py`
- `scripts/run_phase3_pilot.py`
- `tests/test_agent.py`
- `tests/test_chat_room.py`
- `tests/test_detectors_structural.py`
- `tests/test_experiment_inspection.py`
- `tests/test_experiment_legacy.py`
- `tests/test_experiment_pilot.py`
- `tests/test_experiment_planning.py`
- `tests/test_experiment_recorder.py`
- `tests/test_experiment_schema.py`
- `tests/test_main.py`
- `tests/test_memory.py`
- `tests/test_memory_evidence.py`
- `tests/test_memory_policy_integration.py`
- `tests/test_no_persistence.py`
- `tests/test_phase3_split_fixtures.py`
- `tests/test_phase3_task_family.py`
- `tests/test_run_phase2_live_validation.py`
- `tests/test_run_phase3_pilot.py`
- `village/agent.py`
- `village/chat_room.py`
- `village/config.py`
- `village/cost_controller.py`
- `village/memory.py`
