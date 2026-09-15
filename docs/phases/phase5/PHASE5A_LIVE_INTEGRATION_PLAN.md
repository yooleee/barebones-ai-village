# Phase 5A bounded live integration plan

Status: the original attempt was explicitly approved and executed on 2026-09-11.
It stopped on provider connection failures. See the [attempt report](PHASE5A_LIVE_INTEGRATION_REPORT.md).
The original frozen JSON remains unchanged. The separately approved recovery plan under
`data/runs/phase5a-live-20260911-retry1/` has also executed. All three task grades passed,
but cooperative coverage was incomplete. Both attempts are consumed. See the report for
results and limitations. The bounds below preserve the reviewed plan.

## Objective and acceptance

Exercise the implemented cooperative protocol with the existing three models on fresh
fictional development tasks. Preserve exact artifacts, candidate history, lineage,
criterion-level grading, and runtime termination. This is an integration probe, not a
memory comparison or performance benchmark.

Use the first three unchanged garden-development instances once:

| Step | Semantic | Evidence sought |
|---|---|---|
| 1 | `produce_new` | Fresh candidate capture and group communication |
| 2 | `continue` | Exact binding to step 1's final selected candidate |
| 3 | `revise` | Changed artifact with source-bound revision lineage |

The gate report checks discussion, submission, attributed review, within-session candidate
replacement, all three participants approving a final candidate, all three task semantics,
and recorded grading. It also requires at least one session with discussion before
submission, review of a subsequently replaced candidate, and final approval by all three.
Collecting unrelated action types across different sessions does not satisfy that cycle.

An evaluated task failure is different from infrastructure failure. The report preserves
both. The controller stops at the first unsuccessful evaluated task. If required live
protocol behavior is not observed, the gate remains open even if all grades succeed.
No extra attempt, task mutation, forced action sequence, or budget extension is automatic.

## Models, memory, and controls

Retain the configured roster in order:

1. Haiku, `claude-haiku-4-5-20251001`
2. Mini, `gpt-4o-mini`
3. Flash, `gemini-2.5-flash`

All action permissions remain equal. Existing personas are unchanged. The models choose
whether to discuss, submit, review, revise, or approve. This first probe does not assign
exclusive roles or prompt a scripted action schedule. It may therefore expose insufficient
natural discussion, review, or closure, which must be reported rather than inferred.

Structured memory `phase2a-structured` version `1.0` begins empty in an isolated root and
persists only across these three sessions. The history window remains the configured
three sessions. Ordinary project memory is not loaded, reset, or changed. No inherited
private memory or historical run is used as a predecessor.

The study varies task requirements and semantics across steps. Roster, order, personas,
communication rules, policy, context limits, and per-session budgets are controlled.
Autonomous mode, prompted rationales disabled, and web tools disabled match the formal
pilot convention. Native provider behavior otherwise remains as implemented. Only the
fictional task inputs, personas, conversation, and this attempt's generated memory enter
provider requests. Grader oracles are withheld from all model-facing calls.

## Budget requiring approval

The inherited fixture budgets were designed for one model. This live plan explicitly
changes the condition budget without editing fixture bytes or ordinary configuration.

| Per session | Inherited single-agent default | Proposed group condition |
|---|---:|---:|
| Inference call allowance | 6 | 12 |
| Inference tokens | 18,000 | 36,000 |
| Inference estimated-cost gate | $0.12 | $0.20 |
| Shutdown call allowance | 3 | 9 |
| Shutdown tokens | 3,000 | 9,000 |
| Shutdown estimated-cost gate | $0.04 | $0.05 |
| Context bytes per call | 32,000 | 32,000 |
| Selected memory bytes per call | 18,000 | 18,000 |
| Memory state bytes | 32,000 | 32,000 |
| Additional rounds after first candidate | 2 | 2 |

The live condition permits at most four full rounds per session, reduced from the ordinary
configuration's ten. Candidate replacement does not restart the two-round closure allowance.
The configured 20,000-token per-agent cap remains in force. Tools and evaluator providers
have zero call allowances.

**One invocation, at most three sessions. Scheduled cost gates total $0.75. Requested
aggregate estimated-cost ceiling: $0.90.** The extra $0.15 is headroom for a call crossing
a pre-call threshold. The standard reported-usage gates can be crossed by the current
request because its usage is known afterward. They are not an invoice-level hard cap.
Existing bounded runtime retries and SDK transport behavior are retained. Failed requests
without usage may have unknown cost. There is no new retry batch or automatic rerun.

