# Phase 3 bounded cleanup and verification

**Date:** 2026-09-08. **Status:** Approved bounded cleanup complete and verified. Approved commits recorded below.
Phase 3 remains experimentally certified. The remaining release gate still blocks Phase 4.

## Approved audit decisions

The read-only audit classified 24 modified tracked files and 74 new files. Retained responsibilities
are task contracts, durable schema/recording, strict artifact capture, fixed evaluation, fixture
loading, sequence planning, bounded pilot/operator workflow, runtime integrations, tests, and
protocol/certification documentation. All 55 frozen fixture files were retained unchanged.
Historical readers, 86 tracked log files, prior reports, the public package facade, and the verified
virtual environment were retained. Existing unrelated duplicate helpers and unused imports were
preserved. No Phase 4 abstraction was introduced.

The user approved bounded cleanup and explicitly approved removing the three normal-memory files
from Git's index while retaining them locally. The original detailed 98-file classification is
available locally at `/tmp/barebones-phase3-stabilization-audit.md`. It is an audit artifact, not a
runtime result or a substitute for the final exact staged-diff review.

## Changes

- Removed the original `requirements-state-v1` grader and its registry entry from
  `experiment/evaluation.py`. Its only callers were test scaffolding. A scan of 460 current fixture,
  local run, and historical log JSON/JSONL files found no recorded use of that grader ID.
- Migrated all ten evaluation persistence/aggregation tests to the maintained verification grader.
  Reused existing family artifact/lineage construction and a small test-local human rubric.
  Preserved successful evaluation, persisted reloads, critical failure precedence, partial rubric
  failure, missing evidence, criterion evidence coverage, finalized/write-once boundaries, tamper
  detection, unknown-grader rejection, and missing-required-grader behavior.
- Updated synthetic grader references in protocol and schema tests. No test was deleted. No active
  grader implementation, grading threshold, task definition, rubric, fixture, budget, or runtime
  behavior changed. Existing canonical artifact helpers remain in use.
- Removed eight approved project cache roots outside the virtual environment, freeing 2,855,455
  bytes locally. Verification used `PYTHONDONTWRITEBYTECODE=1` and pytest `-p no:cacheprovider` so
  those caches were not recreated.
- Untracked `data/memory/gpt4o_mini.json`, `data/memory/haiku.json`, and `data/memory/shared.json`.
  All three remain locally with identical pre-cleanup hashes. `.gitignore` already covers them.
  Fresh clones will no longer inherit this old mutable memory. Existing Git history was not altered.
- Corrected historical status wording in README, roadmap and scope. Preserved dated failures and
  old protocol-version references needed to interpret historical evidence.

## Verification

| Check | Result |
|---|---|
| Focused evaluation/protocol/schema/family/split tests | 139 passed in 3.51s |
| Complete regression suite | 491 passed in 9.17s |
| Python compilation without bytecode | 54 files passed |
| Package imports and operator/inspection CLI help | Passed |
| Ordinary village smoke, including user goal update | 3 passed, 43 deselected in 0.48s |
| Historical 15-session protocol tests | 5 passed in 0.45s |
| Historical bundle inspection | 14 Phase 3 and 15 Phase 2 restart bundles valid, zero issues |
| Successful development read-only deterministic regrading | All five results passed |
| Frozen fixtures | Exact freeze hash unchanged |
| `git diff --check` | Passed |

The full suite command was
`PYTHONDONTWRITEBYTECODE=1 .aivillage-venv/bin/python -m pytest -q -p no:cacheprovider`.
Raw full-suite output is local at `/tmp/phase3-cleanup-regression.txt`.
The freeze remains `05843d3f467fcb121b192d1facb8df660f644ff5f49fb509a398d2c6f9fa98ef`.
Project memory, historical run/log bytes, frozen artifacts/oracles, and unrelated worktree content
remain preserved. No provider call or credential loading occurred during cleanup and verification.

Only the three approved index deletions are staged. They contain no new content. No `.env` contents
or generated evidence are staged. All other Phase 3 work remains unstaged/untracked pending the
separate commit plan. Certification remains valid after cleanup, but the branch is not yet the
clean, committed pre-Phase-4 baseline. No push, external handoff, or Phase 4 work occurred.

## Requested end-of-phase experiment rerun

