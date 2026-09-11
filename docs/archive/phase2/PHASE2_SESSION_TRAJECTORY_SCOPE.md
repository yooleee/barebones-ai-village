# Phase 2 Scope: Session and Trajectory Schema

**Status:** Phase 2 complete on 2026-09-04. Units 1 through 6 passed the phase gate.

**Roadmap phase:** Phase 2, Reproducible Experiments

**Primary evidence:**

- [ROADMAP.md](../../ROADMAP.md)
- [POEM_MEMORY_SEQUENCE_REPORT.md](../phase1/POEM_MEMORY_SEQUENCE_REPORT.md)
- [PHASE2_LIVE_REPLICATION_REPORT.md](PHASE2_LIVE_REPLICATION_REPORT.md)
- [AIVillage_Monitoring_Schema.md](../monitoring/AIVillage_Monitoring_Schema.md)
- the 27 existing JSONL session logs

## 1. Outcome

Build the smallest recording substrate that can reconstruct observable run behavior and support
later comparisons between memory policies. A completed Phase 2 run must identify the exact task
instance, models, configuration, memory inputs, billable operations, outputs, lifecycle result,
and artifact outcome without treating model agreement as proof of success.

The phase produces a versioned run bundle that future task protocols, memory policies, graders,
and training-data curation can consume. It does not implement those later systems.

## 2. Why Phase 2 is necessary

The existing JSONL logs record successful conversation turns. They do not record:

- a stable run or task-instance identity
- whether repeated instructions request a new artifact or permit reuse
- failed provider attempts and retry numbers
- individual provider calls inside a tool-use turn
- the exact memory items selected for model context
- memory writes or state transitions
- requested, skipped, failed, and completed shutdown stages
- a final artifact reference
- evaluated task success separate from runtime termination

The cumulative-memory validation demonstrated the consequence. All nine sessions terminated by
consensus, but only the three empty-memory sessions produced poems. Six sessions reused a belief
that the task was complete. The current records can show what agents said, but they cannot encode
whether reuse was permitted or whether the requested artifact was actually delivered.

The validation harness added useful manifests, memory snapshots, and full-lifecycle usage. Those
artifacts prove the value of a run-level record, but they remain experiment-specific and do not
capture individual model or memory operations.

## 3. Verified current boundaries

### 3.1 Runtime ownership

- `main.py` constructs configuration, providers, memory, cost accounting, and `ChatRoom`.
- `village/chat_room.py` owns run lifecycle, round-robin turns, retries, consensus, shutdown, and
  the current JSONL writer.
- `village/agent.py` owns provider request translation, optional tool follow-up calls, response
  normalization, and provider usage extraction.
- `village/memory.py` owns current personal and shared JSON persistence.
- `village/cost_controller.py` owns cumulative token and estimated-cost accounting.

Instrumentation must observe these boundaries without transferring their responsibilities to the
recorder.

### 3.2 Monitoring ownership

`monitor/records.py` contains detector output and a minimal derived `SessionMeta` at schema version
0.1. It is not the authoritative runtime record. Making the monitor own the experiment schema
would invert the dependency between the system being measured and the measurement layer.

The new records therefore belong in a separate top-level `experiment/` package. The monitor may
read them through an adapter, but it does not define or mutate them.

### 3.3 Historical evidence

There are 27 existing session logs:

- 14 Phase 1 logs
- one Phase 2a log
- three independent poem-replication logs
- nine cumulative-memory validation logs

Historical logs are immutable. Compatibility means reading them into an explicitly incomplete
legacy view. It does not mean inventing fields or rewriting old files into the new format.

## 4. Terminology and identity

The schema uses the following identifiers. They are separate because each answers a different
experimental question.

| Identifier | Meaning | Example relationship |
|---|---|---|
| `experiment_id` | Optional study or collection | Groups a pilot comparison |
| `task_definition_id` | Stable task template or family | The raven-poem task definition |
| `task_instance_id` | One concrete request to perform a task | A new requested poem |
| `condition_id` | Experimental arm | No memory or structured memory |
| `trial_id` | Matched repetition across conditions | Replicate A under every policy |
| `run_id` | One execution of one task instance under one condition | One ChatRoom invocation |
| `event_index` | Monotonic position inside a run | 1, 2, 3, and onward |

`run_id` is the primary join key for a new bundle. A current ChatRoom session equals one run. A
long-horizon sequence is represented by multiple runs linked through `experiment_id`, `trial_id`,
task metadata, and memory provenance.

