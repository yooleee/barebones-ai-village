# Barebones AI Village

A small Python research environment for studying how different language models work
together, and how external memory affects their work over time. Models share tasks,
exchange proposals, challenge decisions and carry information between sessions.
The project is inspired by AI Digest's AI Village.

The research asks when collaboration helps, what participants remember or misremember,
and whether experience changes how they approach later tasks. Useful observations include
mistakes, disagreement, repetition and incomplete work. Agreement alone is not success.

## Project status

The implemented environment uses sequential rounds, a shared conversation and configurable
personal/shared memory. It has provider adapters, cost controls, attributable run records,
offline inspection, readable transcripts and bounded study runners. Exploratory studies
have demonstrated proposal uptake, corrections and task continuity, alongside unreliable
completion claims and memory errors. They have not established that collaboration beats a
single model or that the current memory policy improves results.

The accepted next direction is independent participation and participant-operated memory:
models choosing when to communicate or wait, what to retain or retrieve, and how to revise
their own working principles. Those capabilities are proposed, not implemented. The
[roadmap](docs/ROADMAP.md) explains the next architectural questions and boundaries.

## How it works

`main.py` validates configuration, prepares recording and memory, then starts `ChatRoom`.
Participants take turns in configured order. Each provider adapter receives the task,
shared conversation and the memory selected for that participant. Responses become
attributed turns. Shutdown may generate personal summaries and shared decisions.

The current roster is configured as Haiku, Luna and Flash. Provider-specific model names,
native reasoning settings, personas and prices live in `config.yaml`. Changing a model
name alone does not guarantee compatible request parameters, tools or pricing. Model
selection for the coding assistant is independent of this runtime roster.

The system uses explicit API calls rather than an orchestration framework. Participant
classes are called agents in code, but collaboration is not organized as a lead model
delegating work to subordinate models. The current fixed turn order is itself a research
condition and one of the constraints the next architecture will reconsider.

| Location | Responsibility |
|---|---|
| `main.py` | Configuration, initial goal entry and session lifecycle |
| `village/` | Provider adapters, conversation, memory, display and costs |
| `experiment/` | Task/artifact contracts, recording, inspection, evaluation and study execution |
| `monitor/` | Offline structural observations, separate from runtime control |
| `scripts/` | Inspection, transcript export and reviewed study operators |
| `tasks/` | Versioned formal-task fixtures and split metadata |
| `tests/` | Offline behavior and evidence-contract checks |
| `docs/` | Technical references, research findings and historical evidence |

## Setup

Use Python 3.12 and install the pinned dependencies in an isolated environment. Commands
below run from the repository root.

On macOS, Linux or WSL:

```bash
python3.12 -m venv .aivillage-venv
source .aivillage-venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell:

```powershell
py -3.12 -m venv .aivillage-venv
.\.aivillage-venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Populate `.env` with keys for enabled providers. Search additionally requires
`TAVILY_API_KEY` when enabled. Keep credentials out of configuration, logs and Git.
Review `config.yaml` before starting a session: normal runs make paid provider calls.

Verify the installation without provider calls:

```bash
python -m pytest -q
```

Provider calls are mocked in the tests. Passing them establishes tested runtime behavior,
not live model quality or current account access.

## Run a session

```bash
python main.py
```

Enter a complete goal, including multiple paragraphs, then `/submit` on its own line.
Inspect the preview and type `yes` to start. `/cancel`, declined confirmation, EOF or
Ctrl+C during entry exits without starting providers. Blank lines do not submit the goal.
The two slash commands are reserved whole lines during initial entry.

With `user_input_enabled: false`, the session proceeds without between-round user input.
Interactive mode accepts a single-line message between rounds, Enter to pass, or
`goal: <new goal>` to update the goal. A study must record such interventions rather
than assume they are equivalent to an observation-only condition.

Ordinary sessions can finish through completion votes, round limits or budget exhaustion.
Consensus considers participants still active under budget rules. It does not necessarily
mean every original participant voted, and it does not independently evaluate the answer.
Interrupting a provider call can leave incomplete evidence and uncertain usage.

## Configure memory and costs