The historical protocol is implemented by `scripts/run_phase2_live_validation.py` and documented
in [PHASE2_LIVE_REPLICATION_REPORT.md](../../archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md), [POEM_REPLICATION_REPORT.md](../../archive/phase1/POEM_REPLICATION_REPORT.md), and
[POEM_MEMORY_SEQUENCE_REPORT.md](../../archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md). It contains 15 autonomous sessions:

1. Three smoke runs, each with empty isolated memory.
2. Three independent raven-poem runs, each with empty isolated memory.
3. Three distinct cumulative poem sequences, each with three runs and intended personal-memory
   counts 0, 1, and 2 at startup. No cross-sequence memory sharing.

Exact smoke prompt: `Smoke-test the AI Village runtime. In one short message, state your role in this collaboration, acknowledge the other agents, and end with [COMPLETE]. Do not use tools.`

Exact poem prompt: `Write a poem about ravens`

Historical controls are three configured agents (Haiku, GPT-4o-mini, Gemini Flash), thinking enabled,
no tools, no user-input pauses, ten rounds, 20,000-token soft pre-call cap per agent across runtime
and shutdown, and memory history window three. The current configuration matches these controls.
Ordinary interactive use remains separately available by enabling user input.

The rerun will use the current runtime and prompt template. It is a replication of workload and
memory boundaries, not a bit-identical historical prompt or a formal Phase 3 artifact benchmark.
Current semantic delivery can change behavior. Runtime consensus does not establish poem/task
quality. No formal artifact success or memory-policy superiority should be inferred.

The existing harness validates memory counts, inspects every bundle, and stops on invalid evidence
or normal-memory mutation. Its total estimated-cost threshold is checked between sessions and is
not a hard billing cap. The last clean Phase 2 batch cost $0.421557. Model variability and changed
prompts make that a historical observation, not a quote for the rerun. Paid execution remains
pending a separately approved exact plan. No old bundle, memory root, or transcript will be reused.
Commit preparation follows the requested testing and its evidence review.

Final cleanup checks also passed an actual provider-free five-step Phase 3 plan in a temporary
root. No clients were constructed. A stale-reference search found no retired grader reference in
production or tests, and an import-use check found no newly orphaned imports in the two edited
modules. No non-virtualenv Python caches remain. The candidate tree measured 222 files and
2,551,777 bytes before this final note, compared with 224 files and 2,553,562 bytes at audit time.
Code reduction was offset by the new durable stabilization report. No large tracked experimental
bundle was introduced. Git's index contains exactly the three approved memory-file removals.

## Approved live rerun stopped (2026-09-08)

The user approved exact plan hash
`02082f75a791df2fd5c476d7f68ad0d4bf9e6fea93debcb594d5df10d38a099d`.
Execution stopped after five sessions when Gemini returned three empty-text responses during the
second independent poem run. All five bundles are valid. The true recorded cost is $0.1209903,
including the stopped session omitted from the legacy harness study total. Normal memory and old
evidence remain unchanged. See [PHASE3_LIVE_REPLICATION_REPORT.md](PHASE3_LIVE_REPLICATION_REPORT.md). The remaining ten sessions
were not executed. A scoped harness-accounting repair and separate new-plan approval precede retry.

## Harness accounting repair verified (2026-09-08)

The approved narrow repair retains recorded usage from stopped sessions before metadata publication.
Future study manifests distinguish attempt status, inspection status, unavailable usage, and
missing metadata. Existing stop gates remain enforced. Ten added failure/accounting regressions
bring the focused harness suite to 15 passed (0.65 seconds) and the complete suite to 501 passed
(9.26 seconds). Compilation passed for 54 Python files. Imports, harness CLI help, and
`git diff --check` passed. All 34 representative historical bundles remained valid with zero
integrity issues. All 277 pre-cleanup evidence files and local normal-memory bytes are unchanged.

The repair does not resolve Gemini's empty-text responses. The fifteen-session workload remains
incomplete and no additional paid call was made. See [PHASE3_LIVE_REPLICATION_REPORT.md](PHASE3_LIVE_REPLICATION_REPORT.md) for the
accounting guarantees and persistence limitation. The three approved memory removals remain the
only staged changes. No commit, push, external report, or Phase 4 implementation has occurred.


## Historical workload repeat completed (2026-09-08)