Legacy filename-based `session_id` values are retained as `source_session_id`. A legacy adapter may
derive a namespaced run ID from them, but it must retain the original identifier and mark the
derivation.

Identifiers are opaque strings. New unique IDs should use UUIDs rather than timestamp-only names,
which can collide when runs begin within the same second. Human-readable labels are separate
optional fields.

## 5. Task-instance contract

Every run records both an exact task prompt and one task semantic:

- `produce_new`: create a new artifact even if a similar task was completed before
- `continue`: advance an identified prior artifact or state
- `revise`: modify an identified prior artifact according to new requirements
- `reuse_if_valid`: a prior artifact may satisfy the request if it can be retrieved and validated
- `verify`: assess a prior artifact or claim without creating a replacement

The semantic is an input contract, not an inference made after seeing model behavior. References
required by `continue`, `revise`, `reuse_if_valid`, or `verify` must be explicit. A run that lacks a
required prior reference is invalid before any paid model call.

Phase 2 records this contract and validates its structural requirements. Phase 3 will decide which
semantics appear in benchmarks and how their success is graded.

## 6. Storage layout

Each new run uses one self-contained bundle:

```text
<run_root>/<run_id>/
├── manifest.json
├── events.jsonl
└── outcome.json
```

`outcome.json` is optional until an evaluator records an outcome. Its absence means not evaluated,
which is distinct from an indeterminate evaluation.

The output root is configurable. Ordinary development runs remain ignored by Git. Selected
validation evidence may be preserved through narrow `.gitignore` exceptions, following the current
project pattern.

### 6.1 `manifest.json`

The manifest identifies what the run was intended to execute and the environment in which it ran.
It is written before the first paid call and finalized through atomic file replacement.

Required sections:

1. **Schema identity**
   - schema name and version
   - run ID
   - creation timestamp in timezone-aware UTC
2. **Experimental identity**
   - optional experiment ID
   - task-definition ID
   - task-instance ID
   - condition ID
   - trial ID
3. **Task contract**
   - exact task prompt
   - task semantic
   - referenced prior artifacts or states
4. **Execution configuration**
   - run mode
   - ordered active agent roster
   - provider and exact model ID
   - exact persona text or a content-addressed reference
   - prompt-template version and content hash
   - known generation settings
   - explicit `provider_default` markers for settings the application does not control
   - tool configuration
   - context, token, round, and monetary controls
5. **Memory condition**
   - policy name and version
   - policy parameters
   - requested memory sources
6. **Pricing snapshot**
   - per-model input and output rates used by the application
   - pricing verification date or version
   - estimate limitations
7. **Code state**
   - Git commit when available
   - dirty-worktree boolean
   - optional source-state hash
8. **Lifecycle summary**
   - start and finish timestamps
   - completed rounds
   - final goal
   - termination reason
   - error summary
   - requested and completed shutdown stages

A manifest left in `running` state after an unclean process exit is valid evidence of an incomplete
run. Recovery must not silently relabel it as completed.

### 6.2 `events.jsonl`

The event stream is append-only and flushed after every record. It is the canonical chronological
record for partial-run recovery. Every line contains:

- schema version
- run ID
- event index
- timezone-aware UTC timestamp
- event type
- actor or agent ID when applicable
- operation ID when applicable
- a typed payload

Initial event types:

1. `run_started`
2. `model_operation_started`
3. `model_operation_finished`
4. `model_operation_failed`
5. `tool_operation_started`
6. `tool_operation_finished`
7. `tool_operation_failed`
8. `turn_committed`
9. `memory_operation`
10. `shutdown_stage`
11. `run_finished`

This vocabulary covers current observable behavior. New event types can be added by a schema
version change. Unknown future event types must produce a clear compatibility error rather than
being silently dropped.

### 6.3 `outcome.json`

The outcome record is separate because termination is produced by the runtime while success is
assigned by an evaluator. Phase 2 supports recording an externally supplied or deterministic
outcome. It does not build a model judge.

Required fields when the file exists:

- run ID and task-instance ID
- outcome schema version
- evaluator identity, type, and version
- evaluation timestamp
- status: `success`, `partial_success`, `failure`, or `indeterminate`
- one or more artifact references when applicable
- artifact disposition
- metric values
- failure categories
- evidence references to events or artifacts
- optional evaluator notes

Artifact disposition uses:

- `produced`
- `revised`
- `reused`
- `referenced`
- `missing`
- `not_applicable`

