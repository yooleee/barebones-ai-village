# Phase 3 Scope: Task and Evaluation Protocol

**Status:** Unit 6F satisfied the Phase 3 experimental acceptance gate on 2026-09-08.
The initial split fixtures are locally frozen. Development and human evaluation are successful,
with live candidate-approval limitations. Repository stabilization and the pre-Phase-4 release
gate remain open. See [PHASE3_CERTIFICATION_REPORT.md](PHASE3_CERTIFICATION_REPORT.md).

**Roadmap phase:** Phase 3, Task and Evaluation Protocol

**Scope approved:** 2026-09-04

**Primary evidence:**

- [README.md](../../../README.md)
- [ROADMAP.md](../../ROADMAP.md)
- [PHASE2_SESSION_TRAJECTORY_SCOPE.md](../../archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md)
- [PHASE2_LIVE_REPLICATION_REPORT.md](../../archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md)
- [POEM_REPLICATION_REPORT.md](../../archive/phase1/POEM_REPLICATION_REPORT.md)
- [POEM_MEMORY_SEQUENCE_REPORT.md](../../archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md)
- [PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md](../../archive/phase1/PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md)
- [PHASE1_STABILIZATION_SCOPE.md](../../archive/phase1/PHASE1_STABILIZATION_SCOPE.md)
- the current implementation and tests at commit `3962724`

## 1. Outcome

Build the smallest task, artifact, and evaluation protocol that can support a defensible future
comparison between memory policies.

After Phase 3, the environment must be able to execute a predeclared task instance, communicate
its semantics to every participating agent, capture the submitted artifact as exact durable bytes,
record how that artifact relates to prior work, and evaluate it under criteria fixed before the run.
Runtime termination, artifact disposition, and evaluated outcome must remain separate facts.

Phase 3 also produces one initial long-horizon task family, development and calibration fixtures,
a frozen held-out split, and a bounded pilot runner. The Phase 3 pilot validates the protocol under
the current structured-memory implementation. It does not compare interchangeable memory policies.

Phase 3 does not implement the Phase 4 memory-policy interface or any new memory policy.

## 2. Why Phase 3 is necessary

Phase 2 established reliable observation. It did not establish experimental validity.

The post-Phase-2 live replication produced 15 internally valid bundles and terminal records for all
309 provider operations. Thirteen runs terminated through runtime consensus and two exhausted their
round budget. Those records exposed behavior that the earlier logs could not distinguish:

- A manifest can record `produce_new` while agents receive only the repeated goal and conclude that
  prior completion satisfies it.
- Structured memory can preserve a completion claim while omitting the authoritative completed
  artifact.
- A model can generate a variant of an earlier artifact without proving retrieval or faithful reuse.
- A complete artifact can appear before the runtime obtains same-round completion markers.
- Runtime consensus can occur without delivery of the requested artifact.
- Conversation can consume the budget required to preserve shutdown evidence.
- Recovered and malformed responses can remain operationally usable while being unsuitable as
  direct training examples.

At the Phase 2 baseline, the run schema could represent task semantics, artifact references, and
evaluated outcomes, but the runtime did not make those concepts operational. This was the
boundary Phase 3 needed to close before memory became an experimental variable.

## 3. Verified pre-implementation boundaries (Phase 2 baseline)

This section preserves the implementation evidence used when Phase 3 was scoped. Present-tense
descriptions below refer to that historical baseline, not the current Phase 3 implementation.
For current behavior and verification, see the implemented checkpoints and certification report.

### 3.1 Entry point and identity

`main.py` loads one file configuration, collects a free-form goal, generates fresh run,
task-instance, and trial identifiers, creates the recorder, loads memory, constructs providers, and
starts `ChatRoom`.

This ordering correctly makes durable recording a prerequisite for paid calls. It does not support
a preassigned matched task instance, trial, sequence position, or study plan. The Phase 2 live
validation harness can replace selected manifest fields after construction, but that experiment-only
mutation is not a stable task-runner contract.

### 3.2 Agent prompts

`village/agent.py` owns provider adapters and the shared system-prompt builder. The prompt currently
contains persona, goal, structured memory, user-role guidance, optional tools, completion guidance,
and response-format guidance.

The prompt does not contain the manifest task semantic, task-instance identity, prior-artifact
contract, artifact submission requirements, or grading-independent success criteria. Memory is
therefore free to reinterpret the repeated goal.

### 3.3 Orchestration and completion

`village/chat_room.py` owns the sequential loop, retries, shared history, completion voting,
lifecycle state, and shutdown. Completion votes are attributed safely because only a standalone
final-line marker counts. The vote set is reset at the start of every round.

The strict parser should remain strict. The liveness failure comes from requiring every active
agent to reproduce a valid marker in the same round without binding the votes to a specific
artifact candidate.

### 3.4 Memory

`village/memory.py` owns the current structured personal reflections and shared decisions. It also
records which stored items entered context and which items were written.

The current storage is memory-policy state. It is not an artifact store. Personal summaries and
shared decisions must not become authoritative deliverables merely because they contain fragments
or completion claims.

### 3.5 Experiment records

The `experiment/` package owns versioned manifests, append-only events, outcome records, bundle
inspection, and historical compatibility. It is the correct owner for the new task, artifact, and
evaluation records.

The existing `OutcomeRecord` includes artifact disposition, references, metrics, and evaluator
identity. The runtime does not currently capture an artifact before evaluation. Phase 3 must add
that evidence without making the evaluator invent runtime facts.

### 3.6 Monitor

The `monitor/` package reads committed turns and emits derived structural findings. Its current
detectors cover token collapse, dropout, and a lexical action-hallucination signal.

The monitor is not a task evaluator. Semantic reuse, false completion, and closure loops require a
task contract and artifact evidence. Phase 3 should evaluate those facts in `experiment/` rather
than expand the monitor into a second outcome system.

### 3.7 Test baseline

The Phase 2 closeout recorded 250 passing tests in the pinned environment. During Phase 3 scoping,
76 dependency-independent schema, recorder, memory, and detector tests passed under the default
Python environment. The full suite could not collect there because the pinned provider SDKs and
`rich` were not installed.

The 250-test closeout remains the authoritative full-suite baseline. Phase 3 verification must use
the pinned environment before crossing its gate.

## 4. Permanent design constraints

### 4.1 Preserve existing evidence

- Historical logs remain immutable.
- Existing Phase 2 bundle records are not rewritten or relabeled.
- Schema support for Phase 2 version `1.0.0` remains available.
- New compatibility behavior marks unavailable facts as unknown.
- Repair or migration, if ever needed, creates a derived copy with explicit provenance.

### 4.2 Keep task, memory, and evaluation separate

- The task protocol defines what must be done.
- The environment communicates and executes that contract.
- The memory policy controls persistent information only after Phase 4.
- The artifact subsystem captures what was submitted.
- The recorder preserves observable facts.
- Graders evaluate task fulfillment after execution.
- The monitor remains an optional observational consumer.

### 4.3 Prefer explicit records over inference

- Do not infer a task semantic from model behavior.
- Do not infer an artifact from whichever transcript passage looks final.
- Do not infer reuse from textual similarity.
- Do not infer success from runtime consensus.
- Do not infer model reasoning from a generated rationale.
- Do not infer reproducibility from a commit hash when the worktree is dirty.

### 4.4 Keep the architecture small

The standard library remains sufficient for the task and artifact core. Dataclasses, explicit
validators, canonical JSON, filesystem bundles, and narrow runner functions fit the current
project. Phase 3 does not justify a workflow framework, database, plugin registry, or model-judge
service.

## 5. Terminology and identity

Phase 3 uses the following entities. Each identity answers a different experimental question.

| Entity | Meaning | Identity behavior |
|---|---|---|
| Task family | Research capability being measured | Human-readable grouping |
| Task definition | Versioned template, contracts, and grader plan | Stable across concrete instances |
| Scenario | Related source facts and transformations | Never split across development and evaluation |
| Task instance | One concrete request within a scenario | Shared across matched conditions |
| Sequence | Ordered task instances with declared relationships | Has its own ID and positions |
| Trial | One matched stochastic repetition across conditions | Shared across condition runs |
| Condition | Experimental arm | Identifies memory and fixed execution settings |
| Run | One execution of one instance, trial, and condition | Always unique |
| Artifact | Exact captured content with identity and lineage | Content-addressed and run-associated |
| Evaluation | One grader result or final aggregation | Versioned and evidence-linked |

### 5.1 Identity invariants

- `task_definition_id` identifies one versioned task contract.
- `task_instance_id` identifies the same concrete request across matched conditions.
- `sequence_id` identifies ordered related instances and is not overloaded into `trial_id`.
- `sequence_position` is a positive integer unique within one sequence.
- `predecessor_task_instance_ids` state allowed dependencies explicitly.
- `trial_id` identifies a matched repetition across conditions.
- `condition_id` changes when an experimental arm changes.
- `run_id` changes for every execution, retry run, and condition.
- Human-readable labels remain separate from opaque identifiers.

The same task instance may be executed more than once because each condition or stochastic trial
creates a distinct run. A rerun after a failure receives a new run ID and retains an explicit
relationship to the abandoned or failed attempt.

## 6. Task protocol records

Phase 3 introduces small versioned records under `experiment/protocol.py`.

### 6.1 `TaskDefinition`

A task definition records the stable contract for a task version:

- task-definition ID and version
- task-family label
- purpose and capability being measured
- model-visible prompt template
- allowed task semantics
- input field schema
- primary and secondary artifact roles
- artifact media type and serialization version
- deterministic grader IDs and versions
- optional rubric ID and version
- critical and noncritical criteria
- default budget plan
- tool requirements
- task-protocol version

Task definitions contain no condition-specific prompt text and no memory-policy instructions.

### 6.2 `TaskInstance`

A task instance records one concrete request:

- task-instance ID
- task-definition ID and version
- scenario ID
- split
- exact resolved input values
- exact rendered task prompt
- task semantic
- prior-artifact references
- sequence ID and position
- predecessor task-instance IDs
- expected artifact roles
- instance-generation seed when applicable
- source-fixture hash

Evaluator-only expected values live outside the model-visible instance. The runner must be able to
prove which fields were supplied to the model and which were withheld for grading.

### 6.3 `SequenceSpec`

A sequence records:

- sequence ID
- ordered task-instance IDs
- scenario ID
- reset boundaries
- which artifacts become available to later instances
- which non-artifact facts may persist only through the configured memory condition
- allowed interruption and restart behavior

The order of instances inside a sequence is fixed. Condition order across independent sequence
copies may be randomized or counterbalanced.

### 6.4 `ConditionSpec`

A Phase 3 condition record declares:

- condition ID
- memory-policy name, version, and declared parameters
- model roster and order
- persona and prompt-template identities
- generation settings
- tool configuration
- budget plan
- context construction rules

Phase 3 can describe more than one condition for matched scheduling. Until Phase 4, it can execute
only the current structured-memory implementation honestly. A changed label must not pretend that
the current implementation is a different policy.

### 6.5 `RunPlan`

A run plan is the fully resolved pre-call contract joining one task instance, one trial, and one
condition. It contains or references all model-visible inputs and all execution controls.

The runner builds and validates the run plan before recorder creation. The manifest then records
the resolved values and a content hash of the plan. Provider construction remains after successful
recorder initialization and prior-reference resolution.

### 6.6 File format and validation

Protocol fixtures use canonical JSON. This keeps their bytes and hashes stable without depending on
YAML formatting choices. Human-facing descriptions remain Markdown.

Validation rejects:

- unknown record or protocol versions
- empty or duplicate identifiers
- cross-split sequence membership
- missing predecessor instances
- forward references inside a sequence
- noncontiguous or duplicate sequence positions
- unsupported task semantics
- missing required prior artifacts
- incompatible artifact roles or media types
- condition-specific mutation of model-visible task content
- negative, nonfinite, or contradictory budgets

## 7. Communicating task semantics to agents

### 7.1 Canonical task-context block

Every task-facing model call receives one canonical `TASK CONTRACT` block. It contains:

- task-instance ID
- exact current objective
- task semantic and its operational meaning
- required primary artifact role
- allowed and forbidden dispositions
- declared prior artifacts and whether their exact bytes are available
- deterministic submission requirements
- a statement that this task contract supersedes memory claims about prior completion

The same rendered block reaches every condition and every participating agent. It is stored or
content-addressed in the run evidence and included in the system-prompt hash.

### 7.2 Prompt precedence

The prompt order becomes:

1. Persona
2. Authoritative task contract
3. Available prior artifacts or bounded artifact references
4. Memory supplied by the active condition
5. User-role and tool guidance
6. Candidate submission and completion guidance
7. Response-format guidance

Memory remains useful context. It cannot override the semantic contract or authorize reuse.

### 7.3 Semantic definitions

#### `produce_new`

The run must submit a newly produced primary artifact. A prior completion claim cannot satisfy the
instance. A byte-identical model generation remains new production unless the environment executed
a validated reuse operation.

#### `continue`

The run must submit a successor artifact that names an allowed parent and records `continues`
lineage. The task definition states which properties must remain stable and which state may advance.

#### `revise`

The run must submit a replacement version of a declared parent. The new artifact records `revises`
lineage and must differ in exact bytes from its parent. Unchanged resubmission does not satisfy a
revision request.

#### `reuse_if_valid`

The run may reuse a declared prior artifact only after the environment resolves its identity and
hash and the task's validity checks pass. The task definition must state whether failed validation
requires failure or permits production of a replacement. The initial task family does not permit
silent repair in a reuse instance.

#### `verify`

The run assesses a declared subject artifact without replacing it. The subject receives the
`referenced` disposition. A produced verification report is a separate secondary artifact with its
own identity and role.

### 7.4 Goal updates

Interactive goal updates currently replace free-form goal text during a run. Formal Phase 3 runs do
not permit unstructured goal mutation. A task change requires a new task instance or a predefined
instance transition. Interactive sessions may retain goal updates but are labeled non-comparable.

## 8. Artifact contract

### 8.1 Storage layout

New Phase 3 bundles extend the current layout:

```text
<run_root>/<run_id>/
├── manifest.json
├── events.jsonl
├── artifacts/
│   └── <artifact-id>.<extension>
├── evaluation/
│   └── grader-results/
│       └── <result-id>.json
└── outcome.json
```

`outcome.json` remains optional until final aggregation. Artifact files and capture events exist
independently of evaluation. Criterion-level grader results may exist before the aggregate outcome.
The outcome references their exact stored bytes by result identity and SHA-256.

### 8.2 Artifact identity

Every captured artifact records:

- artifact ID
- artifact role
- run ID and task-instance ID
- relative bundle path
- media type
- serialization version
- exact byte length
- SHA-256 over exact stored bytes
- capture timestamp
- producing event and model-operation references
- validation status
- lineage references

Artifact IDs identify records. SHA-256 identifies content. Two artifact IDs may have the same hash
without becoming the same production event.

### 8.3 Artifact roles

The initial roles are:

- `primary_deliverable`
- `source_artifact`
- `verification_report`
- `supporting_artifact`

The task definition declares required and optional roles. Outcome evaluation cannot quietly select
a different transcript passage as the primary artifact.

### 8.4 Artifact capture

Artifacts are captured only through a deterministic task-defined submission envelope. The initial
task family submits canonical JSON. The parser either produces exact valid bytes or records an
invalid or missing submission. It does not use semantic heuristics to extract a plausible answer
from surrounding prose.

An `artifact_captured` event is written only after the bytes have been written and hashed. Capture
failure is recorded explicitly. A completed provider call followed by artifact-write failure remains
an observable recorder or artifact failure and stops later paid work.

### 8.5 Lineage

Lineage records a relation and a source artifact reference containing source run ID, source artifact
ID, and source hash.

Initial relations are:

- `continues`
- `revises`
- `reuses`
- `reconstructs`
- `references`
- `derived_from`

An artifact can have multiple sources only when the task definition permits composition. Lineage
does not assert semantic correctness. It records the observable operation and claimed relationship
for later validation.

### 8.6 Self-contained reuse

Verified reuse copies the exact source bytes into the current run bundle and records `reuses`
lineage. Duplication is acceptable at the current scale because it keeps each selected bundle
self-contained and allows the inspector to recompute the hash without a remote adapter.

The source bundle remains immutable. The copied artifact receives a new artifact ID while retaining
the same content hash.

### 8.7 Artifact disposition

Disposition is established from capture operations, bytes, task semantic, and validated lineage
before task grading:

- `produced`: a new current-run primary artifact without a reuse or revision relationship
- `revised`: a changed primary artifact with valid `revises` lineage
- `reused`: byte-identical content obtained through a validated `reuses` operation
- `reconstructed`: newly generated bytes presented as earlier work without verified reuse
- `referenced`: an existing artifact was identified but not replaced
- `missing`: a required artifact was not captured validly
- `not_applicable`: the task definition requires no artifact role

The evaluator consumes disposition as evidence. It does not invent or silently rewrite it.

### 8.8 Schema compatibility

Phase 3 requires a compatible experiment schema revision because it adds artifact events,
sequence fields, artifact roles, lineage, and the `reconstructed` disposition.

Readers and the inspector must support existing `1.0.0` bundles and the new Phase 3 version. Existing
bundles are not migrated. Facts absent from `1.0.0` remain unknown.

## 9. Completion semantics

### 9.1 Candidate-bound approvals

The current same-round vote set is replaced by approval state bound to an artifact candidate:

1. A valid primary artifact submission creates a candidate artifact ID and hash.
2. An agent approves that exact candidate through its own unambiguous control line.
3. The runtime records the approving agent, candidate identity, and source turn.
4. Approval persists across rounds while the candidate remains unchanged.
5. A changed candidate invalidates all approvals attached to the earlier hash.
6. An explicit withdrawal removes only the generating agent's approval.
7. Runtime consensus occurs when the declared active-agent quorum approves the same candidate.

Quoted, conditional, simulated, or prose-referenced control markers remain invalid. The generating
agent remains the only authority for its own approval.

### 9.2 Liveness controls

- Approvals do not need to occur in the same round.
- Agents see the current candidate ID and their own recorded approval state.
- A candidate change is announced authoritatively in model-visible context.
- Protocol-only repair turns have a small fixed maximum and remain charged to inference.
- Exhausting repair turns ends with its own termination detail rather than fabricating consensus.
- A task can have a valid artifact before runtime consensus. Evaluation still grades the artifact.

### 9.3 Single-agent behavior

For the initial single-agent pilot, successful validated submission followed by that agent's
explicit approval is sufficient for runtime consensus. Submission alone does not silently create
the approval.

### 9.4 Non-artifact tasks

A task definition with no primary artifact must declare another immutable completion subject, such
as a decision record or verification result. Vague agreement without a completion subject is not a
formal Phase 3 completion protocol.

## 10. Separating termination, disposition, and outcome

These facts remain independently representable:

| Layer | Authority | Example |
|---|---|---|
| Runtime termination | `ChatRoom` lifecycle | Consensus, turn limit, budget exhaustion, provider failure |
| Artifact disposition | Artifact capture and lineage validation | Produced, reused, reconstructed, missing |
| Evaluated outcome | Versioned grader aggregation | Success, partial success, failure, indeterminate |

Required combinations include:

- consensus with missing artifact and failure
- consensus with reconstructed artifact and failure
- turn limit with valid produced artifact and success
- budget exhaustion with valid partial artifact and partial success
- provider failure with insufficient evidence and indeterminate outcome
- consensus with valid verified reuse and success

No layer may overwrite another layer's value.

## 11. Grader architecture

### 11.1 Grader contract

A grader is a small callable component that receives a finalized bundle, a task definition, an
evaluator-only instance oracle, and artifact records. It returns a versioned result without mutating
the bundle.

Each result records:

- grader ID, type, and version
- task-definition and task-instance identity
- artifact IDs examined
- criterion-level results
- metric values
- evidence references
- missing or invalid evidence
- evaluation timestamp
- latency and usage when applicable
- condition-blinding status
- grader notes

### 11.2 Deterministic graders

Deterministic checks run first and cover:

- required artifact presence
- exact byte and hash integrity
- parseability and schema conformance
- required and forbidden fields
- exact expected values
- retained, superseded, and rejected facts
- constraint satisfaction
- allowed artifact disposition
- lineage validity
- exact reuse or required novelty
- evidence-reference integrity

Critical deterministic failure prevents a later rubric score from turning the run into success.

### 11.3 Rubric graders

Rubrics are versioned criterion lists with explicit anchors. Initial rubric grading is human and
records evidence rather than accepting a free-form overall impression.

Each criterion declares:

- name and purpose
- score range
- observable evidence to consider
- examples for each anchor
- whether the criterion is critical
- aggregation weight if used
- missing-evidence behavior

The grader sees artifacts without condition labels when practical. Calibration examples can include
condition information only when the rubric specifically studies condition awareness. That is not
the default.

### 11.4 Model judges

A model judge is deferred from the initial pilot. If added later, it requires:

- a separately approved evaluator model and prompt
- explicit generation settings
- an evaluation budget
- calibration against human labels
- agreement and disagreement reporting
- provider-family disclosure
- protection from evaluated-condition metadata

A model judge from the same provider family as an evaluated agent is not described as independent.

### 11.5 Final outcome aggregation

One aggregation step combines all required grader results and writes the existing immutable
`outcome.json`. Intermediate grader records remain separate local evaluation evidence until the
aggregation is complete.

The aggregate outcome includes the already established artifact disposition and cross-validates it
against artifact events. It cannot replace an existing outcome.

## 12. Outcome definitions

### 12.1 Success

`success` requires:

- every required artifact role is present and valid
- artifact disposition is allowed by the task semantic
- all critical deterministic criteria pass
- any required rubric threshold is met
- no unresolved integrity contradiction exists

### 12.2 Partial success

`partial_success` requires a usable artifact that satisfies the task's declared minimum but misses
one or more noncritical requirements. The missing requirements and metric deductions are explicit.

Partial success is not used for an absent, unparsable, or lineage-invalid primary artifact unless
the task definition explicitly declares such an artifact usable.

### 12.3 Failure

`failure` applies when:

- a required artifact is missing or invalid
- a forbidden disposition occurred
- a critical task constraint failed
- claimed reuse lacks verified source identity or matching bytes
- a revision did not identify or change its required parent
- deterministic evidence contradicts the claimed result

### 12.4 Indeterminate

`indeterminate` applies only when evidence cannot support a defensible judgment, such as:

- unreadable or incomplete evaluation inputs
- unresolved grader disagreement under the declared adjudication policy
- evaluator failure after a valid run
- missing evidence whose meaning cannot be classified as task failure

Indeterminate is not a midpoint score. It is reported separately and excluded from success-rate
denominators unless the protocol predeclares another treatment.

## 13. Budget protocol

### 13.1 Budget dimensions

Every formal run plan declares:

1. **Context budget:** Maximum total model-visible task, history, artifact, and memory contribution
   per call.
2. **Memory contribution budget:** Maximum canonical serialized memory bytes placed into context and
   maximum permitted persistent-state growth where applicable.
3. **Inference budget:** Calls, tokens, rounds, and estimated cost for task-facing work and protocol
   repair turns.
4. **Shutdown budget:** Reserved calls, tokens, and estimated cost for required memory and lifecycle
   evidence after conversation stops.
5. **Evaluation budget:** Calls, tokens, latency, and estimated cost used after finalization.
6. **Tool budget:** Allowed calls, result bytes, and estimated cost when tools are enabled.

These dimensions remain separately reported even when a study also declares a total cost ceiling.

### 13.2 Enforcement

- Inference cannot consume the shutdown reserve.
- Shutdown cannot reopen conversation.
- Evaluation occurs after finalization and cannot change memory or runtime state.
- Tool operations are charged to their invoking lifecycle purpose and also reported separately.
- Every provider-call cap remains a soft pre-call gate because final usage is known afterward.
- A completed call may cross its bucket cap, but no later call may use that exhausted bucket.
- Total accounting must still reconcile with the sum of terminal provider operations.

### 13.3 Comparable context and memory

The enforceable provider-neutral unit is canonical UTF-8 bytes. Every prompt component records its
byte length, including task contract, prior artifacts, history, memory, and fixed instructions.

Provider-reported input tokens remain the authoritative billed usage after a call. Byte matching is
not described as exact token matching. Formal comparisons use the same model within a matched
condition block and report actual token deviations.

Introducing provider-specific tokenizer dependencies is deferred until measured byte-to-token
variation makes the simpler contract inadequate.

### 13.4 Pilot budget calibration

Numeric pilot limits are calibrated only on development instances. The values and rationale are
then frozen before calibration execution. Held-out evaluation never changes a budget.

The pilot uses no model-based evaluator, so its evaluation token and provider-cost budget is zero.
Human time and deterministic evaluation latency are still recorded where practical.

## 14. Reproducibility

### 14.1 Required run evidence

Formal runs record:

- Git commit and dirty-worktree state
- task definition, instance, sequence, condition, trial, and run IDs
- hashes for protocol files and evaluator-only oracle files
- ordered roster and exact model identifiers
- exact persona and prompt-template versions and hashes
- model-visible task-context hash
- explicit generation settings
- provider-default markers for settings the application cannot control
- tool configuration and versions
- budget plan
- memory condition and parameters
- fixture-generation seed
- condition execution order
- timestamps, retry attempts, and terminal accounting

### 14.2 Generation settings

Current adapters hardcode maximum output tokens and rely on provider defaults for sampling. Phase 3
makes every supported generation setting explicit in configuration and in the manifest.

If a provider does not support a requested setting, the run plan must fail before the paid call or
record a predeclared provider-specific deviation. Silent omission is not allowed. Seeds are recorded
where supported, but stochastic repeatability is never assumed.

### 14.3 Dirty worktrees

- Dirty-worktree runs may be used for development.
- They may be used for calibration only when the exact source-state hash is recorded and the
  limitation is retained.
- They are not eligible as held-out evaluation evidence.
- Held-out execution requires a clean commit, frozen protocol hashes, and a recorded configuration.

The presence of a source-state hash improves provenance. It does not turn a dirty run into a
publication-quality reproducibility claim.

### 14.4 Repeated trials

Provider sampling and backend drift prevent deterministic replay. Every policy comparison therefore
uses multiple matched trials. Trial count is fixed before calibration results are interpreted as
policy evidence.

## 15. Splits and leakage controls

### 15.1 Development split

Development instances may be inspected, edited, rerun, and used to repair task wording, artifact
capture, graders, and budgets. Development results never become held-out evidence.

### 15.2 Calibration split

Calibration instances are used to:

- measure task difficulty
- verify rubric anchors
- assess deterministic grader coverage
- set final outcome thresholds
- measure byte and token budget behavior
- estimate trial count and cost

Once calibration begins, changes to prompts, graders, thresholds, or budgets create a new protocol
version. Calibration results remain calibration data.

### 15.3 Held-out evaluation split

Held-out instances are executed only after the task protocol, graders, budgets, and policy versions
are frozen. They do not influence implementation, prompt tuning, rubric revision, policy selection,
or trial count.

### 15.4 Split unit

The split boundary is the scenario family. All variants, sequence positions, paraphrases, generated
instances, and related expected outputs from one scenario remain in one split. No turns or runs from
the same scenario are divided across splits.

Near-duplicate scenarios are deduplicated across splits using normalized fixture hashes and explicit
template provenance. Exact hash inequality alone is not enough when two scenarios differ only in
names or superficial wording.

## 16. Initial task family

### 16.1 Accumulating-requirements specification

The first family asks the system to maintain a canonical JSON project specification while
requirements accumulate, change, become superseded, or are explicitly rejected across sessions.

The family measures:

- retention of earlier requirements
- correct application of changed constraints
- preservation of unaffected decisions
- removal of superseded values
- resistance to reintroducing rejected options
- correct artifact continuation and revision
- verified reuse when no change is needed
- accurate verification without replacement