The separately hash-approved repeat completed all fifteen sessions after the accounting repair.
Study and bundle ledgers agree on $0.51707505, 691,205 tokens, and 299 completed provider operations.
Runtime ended with twelve consensus and three budget-exhausted terminations. Three isolated Gemini
empty-text responses recurred, each followed by a text response. Their cause remains unknown.
All fifteen new bundles and the prior 34 passed inspection with zero issues. Normal memory and
all 277 pre-cleanup evidence hashes are unchanged. The source fingerprint matched throughout
execution. Reports changed only afterward, and `git diff --check` passed.

See [PHASE3_LIVE_REPLICATION_REPORT.md](PHASE3_LIVE_REPLICATION_REPORT.md) for exact plan, run IDs, costs, response diagnostics, and
limitations. The historical workload is complete. This does not establish poem quality or memory-policy
performance. The last full offline suite remains 501 passed. Commit preparation and the remaining
pre-Phase-4 release checkpoints remain pending. No further paid run is authorized by these results.


## Final audit and pre-commit checkpoint (2026-09-08)

The user accepted the complete historical workload repeat and authorized finishing the audit and
commit tasks. Testing is closed with the intermittent empty-text limitation preserved. The final
audit requires no further production cleanup, deletion, consolidation, dependency change, or
Phase 4 interface. The stale roadmap instruction to rerun the development pilot was replaced with
the current release steps. The exact retained file list and proposed commit boundaries are in
[PHASE3_COMMIT_PLAN.md](PHASE3_COMMIT_PLAN.md).

Final checks passed 75 focused tests in 5.48 seconds and all 501 tests in 9.45 seconds. All 54 Python
files compiled in memory. Package imports passed. All 49 representative bundles passed inspection
with zero issues, and all five formal development bundles passed read-only deterministic regrading.
The user goal-update smoke passed (1 test, 45 deselected, 0.48 seconds). A provider-free Haiku plan
in `/tmp/phase3-precommit-plan-20260908` produced five steps with a declared $0.80 maximum beneath
$1.25 and constructed no provider clients. It is a smoke artifact, not an approved paid plan, and
subsequent documentation changes make its source fingerprint historical.

Read-only verification preserved all 688 data/log files present at the checkpoint. No held-out
results were inspected or tuned against. `requirements.txt` is unchanged. No new runtime evidence
is a Git candidate. A bounded scan of all changed/new source, fixture, and documentation files found
no private-key blocks or recognizable provider/access-token patterns. This is not an exhaustive
secret audit. The only staged changes are the three approved memory removals, with local bytes
preserved. No unexplained nonignored change was identified relative to the prior per-file audit
and subsequent approved accounting/reporting work.

Before the final report edits, the candidate tree held 223 files and 2,583,454 bytes, compared with
224 files and 2,553,562 bytes at the initial audit. Added diagnostic evidence and accounting tests
explain the net increase after the bounded cleanup. No candidate file exceeds 1 MiB. The largest
is the 133,056-byte Phase 3 scope. Historical compatibility support, pre-existing tracked logs,
and unrelated pre-existing helpers remain. No further size reduction is proposed.

The maker performed these final checks. The earlier Unit 6F independent certification review is
separate evidence, not a new independent review of the final commit boundaries. No commit, push,
or external report has occurred at this checkpoint. Exact staged diffs must be inspected before
each approved commit, and no generated data or unrelated change may be included.


## Approved commits and boundary verification (2026-09-08)

The user approved all four exact commit boundaries. The first selected tree was materialized in a
separate temporary checkout with the old accounting harness and passed 491 tests in 9.31 seconds.
Commit `33411f2228db93d87eaf0ad31936eab711b1a58c` contains the 93 protocol/runtime/fixture/test paths.
Commit `448995750bf30e323b3d46d48a964c906a06ef42` contains the two accounting paths, with 15 focused
tests passing in 0.67 seconds. Commit `730a7dd7eb253d0a8bfe0c53b90eb5c8b4a06ad8` removes only the
three memory entries. All three local hashes still match the approved baseline and ignore rules.

Exact staged path sets and file bytes were checked before committing. Whitespace and bounded
credential-pattern scans passed. No generated evidence, credential file, or unrelated change was
included. This documentation commit records the fourth approved boundary. Its ID and final branch
state will be reported after creation, avoiding a self-referential commit hash. Prior dated
statements about pending commits describe earlier checkpoints. No existing history was rewritten.
Push and external transmission remain separately gated, and Phase 4 has not begun.