An artifact reference contains a local path or URI, media type, SHA-256 content hash, and producing
event references. Phase 2 does not create a general artifact store.

## 7. Observable event payloads

### 7.1 Model operations

One model operation represents one provider API call, not one visible agent turn. A tool-use turn
with a follow-up provider request therefore contains two model operations.

Each finished operation records:

- purpose: conversation, personal summary, decision extraction, consensus merge, or tool follow-up
- retry attempt
- provider and exact model ID
- canonical application-level input messages
- system-prompt hash and either its exact local text or a content-addressed reference
- exact memory-item references included in context
- enabled tool declarations by name and version
- normalized output
- raw text when available and permitted by the response contract
- response-format classification
- input and output tokens
- pricing-snapshot reference
- estimated cost
- provider finish metadata that is already available through the adapter

A failed operation records its exception category and safe message. It records usage only when the
provider returned authoritative usage. No usage is invented for failed calls.

Provider SDK objects, credentials, headers, and full exception representations are not serialized.
The schema targets semantic reconstruction of application behavior, not byte-identical replay of a
provider request.

### 7.2 Turns

`turn_committed` means a normalized message entered shared history. It references the successful
model operation that produced it and records:

- round and configured turn position
- agent and role identity
- message content
- optional model-authored rationale as a distinct field
- completion-vote result
- response-format provenance

Rationale is observable prompted text. It is not labeled as hidden reasoning or treated as an
explanation of why the model actually behaved as it did.

### 7.3 Tools

Tool events record the requested tool name, validated arguments, execution status, safe result
reference or bounded result text, latency, and the model operations that requested and consumed the
result.

Tool results may contain sensitive or copyrighted content. The recorder needs a size limit and a
configurable policy for full local content versus a content hash and bounded excerpt. Phase 2 will
implement the smallest local policy needed by the current Tavily and Jina tools.

### 7.4 Memory operations

Phase 2 observes the existing memory module. It does not introduce the Phase 4 policy interface.
The ChatRoom lifecycle records memory operations around current loads, personal writes, shared
writes, and consolidation calls.

Each event records:

- operation type and purpose
- memory condition and current policy label
- state hash before the operation
- exact records selected, using file path, JSON pointer, source run or legacy session, and item hash
- records written or updated
- state hash after the operation
- related model-operation IDs when an LLM generated or consolidated memory
- operation latency
- direct model cost through the related operation rather than a duplicated cost value

Canonical JSON with sorted keys is used before SHA-256 hashing. Hashes identify content and detect
change. They are not a replacement for locally stored values required for semantic reconstruction.

### 7.5 Shutdown stages

The following stages are independently observable:

- personal summary per agent
- decision extraction per eligible agent
- consensus merge
- personal memory write
- shared memory write

Every requested stage ends as `completed`, `skipped`, or `failed`. Skipped and failed stages require
a reason such as budget exhaustion, provider failure, no eligible agents, no decisions, or recorder
failure. This prevents partial shutdown from looking like complete memory maintenance.

## 8. Recorder architecture

The future `experiment/` package will contain:

```text
experiment/
├── __init__.py
├── schema.py
├── recorder.py
└── legacy.py
```

- `schema.py` owns enums, dataclasses, validation, and JSON serialization.
- `recorder.py` owns run-bundle paths, atomic JSON writes, append-only event writes, event indices,
  hashing helpers, and recorder errors.
- `legacy.py` maps historical logs into a read-only compatibility view.

The standard library is sufficient. Dataclasses and explicit validators match the existing project
style and avoid adding Pydantic or a JSON Schema runtime dependency. A machine-readable JSON Schema
file can be added later if another consumer needs it.

### 8.1 Dependency flow

`main.py` creates the manifest and recorder before provider construction. The same recorder is
passed explicitly to the agents and ChatRoom. It is not a mutable global.

- Provider adapters emit individual model and tool operation events.
- ChatRoom emits lifecycle, retry, committed-turn, completion, and shutdown events.
- ChatRoom observes current memory calls and records their before and after references.
- CostController remains the accounting authority. Recorded operation totals must reconcile with
  its final report.
- The monitor reads run bundles but never writes to them.

This is dependency injection with an observer. The recorder observes work and persists facts. It
does not choose prompts, memory, tools, retry behavior, or termination.

### 8.2 Failure policy

Experiment records are part of the validity boundary. The recorder therefore fails closed:

- Failure to create the manifest or event stream prevents the first paid call.
- Failure to record a completed call stops further paid calls after preserving the original error
  as far as the filesystem permits.
