# Barebones AI Village

A minimal model-collaboration environment where three models from different providers
work together in a shared group chat toward a user-set goal, with selectable memory behavior.

The project explores model collaboration from first principles using raw APIs. It is becoming
a controlled experimental platform for studying how memory structures and access to prior
experience affect task results and collaboration across related or distinct goals.

> **Current direction.** The cooperative group is the primary experimental subject, and memory
> structure and access are central research variables. Single-model runs provide controls and
> diagnostic evidence. Tasks and rosters can vary across declared studies or conditions, with
> controls chosen to support the research question.
> The next stages use the existing memory interface for user-run collaborative tasks and
> analysis afterward, then add simple memory baselines incrementally. Retrieval, consolidation,
> learned controllers, and parametric continual learning are later extensions, not prerequisites
> for cooperative memory comparisons. See [ROADMAP.md](docs/ROADMAP.md) for the phased plan.
> Earlier reconciliation, schema, handoff, and Step documents remain historical design records.

**Phases 3 and 4 are complete. Phase 5C's first exploratory task-coverage unit has been evaluated.**
See the [Phase 5C status audit](docs/phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md#later-all-repeat-interpretation-and-research-direction) for findings,
the remaining comparison preparation, and the open phase-closure decision. A controlled memory-policy
comparison remains deferred, with no claim of a demonstrated memory advantage.
The user and assistant design ordinary collaborative tasks together. The user runs the village
through `python main.py`, and saved sessions are analyzed afterward. Models retain different
personas and equal freedom to contribute. A prescribed action sequence or unanimous agreement
is not required for a session to provide research observations.

The [Phase 5A acceptance revision](docs/phases/phase5/PHASE5A_ACCEPTANCE_REALIGNMENT.md) concludes
that phase under a changed boundary. Its formal live approval failures remain recorded failures,
not successful gates. Existing strict artifact controls remain available for tasks that need them.
The [latest formal run](docs/phases/phase5/PHASE5A_LIVE_INTEGRATION_REPORT.md#addressed-turn-attempt) also exposed an
unenforced per-participant cap in formal budget mode. That infrastructure issue remains separate
from model behavior and must not be described as a guaranteed limit.

The [Phase 5B scope](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md) starts with the implemented
no-persistence and structured-memory policies. The [first analysis](docs/phases/phase5/PHASE5B_TASK_PAIR_OBSERVATIONS.md#initial-book-club-sessions) examines the two existing
book-club sessions before ordinary-run readiness and new task design. No new runtime behavior, policy, or provider run is authorized by these documents.

The [certification report](docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md)
records the experimental gate. Cleanup, accepted reruns, verification, all four commits through
`6383111`, push and approved external delivery are complete. The user accepted Phase 3 closure.
[Phase 4 scope](docs/phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md) records the accepted design and
implemented slices. Session-owned retrieval passes one recipient-bound contribution through the
budget check and provider call. Startup now resolves the policy and validates memory before provider
construction. Controlled runs reject legacy input unchanged and require an isolated memory root.
Unexpected memory errors stop further calls and writes while preserving available evidence.
Policy-owned writes now budget and persist one prepared state, reject stale sources, and distinguish
storage from recording failures. Operator inspection is read-only, reset initializes only fresh or
empty isolated roots, and consolidation reports unsupported. The selected policy now declares its
sources and owns startup loading. Versioned operation evidence now pairs memory starts and results
and links exact retrieval contributions to provider calls. Configuration now selects either
structured memory or no persistence. No persistence preserves conversation history and allowed
artifacts while skipping persistence-related shutdown work. Matched offline two-model sessions
verify task, budget, lineage, approval and ownership invariants. The
[Unit 4E audit](docs/phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md) records acceptance evidence and limits. The Phase 4 checkpoint suite passed 684 offline tests. The [post-phase diagnostic](docs/phases/phase4/PHASE4_LIVE_REPLICATION_REPORT.md) records the failed diagnostic attempts, repaired stop check and user-accepted 15-session retry. Bounded cleanup and Phase 4 implementation were committed in `b5c7499`. The user confirmed Phase 4 completion on 2026-09-11. Further implementation requires a separately reviewed unit. Documentation is organized
through the [documentation index](docs/README.md). Coding agents should follow
[AGENTS.md](AGENTS.md) for shared project instructions.

After the initial five-session stop and accounting repair, a separately approved repeat completed
all fifteen historical-workload sessions for an estimated $0.51707505. Three isolated Gemini
empty-text responses recurred, each followed by a text response. All 49 inspected bundles are valid.
The user accepted the repeat and closed Phase 3 testing. Final pre-commit verification passed 501
tests. The four commit boundaries were approved. The original failed batch remains unchanged. See the
[live replication report](docs/phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md) for reconciled costs and limitations.

---

## Inspiration

[AI Digest's AI Village](https://theaidigest.org/village/goal/improve-your-memory) is an
inspiration for models working together across goals and using prior experience. Its
human-written memory-task kickoff explicitly asks participants to reflect on earlier goals.
This project explores related questions with a small raw-API environment and explicit
experimental evidence. It does not aim to reproduce the source village's scale or tooling.

---

## What's Been Built (Phase 1)

Three agents participate in a round-robin conversation, each backed by a different provider:

| Agent | Model | Personality |
|---|---|---|
| **Haiku** | Claude Haiku 4.5 (Anthropic) | Pragmatic, concise, pushes back on vague ideas |
| **Luna** | GPT-5.6 Luna (OpenAI) | Creative, enthusiastic, connects ideas across domains |
| **Flash** | Gemini 3.6 Flash (Google) | Structured, systematic, summarizes and drives toward decisions |

On 2026-09-11, all active personal and shared memory files were cleared at the user's
request after the roster and reasoning changes. That checkpoint supplied an empty-memory
baseline. Subsequent sessions and resets are recorded separately, so it does not describe
the current memory state. Historical logs and bundles remain available for analysis.
Malformed JSON memory now reports its file path and line/column at startup without
printing the memory contents. See the [reset checkpoint](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#common-memory-reset-and-startup-diagnostics).

All three active participants now have native reasoning configured. Haiku uses a
1,024-token extended-thinking budget within a 4,096-token total completion cap. This
applies to conversation and memory generation. Its participant identity remains `haiku`.
The global `thinking_enabled` flag controls prompted `[THINKING]` text, independently of
native provider reasoning. These written rationales are not faithful hidden reasoning.
See the [Haiku reasoning checkpoint](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#haiku-native-reasoning).

Luna uses native low reasoning with a configurable 4,096-token combined reasoning/output
cap. This is a provisional allowance for Luna, not a matched cap across model families.
Its participant ID is `luna`. The migration used a new personal-memory identity rather
than inheriting Mini's history. The later common reset superseded the initial retention
of old/shared memory. Model-specific prices are recorded in `pricing.model_rates`.
The September 14 user runs provide bounded live evidence for this configuration, not
comprehensive provider or tool compatibility validation. See the
[Luna migration scope](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#luna-migration).

Flash uses `gemini-3.6-flash` with low native thinking and a provisional 4,096-token
completion cap. The `gemini_36_flash` migration used a new personal-memory identity.
The later common reset superseded the initial retention of old memory. The `text-v1` request profile
addresses Flash without the historical formal-action instruction. Promotional prices
are $0.75 input and $3.75 output per million tokens through December 31, 2026.
Recheck pricing before 2027 runs. See the
[Flash migration checkpoint](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#flash-36-replacement).

Ordinary sessions receive the task request and prior-work context without instructions to
produce JSON artifacts or use submission envelopes. Explicit artifact tasks retain their
capture and approval protocol. Model messages remain unmodified in the console and raw
recording, so a model can still choose JSON itself. See the
[ordinary-context correction](docs/phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#ordinary-context-correction).

Each session:

- Runs for up to 10 rounds (configurable)
- Supports interactive mode (user injects messages) or autonomous mode (`user_input_enabled: false`)
- Supports mid-session goal updates (`goal: <new goal>`)
- Labels all messages with agent names (`[Haiku]: ...`) for attribution in shared history
- Logs the transcript and response-format provenance as JSONL in `logs/`
- Saves a standalone HTML companion in `logs/readable/<run-id>.html` after `main.run_session` finishes
- Generates a per-agent memory summary at shutdown, stored in `data/memory/`
- Picks up prior session memory on the next run, framed as settled decisions to build forward from

Cost controls are enforced per-agent via a configurable token cap. All parameters — model names, personas, token caps, pricing — live in `config.yaml`.

### Architecture

```
main.py → ChatRoom → [ClaudeAgent, OpenAIAgent, GeminiAgent]
                  ↘ CostController
                  ↘ MemoryManager
                  ↘ Display (rich)
```

**Pattern:** Sequential orchestration with message-passing. Agents don't call each other — all communication flows through a shared history list. No framework; no async; no database.

### Phase 1 Testing

Fifteen exploratory sessions were logged across Phase 1 and Phase 2a, covering creative writing,
technical debate, collaborative design, memory persistence, and debugging. Key findings and the
historical session-by-session analysis are documented in:

- [TESTING_LOG.md](docs/archive/phase1/TESTING_LOG.md): detailed per-session observations, bugs, and fixes
- [PHASE_1_RETROSPECTIVE.md](docs/archive/phase1/PHASE_1_RETROSPECTIVE.md): summary of what worked, what broke, and Phase 2 directions
- [POEM_REPLICATION_REPORT.md](docs/archive/phase1/POEM_REPLICATION_REPORT.md) and [POEM_MEMORY_SEQUENCE_REPORT.md](docs/archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md): the end-of-Phase-1 live
  baselines
- [PHASE2_LIVE_REPLICATION_REPORT.md](docs/archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md): the repaired 15-session Phase 2 replay and comparison

---

## Setup

The current environment is verified with Python 3.12.13. Create an isolated environment so the
pinned provider SDKs do not alter other Python projects.

**1. Create and activate a virtual environment**

macOS, Linux, or WSL:

```bash
python3.12 -m venv .aivillage-venv
source .aivillage-venv/bin/activate
```

Windows PowerShell:

```powershell
py -3.12 -m venv .aivillage-venv
.\.aivillage-venv\Scripts\Activate.ps1
```

**2. Install dependencies**

```bash
python -m pip install -r requirements.txt
```

**3. Create your `.env` file**

```bash
cp .env.example .env
```

Windows PowerShell uses `Copy-Item .env.example .env` for the same step.

Add keys only for agents enabled in `config.yaml`. `TAVILY_API_KEY` is also required when
`web_search_enabled` is true. Keep `.env` out of version control.

**4. Verify the installation without provider calls**

```bash
python -m pytest -q
```

All provider calls are mocked in the test suite.

**5. Run**

```bash
python main.py
```

Paste or type the complete goal, including multiple paragraphs. Enter `/submit` on
its own line, review the full preview, then type `yes` to start. Pasted newlines and
blank lines do not launch a session. `/cancel` during entry, Ctrl-C, end-of-input,
or any confirmation other than `yes` cancels without provider calls. Empty goals
are rejected instead of launching a default task. `/submit` and `/cancel` are reserved
whole-line commands during initial entry.

In interactive mode, messages between rounds still use single-line input. Type a
message to join the conversation, or press Enter to pass. Type `goal: <new goal>`
to redirect the agents mid-session. Set `user_input_enabled: false` in `config.yaml`
for sessions without between-round user input. Planned programmatic runs retain
their supplied task prompt and bypass interactive goal entry.

---

## Protected memory budgets

Ordinary runs now keep the 40,000-token conversation allowance per participant separate
from memory maintenance. In `config.yaml`, `cost_controls.memory_token_budgets` allocates
16,000 tokens per participant for `personal_summary`, 8,000 per participant for
`decision_extraction`, and 8,000 across the session for `consensus_merge`. Edit these
values between runs as task needs become clearer. They count reported input plus output
tokens, not just the generated summary. One call may cross a soft pre-call limit.

Conversation exhaustion does not prevent independently funded maintenance. Each stage
still requires its policy inputs and successful prior work. No-persistence skips memory
maintenance. Omit the mapping to retain the legacy combined participant cap. Formal plans
use their own declared purpose budgets instead. Run manifests record the effective
ordinary allocations, and operation events record usage. No automatic resizing occurs.

## Configuration

All runtime parameters are in `config.yaml`:

```yaml
cost_controls:
  max_turns_per_session: 10      # full rounds, not individual agent calls
  inter_turn_delay_seconds: 1.5
  per_agent_token_cap: 40000
  thinking_enabled: true         # set false to save ~30% tokens
  user_input_enabled: false      # set true for interactive mode
  memory_history_window: 3       # max past sessions rendered into the system prompt
  web_search_enabled: false      # set true to give agents web_search + read_url (needs TAVILY_API_KEY)
  log_phase: "phase_2a"          # subdirectory under logs/ for this phase's session logs

experiment:
  run_root: "data/runs"          # gitignored manifest and event bundle per run
  task_definition_id: "interactive-session-v1"
  task_definition_version: "1.0"
  condition_id: "phase2a-structured-memory"
  task_semantic: "produce_new"   # prior references are required for continuation semantics
  prior_references: []
  memory_policy_name: "phase2a-structured"
  memory_policy_version: "1.0"
  pricing_verification_date: "2026-09-03"
  prompt_template_version: "2.0"

agents:
  gemini_flash:
    provider: "google"
    enabled: true                # disable without editing Python source
    model: "gemini-2.5-flash"
```

Agent personas, model names, and per-million-token prices are also in `config.yaml`, so no code
change is needed to vary them. The token cap is a soft pre-call gate. A successful call can cross
the cap because usage is known only after the provider returns. The configured roster order is the
turn order.

### Pricing freshness

The configured standard text rates were checked against official provider documentation on
2026-09-03. See [PRICING.md](docs/reference/PRICING.md) for sources, known estimate limitations, and the repeatable refresh
procedure. Recheck prices before billed experiment batches and at least every 30 days while
experiments are active.

---

## Project Structure

```
barebones-ai-village/
├── main.py                  # Entry point
├── config.yaml              # All runtime parameters
├── experiment/              # Versioned run schema and durable bundle recorder
├── village/
│   ├── agent.py             # Provider adapters + AgentResponse
│   ├── chat_room.py         # Orchestration loop
│   ├── cost_controller.py   # Token tracking and budget enforcement
│   ├── memory.py            # Per-agent session summaries
│   ├── display.py           # All terminal output (rich)
│   └── config.py            # Config dataclasses
├── monitor/                 # Offline structural detection and records
├── tasks/phase3/            # Split task-fixture catalogs and future pilot records
├── tests/                   # Mocked provider tests plus monitor checks
├── logs/                    # Historical JSONL session transcripts
├── monitor_output/          # Gitignored, regenerable monitor results
├── data/memory/             # Per-agent and shared memory JSONs
└── data/runs/               # Gitignored per-run manifests and append-only events
```

## Runtime records and limitations

Each assistant log entry classifies its response as `structured`, `message_only`, `plain`,
`recovered`, or `malformed`. Recovered and malformed entries retain the original provider text in
`raw_response`. This preserves evidence for later reliability analysis while keeping normalized
message text usable by the conversation.

Normal CLI runs also create a versioned bundle under `data/runs/<run-id>/`. Its manifest records
the task contract, configured condition, roster, pricing snapshot, code state, and lifecycle. Its
append-only event stream distinguishes provider attempts, retries, tool calls, committed turns,
shutdown call purposes, and per-operation usage. Memory events capture load and write state hashes,
exact selected or written items, source paths, JSON pointers, and related model-operation IDs.
Every requested shutdown stage ends as completed, skipped, or failed. Outcome evaluation and
runtime termination remain separate. An external or deterministic evaluator can add one immutable
`outcome.json` whose identity and event references are checked against the bundle. The offline
monitor accepts committed turns from both current bundles and all 27 historical logs. Historical
sources are read only, and facts they did not record remain unknown rather than receiving inferred
defaults.

### Run identity and task metadata

The `experiment` section of `config.yaml` supplies metadata shared by related runs:

- `experiment_id` optionally groups a study.
- `task_definition_id` names the stable task family or template.
- `task_definition_version` identifies the exact task contract version.
- `condition_id` names the experimental condition.
- `task_semantic` states whether the request produces new work or depends on a prior reference.
- `prior_references` lists the required prior artifacts for continuation, revision, reuse, or
  verification semantics.
- `memory_policy_name` and `memory_policy_version` identify the current memory implementation.

The ordinary CLI path generates a fresh `run_id`, `task_instance_id`, and `trial_id` for every
invocation and remains a non-comparable convenience path. Programmatic callers may instead pass a
validated Phase 3 `RunPlan` to `main.main()` or `_build_run_manifest()`. Its run, task-instance,
trial, sequence, and condition identities then reach the manifest unchanged after the plan is
checked against the active runtime configuration.

Current task-protocol records use version `1.1.0`. A continuation-like task instance declares
condition-neutral prior-artifact slots by logical name, predecessor task-instance identity, and
artifact role. Each run plan must resolve every slot to the source run, task instance, artifact
UUID, role, SHA-256, media type, and serialization version before execution. This keeps matched
task-instance identity stable when different conditions produce different source artifact UUIDs.
The resolved binding is stored in the run manifest and supplies runtime lineage identity. Older
protocol `1.0.0` plans and unplanned CLI runs remain readable without invented binding evidence.

Every new run stores the structured inputs and hash needed to reconstruct one exact task context.
The same authoritative block reaches each task-facing agent before memory. It explains the selected
task semantic and states that memory claims cannot override the current contract. Continuation-like
semantics also require the exact declared prior text before provider adapters are constructed.
Shutdown calls omit the task block and conversation completion controls.

Ordinary-session completion requires votes from all active participants in the same round.
A terminal `[COMPLETE]` is accepted on its own line or after a finished, nonconditional
prose sentence. Quoted, fenced, conditional, and nonterminal mentions are rejected by
bounded syntax checks, not semantic interpretation. A standalone final line remains the
recommended form. Formal artifact approvals retain their separate exact controls.

### Readable session companions

Open `logs/readable/<run-id>.html` in a browser to review the task, rounds, speaker
messages, completion votes, usage, and termination. Expand sections for model-written
rationales and distinct memory supplied to each participant. Saved personal and shared
memories appear afterward. Repeated selections and routine storage operations are omitted. Text is preserved and escaped rather than interpreted as HTML. The file works
offline without scripts or external resources. Termination is not a task-success grade.

The companion is derived from the canonical run bundle. Original JSONL logs, bundles,
and memory remain unchanged. Programmatic sessions with an explicit `log_root` save
companions under that root's `readable/` folder. To export a historical bundle:

```bash
python scripts/export_readable_transcript.py data/runs/<run-id>
python scripts/export_readable_transcript.py data/runs/<run-id> --output-dir /path/to/review
```

Exports include an integrity label and the source bundle location for detailed inspection.
Raw event dumps, storage metadata, and hashes remain in the original evidence. Valid bundles and structurally
valid incomplete recordings can be exported. Invalid bundles are rejected without
repair. An interruption during a provider call can currently leave an unterminated
operation that the inspector rejects. In that case no companion is produced. Automatic
export failures produce a warning and preserve the original session result or exception.
The exporter does not support legacy JSONL-only sessions without a canonical bundle.

### Bounded Phase 5C study runner

`python scripts/run_phase5c_study.py --help` lists three explicit actions:

| Action | Required arguments | Result |
| --- | --- | --- |
| `prepare` | `--study-root logs/studies/<study-name> --block A-R2 (optional: --cost-stop-usd <amount>)` | Provider-free plan, readable plan notes, and exact input snapshots |
| `execute` | `<plan.json> --approve-sha256 <plan-hash>` | Runs at most one declared block, preserving each stage |
| `review` | `<block-directory> --approve-ledger-sha256 <ledger-hash>` | Records the human check and permits preparation of the next block |

The approved default estimated-cost thresholds are $2 for three-stage blocks and $4
for six-stage blocks. An explicit override becomes part of the reviewed plan.
Replace angle-bracket placeholders with reviewed values. Each execution needs separate
explicit provider approval. Preparation and execution print the relevant approval hashes.
After completion, open `<block-directory>/index.html` and its linked session companions.
Review the results before recording a decision to continue. The next block cannot be
prepared without that human check. The final block also awaits review.

For the alternating cross-task collection, first record the human review of the completed
B-R3 baseline. Then prepare the first block in a new study root:

```bash
python scripts/run_phase5c_study.py prepare \
  --study-root logs/studies/phase5c-cross-task-v2 \
  --study-version cross-task-v2 --block AB-R1 \
  --baseline-block logs/studies/phase5c-repeatability-retry1/B-R3
```

The plan records the baseline plan/review hashes and before/after hashes for the permitted
protocol and scheduling-source changes. It rejects changes to other frozen conditions.
Inspect `plan.md` and `plan.json`, then approve the exact plan hash for execution.
Later preparation uses the same `--study-version` and root, with `--block BA-R1`,
`AB-R2`, `BA-R2`, `AB-R3`, then `BA-R3`. Omit `--baseline-block` after AB-R1. Each needs
the preceding block's explicit review and a separate execution approval. The original
`repeatability-v1` order remains the default for historical workflow compatibility.

Each block gets fresh isolated memory. Within it, stages share that memory and preserve
byte-exact snapshots after every stage. Active project memory is untouched. Original
recordings remain authoritative. Evaluation is retrospective and never feeds back into
model prompts or automatic progression.

Create `<block-directory>/STOP` to stop before the next session. Ctrl+C requests
interruption of the current session, but cannot guarantee cancellation of an already
sent provider request. The configured cost stop is checked between sessions using
recorded estimates. It is not a hard invoice ceiling or an in-session budget override.
Existing per-session token and round controls remain unchanged.

Plans are single-use, including failed or interrupted attempts. Changed source, input
snapshots, configuration, or prior review invalidates execution. Blocks must use the
same frozen inputs within a study version. The explicit v1-to-v2 boundary above does
not resume an old block or import its memory. Failures require a human decision. The
runner does not implement failed-block continuation plans or automatic resumption. It refuses
existing execution roots and records ambiguous attempts as uncertain. See the
[runner contract](docs/phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md#implementation-history-supporting-these-observations) and
[study protocol](docs/phases/phase5/PHASE5C_REPEATABILITY_PROTOCOL.md).

### Phase 3 task fixture catalogs

`experiment.load_fixture_split` reads one development, calibration, or held-out catalog without
executing a task. Version `1.1.0` indexes name every definition, rubric, scenario source, sequence,
model-visible task instance, and evaluator-only oracle by a safe repository-relative JSON path and
exact SHA-256. The loader requires canonical UTF-8 JSON bytes, rejects duplicate keys and path
escapes, reconstructs the typed protocol records, and validates all identity, split, sequence,
definition, oracle, rubric, and source-hash joins.

`experiment.validate_fixture_repository` loads all three splits together and rejects repeated
scenario IDs, source-provenance IDs, or normalized source hashes across split boundaries. The
existing version `1.0.0` indexes remain readable only while empty. They cannot name unresolved
records.

The development catalog contains the fictional community-garden scenario `dev-garden-planning`,
a five-instance accumulating-requirements sequence:
`produce_new`, `continue`, `revise`, exact `reuse_if_valid`, and `verify`. Shared maintenance and
verification definitions keep the artifact roles distinct. A fictional public display label appears only
in the first request and the final verification oracle, while an irrelevant distractor is forbidden
from every expected output. Calibration contains one five-step scenario and held-out contains two.
All three catalogs are locally bound by `tasks/phase3/frozen-fixtures.json`. A bounded programmatic
controller can run the development sequence against isolated roots, inspect and deterministically
grade each bundle, and stop before the final human rubric. The operator workflow below can prepare
and execute an exact reviewed plan. The first network-enabled paid development attempt stopped at
Step 1 after exposing that structured instance inputs were absent from the rendered task context.
It is diagnostic evidence, not a valid task-difficulty result.

### Real-time village and Phase 3 pilot

The ordinary `python main.py` command remains the real-time village. It displays each model turn as
it arrives. With `user_input_enabled: true`, it prompts the user after every full agent round. The
user may send a message, press Enter to observe, or enter `goal: <new goal>` to redirect the session.
With `user_input_enabled: false`, the same visible conversation runs autonomously.

The existing village demonstrates multi-model interaction. The successful formal Phase 3 pilot
used one agent to validate the task protocol. Phase 5A formal runs produced graded artifacts but did not reliably complete approval.
That failed protocol gate is no longer a prerequisite for ordinary memory research. The current small tasks test
specific infrastructure guarantees. Later tasks must make information transfer, delayed recall,
decision preservation, and unresolved disagreements consequential across stages or sessions.

The Phase 3 development pilot is a separate autonomous experimental path. Human messages are
disabled because they would change the condition being measured. Its operator workflow has four
explicit stages:

```bash
python scripts/run_phase3_pilot.py plan \
  --agent-id haiku \
  --max-total-cost-usd 1.25

python scripts/run_phase3_pilot.py execute \
  --plan /absolute/path/to/pilot-plan.json \
  --confirm-plan-sha256 <reviewed-sha256>

python scripts/run_phase3_pilot.py prepare-review \
  --result /absolute/path/to/pilot-result.json

python scripts/run_phase3_pilot.py finalize-review \
  --result /absolute/path/to/pilot-result.json \
  --assessment /absolute/path/to/human-review-assessment.json \
  --confirm-assessment-sha256 <reviewed-sha256>
```

`plan` validates the configuration and all fixture splits, assigns exact identities, fingerprints
the current source and configuration, and writes canonical `pilot-plan.json` bytes beneath a fresh
gitignored root. It does not load `.env`, construct a provider client, or make a model call. The
separate `execute` command accepts only the exact reviewed plan hash, rechecks source and input
drift, requires only the selected provider's credential, and refuses reused evidence roots. It
writes a separate immutable `pilot-result.json` and stops at `awaiting_human_review` when the
automated five-step path succeeds. Creating or testing this command does not authorize a paid run.
Every paid pilot still requires a separate approval for its exact plan.

`prepare-review` is provider-free. It validates the exact plan, pilot result, five-bundle chain,
fixture index, final verification report, and referenced specification. It then writes an editable
`human-review-assessment.json` beside the operator files. The assessment contains the frozen rubric
and exact artifact paths and hashes, but no oracle answers or condition label. The reviewer supplies
a stable pseudonymous assessor ID and either a score or explicit missing-evidence explanation for
every criterion. The initial development review is recorded honestly as unblinded.

`finalize-review` requires the SHA-256 of the edited assessment bytes. It validates every score and
evidence reference before exclusively writing the human grader and aggregate `outcome.json`. If an
interruption occurs between those writes, rerunning the same confirmed assessment reuses only the
exact matching immutable human result. It never overwrites grader, outcome, or operator records.

### Inspecting a bundle

A bundle contains:

```text
data/runs/<run-id>/
├── manifest.json     # Intended condition plus current or final lifecycle
├── events.jsonl      # Flushed, append-only observable event stream
├── artifacts/        # Exact captured bytes named by artifact UUID
└── outcome.json      # Optional immutable evaluator result
```

Run the read-only inspector from the project root:

```bash
python scripts/inspect_run_bundle.py data/runs/<run-id>
python scripts/inspect_run_bundle.py data/runs/<run-id> --json
```

The inspector does not print prompts, model responses, tool results, or artifact contents. It
checks record schemas, run identity, event ordering, provider and tool operation pairing,
committed-turn provenance, terminal accounting, shutdown evidence, outcome constraints, and local
artifact hashes. It also checks artifact capture identity, byte length, lineage shape, disposition,
and orphan files. Relative artifact references are resolved from the bundle directory. Remote
artifact references receive a warning because their hashes cannot be recomputed locally.

| Status | Meaning | Exit code |
|---|---|---:|
| `valid` | Finalized and internally consistent | 0 |
| `incomplete` | Readable append-only prefix with a running manifest | 0 |
| `invalid` | Missing, malformed, or contradictory evidence | 1 |

The JSON form is intended for local scripts and CI. An `incomplete` result is not proof of failure.
It can mean the process stopped between durable event writes or between the final event and the
atomic manifest update.

The offline structural monitor is a separate consumer:

```bash
python -m monitor.run_offline
```

It reads committed turns from current bundles and historical JSONL logs. It does not perform the
inspector's full integrity reconciliation and does not write into run bundles.

### Incomplete-run recovery

Do not edit an incomplete bundle or append new events to it. Preserve it as evidence, inspect the
valid prefix and last event index, then start a new run with a new ID. A `run_finished` event paired
with a still-running manifest means finalization did not complete. A model-operation start without
a terminal event means the durable record cannot prove whether the external call completed.
The persisted prefix alone may not distinguish an abrupt process stop from a recorder failure at
the same boundary. Runtime errors preserve that distinction while the process is still available.

The inspector intentionally does not repair, truncate, finalize, or migrate evidence. If a later
recovery tool is added, it should write a derived copy with explicit provenance rather than alter
the source bundle.

### Outcomes and artifact evidence

Runtime termination answers why the orchestration stopped. It does not answer whether the requested
artifact was correct or even present. An external or deterministic evaluator may add one
`outcome.json` through `experiment.write_outcome` only after finalization. The writer rejects
identity mismatches, invalid event references, contradictory missing-artifact success, undeclared
reuse, and attempts to replace an existing outcome.

Local artifact references should be relative to the bundle directory and must include their
SHA-256 hash. The inspector recomputes that hash. URI references remain reviewable metadata but
cannot be verified without a future remote artifact adapter.

Artifact-enabled planned tasks use a strict submission envelope:

```text
[ARTIFACT_SUBMISSION]
{"one":"JSON object"}
[/ARTIFACT_SUBMISSION]
```

The opening and closing lines must bound the model message apart from surrounding whitespace. The
initial capture path accepts one JSON object, rejects duplicate keys and nonstandard numeric
constants, and stores canonical UTF-8 JSON with sorted keys and one trailing newline. Discussion
containing an embedded JSON block is not treated as a submission. An optional standalone
`[COMPLETE]` marker may follow the closing line with intervening whitespace-only lines. Any other
non-whitespace content outside the envelope remains invalid.

Every valid capture receives a new artifact UUID and an exact byte hash. A model-generated result
under `reuse_if_valid` is recorded as `reconstructed`, even when its bytes happen to match the
source. For a bound `reuse_if_valid` task, an agent may instead make its entire message an exact
`[REUSE_ARTIFACT reference=... artifact=... sha256=...]` control. The runtime first matches all
three values to the manifest binding, loads the finalized predecessor from the same run root, and
uses `experiment.reuse_artifact` to verify and copy its exact bytes into the current bundle. The
new bundle-local artifact retains the requesting turn and model-operation provenance, receives a
new UUID, and enters the ordinary candidate-approval protocol. A revision must name one declared
source and change its exact bytes. Missing and malformed submissions remain separate
`artifact_capture_failed` events. A filesystem failure during artifact publication records a
bounded failure when possible and permanently stops the recorder, so no later provider call runs.

Planned schema 1.6 runs copy the exact structured task-instance inputs into the durable task
contract and render them as canonical authoritative JSON for every task-facing agent. The context
hash therefore changes when an input value changes. Artifact instructions require the submission
envelope to be the whole message, apart from an optional trailing `[COMPLETE]` marker.
Schema 1.9 formal runs also accept `[DISCUSS]` plus prose and candidate-bound `[REVIEW
candidate=... sha256=...]` plus prose. Every participant may choose every action. Discussion
and review bodies remain inert, even when they quote artifact envelopes or approval controls.
Malformed actions receive explicit feedback without replacing the current candidate.
Formal adapters preserve the complete response instead of recovering MESSAGE wrappers.
See the [Phase 5A protocol](docs/phases/phase5/PHASE5A_COOPERATIVE_PROTOCOL_SCOPE.md).

Artifact tasks use candidate-bound completion. The first valid primary artifact hash becomes the
current candidate. Agents may approve or withdraw only through an exact control-only message that
names both its artifact UUID and SHA-256. Approvals persist across rounds for unchanged bytes, and
a replacement hash invalidates every approval attached to the prior candidate. Legacy `[COMPLETE]`
votes remain available for interactive and non-artifact sessions, but they cannot end an artifact
task. Candidate repair rounds have a fixed cap and exhaustion remains a runtime reason, not an
evaluated outcome. Schema 1.9 records an explicit final evaluation target, including absence.
Evaluation grades that candidate whether approved or unapproved while preserving earlier captures.
Same-content resubmission retains the existing candidate and its approvals. A review neither submits
a replacement nor grants or withdraws approval. Reviews are optional before direct approval.

Resolved Phase 3 run plans activate purpose-aware budgets. Inference, shutdown, and evaluation
provider usage have independent call, token, and cost buckets. Tool calls, result bytes, and their
declared estimated cost are tracked separately. Context and selected memory contributions use
deterministic UTF-8 byte gates, and persistent memory growth is checked before each write. A
completed provider call may cross its soft bucket limit, but no later call can use that exhausted
bucket. This preserves the declared
shutdown reserve even when conversation inference is exhausted.

Finalized Phase 3 bundles can be graded without reopening runtime execution. Deterministic graders
emit criterion-level evidence first, and an optional human rubric path accepts anchored scores with
explicit evidence and condition-blinding status. Grader results are immutable, hash-linked inputs to
the final aggregate outcome. Evaluation calls, tokens, cost, and latency remain separate from
runtime provider accounting. Family-specific graders now check the exact specification and
verification-report schemas, oracle state, forbidden content, source-task traces, subject identity,
and manifest-bound lineage. The final verification rubric evaluates the report together with its
referenced specification. The initial implementation does not call a model judge.

### Privacy and versioning

Run bundles are local, gitignored research artifacts. They may contain exact prompts, messages,
model-authored rationales, tool arguments and results, prior memory selections, and exception text.
They must be reviewed before external sharing even when the inspector reports `valid`.

The inspector rejects obvious credential-oriented field names without printing their values. It is
not a general secret scanner and cannot prove that arbitrary prompt or model text contains no
credential or private data. Keep credentials in the gitignored `.env` file and never place them in
task prompts, tool arguments, memory, or evaluator notes.

Both runtime policies now record schema `1.9.0` with memory-evidence `1.1`.
The default policy remains `phase2a-structured`, version `1.0`. To select no persistence, set
`experiment.memory_policy_name` to `no-persistence`, keeping `memory_policy_version` at `1.0`. The reader continues to accept immutable Phase 2
`1.0.0` bundles, Unit 2 `1.1.0` bundles, artifact-era `1.2.0` bundles, budget-era `1.3.0` bundles,
grader-era `1.4.0` bundles, source-binding `1.5.0` bundles, task-input `1.6.0` bundles, and
memory-evidence `1.7.0` bundles without inventing later facts. Frozen Phase 3 fixture manifests retain `1.6.0`. New runtime manifests declare
the strict evidence version. Memory starts precede operations, successful retrieval records preserve
exact text, hashes, ordered references and byte counts, and provider starts link to that contribution.
Both the live recorder and read-only inspector check operation relationships. Interrupted records
remain incomplete. They do not establish whether an unrecorded storage outcome persisted.
Optional operator evidence requires an external versioned recorder outside the target memory root.
Monitor outputs retain their separate `0.1` schema and detector versions. Readers reject unsupported
experiment versions clearly. Patch versions may add compatible optional fields, minor versions may
add compatible vocabulary, and major versions indicate incompatible meanings or required fields.
Automated migration is deferred.

This remains a sequential prototype. It has task-protocol records, a read-only split fixture
catalog, candidate-bound artifact completion, purpose-aware budget enforcement, criterion-level
evaluation, one concrete development fixture, a planned-run entry seam, and read-only sequence
preflight. The preflight validates a contiguous prefix of finalized bundles and resolves the exact
next `RunPlan` and predecessor bytes without providers or project-memory access. A programmatic
single-session seam accepts explicit memory and transcript roots, returns the final state, bundle
path, and usage, and raises ordinary startup exceptions for a caller to handle. A bounded
development controller now composes those seams, requires fresh isolated roots and preassigned run
IDs, protects normal project state, inspects and deterministically grades every result, and stops
before the final human rubric. A four-stage operator CLI creates provider-free immutable plans,
requires exact hash confirmation before its separately invoked live path loads credentials, and
keeps human assessment preparation separate from hash-confirmed finalization. One paid development
attempt first exposed missing task inputs. A later schema 1.6 attempt verified live input delivery
but did not complete Step 1 because one blank line between the closing artifact marker and the
permitted `[COMPLETE]` marker caused strict capture rejection. Both attempts produced valid
diagnostic bundles. Unit 6D.3 now accepts that exact whitespace-only form while continuing to reject
outside prose, and makes rejection feedback require immediate resubmission. A fresh attempt placed
explanatory prose before a correct envelope, then ignored repair instructions that appeared before
the prompt's generic conversational suffix. Unit 6D.4 now makes bounded malformed-submission repair
the exact final system-prompt instruction through a provider-neutral seam. The same bytes enter
pre-call context accounting and the exact prompt is preserved by existing provider-operation
records. The correction passed 458 offline tests and all four historical Phase 3 bundles remain
valid. Its first separately approved live attempt stopped before any provider response because four
operations ended with recorded connection errors. The valid 20-event diagnostic bundle cost `$0.00`
and did not exercise the repair seam, so live confirmation remains outstanding. A provider-policy
cause was suspected but is not established by the recorded `APIConnectionError` evidence.

Unit 6D.5 replaces the development inventory content with community-garden session planning and
declares the exact Step 5 report vocabulary. It preserves the five semantics, delayed recall,
strict capture, lineage, graders, and budgets. The focused suite passed 138 tests and the full
offline suite passed 468 tests. All five historical Phase 3 bundles and all 15 Phase 2 restart
bundles passed read-only inspection with zero issues and unchanged bytes. This is offline protocol
validation, not evidence of live task success or equivalent empirical difficulty. The old
unexecuted inventory plan must not be used. A new provider-free plan and separate hash approval
are required before execution. The declared sequence maximum remains `$0.80` beneath the `$1.25`
outer ceiling. Token, call, context, and repair limits remain separate stopping conditions.

The first separately approved garden pilot also stopped at Step 1. Haiku prefaced its artifact
with prose, then claimed completion despite receiving the exact final-position rejection instruction
in two repair calls. Its valid 33-event bundle recorded six completed calls and `$0.013097` total
cost. The 6,000-token inference cap was crossed at 6,593 tokens, while monetary limits remained
well above spending. No artifact was accepted and no successor started. Normal project memory
remained unchanged. Unit 6D.4's delivery is now confirmed live, but its sufficiency for compliance
is not. A further prompt change requires an approved scope and a fresh plan before another run.

Unit 6D.6 gives formal artifact calls execution framing instead of generic group-discussion
formatting. From the first call, the final instruction requests submission, exact reuse, or
candidate approval according to runtime state. Rejection feedback still takes priority. Ordinary
interactive prompts and shutdown framing are unchanged. Both task definitions are version `1.1`
with an approved 18,000-token inference allowance per step. The six-call limit, two repair rounds,
shutdown budget, `$0.12` per-step inference cost limit, `$0.80` declared sequence maximum, and
`$1.25` outer ceiling remain unchanged. The full offline suite passed 470 tests. Live effectiveness
remains unverified, and another execution requires approval of a newly prepared plan's exact hash.

The first post-Unit 6D.6 pilot passed deterministic artifact grading for Steps 1 and 2, using
5,184 and 7,084 inference tokens. Both ended through `protocol_repair_exhausted` because the
agent did not emit candidate approval controls. Step 3 stopped before inference because selected
memory was 6,355 bytes against the separate 6,000-byte allowance. Total context remained within
its limit. All three bundles were valid, and total cost was `$0.024222`. No successors or human
assessment followed. Later-step token needs remain unmeasured, so the 18,000-token allowance has
not been reduced. Memory-contribution limits and live approval behavior need a separately approved
scope before another attempt.

Unit 6D.7 increases selected-memory contribution from 6,000 to 18,000 bytes per call with user
approval. Both task definitions are now version `1.2`. Total context and persistent-memory limits
remain 32,000 bytes each, and the 18,000-token inference allowance and all monetary limits are
unchanged. The recorded Step 3 byte sizes now pass the gate. The full suite passed 470 tests and
all 24 historical bundles remain valid and unchanged. Candidate-approval behavior is unchanged,
and the next live attempt still requires a fresh plan and separate hash approval.

The first post-Unit 6D.7 pilot passed deterministic grading across all five steps and reached
`awaiting_human_review` at `$0.068577`. Exact reuse, revision lineage, delayed label recall, and
distractor exclusion passed. All five bundles were valid with unchanged project memory. Every
runtime still ended at the candidate-approval repair limit, with no approvals recorded. Step 5
used 13,175 inference tokens, so the 18,000-token allowance remains appropriate for this observed
trajectory. At that checkpoint, the unscored human assessment was prepared but not finalized.

Assessor `lace` subsequently scored evidence specificity 2/3 and audit clarity 3/3. Following
separate approval of the exact assessment bytes, the provider-free finalizer recorded a passed
human rubric and Step 5 aggregate `success`. All five development outcomes are now successful,
and all five bundles passed post-finalization inspection. The immutable pilot result remains
`awaiting_human_review`; the separate `human-review-result.json` records the completed review.
At that checkpoint, certification still awaited split fixtures and gate verification, including
review of the live candidate-approval limitation. Unit 6F later completed that audit.

Unit 6E.1 adds one independently authored five-step calibration scenario for museum exhibit
signage under `tasks/phase3/calibration/scenarios/cal-exhibit-signage/`. It retains a lighting
question while resolving transcript placement, revises a numeric type-size requirement, and
checks exact reuse and delayed guide-series recall. Shared definitions, graders, rubric, and
budgets are unchanged. Provider-free synthetic artifacts pass all five deterministic graders.
The final expected specification is 816 bytes versus 570 for development, so equivalent empirical
difficulty is not claimed. Focused checks passed 100 tests and the full suite passed 481.
All 29 historical bundles remain valid with zero issues. No live calibration was performed.

Unit 6E.2 adds two independently authored held-out scenarios, `heldout-spec-a` and
`heldout-spec-b`, with five instances each. All three splits are frozen in
[`tasks/phase3/frozen-fixtures.json`](tasks/phase3/frozen-fixtures.json). The record binds split
indexes, shared definitions, rubric, protocol versions, and scenario provenance. Index hashes
transitively bind source, instance, sequence, and oracle bytes. Post-freeze defects require a
documented, explicitly versioned replacement. This is a local byte freeze, awaiting a Git anchor
during later approved stabilization.

Provider-free authoring checks passed both five-step chains. Focused checks passed 110 tests,
the full suite passed 491, and all 29 historical bundles remained valid with zero issues.
No held-out model evaluation or policy comparison occurred. Scenario independence was reviewed
by the author at that checkpoint. Unit 6F later supplied the separate skeptical review. Two held-out scenarios do not
establish statistical power or matched empirical difficulty.

Unit 6F certified the Phase 3 experimental gate on 2026-09-08. See the
[certification report](docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md) for evidence and limitations, including absent
live approvals, unmeasured calibration difficulty, and the dirty source state of prior runs.
The separate repository stabilization gate remains open. The project still has no
controlled memory-policy interface, statistical comparison layer, or parametric training pipeline.
Ordinary interactive village use is unchanged.

## Strategic assessment

A point-in-time, external state-of-play and positioning review of this project lives in the idea incubator at `~/Developer/incubator/assessments/barebones-ai-village.md`. It is a dated snapshot for direction and differentiation context, not a living project doc. Consult it when reconsidering scope or positioning, not for routine work.