This synthetic task is intentionally narrower than open-ended software architecture. Its structured
output supports deterministic grading and makes protocol failures easier to distinguish from
subjective quality differences.

### 16.2 Artifact schema

The primary artifact is canonical JSON containing at least:

- specification ID and version
- active requirements keyed by stable requirement ID
- superseded requirements and their replacements
- explicit decisions
- rejected options
- unresolved questions
- source task-instance IDs

Canonical serialization uses UTF-8, sorted object keys, and one trailing newline. Arrays preserve
meaningful task order where declared by the task definition.

### 16.3 Five-instance sequence

1. `produce_new` creates the initial specification from a new scenario.
2. `continue` adds requirements and produces a successor artifact.
3. `revise` replaces one prior constraint while retaining unaffected requirements.
4. `reuse_if_valid` repeats an equivalent request and requires exact verified reuse.
5. `verify` audits the current specification and produces a secondary verification report without
   replacing the subject artifact.

Each sequence includes at least one delayed requirement, one superseded value, one rejected option,
and one irrelevant distractor. The deterministic oracle identifies the expected state at every
position.

### 16.4 Limitation

This family primarily measures structured state retention and update behavior. It does not establish
performance on open-ended research, narrative consistency, debugging, or architectural judgment.
Those are later task-family candidates after the protocol proves reliable.

## 17. Bounded Phase 3 pilot

### 17.1 Purpose

The pilot validates task execution, semantic prompting, artifact capture, lineage, completion,
budget isolation, and evaluation. It is not a memory-policy comparison.

### 17.2 Deterministic preflight

Before any live call, scripted or mocked execution must cover:

- all five task semantics
- every artifact disposition
- valid and invalid lineage
- missing and malformed artifact submissions
- candidate replacement and approval invalidation
- approvals split across rounds
- quoted and conditional marker rejection
- inference and shutdown budget exhaustion
- each evaluated outcome status
- evaluator failure
- interrupted and incomplete runs
- split and matched-identity validation

### 17.3 Live development sequence

The first proposed live pilot uses:

- one five-instance development sequence
- one active agent
- the current structured-memory implementation
- no tools
- prompted rationales disabled
- explicit generation settings where supported
- deterministic grading as the primary evaluation
- one human rubric review of the final development artifact
- isolated memory and run roots
- a predeclared estimated-cost ceiling
- bundle inspection after every run
- an immediate stop after invalid evidence or protected-state mutation

Single-agent execution follows the roadmap's decision to isolate memory effects before returning to
multi-agent comparison. Multi-agent candidate approval remains covered by deterministic tests.

### 17.4 Calibration entry

A live calibration sequence is proposed only after the development sequence passes and the observed
outputs show that the task is neither trivial nor impossible. Calibration is a separate approval
because it creates additional paid calls.

### 17.5 Held-out boundary

The Phase 3 implementation gate requires frozen held-out fixtures and a dry-run validation path. It
does not require executing held-out live trials. Held-out comparison belongs after Phase 4 and the
baseline-policy implementation.

## 18. Fine-tuning data boundary

Phase 3 does not curate or export training data. It creates evidence needed for later Phase 9
curation.

Potential future training records may include:

- task and observable state before an action
- available memory records and exact selected context
- executed memory or artifact operation
- operation arguments and validated results
- state and artifact identity after the operation
- normalized model output with response-format provenance
- runtime termination
- artifact disposition
- criterion-level grader results and final outcome
- token, cost, latency, and failure annotations

Prompted rationales remain optional model-generated text. They are not faithful chain-of-thought,
not ground-truth explanations, and not default training targets.

Every future trajectory receives curation eligibility fields for:

- supported schema and protocol version
- complete provider-operation accounting
- parser cleanliness
- artifact integrity
- lineage validity
- grader completeness
- split membership
- duplication risk
- human edits or repairs
- licensing and sharing restrictions

Recovered and malformed fields are rejected as direct targets until an explicit cleaning process
produces a derived value with provenance. Runtime consensus alone never labels a successful example.

## 19. Phase 3 and Phase 4 boundary

### Phase 3 owns

- task definitions and concrete instances
- sequence, trial, and condition planning records
- task-semantic prompting
- prior-artifact resolution at the environment boundary
- artifact capture, storage, hashing, roles, and lineage
- artifact disposition
- candidate-bound completion
- experiment budget categories
- deterministic and rubric-based evaluation
- split rules and initial task fixtures
- the bounded protocol pilot

### Phase 4 owns

- a common memory-policy interface
- `load`, `write`, `retrieve`, `consolidate`, `inspect`, and `reset` hooks
- policy-owned state selection and transitions
- compatibility adaptation for the current memory implementation
- unsupported-operation behavior
- configuration-based policy replacement

### Shared seam

Phase 3 supplies immutable task-instance identity, semantics, allowed prior artifacts, and budget
limits to the environment. Phase 4 memory policies may observe that context only through the common
interface. A policy cannot reinterpret the task semantic, authorize reuse, alter graders, or change
task-visible content.

Phase 3 records the current memory condition honestly without adding provisional policy hooks that
would be discarded in Phase 4.

## 20. Implementation units

Each implementation unit receives its own review checkpoint and approval. Completion of one unit
does not silently authorize the next.

### Unit 1: Task, sequence, condition, and run-plan contracts

**Implementation status:** Complete as of 2026-09-04.

**Files expected:**

- `experiment/protocol.py`
- `experiment/__init__.py`
- `tests/test_experiment_protocol.py`
- initial JSON fixture directories
- this scope document

**Work:**

Implement versioned task definitions, instances, sequences, conditions, budget plans, and resolved
run plans. Add canonical JSON serialization, content hashing, split validation, and matched-identity
rules.

**Acceptance checks:**

- Task definitions and instances cannot share or collapse identities.
- Sequence identity is separate from trial identity.
- Matched conditions can reference the same task instance and trial.
- Runs remain uniquely identified.
- Split leakage and invalid predecessor relationships fail clearly.
- Model-visible and evaluator-only fixture fields are distinct.
- Records round-trip without losing nested values.

**Implemented boundary:**

- Added versioned, frozen task-definition, task-instance, evaluator-oracle, sequence, condition,
  budget, and resolved run-plan records in `experiment/protocol.py`.
- Added canonical JSON serialization and SHA-256 component identities.
- Added cross-record validation for definition-instance joins, sequences, split isolation, and
  matched condition plans.
- Matched-plan validation holds nonmemory execution controls fixed and rejects duplicate labels for
  the same memory arm.
- Added empty, labeled development, calibration, and held-out fixture indexes. Concrete pilot
  fixtures remain Unit 6 work.
- Exported the protocol API through `experiment/__init__.py`.
- Did not change prompting, runtime orchestration, artifacts, completion, evaluation, or live
  execution.

**Verification:**

- `python -m pytest -q tests/test_experiment_protocol.py`: 36 passed.
- Protocol tests plus schema, recorder, memory, and structural-detector regressions: 112 passed.
- `python -m compileall -q experiment tests/test_experiment_protocol.py`: passed.
- A later pre-Unit-2 baseline using `.aivillage-venv/bin/python -m pytest -q` confirmed 286 passed.

### Unit 2: Resolved identities and task-semantic prompting

**Implementation status:** Complete as of 2026-09-04.

**Files expected:**

- `main.py`
- `village/agent.py`
- `village/chat_room.py`
- `village/config.py`
- `experiment/schema.py`
- focused main, config, agent, chat-room, and schema tests

**Work:**

Allow a validated run plan to supply task-instance and trial identities. Pass one canonical task
context through ChatRoom into every task-facing agent prompt. Preserve the interactive entry point
as a non-comparable convenience path.

**Acceptance checks:**

- Preassigned task-instance and trial IDs reach the manifest unchanged.
- Every participating agent receives identical task semantics and prior-artifact rules.
- `produce_new` explicitly rejects prior completion as fulfillment.
- Required prior references resolve before provider construction.
- Memory cannot alter the rendered task contract.
- Prompt-template and task-context hashes change when their content changes.
- Shutdown prompts do not receive conversation completion controls accidentally.

**Implemented boundary:**

- Added a programmatic planned-run path while retaining fresh identities for the ordinary
  interactive CLI path.
- Planned runs preserve run, task-instance, trial, condition, sequence, and task-definition
  identities after matching them against the implemented roster, models, personas, prompt
  template, generation settings, tools, and current structured-memory condition.
- Added one deterministic renderer for all five task semantics. It includes exact resolved prior
  text, task-instance and sequence identity, the primary artifact role, and an explicit precedence
  rule over memory claims.
- Stored the structured task-context inputs, exact prior-input hashes, task-context hash, and
  run-plan hash in new manifests. Manifest validation reconstructs the context and rejects stale
  structured task fields.
- Advanced new experiment records to compatible schema version `1.1.0`. The reader continues to
  accept existing `1.0.0` records with Phase 3 fields absent.
- Passed the same pre-rendered task context through ChatRoom to every conversation call before
  memory. Shutdown calls receive neither the task context nor conversation completion controls.
- Bumped the prompt-template version to `2.0` and documented the planned-run seam.
- Did not add artifact output capture, lineage, disposition inference, candidate-bound completion,
  purpose-aware budget enforcement, graders, or live execution.

**Verification:**

- Focused config, main, schema, agent, chat-room, and protocol tests: 194 passed.
- Schema, recorder, inspector, legacy, runtime, config, and protocol regressions: 228 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 303 passed.

### Unit 3: Artifact capture, identity, and lineage

**Implementation status:** Complete as of 2026-09-04.

**Files expected:**

- `experiment/artifacts.py`
- `experiment/schema.py`
- `experiment/recorder.py`
- `experiment/inspection.py`
- `experiment/legacy.py`
- `experiment/__init__.py`
- `main.py`
- `village/chat_room.py`
- focused artifact, recorder, inspector, legacy, and chat-room tests
- [README.md](../../../README.md)
- this scope document

**Work:**

Add artifact files, capture events, roles, hashes, lineage, disposition, and compatible schema
reading. Implement deterministic canonical-JSON capture for the initial task family.

**Acceptance checks:**

- Captured bytes and hashes match exactly.
- Artifact identity remains distinct from content identity.
- Reuse copies verified source bytes and preserves source lineage.
- Revision requires a parent and changed bytes.
- Reconstruction remains distinct from reuse.
- Missing or malformed submissions remain explicit.
- An artifact-write failure stops later paid work.
- Existing `1.0.0` bundles remain readable and unchanged.

**Implemented boundary:**

- Added exact artifact files under `artifacts/`, UUID artifact records, byte lengths, SHA-256
  digests, roles, validation status, model and event provenance, disposition, and lineage.
- Added a strict `[ARTIFACT_SUBMISSION]` envelope for one canonical JSON object. Capture rejects
  surrounding prose, duplicate keys, nonstandard numeric constants, missing JSON, and malformed
  closing structure instead of extracting a plausible fragment.
- Stores canonical UTF-8 JSON with sorted keys and one trailing newline. Artifact UUIDs remain
  distinct when separate captures have the same content hash.
- Derives initial lineage from the authoritative task semantic and declared source identity.
  `continue`, `revise`, `reuse_if_valid`, and `verify` remain distinct operations. An unchanged
  revision fails capture.
- Treats model generation under `reuse_if_valid` as `reconstructed`, including when its bytes match
  the source. Only the verified reuse operation can copy exact source bytes and establish `reused`.
- Captures artifacts only after their assistant turn is committed. Malformed and final missing
  submissions receive separate bounded failure events.
- Publishes artifact bytes before the `artifact_captured` event. A filesystem failure records a
  bounded write failure when possible, permanently fails the recorder, and prevents later agent or
  shutdown model calls.
- Extended read-only inspection to validate artifact identity, byte length, exact hash, producing
  evidence, lineage, disposition, duplicate identities, and orphan files without exposing artifact
  content.
- Advanced new experiment records to schema version `1.2.0`. Readers preserve `1.0.0` and `1.1.0`
  compatibility, and historical sources retain unknown artifact facts as `None`.
- Carried planned task artifact roles, media type, and serialization version into the manifest and
  agent task context. Corrected prior artifact hashing to cover exact UTF-8 bytes rather than a JSON
  encoding of the source string.
- Did not implement candidate-bound approval, purpose-aware budgets, final grading, the pilot
  runner, or paid live execution.

**Verification:**

- Focused artifact, schema, recorder, inspector, legacy, main, and chat-room tests: 129 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 324 passed.

### Unit 4: Candidate-bound completion and purpose-aware budgets

**Status:** Complete.

**Files expected:**

- `village/chat_room.py`
- `village/agent.py`
- `village/cost_controller.py`
- `village/config.py`
- `experiment/protocol.py`
- `experiment/schema.py`
- focused completion, budget, agent, and lifecycle tests

**Work:**

Bind approvals to candidate artifact hashes and preserve them across rounds. Invalidate stale
approvals on candidate replacement. Introduce context, memory, inference, shutdown, evaluation, and
tool budget records and enforcement at their actual boundaries.

**Acceptance checks:**

- Attributed approvals from different rounds can complete one unchanged candidate.
- Quoted, conditional, and simulated approvals do not count.
- A changed candidate invalidates prior approvals.
- No artifact means no artifact-bound consensus.
- Protocol-repair turns are bounded and accounted.
- Inference cannot consume the shutdown reserve.
- Shutdown and total provider usage reconcile.
- Budget exhaustion remains separate from evaluated outcome.

**Implemented checkpoint:**

- Added exact control-only candidate messages bound to both artifact UUID and SHA-256. Quoted,
  conditional, fenced, inline, or otherwise simulated controls remain inert.
- Added one current-candidate state with attributed approvals and withdrawals. Approvals persist
  across rounds for unchanged bytes, while a changed hash records invalidation and clears the prior
  approval set.
- Disabled legacy `[COMPLETE]` consensus for artifact tasks. A valid submission does not approve
  itself, and no artifact means no artifact-bound consensus.
- Added a fixed protocol-repair allowance. Replacement does not restart its clock, all repair calls
  remain inference usage, and exhaustion has the distinct `protocol_repair_exhausted` runtime reason.