Rates checked on 2026-09-11 match configuration, per million standard text tokens:

| Model | Input | Output | Source |
|---|---:|---:|---|
| Haiku 4.5 | $1.00 | $5.00 | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| GPT-4o-mini | $0.15 | $0.60 | [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-4o-mini) |
| Gemini 2.5 Flash | $0.30 | $2.50 | [Google standard pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-2.5-flash) |

Gemini output includes native thinking tokens. The existing cost-estimate limitations in
[pricing provenance](../../reference/PRICING.md) remain applicable. Configuration prices
are unchanged. The isolated live configuration records this fresh verification date.

## Execution and stop rules

The new [operator](../../../scripts/run_phase5a_live.py) has provider-free `plan` and `check`
commands, and a separate `execute` command requiring the frozen SHA-256.

1. Reconstruct and compare exact source state, configuration, development fixture index,
   condition, identities, output roots, and step/cost limits before credential access.
2. Require absent execution roots and atomically create an exclusive attempt claim.
   A claimed plan cannot execute again, including after missing credentials or interruption.
3. Load provider credentials locally for authentication only, then use the existing
   sequence controller and `main.run_session`. Do not print credential values.
4. Inspect and grade each completed step before resolving its successor. Only the final
   selected predecessor supplies bytes, even if several captures are preserved.
5. Stop on the existing runtime budgets and closure bounds, unsuccessful evaluated task,
   exception, invalid evidence, source mutation, user interruption, or the three-step limit.
   A successfully recovered provider error remains recorded under existing retry behavior.
6. Write local execution and gate reports. A `stopped` controller status at the declared
   three-step prefix can be expected even when all three task grades pass. Use the explicit
   gate criteria, rather than that status label, to determine observed integration coverage.

Ask the assistant to stop live calls or terminate its execution process for immediate
cancellation. Ctrl-C invokes the existing runtime interruption path, which may still spend
remaining declared shutdown allowance. Immediate process termination can leave incomplete
bundles. Their recorded events remain evidence and the attempt cannot be relaunched.

The underlying sequence still has five preassigned identity slots. Only its first three
are executable in this wrapper. Steps 4 and 5, exact reuse and human verification, are
unscheduled and cannot start under this approval.

## Files and approval artifact

Proposed local output root: `data/runs/phase5a-live-20260911/`.
The frozen `live-plan.json` and its exact SHA-256 will be presented after offline checks.
It records the current dirty worktree, including the approved Phase 5A implementation.
The SHA-256 changes if any tracked or untracked source changes. All existing changes are
preserved, and no commit is needed for this development-only integration.

Preparatory code changes:

- The sequence resolver uses the same verified final candidate as evaluation.
- `plan_fixture_sequence` has an explicit budget-override option. Existing callers retain
  the strict fixture-default behavior unless they opt in.
- Cost preflight uses the executable condition budget and the scheduled prefix length.
- The new operator freezes and validates this exact three-model plan, enforces a single
  execution claim, and records coverage separately from grades.

Offline checks include predecessor resolution after multiple captures, unchanged legacy
planning behavior, group-budget and prefix-cost accounting, rejection of wrong hashes and
source drift before credentials, three scripted-model sessions through real recording and
evaluation, incomplete coverage despite successful grades, and prevention of repeated launch.
Verification on 2026-09-11:

- Full offline suite: `.aivillage-venv/bin/python -m pytest -q --tb=short`,
  **718 passed in 13.12s**.
- Independent checker: focused live-operator, planning, pilot, and cooperative-protocol
  tests, **62 passed in 3.21s**. Accepted preparation with no confirmed defects.
- Compilation of changed Python files passed. All 37 local links in the documentation
  index and both Phase 5A scope/plan documents resolved. `git diff --check` passed.
- At this pre-launch checkpoint, provider behavior remained untested. Scripted adapters exercise real
  runtime, recording, inspection, and grading without making provider calls.

The approval artifact will be `data/runs/phase5a-live-20260911/live-plan.json`.
Its SHA-256 is presented to the user after freezing this documentation and source.
The provider-free `check` command must pass against that hash before execution.

The live run will produce a local report only. Approval of this plan does not authorize
commits, pushes, external reports, additional provider batches, or Phase 5B implementation.