- An already completed provider call cannot be undone. Its cost remains reportable even if the
  subsequent recorder write fails.
- Recorder failure is distinct from provider failure and task failure.

A no-op recorder is allowed only in tests that explicitly do not exercise experiment recording.
Normal CLI runs use the real recorder once Phase 2 integration is complete.

## 9. Privacy and data handling

Run bundles are local research artifacts. They can contain prompts, messages, model-authored
rationales, and tool results, so they are potentially sensitive even when they contain no API key.

Permanent rules:

- Never serialize environment variables, API keys, authorization headers, webhook URLs, or SDK
  client configuration.
- Convert exceptions into bounded safe categories and messages.
- Do not serialize arbitrary provider SDK objects.
- Keep raw and normalized model text distinct.
- Record whether redaction or truncation occurred.
- Keep output roots configurable and ignored by default.
- Require separate review before sharing a run bundle externally.

Phase 2 records local content needed for semantic reconstruction. It does not add encryption,
remote storage, or automatic uploads.

## 10. Versioning and validation

The new experiment schema starts at version `1.0.0`. It is separate from the monitor's current
schema version `0.1` and detector version `0.1`.

- Patch versions clarify or add backward-compatible optional fields.
- Minor versions add backward-compatible event types or fields.
- Major versions change required fields, meanings, or compatibility behavior.

Readers validate required fields, enum values, nonnegative token counts, finite nonnegative costs,
monotonic event indices, matching run IDs, and valid references. Distinct states such as absent,
unknown, skipped, failed, empty, and not evaluated remain distinct.

Serialization round trips must preserve values exactly enough for equality. JSON numbers remain
appropriate for estimated costs because they are not provider invoices. The pricing snapshot and
raw token counts remain available for recomputation.

## 11. Legacy compatibility

`experiment/legacy.py` reads the existing session JSONL through `monitor.loader` or a shared narrow
turn parser. It returns a compatibility view without editing the source file.

The adapter can derive:

- source session ID and namespaced run ID
- timestamps present in logged turns
- participating agents and model IDs
- rounds and committed turns
- normalized and raw response fields where available
- conversation token totals

The adapter must mark these values unknown when absent:

- task-definition and task-instance identity
- task semantic
- exact system prompts and memory inputs
- failed attempts
- individual calls inside aggregated tool turns
- shutdown operations and costs in historical logs
- termination reason unless separately evidenced
- artifact disposition
- evaluated outcome

Historical `completion_status: completed` defaults in monitor metadata are not promoted into the new
outcome schema. Absence of contrary evidence is not proof of completion.

All 27 logs must load through the compatibility path. Their current bytes and paths must remain
unchanged.

## 12. Implementation units

Each unit receives its own checkpoint and approval. Later units do not begin merely because an
earlier unit passed.

### Unit 1: Schema vocabulary and records

**Status:** Complete on 2026-09-03. The focused schema suite passed 22 tests, and the full
project suite passed 188 tests in the pinned virtual environment.

**Files expected:**

- `experiment/__init__.py`
- `experiment/schema.py`
- `tests/test_experiment_schema.py`
- [PHASE2_SESSION_TRAJECTORY_SCOPE.md](PHASE2_SESSION_TRAJECTORY_SCOPE.md)

Implement enums, record dataclasses, explicit validation, and JSON round trips. Include fixtures for
a normal run, consensus without an artifact, and an unevaluated run.

**Acceptance checks:**

- Task definition and task instance cannot be collapsed into one identifier.
- Task semantic and artifact disposition use validated vocabularies.
- Runtime termination and evaluated outcome are separate records.
- Invalid identifiers, timestamps, counts, costs, and enum values fail clearly.
- Records round-trip through JSON without losing nested types.

### Unit 2: Run-bundle recorder

**Status:** Complete on 2026-09-03. The focused recorder suite passed 12 tests, the combined
experiment suite passed 34 tests, and the full project suite passed 200 tests in the pinned
virtual environment.

**Files expected:**

- `experiment/recorder.py`
- `tests/test_experiment_recorder.py`

Implement directory creation, manifest lifecycle, append-only events, atomic JSON replacement,
event indexing, content hashing, and recorder errors.

**Acceptance checks:**

- A run bundle is created before any operation can be recorded.
- Event indices are monotonic and survive flushes.
- Reusing a run ID or overwriting an existing bundle fails.
- A hard-stop fixture leaves an honestly incomplete manifest and readable events.
- Recorder write failures surface as distinct errors.