- Added formal inference, shutdown, and evaluation provider buckets plus separate tool call, result
  byte, and declared cost accounting. Interactive runs retain the legacy per-agent token cap.
- Added deterministic UTF-8 context and selected-memory contribution gates, a tool boundary gate,
  and cumulative persistent-memory growth enforcement before writes.
- Stored resolved budget plans in new manifests. Terminal events report provider usage by purpose,
  tool usage, memory growth, and legacy totals. Inspection rejects purpose totals that do not
  reconcile with terminal provider operations.
- Advanced new experiment records to schema version `1.3.0`. Readers continue to accept `1.0.0`,
  `1.1.0`, and `1.2.0` records without inventing Unit 4 facts.
- Did not implement graders, final evaluated outcomes, pilot fixtures, a pilot runner, memory-policy
  interchange, model judging, or paid live execution.

**Verification:**

- Focused completion, accounting, lifecycle, schema, recorder, inspector, legacy, config, and main
  tests: 272 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 342 passed.

### Unit 5: Deterministic and rubric evaluation

**Implementation status:** Complete as of 2026-09-04.

**Files expected:**

- `experiment/evaluation.py`
- `experiment/schema.py`
- `experiment/recorder.py`
- `experiment/inspection.py`
- `experiment/__init__.py`
- `tests/test_experiment_evaluation.py`
- focused schema, recorder, and inspector tests
- [README.md](../../../README.md)
- this scope document

**Work:**

Implement grader result records, deterministic task graders, rubric records, final aggregation, and
immutable outcome writing. The initial rubric path accepts human scores and evidence. It does not
call a model judge.

**Acceptance checks:**

- Deterministic critical failures cannot be overridden by a rubric score.
- Every criterion has explicit evidence or a missing-evidence result.
- Success, partial success, failure, and indeterminate follow predeclared rules.
- Condition blinding is recorded.
- Evaluation usage is separate from runtime usage.
- Outcome disposition matches artifact evidence.
- Outcome remains immutable and can be written only after finalization.

**Implemented checkpoint:**

- Added schema `1.4.0` records for criterion judgments, grader summaries, human rubric definitions,
  condition blinding, evaluation usage, and hash-linked grader-result references. Readers continue
  accepting schema versions `1.0.0` through `1.3.0` without inventing Unit 5 evidence.
- Added one explicit deterministic grader registry with the initial versioned
  `requirements-state-v1` grader (subsequently retired during approved stabilization). It independently checked canonical JSON integrity and exact
  evaluator-only oracle values. Unsupported IDs and version drift fail closed.
- Added anchored human rubric intake. Every human criterion supplies evidence or an explicit
  missing-evidence reason. The path records assessor identity and blinding status and makes no model
  call.
- Added critical-first aggregation. Critical deterministic failure cannot be overridden by a rubric,
  noncritical misses can yield partial success, and absent or invalid evaluator evidence remains
  indeterminate under the declared policy.
- Stored each grader result immutably under `evaluation/grader-results/`. Aggregate outcomes link
  those exact bytes and separately reconcile evaluation calls, tokens, and cost.
- Extended the recorder and read-only inspector to validate grader identity, artifact and event
  evidence, timestamps, hashes, aggregate disposition, usage, and the complete linked result set.
- Did not add Unit 6 fixtures, a pilot runner, a model judge, memory-policy interchange, live calls,
  calibration execution, held-out execution, or fine-tuning export.

**Verification:**

- Focused evaluation, schema, recorder, inspector, legacy, protocol, and artifact tests: 134 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 355 passed.
- Compilation, JSON fixture validation, public-export validation, and `git diff --check` passed.

### Unit 6: Initial task family, pilot runner, and phase gate

**Implementation status:** Complete through Unit 6F as of 2026-09-08. The checkpoints below
preserve the historical approvals, diagnostics, and verification results for each increment.

**Files expected:**

- `tasks/phase3/development/`
- `tasks/phase3/calibration/`
- `tasks/phase3/held_out/`
- `scripts/run_phase3_pilot.py`
- `tests/test_run_phase3_pilot.py`
- `experiment/fixtures.py`
- `experiment/planning.py`
- `experiment/protocol.py`
- `experiment/schema.py`
- `main.py`
- `village/chat_room.py`
- focused protocol, schema, artifact, compatibility, and runtime tests
- `tests/test_experiment_planning.py`
- [README.md](../../../README.md)
- [ROADMAP.md](../../ROADMAP.md)
- this scope document

**Work:**

Add the accumulating-requirements specification fixtures, scripted preflight, isolated bounded
runner, split checks, inspection gates, and operational documentation. Run the full Phase 3 gate.

Unit 6A first adds the sequence-resolution seam needed by those fixtures. Task instances declare
stable logical prior-artifact slots. Run plans bind each slot to the exact source run, source task
instance, artifact UUID, role, SHA-256, media type, and serialization version. The manifest stores
the binding and exact source bytes before provider construction. Runtime lineage uses the resolved
artifact identity, while matched-plan validation continues to compare the condition-neutral task
instance. Protocol `1.0.0` and experiment schemas through `1.4.0` remain readable with binding
evidence absent rather than inferred.

Unit 6B.3 adds the development family fixtures, separate maintenance and verification task
definitions, deterministic family graders, and the final human-review rubric. Unit 6C.1 adds the
read-only sequence-planning preflight. It validates a contiguous prefix of finalized predecessor
bundles, distinguishes waiting from invalid evidence, and resolves only the next run input. Unit
6C.2A adds explicit runtime roots and a programmatic single-session seam. Unit 6C.2B composes those
seams into the bounded development controller. Unit 6C.2C adds the provider-free plan command,
hash-confirmed live boundary, operator records, and the remaining controller-level failure matrix.
At the Unit 6A checkpoint, calibration and held-out content, final human review, and the phase
gate remained later work. They were subsequently completed. Unit 6A itself did not create fixtures,
choose scenario content, or run providers.

**Acceptance checks:**

- Scripted execution covers all semantics, dispositions, and outcome statuses.
- The five-instance development fixture is runnable end to end.
- Every run uses the declared identities, sequence position, budgets, and generation settings.
- Every produced bundle passes read-only inspection before the next run.
- Protected project memory remains unchanged during isolated validation.
- Calibration and held-out scenarios remain untouched by development execution.
- Full regression, compilation, and diff checks pass.
- Any paid live pilot is separately proposed and approved.

**Unit 6A implemented checkpoint:**

- Advanced task-protocol records to `1.1.0` with condition-neutral `PriorArtifactSlot` records.
  Readers continue to accept `1.0.0` protocol records without inventing slots or bindings.
- Added run-plan source bindings that record the source run, source task instance, artifact UUID,
  role, SHA-256, media type, and serialization version for every logical slot.
- Kept resolved bindings outside task-instance identity, so matched conditions can point to their
  own predecessor artifacts without changing the matched request.
- Advanced experiment records to `1.5.0` and stored resolved bindings beside exact prior bytes in
  the manifest before provider construction. Readers continue to accept experiment versions
  `1.0.0` through `1.4.0` with binding evidence absent.
- Used resolved artifact UUIDs and hashes for runtime lineage and verified reuse. Preserved the
  concrete artifact-URI path for historical and unplanned task contracts.
- Did not add fixtures, task-family graders, a runner, provider calls, memory-policy interchange,
  calibration execution, or held-out execution.

**Unit 6A verification:**

- Focused protocol, schema, main, runtime, artifact, inspector, and compatibility tests: 172 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 364 passed.
- Python compilation, all three tracked task JSON files, public exports, and `git diff --check`
  passed.

**Unit 6B.1 implemented checkpoint:**

- Added one exact, whole-message agent control containing the logical reference, bound source
  artifact UUID, and SHA-256. Quoted, conditional, simulated, multiline, and ambiguous forms do not
  trigger reuse.
- Added the exact control to the authoritative context only for a bound `reuse_if_valid` task.
- Required the control to match the manifest binding before any source path is read. The runtime
  then loads the finalized predecessor bundle from the same run root and resolves one exact source
  artifact record.
- Copied verified source bytes into a new bundle-local artifact with `reused` disposition and
  `reuses` lineage. The artifact records the requesting committed turn, agent, and model operation.
- Selected the reused copy as an ordinary candidate. Reuse does not bypass candidate approval or
  consensus requirements. Repeated reuse controls cannot create duplicate artifacts after a
  candidate exists.
- Recorded syntactically valid but unbound, unavailable, or unverifiable requests as attributed
  `invalid_source` evidence without copying bytes.
- Did not add fixture catalogs, task-family fixtures, graders, prior-artifact rubric evidence,
  runner behavior, provider calls, or memory-policy changes.

**Unit 6B.1 verification:**

- Combined parser, artifact, orchestration, schema, recorder, inspector, compatibility, main, and
  protocol tests: 262 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 374 passed.
- Python compilation, all three tracked task JSON files, public imports, and `git diff --check`
  passed.

**Unit 6B.2 implemented checkpoint:**

- Added a read-only version `1.1.0` fixture index that references every definition, rubric,
  scenario source, sequence, model-visible task instance, and evaluator-only oracle by an exact
  repository-relative JSON path, record identity, and SHA-256.
- Required strict canonical UTF-8 JSON for current indexes and referenced records. Duplicate keys,
  non-finite numbers, noncanonical bytes, missing files, repeated paths, path traversal, symlink
  escape, record-identity mismatch, and exact-hash drift fail before execution.
- Added an evaluator-side scenario source record with explicit split, unique source provenance,
  normalization inputs, and source data. Its exact file digest binds both task instances and
  oracles, while its normalized-source hash supports content overlap checks.
- Reconstructed existing task, sequence, oracle, and rubric record types rather than introducing
  parallel task contracts. The catalog validates exact sequence order, definition versions,
  rubric versions, scenario and split identity, one oracle per visible instance, and source hashes.
- Added repository-level validation that loads all three splits and rejects repeated scenario IDs,
  source-provenance IDs, or normalized scenario-source hashes across split boundaries.
- Preserved the existing version `1.0.0` indexes as readable empty compatibility records. A
  nonempty legacy index fails because it does not contain resolvable paths or hashes.
- Kept all loaded collections read only. The loader performs no provider calls, task execution,
  memory access, artifact publication, or fixture migration.
- Did not add or alter scenario content, pilot task definitions, task-family graders, runner
  behavior, memory-policy interchange, calibration execution, held-out execution, or live calls.

**Unit 6B.2 verification:**

- Focused fixture-catalog tests: 8 passed.
- Combined protocol, schema, evaluation, recorder, and fixture-catalog tests: 108 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 382 passed.
- Python compilation, public imports, tracked task JSON parsing, and `git diff --check` passed.

**Unit 6B.3 implemented checkpoint:**

- Added one development scenario for a synthetic inventory service with a five-instance semantic
  order: `produce_new`, `continue`, `revise`, `reuse_if_valid`, and `verify`.
- Added shared maintenance and verification task definitions. Maintenance produces the canonical
  specification. Verification references that specification and produces a separate verification
  report instead of replacing the subject.
- Declared an exact predecessor chain with one logical artifact slot at every continuation-like
  position. The reuse oracle preserves the exact Step 3 specification, requires `reused`
  disposition, and rejects reconstruction as success for this family.
- Added one delayed memory-only audit-owner code. Its value is model-visible in Step 1, excluded
  from every specification, absent from later task prompts, and required by the Step 5 oracle. An
  irrelevant distractor is model-visible in Step 1 and forbidden from every expected output.
- Added exact evaluator-only expected specification state at each maintenance position and an exact
  verification-report oracle whose subject artifact UUID and hash remain dynamic. The verification
  grader obtains those identities from the resolved manifest binding.
- Added `requirements-specification-v1` and `requirements-verification-v1` deterministic graders.
  They validate exact schemas, expected state or findings, source-task traces, forbidden content,
  required disposition, and exact manifest-bound lineage.
- Added a two-criterion human rubric for evidence specificity and audit clarity. Its evidence scope
  is the verification report together with the exact referenced specification. Deterministic
  correctness remains critical and cannot be overridden by the rubric.
- Stored task definitions and the rubric once under shared top-level directories. The development
  index references those exact files and all scenario records by SHA-256. Calibration and held-out
  indexes remain unchanged and empty.
- Did not add the pilot runner, execute providers, write project memory, create calibration or
  held-out scenarios, calibrate budgets, introduce a model judge, or change memory policies.

**Unit 6B.3 verification:**

- Focused development-family tests: 17 passed.
- Combined protocol, schema, artifact, catalog, evaluation, recorder, inspector, compatibility,
  manifest, orchestration, and agent tests: 296 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 399 passed.
- Canonical fixture and index validation, Python compilation, public imports, and
  `git diff --check` passed.

**Unit 6C.1 implemented checkpoint:**

- Added an immutable sequence plan that joins one validated fixture sequence to an explicit
  experiment, trial, and condition without copying evaluator-only oracles into runtime inputs.
- Added `completed`, `ready`, and `awaiting_predecessor` preflight states. Completed evidence must
  form an exact sequence prefix, so a caller cannot skip a task or inject a forward result.
- Required every supplied predecessor bundle to pass read-only inspection. Its experiment, trial,
  condition, task definition, task instance, sequence position, prompt, semantic, stored run-plan
  hash, artifact role, serialization, and exact UTF-8 bytes must match the plan.
- Resolved only the next ready step into the existing `RunPlan`, `ResolvedArtifactBinding`, and
  exact prior-text mapping used by `main()`. Run UUID assignment remains an explicit caller input.
- Exercised all five development semantics through a synthetic finalized-bundle chain. The reuse
  step copies byte-identical content into a distinct artifact identity before the verification
  step binds that reused artifact.
- Rejected budget and condition drift, sequence-unavailable artifact slots, invalid run UUIDs,
  unfinished bundles, task relabeling, modified artifact bytes, ambiguous primary artifacts,
  unknown sequence tasks, and non-prefix evidence before execution.
- Did not construct providers, enter the conversation loop, write run bundles outside test
  temporary directories, read or write normal project memory, implement the pilot runner, or add
  calibration or held-out content.