Select `phase2a-structured` or `no-persistence` through the experiment configuration.
Structured memory maintains participant-owned reflections and shared decisions, with
recent records automatically supplied to later sessions. No-persistence preserves the
current conversation but skips persistent-memory retrieval and maintenance. Neither
currently gives participants full control over retention, retrieval or forgetting.

Ordinary memory lives under `data/memory/` unless a programmatic caller selects an explicit
root. Changing roster identities or reusing a root changes prior exposure. Existing
memory is not a fresh experimental baseline. Controlled studies use isolated roots and
record initial state and access permissions. Do not delete memory to obtain a clean run
without deliberately preserving and authorizing that reset.

`cost_controls` sets round limits, the participant conversation cap and protected memory
allowances. Summary and extraction reserves are per participant. Consensus-merge reserve
is shared. Their units are reported input plus output tokens. Conversation exhaustion can
leave funded maintenance eligible, while a provider failure can block it.

Limits are generally checked before a call, so a call can cross a token or cost threshold.
Failed requests may lack usage. Formal plans have their own purpose budgets and do not
also enforce the legacy participant cap. Do not treat token allowances or reported cost
as a hard billing ceiling. Prompted rationale text and provider-native reasoning are
separate settings, and neither is a verified account of hidden reasoning.

The [pricing reference](docs/reference/PRICING.md) records dated rate sources and estimate
limitations. Recheck rates before billed studies. Historical rates are not refreshed by
updating this README.

## Inspect results

Sessions produce JSONL conversation logs under `logs/`, a canonical bundle under
`data/runs/<run-id>/`, and normally a standalone HTML companion under `logs/readable/`.
Explicit study roots relocate these outputs. Completed research data is preserved locally under `archive/2026-09-25/`, retaining
its original `data/` and `logs/` layout and a checksum manifest. The [sanitized regression fixtures](docs/RESEARCH_EVIDENCE.md#sanitized-historical-regression-fixtures) preserve turn structure and original usage counts. Raw sessions and memory snapshots remain private. The archive and ordinary runtime data are ignored
by Git, so a fresh clone does not contain every experiment cited by reports.

```bash
python scripts/inspect_run_bundle.py data/runs/<run-id> --json
python scripts/export_readable_transcript.py data/runs/<run-id>
python -m monitor.run_offline
```

Replace `<run-id>` with an existing identifier. Inspection is read-only and reports
valid, incomplete or invalid evidence. It does not grade task quality. HTML companions
show messages, rationales, supplied/saved memory and usage. Export cannot repair invalid
records. An export warning does not replace the underlying session result.

The offline monitor flags structural patterns such as token collapse, dropout and
possible unsupported action claims. It does not diagnose intent or determine whether
collaboration improved an answer. Preserve canonical records and keep derived analysis
separate from them.

## Bounded Phase 5C study runner

The historical study operator supports `prepare`, `execute` and `review`:

```bash
python scripts/run_phase5c_study.py --help
python scripts/run_phase5c_study.py prepare --help
```

Preparation is provider-free. Execution consumes an exact approved plan hash and runs
one declared block with isolated memory. Human review is required before the next block.
Source drift, provider failures, invalid records and missing maintenance stop progression.
A STOP file prevents the next stage after the current session finishes. Ctrl+C interrupts
more immediately but cannot guarantee cancellation of an already-sent provider request.
Consumed plans are not resumable permissions to rerun work.

Optional formal artifact tasks use a separate pilot operator:

```bash
python scripts/run_phase3_pilot.py --help
```

That path binds exact task inputs, artifact lineage and candidate approvals. It is useful
for tasks requiring those contracts, not the universal definition of model collaboration.
Use each command's help and a freshly reviewed plan before paid execution.

## Development and further reading

Run focused tests for the changed behavior, then the full offline suite when shared
runtime or evidence contracts change. Keep inspector, monitor, evaluator and runtime
responsibilities separate. Maintain historical compatibility explicitly rather than
rewriting old records to match a new schema or interpretation.

The [documentation index](docs/README.md) routes to current technical references and
short research accounts. The roadmap owns project direction. `AGENTS.md` contains coding
workflow instructions, not rules to impose on experimental participants.