### Unit 3: Model, tool, and turn instrumentation

**Status:** Complete on 2026-09-03. The focused instrumentation and persistence suite passed
164 tests, and the full project suite passed 213 tests in the pinned virtual environment.

**Files expected:**

- `main.py`
- `village/agent.py`
- `village/chat_room.py`
- `village/config.py`
- `config.yaml`
- focused agent, chat-room, configuration, and main tests

Create the recorder before provider initialization, pass it explicitly, and record provider
attempts, tool operations, committed turns, lifecycle state, and operation usage. Preserve current
provider behavior and response normalization.

**Acceptance checks:**

- Retries create distinct failed and successful model operations.
- A two-call tool turn records two provider calls and one committed turn.
- Conversation and shutdown purposes are distinguishable.
- Failed calls do not receive invented usage.
- Recorded operation totals reconcile with CostController.
- Recorder failure prevents later provider calls.

### Unit 4: Memory and shutdown provenance

**Status:** Complete on 2026-09-03. The focused memory, instrumentation, and persistence suite
passed 151 tests, and the full project suite passed 220 tests in the pinned virtual environment.

**Files expected:**

- `village/chat_room.py`
- `village/memory.py`
- `experiment/recorder.py`
- focused memory and chat-room tests

Record current memory loads and writes, item-level references, before and after hashes, related
model operations, and every shutdown-stage result. Do not create the Phase 4 memory-policy API.

**Acceptance checks:**

- A reviewer can identify the exact personal and shared entries rendered for each agent.
- A personal or shared write records changed state and item hashes.
- Missing shared output after budget exhaustion is represented as skipped, not empty success.
- Memory-generation costs point to model operations and are not double-counted.
- Existing memory file format and migration behavior remain compatible.

### Unit 5: Outcome and legacy adapters

**Status:** Complete on 2026-09-03. The focused outcome, compatibility, and detector suite passed
31 tests, and the full project suite passed 234 tests in the pinned virtual environment.

**Files expected:**

- `experiment/legacy.py`
- `monitor/loader.py`
- `monitor/run_offline.py`
- `tests/test_experiment_legacy.py`
- focused monitor tests

Support externally supplied outcome records and read-only compatibility views for historical logs.
Allow the monitor to consume committed turns from new bundles without abandoning its current legacy
input path.

**Acceptance checks:**

- Consensus plus a missing required artifact can be recorded as failure or indeterminate.
- Artifact reuse is valid only when task semantics permit it and a verifiable reference exists.
- All 27 historical logs load with unsupported facts marked unknown.
- Existing detector results remain stable on historical logs.
- No historical file is rewritten.

### Unit 6: Operational documentation and phase gate

**Status:** Complete on 2026-09-04. The focused phase gate passed 18 tests, the full project suite
passed 243 tests, Python compilation succeeded, and `git diff --check` passed. The offline monitor
also reproduced 21 detections across all 27 unchanged historical logs.

**Files expected:**

- `experiment/inspection.py`
- `scripts/inspect_run_bundle.py`
- `tests/test_experiment_inspection.py`
- focused lifecycle tests
- [README.md](../../../README.md)
- [ROADMAP.md](../../ROADMAP.md)
- [PHASE2_SESSION_TRAJECTORY_SCOPE.md](PHASE2_SESSION_TRAJECTORY_SCOPE.md)
- narrow configuration documentation as needed

Document bundle inspection, privacy, schema versioning, incomplete-run recovery, and how to supply
task-instance metadata. Run the complete phase gate.

**Acceptance checks:**

- A mocked normal run produces a complete valid bundle.
- Capped, interrupted, provider-failed, and recorder-failed fixtures remain distinguishable.
- A bundle can show consensus termination with no artifact and no successful outcome.
- JSONL events survive a simulated mid-run interruption.
- Full regression suite passes.
- `git diff --check` passes.
- A paid live smoke test is proposed separately and runs only after explicit approval.

## 13. Phase acceptance gate

**Status:** Passed on 2026-09-04 using mocked provider execution and local immutable evidence. No
paid provider call was included in the gate.

Phase 2 is complete only when:

1. A run is identifiable as a unique task instance under one experimental condition.
2. Task semantics state whether prior work may satisfy the request.
3. Every attempted provider call is represented, including retries and tool follow-ups.
4. Per-operation usage reconciles with final application accounting.
5. A reviewer can identify exactly which memory records entered each model context.
6. Memory state transitions and incomplete shutdown stages are visible.
7. Runtime termination remains separate from artifact disposition and evaluated outcome.
8. All 27 historical logs remain readable without invented facts or rewritten evidence.
9. Recorder failure cannot silently allow an unrecorded sequence of paid calls.
10. Documentation and tests explain how to inspect and validate a run bundle.