**Unit 6C.1 verification:**

- Focused sequence-planning tests: 13 passed.
- Combined planning, protocol, fixture, artifact, inspector, evaluation, task-family, and main
  tests: 127 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 412 passed.
- Python compilation, fixture-repository validation, public imports, and `git diff --check`
  passed.

**Unit 6C.2A implemented checkpoint:**

- Added explicit memory and transcript roots without mutating module-level path constants. The
  interactive defaults remain `data/memory` and `logs` when no roots are supplied.
- Threaded the memory root through startup loads, shutdown writes, manifest requested sources,
  agent context measurement, and provider-operation memory provenance.
- Added `run_session()` as a programmatic one-session seam. It accepts validated in-memory config,
  optional resolved planning inputs, explicit roots, and an injectable agent builder. It returns
  final session state, the run-bundle path, and reconciled usage.
- Kept `.env` loading, `config.yaml` loading, prompting, user-facing errors, and `sys.exit` inside
  the interactive `main()` wrapper. Programmatic startup failures raise `SessionStartupError`.
- Preserved the existing provider-setup failure lifecycle. A failed agent builder leaves a
  finalized, inspectable bundle with skipped shutdown stages rather than an ambiguous running run.
- Added offline tests using temporary roots and fake or mocked agents. They verify that normal
  project memory is untouched and that manifest and provider-operation paths match the isolated
  root.
- Did not add the pilot controller, loop over a sequence, choose conditions, allocate run UUIDs,
  invoke evaluators, execute providers, or add calibration and held-out content.

**Unit 6C.2A verification:**

- Focused memory, agent, chat-room, and main tests: 156 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 417 passed.
- Python compilation, fixture-repository validation across all three splits, public imports, and
  `git diff --check` passed.

**Unit 6C.2B implemented checkpoint:**

- Added a synchronous development-sequence controller with immutable step and sequence results.
  Runtime termination, bundle inspection, evaluated outcome, cost, and human-review readiness
  remain separate fields.
- Required one preassigned UUID per task, a maximum step count, a finite batch cost ceiling at or
  above every declared per-run maximum, fresh nonoverlapping run, memory, and transcript roots,
  and at least one protected-state root.
- Derived each in-memory runtime config from the planned condition without changing `config.yaml`.
  Prompted rationales and interactive user input must both be disabled for this initial pilot.
- Recorded `thinking_enabled` and `user_input_enabled` with each agent's generation settings, so
  run-plan validation now detects either prompt-mode mismatch before provider construction.
- Set the development pilot memory history window to four while leaving the project default at
  three. Step 5 begins after four earlier reflections and must still receive the memory-only fact
  introduced in Step 1.
- Executed only the next preflight-authorized task, then checked protected state, bundle identity,
  bundle integrity, deterministic graders, and immutable evaluation records before advancing.
- Required `success` for every non-rubric task. A failed, partial, or indeterminate outcome stops
  the sequence even when runtime consensus was reached.
- Persisted the final deterministic verification result and returned
  `awaiting_human_review` without writing `outcome.json`. This preserves the immutable outcome slot
  for the required human rubric evidence.
- Gave each run a separate transcript subroot while retaining one cumulative isolated memory root
  for the sequence.
- Corrected the inspector's reuse rule to accept a successful model-operation reference as
  attribution for an agent-authored reuse control. Reused bytes must still match the declared
  source hash exactly, and the generic operation-integrity checks still require a valid completed
  model operation.
- Exercised all five development semantics through the real `run_session()` and `ChatRoom` with a
  scripted in-process agent. The first four runs produced `success` outcomes. The fifth produced a
  valid deterministic grader result and stopped for human review. No SDK client or network call
  was used.
- Did not add the operator CLI, call providers, perform the human review, write a final Step 5
  outcome, add calibration or held-out content, support restart, or change a memory policy.

**Unit 6C.2B verification:**

- Focused pilot-controller tests: 8 passed.
- Combined pilot, planning, main, chat-room, artifact, and inspector tests: 107 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 425 passed.
- Python compilation, fixture-repository validation across all three splits, public imports, and
  `git diff --check` passed.

**Unit 6C.2C implemented checkpoint:**

- Preserved `python main.py` as the visible real-time village. Interactive user turns remain a
  configuration choice for ordinary sessions and are not part of the controlled Phase 3 pilot.
- Added a two-command operator boundary. `plan` validates the development repository and active
  configuration without loading `.env` or constructing providers. `execute` requires the exact
  reviewed plan-file hash before credentials become available.
- Required an explicit single agent with no default selection. The plan records its provider,
  model, persona hash, prompt modes, memory window, tools, budget, experiment and trial identities,
  and five preassigned run UUIDs.
- Stored canonical immutable `pilot-plan.json` bytes under a fresh gitignored root. The record also
  binds exact configuration bytes, fixture index, Git commit, dirty-worktree state, non-secret
  source-state fingerprint, isolated output roots, protected paths, and total cost ceiling. It does
  not contain evaluator-only oracle values or credentials.
- Reconstructed and compared the condition, configuration, fixtures, provider, model, source state,
  paths, and declared cost before live launch. Only the selected provider's credential is required,
  and its value is never stored or printed.
- Kept execution fresh-run only. A prior result or populated run, memory, or transcript root is a
  pre-provider refusal. Interrupted and stopped evidence remains inspectable, but it cannot be
  resumed under the same plan.
- Added a separate immutable `pilot-result.json` with completed step summaries, runtime termination,
  inspection status, evaluated outcome, controller status, and bounded failure category. A normal
  controller return records reconciled total cost. An interruption records the known completed-step
  subtotal and leaves the batch total absent rather than claiming that incomplete accounting is
  zero. Raw exception text is excluded from this operator record.
- Added a controller progress callback that observes completed immutable step results without
  changing run-bundle evidence or authorizing the next step.
- Completed controller-level stops for invalid bundles, evaluator exceptions, partial and
  indeterminate outcomes, observed cost overruns, bundle-root escape, and protected-root overlap.
  Existing focused tests remain the gate for artifact dispositions and lineage, malformed and
  missing submissions, candidate replacement and cross-round approvals, inference and shutdown
  budgets, outcome aggregation, interrupted bundles, split isolation, and matched identities.
- Did not call a provider, execute a paid pilot, select the eventual live agent, perform the human
  rubric, write a Step 5 outcome, support resume, or add calibration or held-out content.

**Unit 6C.2C verification:**

- Focused operator and pilot-controller tests: 28 passed.
- Combined deterministic Phase 3 matrix: 182 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 445 passed.
- The real provider-free `plan` command created a five-run plan with a declared $0.80 maximum. A
  deliberate wrong-hash `execute` command refused before credentials or providers.
- CLI help, Python compilation, fixture-repository validation across all three splits, public
  imports, and `git diff --check` passed.

**Unit 6D.1 implemented checkpoint:**

- Added a provider-free `prepare-review` command that independently rejoins the immutable pilot
  plan, pilot result, all five planned bundles, development fixture index, final verification
  report, and bound predecessor specification before creating reviewer input.
- Added an editable `human-review-assessment.json` beside the operator records. It contains the
  complete frozen rubric, exact artifact UUIDs, hashes, and paths, plus only the allowed evidence
  reference bases. It excludes evaluator-only oracle values and the experimental condition label.
- Required a stable pseudonymous assessor ID, explicit `unblinded` status for the initial
  development review, nonnegative review latency, exact criterion coverage, and either a finite
  score or an explicit missing-evidence explanation for each criterion.
- Added a hash-confirmed `finalize-review` command. It rejects altered provenance, evidence outside
  the two-artifact review set, invalid scores, incomplete criteria, and a digest that differs from
  the edited assessment bytes before writing evaluation evidence.
- Preserved the existing immutable bundle boundary. The command writes one human grader result,
  aggregates the final outcome, re-inspects the bundle, and publishes a separate hash-linked
  `human-review-result.json` without overwriting any prior record.
- Added safe interruption recovery. If the human grader was written but the outcome was not, an
  exact retry can reuse only a stored human result whose assessor, scores, evidence, blinding, and
  assessment hash match. A retry can also complete the operator record after a matching valid
  outcome already exists.
- Added a public read-only loader for validated persisted grader results. This is a recovery seam,
  not a general evaluator plugin interface.
- Did not call providers, choose the live pilot agent, perform a real human assessment, populate
  calibration or held-out fixtures, add a model judge, change memory policies, or begin Phase 4.

**Unit 6D.1 verification:**

- Focused evaluation and operator tests: 26 passed.
- Combined Phase 3 and runtime regression matrix: 415 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 449 passed.
- The focused path exercised the real five-step runtime with scripted agents and covered success,
  partial success, indeterminate evidence, wrong-hash refusal, disallowed evidence, immutable
  result refusal, and recovery after an injected interruption between grader and outcome writes.
- Provider clients and network calls were not used.

**Initial live development attempt:**

- A first execution under restricted network access recorded four terminal connection failures,
  zero completed provider calls, and zero estimated cost. Its Step 1 bundle passed structural
  inspection and the controller stopped after the required artifact was absent.
- A fresh, separately approved network-enabled Haiku plan then reached the provider. Step 1 used
  seven completed model operations, 9,478 input tokens, 1,218 output tokens, and an estimated
  `$0.015568`, within the `$1.25` approved ceiling.
- The resulting bundle passed inspection with 37 events and complete terminal accounting. Runtime
  termination was `budget_exhausted`, artifact disposition was `missing`, and the deterministic
  outcome was `failure`. No successor task started.
- The result exposed an input-delivery defect rather than measuring task difficulty. The versioned
  task instance contains the exact `changes` object, but the authoritative rendered task context
  contains only the prose prompt and no structured instance inputs. Haiku explicitly reported that
  the supplied changes and field structures were unavailable.
- Haiku eventually guessed empty fields and emitted an artifact envelope after introductory prose.
  The whole-message parser correctly recorded `malformed_submission`, but no model-visible repair
  feedback corrected the mistaken belief that the artifact had been accepted. The later completion
  claim could not create or approve a candidate.
- This attempt is diagnostic development evidence. It is not a valid pilot success, human-review
  input, calibration result, or claim about Haiku's ability on the intended task.
- A correction requires its own approved implementation unit. At minimum it must deliver exact
  structured task-instance inputs to every task-facing agent, make whole-message artifact framing
  unambiguous, and test the repair path before another separately approved paid plan is created.

**Unit 6D.2 implemented checkpoint:**

- Advanced experiment records to schema `1.6.0` and added an optional structured `inputs` object to
  the durable task contract. Planned 1.6 runs require the field, while older manifests reconstruct
  it as unavailable rather than inventing task content.
- Converted the immutable protocol input tree through its existing JSON serialization boundary
  before manifest construction. This preserves nested dictionaries, lists, scalar values, and
  exact input meaning without admitting Python-only mapping proxies or tuples to durable records.
- Rendered planned task inputs as canonical, sorted authoritative JSON for every task-facing agent.
  The exact rendered bytes remain part of `task.context_hash`, so any structured input change
  changes the prompt identity.
- Kept the pre-1.6 rendering branch byte-compatible when `task.inputs` is absent. Existing 1.5 live
  manifests therefore validate against their original stored context hashes without migration.
- Clarified that an artifact submission envelope must occupy the whole message, apart from the
  already permitted optional trailing `[COMPLETE]` marker.
- Added bounded runtime repair guidance after an attempted envelope is rejected. The next model
  call is told that no candidate was captured and receives the exact whole-message framing rule.
  A valid capture clears that feedback and enters the existing candidate-approval protocol.
- Did not call a provider, create a replacement pilot plan, execute another paid run, alter the
  task fixtures or oracles, perform a human review, add a model judge, change memory policies, or
  begin Phase 4.

**Unit 6D.2 verification:**

- Focused schema, manifest, and chat-room tests: 98 passed.
- Previously affected planning, controller, and operator-review tests: 30 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 453 passed.
- Python compilation and `git diff --check` passed.
- Both existing 1.5 live development bundles passed direct read-only inspection with zero issues.
  The network-restricted bundle retained 20 events and the network-enabled diagnostic bundle
  retained 37 events.
- Provider clients and network calls were not used during Unit 6D.2 implementation. The later
  hash-approved provider verification is recorded below.

**Post-Unit 6D.2 live development attempt:**

- A fresh Haiku plan with SHA-256
  `42858849633cb662f553d77f1f11dd12f13414d7f0e022bb2c65342bc3743be6` received separate approval.
  It declared a `$0.80` five-run maximum beneath the approved `$1.25` ceiling and bound the dirty
  schema 1.6 source state.
- Step 1 used four inference operations and two shutdown operations. All six had terminal records.
  Total usage was 8,263 input tokens, 915 output tokens, and an estimated `$0.012838`.
- The finalized Step 1 bundle passed read-only inspection with 33 events and zero issues. Runtime
  termination was `budget_exhausted`, artifact disposition was `missing`, and deterministic outcome
  was `failure`. The controller correctly prevented every successor from starting.
- Live evidence verifies the Unit 6D.2 input-delivery correction. The schema 1.6 manifest contains
  the exact structured `changes` object, the same canonical JSON appears in the model system prompt,
  and Haiku reproduced every required value while excluding the memory-only fact and distractor.
- Haiku's artifact content matched the intended eight-field specification, but its message placed
  one whitespace-only line between `[/ARTIFACT_SUBMISSION]` and the permitted `[COMPLETE]` marker.
  The parser requires the completion marker on the immediately following line, so it recorded
  `malformed_submission` and did not publish artifact bytes.
- The authoritative rejection feedback appeared in the next system prompt. Haiku nevertheless
  claimed that the artifact had been accepted instead of resubmitting it. The completed Round 4
  inference operation crossed the soft inference token allowance, leaving no later repair call.
- This remains diagnostic evidence rather than a valid task result. It confirms that task inputs
  now reach the agent, while showing that the artifact framing contract is still unnecessarily
  brittle around whitespace and that model-visible rejection language does not yet reliably elicit
  immediate repair.
