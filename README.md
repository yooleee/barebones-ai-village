# Barebones AI Village

A minimal multi-agent LLM system where three AI agents, backed by different providers,
collaborate in a shared group chat toward a user-set goal, with memory that persists across
runs.

The project began as a way to learn multi-agent orchestration from first principles without a
framework. It is now becoming a controlled experimental platform for comparing memory
architectures on long-horizon model tasks.

> **Current direction.** Memory design is the primary experimental variable. The project will
> progress from no-memory and recent-context controls through free-form, structured, retrieval,
> consolidation, learned-controller, and parametric-memory approaches. The village remains the
> execution environment. Existing monitoring and multi-agent comparison work becomes supporting
> evaluation infrastructure and a later research track. See `ROADMAP.md` for the canonical phased
> plan. The reconciliation, schema, handoff, and Step documents are retained as historical design
> records.

---

## Inspiration

The "AI Village" concept imagines multiple LLM-backed agents working together in a shared space, each with a distinct personality and memory, toward a common goal. Most implementations reach for orchestration frameworks immediately. This project asks: what does that system look like when you build it with nothing but raw API calls and a shared Python list?

The answer turns out to be surprisingly readable — and the constraints force every design decision to be explicit.

---

## What's Been Built (Phase 1)

Three agents participate in a round-robin conversation, each backed by a different provider:

| Agent | Model | Personality |
|---|---|---|
| **Haiku** | Claude Haiku 4.5 (Anthropic) | Pragmatic, concise, pushes back on vague ideas |
| **Mini** | GPT-4o-mini (OpenAI) | Creative, enthusiastic, connects ideas across domains |
| **Flash** | Gemini 2.5 Flash (Google) | Structured, systematic, summarizes and drives toward decisions |

Each session:

- Runs for up to 10 rounds (configurable)
- Supports interactive mode (user injects messages) or autonomous mode (`user_input_enabled: false`)
- Supports mid-session goal updates (`goal: <new goal>`)
- Labels all messages with agent names (`[Haiku]: ...`) for attribution in shared history
- Logs the transcript and response-format provenance as JSONL in `logs/`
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

- `TESTING_LOG.md`: detailed per-session observations, bugs, and fixes
- `PHASE_1_RETROSPECTIVE.md`: summary of what worked, what broke, and Phase 2 directions
- `POEM_REPLICATION_REPORT.md` and `POEM_MEMORY_SEQUENCE_REPORT.md`: the end-of-Phase-1 live
  baselines
- `PHASE2_LIVE_REPLICATION_REPORT.md`: the repaired 15-session Phase 2 replay and comparison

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

You'll be prompted for a goal. In interactive mode, type a message each round to join the conversation, or press Enter to pass. Type `goal: <new goal>` to redirect the agents mid-session. Set `user_input_enabled: false` in `config.yaml` for fully autonomous sessions.

---

## Configuration

All runtime parameters are in `config.yaml`:

```yaml
cost_controls:
  max_turns_per_session: 10      # full rounds, not individual agent calls
  inter_turn_delay_seconds: 1.5
  per_agent_token_cap: 20000
  thinking_enabled: true         # set false to save ~30% tokens
  user_input_enabled: false      # set true for interactive mode
  memory_history_window: 3       # max past sessions rendered into the system prompt
  web_search_enabled: false      # set true to give agents web_search + read_url (needs TAVILY_API_KEY)
  log_phase: "phase_2a"          # subdirectory under logs/ for this phase's session logs

experiment:
  run_root: "data/runs"          # gitignored manifest and event bundle per run
  task_definition_id: "interactive-session-v1"
  condition_id: "phase2a-structured-memory"
  task_semantic: "produce_new"   # prior references are required for continuation semantics
  prior_references: []
  memory_policy_name: "phase2a-structured"
  memory_policy_version: "1.0"
  pricing_verification_date: "2026-09-03"
  prompt_template_version: "1.0"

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
2026-09-03. See `PRICING.md` for sources, known estimate limitations, and the repeatable refresh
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
- `condition_id` names the experimental condition.
- `task_semantic` states whether the request produces new work or depends on a prior reference.
- `prior_references` lists the required prior artifacts for continuation, revision, reuse, or
  verification semantics.
- `memory_policy_name` and `memory_policy_version` identify the current memory implementation.

`main.py` generates a fresh `run_id`, `task_instance_id`, and `trial_id` for every invocation. The
exact entered goal becomes the task prompt. The current interactive entry point does not accept a
preassigned task-instance or matched-trial ID. Phase 3 must add that capability before controlled
cross-policy experiments begin.

### Inspecting a bundle

A bundle contains:

```text
data/runs/<run-id>/
├── manifest.json     # Intended condition plus current or final lifecycle
├── events.jsonl      # Flushed, append-only observable event stream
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
artifact hashes. Relative artifact references are resolved from the bundle directory. Remote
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

### Privacy and versioning

Run bundles are local, gitignored research artifacts. They may contain exact prompts, messages,
model-authored rationales, tool arguments and results, prior memory selections, and exception text.
They must be reviewed before external sharing even when the inspector reports `valid`.

The inspector rejects obvious credential-oriented field names without printing their values. It is
not a general secret scanner and cannot prove that arbitrary prompt or model text contains no
credential or private data. Keep credentials in the gitignored `.env` file and never place them in
task prompts, tool arguments, memory, or evaluator notes.

Experiment records currently use schema version `1.0.0`. Monitor outputs retain their separate
`0.1` schema and detector versions. Readers reject unsupported experiment versions clearly. Patch
versions may add compatible optional fields, minor versions may add compatible vocabulary, and
major versions indicate incompatible meanings or required fields. Automated migration is deferred.

This remains a sequential prototype. It has no experiment runner, task data schema, controlled
memory-policy interface, statistical evaluation layer, or parametric training pipeline yet. Those
are later roadmap phases, not implemented capabilities.

## Strategic assessment

A point-in-time, external state-of-play and positioning review of this project lives in the idea incubator at `~/Developer/incubator/assessments/barebones-ai-village.md`. It is a dated snapshot for direction and differentiation context, not a living project doc. Consult it when reconsidering scope or positioning, not for routine work.