## 14. Non-goals

- Implementing no-memory, transcript-window, free-form, or structured policy switching
- Changing the current memory storage schema beyond observation metadata
- Building the Phase 3 task fixture and grader protocol
- Building a model judge
- Adding a database, dashboard, data warehouse, or remote telemetry service
- Building a general artifact store
- Guaranteeing deterministic model replay
- Capturing hidden chain-of-thought
- Encrypting or uploading run bundles
- Rewriting historical logs
- Curating fine-tuning data

## 15. Risks and controls

### Instrumentation changes behavior

Passing a recorder through provider and orchestration boundaries can accidentally alter request
construction or retry flow. Each integration unit must compare provider call arguments and
ChatRoom behavior against existing tests.

### Records grow quickly

Repeated full prompts can create quadratic storage growth. Phase 2 should store canonical local
content once where practical and use content-addressed references. It must still retain enough
information for semantic reconstruction.

### Schema overreach

The old monitoring design proposed fields for hypothetical future run modes and adversarial roles.
Phase 2 records only current behavior plus the identifiers and seams required by the approved
memory roadmap. Unsupported future concepts remain absent, not prefilled.

### False reproducibility

A Git commit alone does not identify a dirty worktree, and provider defaults can change. The
manifest records both limitations. Formal Phase 3 comparisons should require a clean revision and
explicit generation settings where providers support them.

### Outcome leakage

Graders and outcomes must not silently influence memory-policy execution. Outcome recording occurs
after the run unless a later protocol explicitly declares feedback as an input shared by every
condition.

## 16. Deferred general inspection framework

Unit 6 uses one explicit read-only inspector because the project currently has one experiment
schema, one bundle layout, and a small set of cross-record invariants. A general framework would be
justified later if inspection must support multiple independently evolving producers, schemas,
artifact systems, or research protocols.

That future framework would likely contain:

- A versioned rule registry keyed by schema name, schema version, record type, and protocol.
- Validation profiles such as collection-time, strict comparison, privacy review, publication, and
  legacy compatibility.
- Extension points for memory policies, task protocols, evaluators, and local or remote artifact
  backends.
- Batch discovery, parallel inspection, study-level joins, and aggregate integrity reports.
- Machine-readable output formats for CI and data pipelines, with stable rule identifiers and
  documented severity levels.
- Explicit migration and repair workflows that always create derived copies and retain source
  hashes, transformation versions, and provenance.
- Configurable privacy rules and dedicated secret-scanning integrations rather than claims based
  only on field-name checks.

Adoption should be triggered by concrete pressure, such as supporting a second active major schema,
inspecting hundreds of bundles per study, accepting third-party policy packages, resolving remote
artifacts, or enforcing different review profiles across a team. Until then, a plugin system would
increase indirection without improving the validity of current experiments.

Permanent boundaries still apply. Inspection remains read only. Repair and migration remain
separate operations. Policy-specific rules cannot redefine core identity, accounting, or evidence
integrity. A framework must report which rule versions ran and must not silently reinterpret old
records.

## 17. Implementation entry point

Phase 2 is complete. Its six units established schema vocabulary, run-bundle persistence, runtime
instrumentation, memory and shutdown provenance, immutable outcome records, legacy compatibility,
and read-only integrity inspection.

The approved post-gate live replication completed on 2026-09-04 after repairing one empty Gemini
response path. All 15 restarted sessions produced valid inspected bundles, all 309 started model
operations reached a terminal event, and normal project memory was unchanged. The complete study
cost an estimated $0.421557. Thirteen sessions reached consensus and two exhausted their round
budget. [PHASE2_LIVE_REPLICATION_REPORT.md](PHASE2_LIVE_REPLICATION_REPORT.md) contains the comparison with the Phase 1 test protocol
and the evidence behind the following Phase 3 requirements:

- propagate the recorded task semantic into the runtime prompt
- capture and identify the delivered artifact before evaluating success
- define a completion protocol that remains live when agents disagree only about marker syntax
- account for shutdown budget separately enough to preserve required evidence

These findings do not reopen the Phase 2 recording architecture. They define behavioral and
evaluation requirements for Phase 3. Scope Phase 3 before implementing them or beginning the
memory-policy interface.