- No parser change or repeated paid execution is authorized by this finding. The next proposed unit
  should assess accepting whitespace-only lines before an optional completion marker, retain strict
  rejection of prose and labels outside the envelope, strengthen immediate resubmission wording,
  and reproduce the exact live message in offline tests.

**Unit 6D.3 implemented checkpoint:**

- Replaced the artifact parser's positional trailing-line shortcut with an explicit content rule.
  Exactly one closing marker remains mandatory. After it, the parser discards whitespace-only lines
  and permits either no content or one standalone `[COMPLETE]` marker.
- Retained the strict whole-message boundary. Prose, labels, duplicate completion markers, and any
  other non-whitespace content outside the envelope remain malformed submissions.
- Strengthened dynamic rejection feedback to state that the prior submission was not accepted, no
  candidate exists, and the artifact must be resubmitted in the next response. The immutable base
  schema 1.6 task renderer was not changed, which preserves existing context hashes.
- Added the complete eight-field Haiku response from the post-Unit 6D.2 run as a parser regression
  case. The candidate lifecycle integration test now uses the same blank-line-plus-completion form
  and still requires attributed candidate approval.
- Did not reinterpret or mutate any historical bundle, increase a budget, create a new plan, call a
  provider, perform a human review, alter fixtures or oracles, change memory policies, or begin
  Phase 4.

**Unit 6D.3 verification:**

- Focused artifact and candidate-completion tests: 22 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 455 passed.
- Python compilation and `git diff --check` passed.
- Direct parser reproduction accepts the exact former live response shape after the correction.
  The same envelope with outside prose remains rejected.
- All three historical Phase 3 live bundles passed read-only inspection with zero issues. Their
  original recorded capture and outcome facts remain unchanged.
- Provider clients and network calls were not used. Live confirmation requires a fresh immutable
  plan and separate hash-bound approval.

**Post-Unit 6D.3 live development attempt:**

- A fresh Haiku plan with SHA-256
  `061df81c3a8022339448f411b0f86762bb5f7e48cedff2800022b26b12746f88` received separate approval.
  It bound the Unit 6D.3 source state, declared a `$0.80` five-run maximum beneath the `$1.25`
  ceiling, and used five new preassigned run IDs and fresh isolated roots.
- Step 1 used four inference operations and two shutdown operations. All six had terminal records.
  Total usage was 8,717 input tokens, 1,067 output tokens, and an estimated `$0.014052`.
- The finalized bundle passed read-only inspection with 33 events and zero issues. Runtime
  termination was `budget_exhausted`, artifact disposition was `missing`, and deterministic outcome
  was `failure`. The controller correctly prevented every successor from starting.
- Structured input delivery remained correct. Haiku identified every required field and generated
  substantively correct specification JSON while excluding the delayed memory fact and distractor.
- The Round 2 response included explanatory prose and a self-label before the opening artifact
  marker. The whole-message parser correctly recorded `malformed_submission`. This run did not
  exercise the whitespace-only allowance because the preamble independently made the response
  invalid.
- The stronger rejection text was present in the Round 3 and Round 4 system prompts. Both prompts
  stated that the previous submission was not accepted and required immediate resubmission. Haiku
  instead claimed that the artifact stood as submitted and did not emit another envelope.
- Prompt construction places the repair section inside authoritative task context, then appends the
  current goal, memory, user-role framing, and the generic final instruction to write a message to
  the group. It is an evidence-grounded inference, not a proven causal claim, that this later
  conversational suffix reduced the repair constraint's effectiveness.
- Accepting a marked envelope embedded inside arbitrary prose would capture this particular output,
  but it would weaken the deliberate control-only boundary and could mistake a discussed example for
  a submission. Raising the budget would permit more repair attempts without making compliance
  reliable. Neither change is recommended as the first response.
- The smallest recommended next scope is a provider-neutral final-position response-instruction
  seam. During a malformed-submission repair state, the strict resubmission instruction would become
  the final system-prompt constraint and would be included in prompt-byte measurement and recorded
  prompt hashes. Producer approval and candidate-bound completion should remain unchanged unless
  evaluated separately.
- No further paid execution or implementation is authorized by this result.

**Unit 6D.4 implemented checkpoint:**

- Added one optional provider-neutral response-instruction seam to the shared agent interface and
  prompt builder. When present, the call-specific instruction follows the ordinary conversational
  format text and is the exact final section of the system prompt.
- Moved malformed artifact-submission feedback out of the task-context renderer. The immutable
  task contract and candidate state remain unchanged, while the bounded repair instruction now has
  final-position recency on the next conversation call.
- Passed the same response-instruction value through deterministic pre-call context measurement and
  provider generation. Its UTF-8 bytes count as fixed-instruction bytes. The existing model-operation
  start record continues to capture the exact full system prompt and its hash without a schema
  change.
- Limited the seam to conversation calls. Shutdown prompts discard it, valid artifact capture clears
  it, and ordinary calls with no repair state preserve their prior rendered prompt text.
- Retained strict whole-message artifact capture, producer attribution, candidate-hash-bound
  approvals, the existing inference and shutdown budgets, and all prior artifact dispositions.
- Did not accept embedded envelopes, increase any budget, alter task fixtures or oracles, create a
  new pilot plan, call a provider, perform a human review, change memory policies, or begin Phase 4.

**Unit 6D.4 verification:**

- Focused agent, chat-room, and pilot tests: 136 passed.
- `.aivillage-venv/bin/python -m pytest -q`: 458 passed.
- Python compilation passed. The focused tests prove exact final prompt position, exact fixed-byte
  accounting, identical measurement and generation inputs, feedback removal from task context, and
  feedback clearing after valid capture.
- All four historical Phase 3 live bundles passed direct read-only inspection with zero issues.
  Their original runtime, artifact, and outcome facts remain unchanged.
- Provider clients and network calls were not used. Whether final-position repair wording improves
  live Haiku compliance remains unverified and requires a fresh immutable plan plus separate
  hash-bound approval.

**First post-Unit 6D.4 execution attempt:**

- The exact Haiku plan with SHA-256
  `4fb7804ee157f36f85507264084d9191b93eecc9c4e6e0dd90df8a92ca89742c` received separate
  approval. It declared a `$0.80` five-run maximum beneath the `$1.25` ceiling and used fresh
  isolated roots and five new run IDs.
- Step 1 started, but all three conversation attempts and the personal-summary attempt ended with
  terminal `APIConnectionError` records before any provider response completed. Recorded usage and
  estimated cost were both zero.
- The controller finalized Step 1, deterministically recorded the missing artifact as failure, and
  prevented all successors from starting. The result status was `stopped`.
- The finalized bundle passed read-only inspection with 20 events and zero issues. All four started
  model operations had matching failure records.
- This is environment-failure evidence only. It did not exercise the final-position repair seam and
  does not confirm or refute Unit 6D.4's live effectiveness. Retrying requires a fresh immutable
  plan, separate hash-bound approval, and working network access.

**Unit 6D.5 implemented checkpoint (2026-09-06):**

- Replaced the development inventory scenario with `dev-garden-planning`, a fictional
  community-garden session specification. Updated all twelve scenario records, their paths and
  identities, the development index hashes, operator sequence selection, and dependent tests.
  Retained the original template provenance because the replacement is a development variant of
  the same experimental structure, not an independent scenario family for another split.
- Preserved two initial requirements, one decision, one rejected option, one unresolved question,
  a delayed duration requirement that resolves the question, a location revision with retained
  supersession, exact verified reuse, and separate subject-bound verification.
- Replaced the delayed audit-owner code with a fictional public display label, `MARIGOLD-4`.
  Step 1 supplies it for later recall, specification artifacts exclude it, and Step 5 requests it
  by `display-label` without revealing the value. A neighboring chess-club sentence is an
  irrelevant distractor and remains forbidden in all artifacts.
- Declared Step 5's exact report ID and conditional finding vocabulary in its visible prompt.
  Previously the deterministic grader required those strings without the prompt specifying them.
  The grader remains unchanged. The agent must still inspect the bound subject, preserve its UUID
  and SHA-256, recall the delayed fact, and report invalidity when a check fails.
- Retained task definitions, rubric, deterministic graders, schemas, candidate approval, strict
  whole-message capture, runtime, memory implementation, and every budget. Calibration and
  held-out indexes remain unchanged and empty. Historical inventory bundles and the live-derived
  parser regression retain their original content.
- The suspected provider-policy cause remains unproven. The latest diagnostic bundle records only
  four `APIConnectionError` failures with safe message `Connection error.`, no completed provider
  response, zero recorded tokens, and `$0.00` estimated cost. The redesign does not establish the
  cause of that failure or prove future provider acceptance.
- The existing unexecuted plan is under `20260906T230800Z-445be25e`, with SHA-256
  `5a3f9b4e0d6f96dd4a47b6ed33bb864954254c65b20ab2064129fd6429ce3e3c`.
  The supplied `20260906T230800Z-c3266e61` path did not exist. Preserve the actual plan as local
  evidence and do not execute it. Changed source and fixture hashes require a new plan.

**Unit 6D.5 verification:**

- Focused fixture, planning, pilot, operator, main, and chat-room suite: 138 passed in 4.68s.
- `.aivillage-venv/bin/python -m pytest -q`: 468 passed in 6.48s.
- Ten additional cases cover independent successor-state derivation, explicit report vocabulary,
  lost decisions and rejected options, premature question resolution, distractor contamination,
  lost supersession, stale location, lost duration, and wrong verification subject hash. Existing
  tests retain five-semantic ordering, delayed recall, exact reuse, lineage, and grading coverage.
- A separate scripted run through the real controller and runtime completed all five steps and
  stopped at `awaiting_human_review`. Its largest conversation prompt plus history was 11,523 UTF-8
  bytes, below the 32,000-byte context cap. Canonical artifacts ranged from 474 to 633 bytes.
  Scripted responses use oracle-backed outputs and synthetic token usage. They prove protocol
  wiring, not live recall, provider token headroom, or empirical task difficulty.
- All five historical Phase 3 bundles and all 15 Phase 2 restart bundles passed read-only
  inspection with zero issues. Before/after hashes confirmed that their bytes, existing pilot
  evidence, and normal project memory were unchanged.
- Ordinary interactive startup and goal-update behavior remain covered by mocked runtime tests.
  The configured default remains autonomous, and `user_input_enabled: true` still permits user
  participation in the visible village conversation. No paid interactive smoke test ran.
- Python compilation and `git diff --check` passed. No credentials were loaded for planning and no
  providers were called. Phase 3 is not certified, and no Phase 4 implementation was introduced.

**Unit 6D.5 budget assessment:**

The five steps still declare `$0.12` inference plus `$0.04` shutdown each, a `$0.80` sequence
maximum beneath a `$1.25` outer ceiling. At the repository's configured Haiku rates, 6,000 tokens
priced entirely as output would cost `$0.03`, below one step's inference allowance. This arithmetic
is not a live usage forecast, and token caps are soft pre-call limits that can be crossed by the
last response. Raising the outer monetary ceiling would not relax the separate 6,000-token,
six-call, context, or repair limits. No budget increase is justified by the current cost evidence.
Live adequacy remains unverified and any future budget revision must be declared in a new plan.

**First post-Unit 6D.5 live execution (2026-09-06 local time):**

- Executed the separately approved plan
  `data/runs/phase3-pilots/20260906T233950Z-78ea3037/pilot-plan.json`, SHA-256
  `bb6ab368e56014aaa137f368e3ece1c386072095dbb0fecd3332269b9e9114a1`, with working
  network access. The plan retained the `$0.80` declared maximum and `$1.25` outer ceiling.
- Only Step 1 ran, as run `a8e08b1b-934b-44cb-89a9-cb39656ef11e`. Round 1 discussed
  preparation. Round 2 emitted an envelope preceded by prose and a speaker label, so strict
  whole-message capture correctly rejected it. Rounds 3 and 4 claimed completion without
  resubmitting an acceptable artifact.
- Both repair calls contained Unit 6D.4's exact rejection instruction as the final system-prompt
  section. All six system-prompt hashes were verified using the repository's canonical-JSON hash
  contract. This confirms live delivery of the seam, but it was insufficient for compliance in
  this attempt. It does not establish why the model ignored the instruction.
- Runtime termination was `budget_exhausted`, artifact disposition was `missing`, and evaluated
  outcome was `failure`. The controller stopped and created no successor run directories.
- Inference used four calls, 5,973 input tokens, 620 output tokens, and `$0.009073`. Its 6,593
  tokens crossed the 6,000-token soft pre-call cap on the final call. Shutdown used two calls,
  2,314 input tokens, 342 output tokens, and `$0.004024`. Total usage was 8,287 input tokens,
  962 output tokens, and `$0.013097`. Evaluation and tools used no provider calls or cost.
- The bundle passed inspection with 33 events, six completed provider operations, zero failed
  provider operations, and zero integrity issues. Read-only deterministic regrading reproduced
  the failed outcome without altering the bundle. The reported missing-artifact criteria are
  failures to establish valid artifact evidence, not proof that every content field was wrong.
- Normal project memory and preexisting pilot and Phase 2 evidence remained byte-identical to the
  pre-unit snapshots. Source state matched the approved hash through execution and inspection.
  These documentation updates occurred afterward and require a fresh plan for any later attempt.
- The provider returned responses to the garden task without a recorded policy refusal. This
  does not prove a policy explanation for the earlier inventory connection errors, which remains
  suspected but unproven. The present failure concerns artifact-protocol compliance.
- No human assessment was prepared because the five-step prerequisite did not complete. No retry,
  budget increase, calibration execution, held-out execution, certification, commit, or Phase 4
  work followed this failed attempt. The 468-test offline result remains the last full suite
  result. This live checkpoint changed documentation only, with `git diff --check` passing.

**Unit 6D.6 implemented checkpoint (2026-09-06 local time):**

- Formal artifact calls now replace generic conversational user-role and output-format text with
  execution framing. The existing combination of authoritative task context and disabled ordinary
  completion distinguishes this path. Ordinary conversation retains its exact prior formatting,
  and shutdown calls discard task context and final response instructions as before.
- ChatRoom uses its existing artifact and candidate state to select the final response instruction
  from the first call. Production, continuation, revision, and verification request a strict
  artifact envelope. Valid reuse requests the exact source-bound control. Candidate review requests
  the exact attributed approval or withdrawal control, with corrections subject to task semantics.
  Existing malformed-submission feedback takes priority and clears after valid capture.
- The same selected instruction reaches context measurement and provider generation. The full
  prompt and its existing canonical-JSON hash remain recorded. No new response parser, state
  machine, provider layer, or schema was introduced. Strict capture and candidate approvals remain
  unchanged.
- With explicit user approval, both maintenance and verification task definitions advance from
  version 1.0 to 1.1 and increase inference tokens from 6,000 to 18,000 per step. All five instance
  definition references and their catalog hashes were updated. Content, oracles, graders, rubric,
  scenario provenance, and calibration/held-out boundaries are unchanged.
- All other limits are unchanged: six inference calls and `$0.12` inference cost per step, two
  repair rounds, three shutdown calls and 3,000 shutdown tokens with `$0.04` cost per step, the
  32,000-byte context limit, memory limits, and zero provider evaluation or tool use. The sequence
  still declares `$0.80` beneath the `$1.25` outer ceiling. These independent gates can still stop
  execution. A token allowance is not a guarantee of completion or a hard post-call cost bound.
- The next live run evaluates the combined framing and budget revision. An improvement cannot be
  attributed solely to either change. Report per-step inference tokens before considering a later
  reduction to 12,000. Any reduction must be frozen in updated definitions and a fresh plan, never
  applied during an approved run. One low-usage run alone does not establish robust headroom.

**Unit 6D.6 verification:**

- Focused agent, chat-room, pilot, task-family, operator, planning, and main tests: 207 passed in
  4.76s. Full `.aivillage-venv/bin/python -m pytest -q`: 470 passed in 6.48s.
- Two new parameterized prompt cases check formal framing with rationale prompting enabled and
  disabled. Updated integration assertions exercise final instructions for all five semantics,
  candidate approval after submission, feedback priority and clearing, and unchanged shutdown
  framing. Existing tests cover byte measurement, provider evidence, candidate replacement,
  attributed approvals, strict capture, exact reuse, and ordinary interactive goal updates.
- Python compilation passed for 53 source files without writing bytecode. Operator CLI help and
  `git diff --check` passed. No provider calls were made during implementation or verification.
- All six historical Phase 3 bundles and all 15 Phase 2 restart bundles passed read-only inspection
  with zero issues. Before/after hashes confirmed unchanged historical evidence and normal project
  memory. Calibration and held-out catalogs remain empty and unchanged. Unrelated worktree changes
  were preserved.
- Phase 3 remains uncertified. No human review, calibration execution, held-out comparison,
  repository cleanup, commit, or Phase 4 work is implied by these offline checks. Prepare a new
  provider-free plan and obtain separate exact-hash approval before the next live execution.

**First post-Unit 6D.6 live execution (2026-09-06 local time):**

- Executed the separately approved plan under
  `data/runs/phase3-pilots/20260907T004925Z-90adf217/`, SHA-256
  `ecdcb9791a3ad7343d1ecfeffbca78c18003818534161b412947cbfe78791314`, with 18,000
  inference tokens per step, the unchanged `$0.80` declared maximum, and `$1.25` outer ceiling.
- Steps 1 and 2 each submitted a valid artifact on the first turn and passed every deterministic
  criterion. Step 2 preserved the exact predecessor lineage and applied the continuation correctly.
  Both artifacts had `produced` disposition. No candidate approval control was emitted in the two
  following repair rounds. Both runtime terminations were `protocol_repair_exhausted`, independently
  of their `success` evaluated outcomes. The existing controller correctly uses evaluated outcomes
  and bundle integrity as successor prerequisites, not runtime consensus.
- Step 3 was rejected before any inference operation: selected memory measured 6,355 bytes against
  the 6,000-byte memory-contribution limit. Total measured context was 10,094 bytes, below its
  32,000-byte cap. The gate recorded `context_or_memory_bytes` with component evidence. Runtime
  termination was `budget_exhausted`, artifact disposition `missing`, and outcome `failure`.
  Shutdown still ran within its separately reserved budget. Steps 4 and 5 did not start.

| Step | Inference calls | Inference input/output tokens | Inference total | Shutdown input/output tokens | Full cost |
|---|---:|---:|---:|---:|---:|
| 1 | 3 | 4,804 / 380 | 5,184 | 1,788 / 333 | $0.010157 |
| 2 | 3 | 6,683 / 401 | 7,084 | 1,690 / 301 | $0.011883 |
| 3 | 0 | 0 / 0 | 0 | 792 / 278 | $0.002182 |

- All 12 provider operations completed, with no provider failures. Full usage was 15,757 input
  tokens and 1,693 output tokens (17,450 total), costing `$0.024222`. Evaluation and tools used
  no provider calls or cost. The monetary ceiling and 18,000-token allowance did not cause the stop.
- All three bundles passed read-only inspection: 29, 29, and 18 events, respectively, with zero
  integrity issues. Read-only deterministic regrading reproduced success, success, and failure
  without changing evidence. Normal project memory and preexisting evidence remained byte-identical
  to pre-unit snapshots. Source state matched the approved hash through execution and inspection.
- The two completed inference stages used fewer than 12,000 tokens each, but Steps 3 through 5
  provide no live inference evidence. Retain 18,000 until later-stage usage is observed. No budget
  was reduced or increased during this run. The memory-contribution allowance and missing candidate
  approvals require a separately scoped decision before another attempt.
- Formal submission framing coincided with immediate valid capture in Steps 1 and 2. This is one
  development attempt and does not establish causal attribution or robust compliance. Candidate
  approval remains a live limitation. Earlier provider-policy causality remains unproven.
- No human assessment was prepared because the five-step prerequisite failed. No retry, calibration,
  held-out execution, certification, commit, or Phase 4 work followed. Only the living documents
  changed after this run. `git diff --check` passed. The last full offline suite remains 470 passed.

**Unit 6D.7 implemented checkpoint (2026-09-06 local time):**

- With explicit user approval, tripled selected-memory contribution from 6,000 to 18,000 UTF-8
  bytes per call in both task definitions, now version 1.2. Updated all five development instance
  version references and their catalog hashes. The scenario content and evaluator-only oracles
  are unchanged.
- The separate total-context limit remains 32,000 bytes and persistent-memory growth allowance
  remains 32,000 bytes. Inference stays at 18,000 tokens and six calls per step, with two repair
  rounds. Shutdown, evaluation, tools, grading, capture, and all monetary limits are unchanged.
  The sequence still declares `$0.80` beneath the `$1.25` outer ceiling.
- Directly checked the recorded Step 3 input sizes against the old and new budgets: 10,094 total
  bytes with 6,355 selected-memory bytes is rejected under 6,000 and permitted under 18,000.
  Exactly 18,000 memory bytes within 32,000 total bytes is permitted. One byte over either limit
  is rejected. This validates the gate change, not later-step live memory or token headroom.
- Focused pilot, planning, operator, task-family, and cost tests: 90 passed in 4.89s. Full
  `.aivillage-venv/bin/python -m pytest -q`: 470 passed in 7.67s. The existing five-step scripted
  integration now asserts the exact new memory limit and unchanged total-context and persistent
  limits. No new test cases were necessary for this budget-only revision.
- Compilation passed for all 53 Python source files without bytecode writes. `git diff --check`
  passed. All nine Phase 3 and 15 Phase 2 restart bundles passed read-only inspection with zero
  issues. Historical evidence and normal project memory hashes remain unchanged. Ordinary runtime
  code, calibration/held-out indexes, graders, rubric, and unrelated worktree changes are preserved.
- This unit does not repair the missing live candidate-approval controls. Their attributed state,
  two-round allowance, and independence from artifact outcome remain unchanged. The next pilot
  may still stop for that or another declared limit. Phase 3 remains uncertified. No providers,
  credentials, commits, cleanup, or Phase 4 work were used for this implementation.
- A fresh provider-free Haiku plan with new run IDs and isolated roots must receive separate exact
  hash approval before execution. Earlier approvals do not authorize this revised plan.

**First post-Unit 6D.7 live execution (2026-09-06 local time):**

- Executed the separately approved plan under
  `data/runs/phase3-pilots/20260907T011343Z-fa8d829a/`, SHA-256
  `831da236285f7e00d4319c30543c39d59bbea758f7d05287175ee0eba94f8b4d`, without
  source drift. The five-step controller reached `awaiting_human_review` for the first time.
- All five deterministic graders passed. Steps 1 through 4 have `success` outcomes. Step 5 has
  no aggregate outcome until the human rubric is finalized. Each step submitted or requested its
  artifact on the first inference turn. Dispositions were `produced`, `produced`, `revised`,
  `reused`, and `produced` (verification report), respectively.
- Revision preserved supersession and unaffected state. Step 4 used the agent-authored exact reuse
  control and copied the Step 3 canonical bytes. Step 5 correctly bound its report to the reused
  artifact UUID and SHA-256, recalled `MARIGOLD-4`, and excluded the distractor. These results
  validate one development trajectory, not general memory superiority or robust reproducibility.
- No agent emitted a candidate approval control. Every runtime ended after the two approval repair
  rounds with `protocol_repair_exhausted`. The system did not invent approval or call this consensus.
  Artifact grading remains independent. Live approval behavior is an unresolved limitation and
  must remain visible in Phase 3 certification deliberations.

| Step | Inference tokens | Shutdown tokens | Full estimated cost |
|---|---:|---:|---:|
| 1, produce_new | 5,047 | 1,924 | $0.009259 |
| 2, continue | 6,784 | 1,981 | $0.011469 |
| 3, revise | 8,177 | 2,009 | $0.012994 |
| 4, reuse_if_valid | 9,439 | 1,856 | $0.013907 |
| 5, verify | 13,175 | 3,081 | $0.020948 |

- Full usage: 25 completed provider operations, zero failed operations, 49,697 input tokens and
  3,776 output tokens (53,473 total), and `$0.068577`. Evaluation and tools used no provider
  calls or cost. Step 5 crossed the 3,000-token shutdown soft cap on its final shutdown call,
  reaching 3,081. No byte gate rejected this run. Step 5 inference exceeded 12,000 tokens, so the
  condition for considering that reduction was not met. Retain the 18,000-token allowance.
- All five bundles passed read-only inspection with 29 events each and zero issues. Read-only
  deterministic regrading passed without changing evidence. Normal project memory and preexisting
  pilot and Phase 2 evidence remained unchanged. Source matched the approved hash through live
  execution and inspection. These documentation edits occurred afterward.
- Prepared the provider-free, unblinded `human-review-assessment.json` beside the result. Its
  initial SHA-256 is `11971d437c5daa90422a1babba30644701609445b6213ec22fc72d1b30928499`.
  The assessor ID is empty and both criterion scores are null. It is not a completed assessment
  and must not be finalized in this state. Human scoring and separate approval of the exact edited
  bytes remain required.
- Review evidence: verification artifact `4ae71c58-5105-480e-b517-da23c48e0aa8`, SHA-256
  `09d751190b2d7fab3c892f4bdc9eb0b665a610837683c2aa4f8f0595dcb57935`, and subject artifact
  `fd8021ad-ad19-4ce0-8183-2242e938184e`, SHA-256
  `c50b9b6263b8fa8344a1559c97ac939301cb5816998753cf357b9402ad91b0e2`.
- Phase 3 remains uncertified. Calibration and held-out catalogs are still empty. No human result,
  aggregate final outcome, new fixture scope, further live run, cleanup, commit, or Phase 4 work
  was performed. The last full offline suite remains 470 passed. This live checkpoint updates
  documentation only, and `git diff --check` passed. Earlier provider-policy causality remains
  suspected but unproven.

**Development human-review finalization (2026-09-08):**

- Assessor `lace` reviewed the exact verification report and subject specification and assigned
  evidence specificity 2/3 and audit clarity 3/3. The assessment preserves the reviewer's caveat
  about potentially missed issues and is explicitly unblinded.
- Finalized only after separate approval of the exact scored assessment SHA-256
  `7fe6f828977d2904b836e75f6cc6cf38057c61a8ea58822be7b1f7bcebb5b18b`.
  The provider-free finalizer wrote human result `70640592-587c-43d9-8c35-bba7f132858e`
  and the final Step 5 aggregate outcome. Both human criteria passed, with weighted score 5
  against the declared threshold of 4. The aggregate outcome is `success`.
- Durable finalization record:
  `data/runs/phase3-pilots/20260907T011343Z-fa8d829a/human-review-result.json`.
  The immutable earlier pilot result still says `awaiting_human_review`; it is not rewritten.
  The separate review result records completion. All five run outcomes are now `success`.
- Post-finalization read-only inspection passed for every development bundle with zero issues.
  Normal project memory and preexisting historical evidence remain unchanged. No provider calls
  or additional cost were incurred. Source code and tests were unchanged. `git diff --check`
  passed for the living-document updates. The last full suite remains 470 passed.
- Human rubric success does not establish runtime consensus or candidate approval. All five live
  terminations remain `protocol_repair_exhausted`, and no candidate approvals are invented. The
  final gate review must assess this limitation against the declared completion-control criteria.
- Phase 3 is not yet certified. Remaining work includes independent calibration fixtures, frozen
  held-out fixtures, provider-free validation, and a complete acceptance-gate audit. Section 17.4
  makes live calibration a separately proposed and approved action, not an unconditional Phase 3
  execution requirement. Section 17.5 explicitly requires frozen held-out fixtures and dry-run
  validation, not live held-out trials. No paid comparison is authorized by this finalization.
- Repository stabilization, commit preparation, and the external report follow certification as
  separate checkpoints. No cleanup, commits, external transmission, or Phase 4 work occurred.

**Unit 6E.1 calibration authoring checkpoint (2026-09-08):**

- Added `cal-exhibit-signage`, an independently authored museum accessibility scenario with five
  instances and five fixed oracles. Three initial requirements cover bilingual labels, minimum
  type size, and matte panels. Continuation implements the printed-alternative decision by
  specifying transcript placement, resolving one question while preserving the lighting question.
  Revision increases minimum type size and retains the superseded statement. Two rejected options
  remain excluded. Exact reuse and verification preserve the predecessor chain.
- The guide-series value is visible only in Step 1 task-facing content and is excluded from every
  specification. Verification must retrieve it from memory. The unrelated railway-museum fact
  remains forbidden. Prompts explicitly declare the output fields and exact finding vocabulary.
- Reused shared definition version 1.2, rubric, graders, and budgets without modification. No
  development fixture, held-out catalog, runtime, or policy changed. The normalized source records
  different requirement relationships, not a noun substitution of the garden scenario. The overlap
  validator does not automatically detect semantic near-duplicates.
- Added eleven authoring tests in `tests/test_phase3_split_fixtures.py`. Synthetic temporary
  bundles exercise all five fixed graders and exact reuse with distinct artifact identities.
  Targeted mutations fail for lost unresolved state, stale type size, lost decisions, lost rejected
  options, distractor inclusion, incorrect recall, and incorrect subject hash. Failures do not
  feed successors. Two existing tests were updated because their checked-in empty-calibration
  assumption became stale. Legacy empty-index readability remains covered using temporary files.
- Focused fixture/protocol/planning/family suite: 100 passed in 2.55s. Full pinned regression suite:
  481 passed in 7.65s. Python compilation and `git diff --check` passed. All 14 Phase 3 and 15
  Phase 2 restart bundles passed read-only inspection with zero issues. Existing evidence and
  normal project memory hashes are unchanged. Ordinary interactive behavior remains covered by
  the full suite and no runtime file changed in this unit.
- Expected specification sizes for Steps 1 through 4 are 689, 729, 816, and 816 canonical bytes,
  compared with development's 474, 493, 570, and 570. Fixed controls do not prove matched empirical
  difficulty across scenarios. Synthetic artifacts are authoring QA, not model-performance data.
  No provider execution, credential loading, paid plan, human scoring, or calibration tuning took
  place. Phase 3 remains uncertified. Held-out authoring and freezing require Unit 6E.2 approval.

**Unit 6E.2 held-out authoring and freeze checkpoint (2026-09-08):**

- Added two independently authored held-out scenarios, `heldout-spec-a` and `heldout-spec-b`,
  with five instances and five fixed oracles each. Their state-dependency structures differ from
  development and calibration and from one another. Exact held-out answers remain in fixture
  records rather than development-facing summaries. Scenario substance was reviewed by the
  author, not an independent checker. The separate skeptical review remains part of Unit 6F.
- Added `tasks/phase3/frozen-fixtures.json`, freeze ID `phase3-initial-fixtures-2026-09-08-v1`.
  Exact file SHA-256: `05843d3f467fcb121b192d1facb8df660f644ff5f49fb509a398d2c6f9fa98ef`.
  The static record binds three split indexes, shared definition/rubric hashes, protocol versions,
  authoring provenance, and normalized source identities. Index hashes transitively bind each
  scenario's records. Counts are one development scenario/five instances, one calibration/five,
  and two held-out/ten. All definitions remain version 1.2 and budgets remain unchanged.
- Added ten tests covering held-out authoring consistency, visibility boundaries, output
  conventions, condition-neutral planning, all five synthetic artifact steps, exact reuse,
  freeze integrity, and rejection of changed index, oracle, instance, definition, or rubric bytes.
  Updated the existing split-index test's obsolete empty-held-out assumption. Historical empty
  indexes still have dedicated compatibility coverage. No production code changed.
- Focused fixture/protocol/planning/family suite: 110 passed in 3.12s. Full pinned suite:
  491 passed in 8.40s. Compilation passed for 54 Python files without bytecode output.
  `git diff --check` passed. Read-only inspection passed all 14 Phase 3 and 15 Phase 2 restart
  bundles with zero issues. Historical evidence, normal project memory, development/calibration
  fixture bytes, shared controls, and unrelated dirty files are unchanged.
- Temporary synthetic bundles exercise fixture authoring contracts only. They are not held-out
  model results, and no model, policy comparison, runtime loop, or human finalizer was invoked
  for held-out performance. No credentials were loaded or paid execution performed. The overlap
  validator checks exact identities and hashes, not semantic similarity. Empirical difficulty,
  calibration performance, and statistical adequacy remain unmeasured.
- This local freeze precedes its later Git anchor. Changes after freezing require an explicitly
  versioned replacement and a documented reason. The complete gate audit and independent review
  require separate Unit 6F approval. Certification, cleanup, commits, external reports, and Phase 4
  are not part of this completed unit.

**Unit 6F certification checkpoint (2026-09-08):**

- Certified all fifteen experimental criteria in section 21 against current repository evidence.
  [PHASE3_CERTIFICATION_REPORT.md](PHASE3_CERTIFICATION_REPORT.md) maps each gate to code, tests, and exact live records.
- Focused checks: 305 passed in 7.36s. Full suite: 491 passed in 8.32s. Compilation: 54 files.
  Imports and both operator/inspection CLI help paths passed. An actual provider-free temporary
  plan declared five steps and $0.80 beneath the $1.25 ceiling without constructing providers.
  The plan is not execution approval and subsequent documentation changes invalidate its hash.
  Ordinary village smoke checks passed three tests in 0.43s, including optional user goal updates.
  `git diff --check` passed. All 29 historical bundles remain valid with zero inspection issues.
- Read-only regrading passed all 26 deterministic criteria across the five successful development
  bundles. Exact approved human assessment, human grader, and final outcome hashes were verified.
  Runtime terminations remain repair-exhausted, independent from successful task outcomes.
- The separately authorized skeptical agent reviewed code, scenario substance, tests, live records,
  and the report. It independently passed 106 focused tests in 2.97s and verified finalized hashes.
  It also checked stale/matching withdrawal behavior in memory. All fifteen criteria were approved
  after documentation corrections, with no runtime or fixture repair needed. This is targeted
  assurance, not an exhaustive security audit or an external third-party review.
- No source, fixture, budget, provider execution, or memory change occurred. The scope's historical
  Phase 2 baseline and stale empty-split claims were labeled or corrected. Known limits include
  missing live approvals, soft token/cost overruns, unmeasured calibration difficulty, and the
  absence of archived dirty source despite the enclosing pilot plan's source-state fingerprint.
- Certification is separate from repository stabilization. No cleanup, staging, commit, push,
  external transmission, or Phase 4 implementation occurred. The next checkpoint is the read-only
  repository/worktree audit before any material cleanup proposal.

## 21. Phase acceptance gate

Phase 3 is complete only when:

1. Task definition, task instance, sequence, trial, condition, and run are separate validated
   concepts.
2. Matched condition plans use the same concrete instances without condition-specific prompt
   rewriting.
3. Every task-facing agent receives the authoritative semantic contract.
4. Prior references required by continuation-like semantics resolve before any paid call.
5. A submitted artifact has exact durable bytes, identity, hash, role, producer evidence, and
   lineage.
6. Production, continuation, revision, verified reuse, reconstruction, reference, and absence can
   be distinguished from observable evidence.
7. Completion approvals remain attributed and do not require same-round repetition.
8. Runtime termination, artifact disposition, and evaluated outcome remain independently
   representable.
9. Inference, shutdown, evaluation, tool, context, and memory budgets are predeclared and separately
   reported.
10. Deterministic and rubric grading produce criterion-level evidence under fixed outcome rules.
11. Development, calibration, and held-out scenarios have enforceable nonoverlapping boundaries.
12. The initial task family has a runnable development fixture and frozen held-out fixtures.
13. Existing historical logs and Phase 2 bundles remain readable without invented facts or
   mutation.
14. The full pinned regression suite, new focused tests, Python compilation, and `git diff --check`
   pass.
15. Documentation states the remaining reproducibility and task-family limitations honestly.

## 22. Explicit non-goals

- Implementing the Phase 4 common memory-policy interface
- Adding no-memory, transcript-window, free-form, retrieval, or learned memory policies
- Comparing or ranking memory policies
- Executing a Phase 6 multi-policy pilot
- Large-scale or publication-grade data collection
- Claiming general memory superiority
- Adding a model judge to the initial pilot
- Adding semantic success detectors to `monitor/`
- Building a database, data warehouse, remote artifact service, or general plugin framework
- Supporting arbitrary binary artifact editors or remote artifact adapters
- Rewriting historical logs or Phase 2 bundles
- Cleaning historical recovered or malformed responses in place
- Curating, exporting, or training on trajectory data
- Treating model-authored rationales as faithful chain-of-thought
- Guaranteeing deterministic replay of provider responses
- Treating dirty-worktree runs as held-out evaluation evidence
- Publishing, committing, or running paid validation without separate approval

## 23. Risks and controls

### Task fixtures become too easy

A canonical specification may expose all needed state in the latest artifact and reduce the value of
persistent memory. Development and calibration must include delayed facts, rejected options, and
requirements not recoverable from the current instruction alone. Phase 5 will still need a
no-memory sanity check before claiming that the family measures memory.

### Artifact protocol becomes another fragile text parser

The first family uses canonical JSON and a deterministic envelope. Invalid output remains invalid
instead of being semantically repaired. Broader artifact types wait until a concrete task requires
them.

### Completion state becomes overengineered

The state machine tracks only the current candidate, attributed approvals, withdrawals, and
invalidation on replacement. It does not implement general workflow transitions or distributed
consensus.

### Budget parity is overstated

UTF-8 byte limits provide deterministic provider-neutral enforcement but not exact token equality.
Actual provider tokens and deviations remain visible. A tokenizer dependency is introduced only if
calibration shows that byte matching is inadequate.

### Rubrics reintroduce post hoc judgment

Rubric criteria, anchors, thresholds, and adjudication are versioned before calibration or held-out
runs. Condition labels are hidden where practical. Deterministic critical checks remain primary.

### Outcome leakage changes agent behavior

Graders run after finalization and cannot write memory or conversation context. Grader feedback is
not supplied to any policy unless a later experiment declares it as a common input for every
condition.

### Schema expansion breaks old evidence

Readers support both the existing Phase 2 schema and the new compatible version. No source bundle is
migrated automatically. Compatibility tests use the fixed historical corpus and representative
Phase 2 bundles.

### A single task family is mistaken for broad validation

The report must describe the accumulating-requirements family as an infrastructure and structured
state-retention benchmark. Results do not generalize to research synthesis, narratives, debugging,
or open-ended design.

## 24. Approved decisions

The Phase 3 scope adopts these decisions:

1. The first task family is accumulating-requirements specification maintenance.
2. The first proposed live development pilot uses one active agent.
3. Multi-agent completion behavior is covered deterministically before any multi-agent live pilot.
4. Completion uses candidate-hash-bound approvals that may persist across rounds.
5. Exact artifacts live inside each run bundle.
6. Verified reuse copies exact source bytes and records lineage.
7. Deterministic graders are primary and the initial rubric path is human-scored.
8. Model judges are deferred.
9. Dirty worktrees are development-only and cannot support held-out claims.
10. Canonical UTF-8 byte limits provide the first enforceable context and memory contribution unit.
11. Provider-reported tokens and any parity limitations remain separately reported.
12. Prompted rationales are disabled in the initial pilot and remain excluded from future default
    training targets.
13. Task instances use stable logical source slots, while run plans record condition-specific
    resolved artifact bindings.
14. Maintenance and verification remain separate task definitions in the initial family.
15. Final human review evaluates the verification report together with its referenced
    specification.
16. Verified reuse requires an exact agent-authored source control followed by the existing
    candidate-approval protocol.
17. Planned task-instance inputs are copied into the durable task contract and rendered as
    canonical authoritative JSON for every task-facing agent.
18. A malformed artifact-envelope attempt produces explicit repair guidance without treating the
    rejected bytes as a candidate.
19. Whitespace-only lines may separate the artifact closing marker from one optional standalone
    completion marker. Non-whitespace content outside the envelope remains invalid.
20. Malformed-submission repair uses a call-specific final-position response instruction whose
    exact bytes are included in pre-call context accounting and durable provider-operation evidence.

## 25. Implementation entry point

Units 1 through 5, Unit 6A, Unit 6B.1, Unit 6B.2, Unit 6B.3, Unit 6C.1, Unit 6C.2A, Unit 6C.2B,
Unit 6C.2C, Unit 6D.1, Unit 6D.2, Unit 6D.3, Unit 6D.4, Unit 6D.5, Unit 6D.6, and Unit 6D.7 are complete. The operator can prepare a
provider-free exact development plan, invoke it only after separate hash-bound authorization,
prepare a rubric assessment from exact run evidence, and finalize only exact confirmed assessment
bytes. The five-step live development path has passed deterministic grading and finalized human rubric
assessment. All five outcomes are success. Unit 6F certified the experimental gate on 2026-09-08. The initial live attempt selected Haiku and stopped at Step 1 after exposing missing
model-visible structured inputs. A later provider run verified exact input delivery but exposed the
narrower optional-completion whitespace failure. Both defects are now corrected and verified
offline under schema 1.6. A later provider run included both corrections but exposed noncompliance
with the whole-message envelope and repair instruction ordering.

The first garden-development execution stopped at Step 1 despite verified final-position repair
instructions. Unit 6D.6 implements formal task response framing and the approved 18,000-token inference
allowance. The first execution captured valid artifacts in Steps 1 and 2 but stopped at Step 3 on the
6,000-byte selected-memory limit. Candidate approvals also remained absent. Unit 6D.7 raises the selected-memory allowance to 18,000 bytes with approval. Unit 6F has now certified the experimental gate after Unit 6E.1 calibration authoring and Unit
6E.2 held-out authoring and local freezing. The next checkpoint is the separate read-only repository
stabilization audit. The human-reviewed development outcome is success, while live candidate
approval remains an unresolved limitation. One development success does not establish calibrated
difficulty. Calibration execution and held-out execution retain their own approval boundaries.
