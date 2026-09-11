# Phase 4: Common memory-policy contract

## Status and purpose

Units 4A through 4B establish the accepted design. Implementation through Unit 4D.B includes
policy-owned source declaration, startup loading, retrieval, writes, and explicit operator controls.
Both policies are selectable with versioned operation evidence and policy-driven shutdown
requirements. Unit 4E passed the approved offline acceptance gate on 2026-09-10. The
[acceptance audit](PHASE4_ACCEPTANCE_AUDIT.md) records criterion-level evidence and limitations.
Subsequent implementation slices require review,
and paid experiments require separate bounded approval.

Phase 3 is complete by user acceptance. The four approved commits through `6383111` were pushed to
origin/main. The final Phase 3 baseline passed 501 tests, compilation of 54 Python files,
and inspection of 49 bundles with zero issues. These are prior verification results, not tests of
this proposed contract. Historical limitations remain in the Phase 3 reports.

The Phase 4 outcome is configuration-based replacement of memory behavior within the cooperative
village while keeping task, model roster, communication rules, and environment controls fixed.
The cooperating group is the primary experimental subject. Single-model runs are controls and
diagnostic checks. Unit 4A.1, approved on 2026-09-09, makes multi-agent integration evidence explicit.
This establishes interface correctness, not evidence that either policy improves performance.

Phase 5A separately defines how discussion and formal artifact submissions coexist, preserving
strict capture and candidate-bound approvals. Phase 4 must preserve existing communication behavior
rather than introduce that protocol early. Phases 5B and 5C establish simple baselines and stronger
cooperative tasks before the Phase 6 comparison. Learned controllers and continual learning remain
optional later extensions, not prerequisites for cooperative memory research.

## Inspected starting point

| Current component | Current responsibility | Required boundary |
|---|---|---|
| `main.py:run_session` | Records the run and calls `memory.load_all` before constructing agents | Resolve a validated policy and load through it before task-facing calls |
| `village/memory.py:load_all` | Creates a root, loads personal/shared dictionaries and records observations | Adapter owns storage details and declares load side effects |
| `village/memory.py:_migrate_legacy_file` | Converts and persists old personal memory on load | Preserve compatibility while recording migration as a state change |
| `village/agent.py:_render_structured_memory` | Selects recent shared decisions and personal reflections, then renders them | Render an already selected contribution without selecting again |
| `village/memory.py:select_context_references` | Repeats the renderer's selection for provenance | Derive content and references from the same retrieval result |
| `village/chat_room.py:_shutdown` | Generates summaries, extracts decisions and merges consensus | Environment schedules lifecycle work and enforces model-call budgets |
| `ChatRoom._save_personal_memory` and `_save_shared_memory` | Construct next JSON state, calculate growth, gate writes and update cached state | Policy owns next-state construction, environment gates persistence |
| `village/config.py:ExperimentConfig` | Records policy name/version as metadata | Configuration must select a validated implementation, not just a label |
| `experiment/schema.py` and `experiment/inspection.py` | Validate durable memory provenance and historical records | Add only necessary evidence fields while retaining historical readers |

The existing policy is spread across storage, rendering and orchestration. Wrapping only the file
functions would leave selection and state transitions outside the policy and fail the Phase 4 goal.
Existing memory tests protect append behavior, migration, source absence, isolation, provenance and
legacy wrappers. Those contracts should survive through an adapter, not a storage rewrite.

## Ownership and immutable boundaries

The environment owns run timing, task identity and semantics, authoritative inputs, allowed prior
artifact bindings, conversation history, model/provider configuration, all budget limits, artifact
capture, completion controls, grading and recorder lifetime. Interactive user participation remains
available. Task artifacts are not memory records and retain their independent permissions.

The policy owns stored-state interpretation, selection, retention and next-state construction.
It receives only the task context needed for its operation. It cannot mutate the authoritative
contract, grant artifact access, rewrite a task prompt, change a grader or increase a budget.
Memory text is a bounded context contribution, not an instruction channel with authority over tasks.

The recorder observes operations. Observations must not change selected content, ordering, storage
transitions or provider requests. Recorder failure follows existing integrity-stop behavior. Do not
hide an unrecorded write as successful. Persistence and recorder publication can fail independently.

## Six conceptual operations

Unit 4B fixes the responsibilities below. Exact Python signatures will be reviewed with the
implementation slices that introduce them. Prefer a small explicit interface and typed
records over a framework or dynamically discovered plugins. No new dependency is proposed.

| Operation | Input and responsibility | Result and effects |
|---|---|---|
| `load` | Policy configuration, scoped storage root and run context | Policy-owned state and source provenance. Distinguish missing, empty and invalid state. Declare any migration before mutation |
| `write` | An accepted observation or episode with owner and source evidence | Proposed transition and, after authorization, its persistence result. Selection/retention rules belong to the policy |
| `retrieve` | Agent identity, permitted task context and contribution allowance | Ordered selected content and matching provenance. No persistence or additional model calls in the initial policies |
| `consolidate` | Explicit lifecycle request and current state | Proposed merge/reorganization when supported, otherwise an explicit unsupported result. Never silently substitute retrieval or writing |
| `inspect` | Policy state or an explicitly scoped existing root | Read-only state/provenance view. Never create a directory, migrate a file or call a provider |
| `reset` | Explicit experimental initialization request for an owned isolated root | Establish clean state without touching another condition or normal user memory. Fresh-root initialization is sufficient for the first implementation |

Results must distinguish success with data, success with no selection, source absence, unsupported,
skipped by lifecycle, budget rejection and failure. Do not invent a separate class for every status
unless the implementation needs it. A single result shape with validated status-specific fields is
an option to review. Do not equate a successful no-op with an unsupported operation or an I/O failure.

Expose policy identity/version, operation identity, actor/scope, source references and outcome in
evidence. State transitions include before/after hashes and affected item references where applicable.
Retrieval ties ordered references to the exact contribution delivered to the prompt and measured
before the provider call. Preserve existing provider-operation links for model-generated summaries.
Opaque state handles may hide storage dictionaries from callers. Public records must not require
all policies to use the structured JSON file layout.

## Lifecycle and budget enforcement

1. Validate task, configuration, policy identity and allowed artifacts before provider construction.
   Resolve roots explicitly. Unknown policies fail closed rather than falling back to another policy.
2. Load at session start. The compatibility adapter may preserve legacy migration during normal
   operation, but the transition must be visible. Read-only inspection never triggers migration.
3. Retrieve before a task-facing prompt is measured and sent. Render and record the same selection.
   Keep current conversation context separate from persistent memory. A retrieval failure is not
   a successful empty result and must follow an explicit stop/report rule.
4. On shutdown, the environment invokes documented hooks under existing shutdown budgets. The
   compatibility path retains personal summary, decision extraction and consensus-merger behavior.
   A no-persistence policy declares that it needs none of that persistence-specific generation.
   Skipped calls are recorded as such, not as zero-cost completed calls.
5. Policy code constructs the proposed change and its measured storage effect before writing. The
   environment checks the persistent-growth allowance before any mutation, then authorizes the exact
   proposed transition. A denied transition changes neither persistent nor cached state. Check stale
   state before committing a prepared transition. Do not let the environment reconstruct policy JSON.
6. Finalize memory and shutdown evidence independently from task grading and runtime termination.
   No policy may convert budget exhaustion or skipped memory generation into task success.

The prepare/check/persist split reconciles policy-owned transitions with environment budgets.
The accepted Unit 4B design keeps the sequence inside `write`, using an environment-supplied
budget-check callback rather than a second public persistence API or a general transaction framework. Partial persistence/recording failures
must retain their actual outcomes. Avoid promises of filesystem-wide atomicity the code cannot meet.

All Phase 3 budget categories remain fixed and separately reported. Policy changes can alter actual
usage, for example skipping summaries when nothing persists, but cannot change the declared budget.
Compatibility must reproduce the existing prompt bytes, selection order and summary workflow for
matched inputs. The no-persistence policy intentionally changes only the memory contribution and
required memory work. It must retain conversation history and allowed prior task artifacts.

## Initial policy pair and compatibility

**Current structured-memory adapter:** preserve existing file formats, ordering, recent-entry window,
legacy wrappers and ordinary interactive behavior. Use the existing module behind the adapter where
possible. Expose existing on-load migration honestly. Controlled comparisons must operate on isolated
copies or new roots so the source historical files are never rewritten. Malformed state must remain
an error rather than being treated as missing. General consolidation is explicitly unsupported in
this first adapter unless an existing operation is deliberately mapped and reviewed.

**No persistence:** do not read inherited memory, produce a memory contribution or write durable
memory. `load` establishes empty policy state, `retrieve` returns a successful empty selection,
`write` explicitly declines retention under this policy, and `inspect` reports no persistent state.
Consolidation is unsupported. Reset initializes empty state without deleting normal user files.
Declined retention is a policy decision, distinct from an unsupported operation. Do not silently
acknowledge a durable write that never happened.

This pair minimizes new mechanisms while testing a real behavioral difference. Its tradeoff is that
the adapter is more complex than two toy policies. That complexity protects historical and ordinary
usage rather than adding a speculative storage design. Neither policy requires vector storage,
learned retrieval, background loops or an unbounded model-call capability.

## Acceptance matrix

| Guarantee | Required evidence |
|---|---|
| Configuration selects behavior | Same concrete task, models, environment and budget limits run with only policy configuration changed, apart from fresh run identities and isolated roots |
| Cooperative ownership | Offline runs with multiple agent identities demonstrate correctly scoped personal retrieval/writes, shared contributions, and source provenance. One agent cannot receive another agent's personal records through an attribution or selection error |
| Immutable task protocol | Semantic contract, structured inputs, allowed artifacts, grader rules and completion protocol match across the policy pair |
| Selection and attribution agree | Exact memory content, ordered references and pre-call byte measurement originate from one retrieval result |
| Adapter compatibility | Matched inputs produce identical memory prompt bytes, stored transitions and shutdown requests before/after adaptation |
| Budget rejection precedes mutation | Over-limit proposed writes leave storage and cached state unchanged and produce explicit rejection evidence |
| Unsupported and absent remain distinct | Table-driven operation checks cover unsupported, empty, missing, invalid, skipped and failed outcomes |
| Historical compatibility | Copied legacy memory loads through the adapter. Inspecting original evidence is non-mutating. Existing Phase 2/3 bundles remain readable |
| Isolated reset | The operator supplies ownership of an explicit isolated root. Reset rejects protected or populated roots and deletes nothing. Fresh roots begin without inherited state |
| Recorder independence | Recording enabled/disabled yields identical selected content and planned transitions. Recording failure remains an integrity failure |
| Ordinary village retained | Offline user-participation and legacy entry-point smoke checks pass without provider calls |
| Bounded experimental scope | No calibration/held-out execution, oracle tuning or policy-performance claim is required to validate the interface |

Use development fixtures and deterministic fake provider responses for initial integration.
At least one matched integration scenario must use multiple agents with distinguishable personal
records and shared records. Verify exact contributions per recipient, source and owner attribution,
shutdown transitions, and no-persistence behavior across fresh isolated runs. A single-agent smoke
alone cannot satisfy this gate. Fake responses validate wiring and invariants, not live cooperation
or model performance. Representation and shared/private placement remain separate design choices.

Run focused tests before the full suite, compile sources, inspect representative historical bundles and
run whitespace checks. Any later paid smoke needs its own bounded plan and exact-hash approval.
Do not weaken artifact acceptance or change fixture bytes to make either policy pass.

## Incremental implementation plan

- **Unit 4B: contract and transition review, recommendations accepted.** Record the ownership,
  configuration, budget, migration, and evidence decisions below. Exact declarations and failure
  mappings are reviewed with the narrow implementation slices before coding.
- **Unit 4C: compatibility path, implementation through 4C.6B.** Introduce only the reviewed seam, adapt current memory and prove
  prompt/storage/lifecycle equivalence with focused regressions. Preserve current default behavior.
- **Unit 4D: second policy and integration.** Add no persistence, configure the policy pair and prove
  matched task/artifact/budget invariants with offline multi-agent runs, including personal/shared
  ownership and provenance. No live cooperation or policy-performance results claimed.
- **Unit 4E: acceptance audit.** Run complete checks, historical inspection and documentation review.
  Scope any live validation separately if offline evidence leaves a concrete unanswered question.

Likely later code surfaces are `village/memory.py`, `village/agent.py`, `village/chat_room.py`,
`village/config.py`, `main.py`, and narrow policy/result definitions, plus corresponding tests.
Only touch experiment schema, recorder, inspector and planning code where required by reviewed
identity/evidence changes. This list is a scoping forecast, not approval for a broad refactor.

## Decisions and next checkpoint

The Unit 4B recommendations and Unit 4D scope are accepted. Implementation through Unit 4D.B
passed Unit 4E acceptance. The final live compatibility rerun is user-accepted. Complete approved
repository stabilization and commit planning before closure and separately scoped Phase 5A design.
See the [replication report](PHASE4_LIVE_REPLICATION_REPORT.md) for the unexplained Gemini response
and the [cleanup audit](PHASE4_STABILIZATION_AUDIT.md) for the stabilization boundary.
Live validation requires a specific unanswered question and separate bounded approval.
No further runtime implementation is authorized by this checkpoint. No plugin framework is planned.

Before Unit 4B, the user requested and approved a separate Markdown organization unit. The layout
now keeps root entry points, current guidance, the Phase 3 baseline and archived records distinct.
See the [documentation index](../../README.md). Runtime implementation still requires a separate
reviewed unit. Documentation organization does not change frozen fixtures or historical evidence.

## Unit 4A.1 documentation checkpoint

The approved realignment changes only the README, roadmap, and this scope. Phase 3 certification
and its historical single-agent pilot remain unchanged. The ordinary village already supports
multi-model interaction. Live integration with formal cooperative task evaluation remains a
Phase 5A validation requirement. No interface implementation, new fixture, paid run, budget change,
or commit was authorized by that documentation unit. Unit 4B was its next design review.

## Unit 4B accepted decisions (2026-09-09)

These decisions are accepted design requirements, not implemented capabilities.

### Policy lifetime and responsibilities

Use one policy instance per session, configured with the active agent identities, policy settings,
and an explicit memory root. Stored state is private to the implementation. Small typed records
carry results across the boundary. No dependency or plugin discovery framework is needed.

| Operation | Accepted responsibility |
|---|---|
| `load` | Read state and report present, missing, invalid, or failed sources separately. Expose compatibility migration |
| `retrieve` | Return one immutable contribution for an identified recipient, containing rendered text, ordered references, and byte measurements |
| `write` | Prepare a transition from an owned observation and producer evidence, request the environment's budget decision, check stale state, and persist that exact transition |
| `consolidate` | Explicitly unsupported in both initial policies. Existing summary generation remains an environment-scheduled workflow |
| `inspect` | Read state and provenance without directory creation, migration, or provider calls |
| `reset` | Initialize a fresh, explicitly owned experimental root. Reject populated existing roots instead of deleting their contents |

Personal retrieval is restricted to its owner. Shared records are available to the configured
group. Preserve those existing boundaries without introducing speculative subgroup access control.
Provider adapters consume prepared contributions rather than interpreting storage or selecting
records. Prompt text and evidence originate from the same selection.

### Persistence and failure semantics

Within `write`, prepare the next state and measured growth before invoking a narrow environment
budget-check callback. A denied transition changes neither persistent nor cached state. Before
persistence, verify that the source still matches the prepared transition. A stale transition is
rejected without applying it. Successful persistence updates cached state and usage evidence.

Record storage failure independently from recorder failure. A write that reached disk must not
be reported as absent merely because later evidence publication failed. Unknown persistence after
an I/O failure remains unknown unless read-back establishes the actual result. Exact integration
with the recorder's integrity-stop path is part of the write implementation review.

This contract targets the existing sequential runtime. It does not promise filesystem-wide
transactions or protection against arbitrary concurrent writers. Fresh isolated roots remain a
prerequisite for controlled comparisons.

### Accepted compatibility choices

**Byte accounting:** Preserve the current memory allowance measurement in Phase 4: canonical
serialized source-reference records including content, with zero bytes for an empty reference
list. Report rendered memory text bytes separately. Do not silently replace the existing gate
with a different measurement while retaining the same numeric budget. Derive both measurements
from the same retrieval result. The full-context gate continues to measure the delivered prompt
and history.

The legacy metric includes provenance overhead. Before Phase 6, explicitly review whether it
provides comparable allowances across memory representations. Any change in measurement requires
a declared contract and comparison boundary. Phase 4 does not resolve that research-design issue.

**Migration:** Preserve explicitly observed legacy migration in ordinary use. Controlled memory
comparisons use prepared current-format copies in isolated roots so migration is outside measured
comparison execution. Preparation must preserve source evidence, leave originals unchanged, and
record the input state. Read-only inspection never migrates. The runtime preflight needed to enforce
this controlled-run boundary belongs in the integration slice.

### Configuration and evidence

Use existing `experiment.memory_policy_name` and `memory_policy_version` to select a known
implementation. Unknown combinations fail before provider construction. The current adapter is
the default. Avoid a second selector that could disagree with the manifest's declared policy.

Retain `memory_operation` and introduce an explicitly versioned policy-operation payload with
validation and inspection rules. Historical payloads remain readable without invented fields.
A top-level schema change requires a concrete compatibility need, not an automatic version bump.
Exact payload fields and mappings to existing events are reviewed before implementation.

Results distinguish completed content, completed empty selection, missing source, invalid source,
unsupported operation, declined retention, lifecycle skip, budget rejection, stale state, and
storage failure. No persistence returns a successful empty contribution, declines retention,
and skips persistence-specific generation. Skipped calls are never fabricated completed calls.

### Accepted verification boundaries

| Boundary | Proves | Does not prove |
|---|---|---|
| Policy operations against temporary files | Ownership, selection, transitions, rejection, and read-only inspection | Provider behavior |
| Prompt construction with independently specified expected output | Compatibility bytes and matching provenance | Live model compliance |
| `run_session` with deterministic provider responses | Multi-agent lifecycle, configuration switching, budgets, artifacts, and evidence | Cooperative task performance |
| Read-only historical bundle inspection | Reader compatibility without mutation | Reproduction of past provider responses |

Inspection baseline: `pytest tests/test_memory.py tests/test_config.py tests/test_main.py -q`
passed 64 tests in 0.74 seconds. `git diff --check` passed. These checks exercised the existing
implementation before any policy changes. The full suite was not rerun for the design inspection.

### Unit 4C.1 approved implementation scope

Introduce a prepared memory contribution in the current compatibility path. Select recent records
once, then derive prompt text, ordered provenance, and both byte measurements from those records.
Route current prompt construction, context measurement, and provider-operation evidence through
that contribution. Preserve existing entry points with compatibility wrappers where required.

Likely code files are `village/memory.py` and `village/agent.py`, with focused regressions in
`tests/test_memory.py` and `tests/test_agent.py`. Update this scope and living status documentation
in the same logical change. Review precise signatures before coding. This slice does not implement
the complete policy object, configuration selection, write transitions, reset, or no persistence.
Those follow as separate reviewed slices, without declaring Phase 4 complete early.

### Unit 4C.1 results (2026-09-09)

Implemented `MemoryContribution` and `prepare_memory_contribution` in `village/memory.py`.
The frozen contribution stores text and canonical reference JSON. Exporting references produces
fresh dictionaries so callers cannot mutate its nested evidence. The existing selector supplies
one ordered list, from which rendering and evidence are derived. Existing rendering entry points
remain compatibility wrappers.

All three provider adapters prepare one contribution per `generate` invocation and use it for
prompt text and primary/tool-follow-up evidence. Prompt construction and context measurement can
also accept an explicitly prepared contribution. The legacy memory byte gate remains unchanged.
`memory_rendered_bytes` separately reports UTF-8 text size in context measurements and new provider
start events. The empty-memory placeholder still renders as `No prior sessions.` (18 bytes), while
the legacy reference-based memory allowance remains zero. Schema 1.6.0 remains unchanged. This
additive provider-event field is not the full versioned policy-operation payload planned in 4B.

Verification:

- The first contribution regression failed on the missing helper, then passed after implementation.
- The prompt integration regression failed on the missing contribution argument, then passed.
- Focused memory and provider tests: 115 passed in 0.52 seconds.
- Full offline suite: 513 passed in 9.92 seconds, including ordinary user-update behavior.
- Pre-change versus post-change prompt/reference parity: 288 combinations matched exactly.
- Compilation: 54 Python files, including tests, passed.
- Certified historical inventory: 49 bundles valid, zero issues, inspected file bytes unchanged.
- A broader inspection additionally found three valid archived pre-repair bundles and one with
  `open_model_operation`. This is the preserved failure already described in the
  [Phase 2 report](../../archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md#3-defect-found-before-the-restart),
  not a new regression. Its inspected bytes also remained unchanged.
- `git diff --check` passed. No paid provider calls or commits occurred.

Limits and decisions:

- Zero-window selection retains its existing all-entry behavior. Changing that meaning requires
  a separate explicit compatibility decision.
- The helper trusts the supplied owner/state pairing. It records ownership but does not implement
  the later policy object's recipient-access enforcement.
- The current session separately calls measurement and generation with the same dictionary state.
  Each uses the shared preparation rule, but a single snapshot is not yet passed through that
  entire lifecycle. Session integration must establish that stronger invariant.
- Writes, migrations, policy selection, reset, no persistence, and communication rules are unchanged.
- Prompt bytes match the parity corpus, but the prompt-builder source hash changes with its source.
  Previously created paid plans must not be reused across this source-state change.

Next checkpoint: propose the smallest session-owned compatibility-adapter slice, including how
one prepared contribution reaches both the budget check and provider call. Review its ownership
and startup failure behavior before implementation. Persistence transitions remain a separate slice.

## Unit 4C.2 approved scope: session-owned retrieval

Status: approved and implemented. Results and limitations follow this scope. This scope follows inspection of
`ChatRoom._generate_with_budget`, `_run_loop`, `run`, `main.run_session`, and the provider
`generate` signatures after Unit 4C.1.

### Evidence and bounded sequence

`ChatRoom._run_loop` currently selects the personal dictionary by agent name and passes it with
shared state to `_generate_with_budget`. That helper passes dictionaries separately to measurement
and generation. Each now prepares internally consistent contributions, but the same snapshot does
not cross both calls. Provider `generate` methods do not yet accept a prepared contribution.

Memory loading occurs before provider construction in `main.run_session`. The load block catches
recorder errors, but ordinary load failures do not use the provider-startup finalization helper.
That helper specifically records provider failure, so it cannot honestly be reused unchanged for
memory errors. During conversation, generic exceptions enter provider retries. The session's
`finally` path normally runs summary generation and memory writes even after an error.

Proposed sequence:

- **4C.2:** session-owned retrieval and contribution forwarding, including retrieval-failure routing.
- **4C.3:** known-policy selection, source validation, startup-failure finalization, and the accepted
  controlled-run migration boundary before provider construction.
- **4C.4:** policy-owned prepared writes with budget checks and persistence evidence.

Each slice requires approval. This ordering does not defer failure handling for operations that a
slice introduces. It avoids claiming a complete policy adapter before startup and writes use it.

### Proposed retrieval boundary

Introduce a small `StructuredMemoryContext` compatibility component in `village/memory.py`.
Construct it once per session from the active agent IDs, loaded personal/shared state, history
window, and explicit memory root. It takes an independent snapshot of loaded state rather than
retaining caller-owned mutable dictionaries. This is a transitional read component, not a second
persistent store or a new policy framework. Current memory changes happen during shutdown, after
conversation retrieval is finished. The later write slice must bring state transitions and
retrieval under the same owner rather than retaining duplicate mutable state.

Proposed public method:

```python
def retrieve(self, agent_id: str) -> MemoryContribution:
    ...
```

The component checks active-roster membership and chooses that identity's personal records plus
group records internally. Callers cannot provide an arbitrary personal dictionary to this method.
Missing personal/shared sources remain normal empty inputs. Invalid container structure fails
explicitly instead of being treated as empty. Concrete validation rules must preserve optional
legacy entry fields and the existing fallback rendering behavior.

Add a recipient identity to prepared contributions, then reject a contribution bound to another
agent before measurement or generation. This guards accidental cross-agent forwarding. It is not
a security boundary against arbitrary code constructing false records inside the process.

### Turn and provider flow

After the existing purpose-budget check, retrieve once for the conversation agent. Pass that
exact object to both `measure_context_bytes` and `generate` through a `memory_contribution`
keyword argument. All three provider implementations consume it without preparing again. Tool
follow-ups reuse it. Legacy direct calls without a contribution continue to prepare from their
existing dictionary arguments, preserving external entry points.

For shutdown purposes, pass an explicit empty contribution and preserve the existing separation
from conversation memory, task context, completion controls, and repair instructions. Normalize
purpose-dependent prompt arguments before both measurement and generation, so the pre-call check
measures the prompt that will actually be sent. This must not add task-facing instructions to
shutdown calls or change the provider request bytes for matched existing shutdown inputs.

Do not add a cache between independent calls or use object identity heuristics to recover an earlier
selection. Snapshot lifetime follows the explicit call path. Direct `ChatRoom` construction with
loaded dictionaries remains supported by creating the same context component internally.

### Accepted failure decision

The user approved stopping both ordinary and formal sessions on invalid memory, unknown recipients, or
retrieval failures. Do not retry these failures as provider/network failures. Do not silently
continue with empty memory. Suppress further provider calls and memory writes, while closing logs
and finalizing available evidence with explicit skipped shutdown stages. Missing sources remain
normal first-run states.

Use the existing runtime-error classification with a memory-specific operation/error description
rather than claiming provider failure or budget exhaustion. If the recorder itself fails, preserve
its existing integrity-stop behavior and do not claim successful finalization.

The user distinguished unexpected implementation errors from deliberate experimental memory loss.
Unexpected errors stop the run while preserving prior evidence. Automatic fallback is not enabled.
The rule is implemented for session snapshot and retrieval errors in this slice. Disk-load failure
finalization remains in 4C.3, and persistence failures remain in the write slice.

### Files and acceptance evidence

Expected production files: `village/memory.py`, `village/chat_room.py`, and `village/agent.py`.
Expected tests: `tests/test_memory.py`, `tests/test_agent.py`, `tests/test_chat_room.py`, and
`tests/test_experiment_pilot.py` for the existing scripted agent's expanded interface. Update the
README, roadmap, and this scope with implemented results. `main.py` startup integration belongs
to 4C.3, not this slice. Any additional necessary file change must be justified before expansion.

Acceptance checks:

1. Two agents receive distinguishable personal records and the same shared records, with exact
   owner/source evidence. Unknown recipients and cross-agent contributions fail before provider use.
2. A source dictionary mutation after snapshot creation cannot change measured or sent memory.
   Exact SDK request text matches recorded prompt text and the budgeted memory contribution.
3. Over-budget contributions cause zero task-facing provider calls. Empty contributions preserve
   the legacy zero reference-byte allowance and 18-byte rendered placeholder.
4. Shutdown calls retain their existing prompt bytes and exclude task/repair controls, with
   measurements reflecting those exact requests.
5. Failure-path tests follow the user's selected rule and demonstrate explicit shutdown outcomes.
6. Ordinary interaction, candidate approvals, strict artifacts, source-bound reuse, and the
   scripted five-step development path retain their existing behavior.

Test at the context component, real provider adapters with SDK boundaries replaced, and session
execution with deterministic responses. These checks establish wiring and attribution, not live
cooperation or memory-policy performance. Run focused checks before the full suite, compile,
inspect the certified historical bundle inventory read-only, and run `git diff --check`.

Non-goals: no new policy, subgroup permissions, concurrent writes, persistence redesign, budget
increase, zero-window reinterpretation, held-out execution, paid calls, or commits.

### Unit 4C.2 results (2026-09-09)

`StructuredMemoryContext` owns an independent snapshot of loaded state and retrieves by active
agent identity. It chooses the recipient's personal records and group records internally.
`MemoryContribution.recipient_id` is checked by the agent before measurement or generation.
An unknown recipient, malformed container or collection, or cross-agent contribution raises a
bounded `MemoryContextError`. Missing sources and omitted optional entry labels remain supported.

`ChatRoom` retrieves after the purpose-budget check, then passes the same contribution object to
both measurement and generation. All three provider adapters accept it without reselection and
reuse it on tool follow-ups. Existing direct calls without a contribution retain their legacy
preparation path. Session dictionaries remain in use only for the unchanged shutdown write path.

Shutdown receives an explicit empty contribution. Completion/task/repair controls are normalized
before measurement as well as generation. The existing provider prompt bytes are preserved, while
the gate no longer includes conversation completion text that shutdown generation would discard.
This corrects measurement, without increasing budgets or changing task-facing acceptance.

Unexpected snapshot/retrieval failures bypass provider retries, end the session as `runtime_error`,
and suppress further provider calls and memory writes. A failed memory event records the snapshot
or retrieval stage, with bounded metadata rather than raw memory content. Completed model events,
usage, and committed turns remain available. Unreached shutdown stages are explicitly skipped.
Recorder failures retain the integrity-stop path rather than claiming successful finalization.

Verification:

- The recipient-snapshot test failed before the context existed, then passed.
- The cross-agent forwarding test failed before recipient checking, then passed.
- The session failure regression first demonstrated retries and fallback writes after malformed
  memory. It now proves stopping with preserved evidence, without those calls or writes.
- Focused memory, provider, session, and scripted-pilot tests: 192 passed in 1.46 seconds.
- Full offline suite: 529 passed in 9.98 seconds.
- Compilation: 54 Python files passed.
- Prompt/reference compatibility corpus: all 288 cases still match the pre-4C.1 baseline.
- Certified historical inventory: 49 valid bundles, zero issues, inspected bytes unchanged.
- `git diff --check` and documentation link checks passed.

New integration coverage includes two agents with distinct personal records, mutation of the
caller's state between measurement and generation, actual byte-budget rejection before provider
use, exact shutdown prompt measurement, malformed states, and error stops in both ordinary and
formal budget modes before the first turn and after one completed turn. Provider SDKs were
replaced with deterministic responses. These are offline guarantees, not live cooperation results.

Limits: disk-load errors before `ChatRoom` exists still need the separately scoped 4C.3 startup
handling. Current migration and writes remain unchanged. The read snapshot is a transitional
component, not a complete replaceable policy. No no-persistence implementation, automatic backup,
paid call, fixture change, or commit was introduced. Existing dirty changes remain preserved.

### Future research: memory unavailability and per-agent backup

The user identified loss of memory access and alternative backup memory as relevant cooperative
research questions. A future condition may deliberately remove one agent's memory access and
allow a declared alternative while other agents retain their original memory. This is distinct
from an unexpected implementation error and must not occur silently in baseline comparisons.

Scope the affected agents, personal/shared sources, onset and duration, agent notification,
permitted recovery, backup initialization, and return-to-primary behavior before execution.
Record which policy supplies each contribution, the reason and timing of switching, memory
provenance, additional costs, and task outcomes. Control information availability so a backup
cannot introduce facts or grader information unavailable to the declared condition. Compare with
appropriate uninterrupted and no-backup conditions under a predeclared protocol.

No fallback interface or fault-injection machinery is implemented now. Bring this question into
cooperative task and comparison scoping after the basic policy contract and baselines exist.

## Unit 4C.3 approved scope: policy selection and validated startup

Status: approved and implemented. This scope was grounded in the 529-test Unit 4C.2 baseline.
Implementation results and limitations follow below.

### Outcome and decisions

A valid session reaches provider construction only after its declared policy is resolved and
all requested memory sources are loaded and validated. A memory startup failure leaves bounded,
truthful terminal evidence when a recorder has been created. Policy resolution and provider-free
planning do not load credentials, construct providers, or read persistent memory.

Use an explicit resolver for the existing `memory_policy_name` and `memory_policy_version` pair.
Only `phase2a-structured` / `1.0` is executable in this slice. The resolver supplies the current
compatibility context, rather than accepting arbitrary labels while always running structured
memory. Unknown names and versions fail preflight before memory access or provider construction.
Historical manifest readers continue accepting their recorded identities. No persistence is still
reserved for Unit 4D and is not represented by an unimplemented selector entry.

Resolve configuration before creating a run bundle. A rejected unknown policy is a configuration
error, not a fabricated executed run. Once a valid configuration has a recorder, memory loading
failures must finalize that bundle. The provider-free pilot planner uses the same pure resolver so
it cannot produce an executable plan for an unsupported policy. Source changes still invalidate
previous plan approval. No paid plan is executed in this slice.

### Loading and validation

Keep ordinary missing sources distinct from present empty sources and invalid files. Parse
requested personal/shared files without exposing their contents in errors. A present empty JSON
object remains an empty state, not an absent source. Recognized structured collections retain
optional entry fields and current fallback rendering. Reject malformed JSON, invalid collections,
and unsupported file shapes rather than silently returning missing memory. Duplicate JSON keys
must be rejected rather than silently choosing one value. Session counters, when present, must
be nonnegative integers rather than booleans or strings because shutdown increments them.

Reuse the 4C.2 validation rules through a shared helper instead of maintaining independent load
and retrieval validators. Validate all active personal sources and shared state before constructing
providers. The successful context snapshot is passed to `ChatRoom`, which must verify its active
roster, selection settings, and root agree with the session. Direct `ChatRoom` construction still
supports dictionary inputs through its compatibility path. Avoid re-reading or reselecting the
loaded state to construct a second context at normal startup.

The environment still retains loaded dictionaries for the existing shutdown write path. This is
an explicit transitional boundary, not full policy ownership of writes. Unit 4C.4 will remove that
division when transitions move behind the policy. Do not add a general loader plugin system.

### Controlled migration boundary

Use the existing explicit `run_plan is not None` boundary to identify controlled formal execution.
Disabling user input alone does not make an ordinary village session a controlled experiment.
Require an explicit isolated memory root for controlled execution, rejecting the normal project
memory root after path resolution. Missing files in that root are valid first-run states.

For controlled execution, inspect all requested source shapes before any migration or source write.
Reject a legacy personal file with a clear preparation-required error and unchanged source bytes.
Do not migrate it during the measured run. This check applies to every active personal source,
so encountering a later legacy file cannot leave earlier sources partly migrated. Continue from
the validated state rather than calling a mutating loader after the check.

Ordinary use preserves recognized legacy migration through the existing adapter path, with explicit
before/after evidence. Do not promise rollback of an earlier ordinary migration if a later source
fails. A separate prepared-copy workflow may be scoped when an experiment needs legacy input.
This slice enforces the boundary but does not add an unrequested migration command or rewrite any
historical memory or bundle.

### Startup failure evidence

Extend the existing startup finalization helper with an explicit failure stage and termination
classification. Preserve provider-construction failures as `provider_failure`. Memory validation,
load, or controlled-migration rejection uses `runtime_error`, with zero completed rounds and all
unattempted shutdown stages skipped. Record source identity, operation/failure category, and a
bounded locally authored explanation, not arbitrary parser messages or stored memory text.

No provider construction, paid call, fallback summary, or memory write follows a failed memory
preflight. Preserve evidence already emitted for prior source reads. A recorder failure remains
an integrity stop, without claiming a complete finalized bundle or retrying failed publication
through a hidden path. Raise `SessionStartupError` for programmatic callers after recording the
available outcome. CLI handling remains a concise failure message and nonzero exit.

### Expected files and verification

Production surfaces: `village/memory.py` for policy resolution and validated loading,
`main.py` for startup sequencing and honest finalization, `village/chat_room.py` for receiving
and checking the already validated context, and `scripts/run_phase3_pilot.py` for pure planning
validation. Update the policy-field documentation in `village/config.py` if its description still
calls these fields labels. No top-level schema change is proposed.

Tests: `tests/test_memory.py`, `tests/test_main.py`, `tests/test_chat_room.py`, and
`tests/test_run_phase3_pilot.py`, plus corresponding living-documentation status updates. Narrow
shared test helpers may change only where these interfaces require it.

Acceptance checks:

1. Unsupported policy names/versions stop before provider construction and memory access. Pure
   planning rejects the same pairs without loading credentials or inspecting memory contents.
2. Missing, present empty, structured, legacy, malformed, and unsupported memory sources have
   explicit outcomes. Active sources are validated before any provider is constructed.
3. Ordinary legacy migration remains compatible and observed. Controlled execution rejects legacy
   input with unchanged files, including when it is the last source checked.
4. Controlled runs cannot default to normal project memory. Fresh explicit isolated roots work.
5. Memory startup failure leaves an inspectable finalized bundle when recording succeeds, with
   correct runtime termination, skipped shutdown, zero provider usage, and no invented artifact.
6. Provider initialization failures retain their existing classification. Recorder failures do
   not falsely report complete evidence.
7. The successfully loaded context reaches the session without a second load or substituted owner
   mapping. The existing two-agent snapshot and provider-evidence guarantees remain intact.

Run focused checks first, then the full offline suite, Python compilation, read-only inspection of
the 49 certified historical bundles, provider-free planning validation, documentation links, and
`git diff --check`. No paid execution is required. Preserve the current dirty worktree and frozen
fixtures. Backup memory, fault injection, prepared writes, new policies, and commits are non-goals.

### Unit 4C.3 results (2026-09-09)

`resolve_memory_policy` selects only `phase2a-structured` version `1.0`. Unsupported identity pairs
fail configuration preflight before memory access or run creation. Provider-free pilot planning
uses the same resolver. Historical readers retain their existing policy metadata compatibility.

Startup loading now uses strict JSON parsing and shared structured-state validation. Missing files,
present empty objects, and valid empty collections remain distinct. Duplicate keys, invalid JSON,
non-object roots, unsupported shapes, invalid counters, and malformed collections fail explicitly.
Recognized ordinary legacy memory still migrates with before/after evidence. Present empty personal
objects no longer pass through migration as if they were absent.

A formal `run_plan` selects controlled loading. It requires an explicit root outside normal project
memory and rejects source paths resolving outside that isolated root. Controlled loading validates
the parsed snapshot without re-reading it through a mutating loader. Legacy input is rejected
unchanged, including when it occurs late in the active roster. Missing sources are permitted and a
fresh controlled root is not created merely by loading. Ordinary autonomous village sessions still
use ordinary loading, independent of whether user input is enabled.

`main.run_session` builds and validates the context before provider construction and passes it to
`ChatRoom`. The handoff verifies recipient roster, history window, and resolved root. Normal startup
does not reconstruct the context from a second load. Direct room construction remains available.

Memory startup failures finalize an existing bundle as `runtime_error` with zero provider usage
and explicit skipped-shutdown events and lifecycle outcomes. Provider-construction failures retain
`provider_failure`. Memory errors use bounded local messages. Recorder failures propagate without
claiming successful terminal evidence. Configuration rejection before recorder creation does not
fabricate an executed run.

Verification:

- Policy-resolution and startup-failure regressions failed before implementation, then passed.
- Inspection initially exposed missing supporting shutdown events. The implementation now emits
  them, preserving the inspector's requirements.
- A source-symlink regression exposed an isolation bypass and now passes after containment checks.
- Focused memory, startup, session, and operator tests: 148 passed in 4.19 seconds.
- Full offline suite: 553 passed in 10.30 seconds.
- Compilation: 54 Python files passed.
- Certified historical inventory: 49 valid bundles, zero issues, inspected file bytes unchanged.
- Provider-free planning CLI passed with the existing $0.80 declared maximum and $1.25 ceiling.
  No provider clients were constructed or live runs executed. The final diagnostic plan is local
  under `/tmp/village-phase4c3-final-plan-20260909/`; it is not approved for execution.
- Documentation links and `git diff --check` passed.

Limits: controlled-root checks are preflight checks for the existing sequential runtime, not a
filesystem security boundary against concurrent external mutation. Ordinary migration is not a
transaction across files and an earlier migration is not rolled back after a later source fails.
No standalone migration-preparation command was added. The environment still owns the legacy
shutdown dictionaries and write path until 4C.4. No new policy, backup-memory fallback, budget
increase, fixture change, paid call, or commit was introduced. Existing dirty work was preserved.


## Unit 4C.4 approved scope and results (2026-09-09)

The user approved policy-owned prepared writes, existing budget authorization, stale-source rejection,
atomic replacement of individual memory files, and separate storage and recording outcomes. This
unit follows 4C.3 startup validation and brings shutdown state transitions under the same owned
context used for retrieval. The earlier per-unit limitations above describe their historical checkpoints.

`StructuredMemoryContext.write` copies accepted observations and freezes the source's canonical hash,
next-state JSON, exact serialized UTF-8 bytes, and proposed growth before asking the environment's
budget callback. Personal writes require an active owner. Shared writes have no personal owner.
The environment retains lifecycle and budget authority. It no longer constructs a second memory
state or retains independent shutdown dictionaries. The policy also supplies the next session count.
The public `save_personal` and `save_shared` compatibility entry points use this persistence path.

The canonical-JSON positive-growth calculation is unchanged, including the logical empty baseline
used for missing or empty state. Serialized file length is not substituted for that budget metric.
Budget rejection leaves storage and cache unchanged. A changed, deleted, newly present, or malformed
source cannot silently replace the prepared source. Source identity is canonical JSON identity,
so whitespace-only file reformatting does not create a different logical memory state.

Persistence writes the prepared bytes to a unique temporary sibling, flushes and synchronizes it,
and replaces the destination with `os.replace`. Confirmed persistence updates the policy cache and
charges growth before publishing memory or shutdown success. A recording failure propagates through
the existing integrity stop. Persisted memory and local usage remain preserved, without claiming a
successfully finalized bundle or rolling memory back.

Write events retain the existing type, provenance and hash fields, with additive `write_outcome`,
`persistence`, `growth_bytes`, `proposed_growth_bytes`, and `accounting_status`. Preparation,
authorization, stale-source, storage, and accounting failures are distinct from budget rejection.
Storage results distinguish unchanged, persisted, and unknown. Unknown growth is null, not zero.
After an I/O error, read-back can
establish unchanged source state or the exact prepared replacement bytes. Identical pre-existing
state alone does not establish a new persistence operation. Callback errors emit failure evidence.
If accounting fails after replacement, storage remains recorded as persisted and accounting failed.

Unexpected write failures stop subsequent model calls and memory writes. With a working recorder,
the session finalizes as a runtime error with a failed write stage and later stages skipped. There is
no fabricated retrieval error for a write failure. A failed recorder cannot promise final evidence.

Verification:

- The budget-rejection test failed before the write seam existed, then passed.
- A failed no-op replacement initially claimed persistence. Its regression now passes with unchanged
  state. Authorization/accounting callback regressions initially escaped without write evidence and
  now pass with explicit failures.
- Focused memory and session tests: 135 passed in 1.30 seconds.
- Full offline suite: 574 passed in 10.29 seconds.
- Compilation: 54 Python files passed.
- Certified historical inventory: 49 valid bundles, zero issues, inspected file bytes unchanged.
- All 32 local links in the three updated living documents resolve. `git diff --check` passed.
- Provider-free pilot planning passed with the unchanged $0.80 declared maximum and $1.25 ceiling.
  Plans are diagnostic only and are not approved for execution.
- The three normal memory files retain their preceding checkpoint hashes.
- OS-boundary failure injection covers replacement failure, replacement followed by an error,
  unreadable read-back, and recorder synchronization failure after persistence.
- Two-agent ordinary and formally budgeted sessions prove that a failed first write suppresses later
  summaries and shared writes, while preserving inspectable evidence when recording works.
- The session-counter fixture now seeds its backing files to match its supplied startup snapshot.
  It continues to prove use of the highest active counter, without bypassing stale-state checks.
- The interactive entry point passed with provider execution and credential loading stubbed and
  participation enabled in the in-memory configuration. Saved `user_input_enabled` is false and
  remains unchanged. An earlier `main.py --help` probe reached its interactive prompt and ended at
  EOF before provider construction. This entry point does not implement a help argument.

Limits and boundary:

Atomic replacement covers individual files in the existing sequential runtime. It does not promise
multi-file transactions, concurrent-writer exclusion, or power-loss durability of directory metadata.
Already completed personal writes are preserved if a later agent's write fails. Temporary-file cleanup
is best effort when the filesystem itself fails. A callback failure can leave accounting uncertain,
which is reported explicitly rather than treated as a clean completed run.

The new write fields are additive observations in schema 1.6.0, not certification of the future full
policy-operation evidence contract. Inspection, reset, consolidation support declarations, the complete
six-operation interface, and the second policy still need their reviewed slices. No new dependency,
budget increase, task-fixture change, paid call, automatic backup policy, or commit was introduced.
The existing dirty worktree and historical bundles were preserved.


## Unit 4C.5 approved scope and results (2026-09-09)

The user approved read-only operator inspection, explicit fresh-root initialization, and unsupported
consolidation declarations. These are methods on the existing structured adapter with immutable
result records. This unit does not add automatic lifecycle calls or alter startup and shutdown.

### Operator behavior

`StructuredMemoryContext.inspect(agent_ids, memory_root=...)` requires an explicit root and returns
an immutable tuple of personal-source reports in requested order, followed by shared memory. It reads
disk state without refreshing a session cache, creating directories, or invoking migration. It can
inspect ordinary memory as well as experimental roots. This is an operator API, not a new tool or
permission granted to task-facing agents.

Each `MemorySourceInspection` identifies the source path, scope and personal owner. Status distinguishes
missing, empty, structured, legacy, invalid, and unreadable. Readable sources retain their exact byte
SHA-256. Valid sources also retain canonical state identity and detached state access. Current-format
records carry existing item provenance with unknown producer run IDs left unknown. Legacy state remains
legacy, without invented migrated reflections. Invalid readable content keeps its byte identity but is
not exposed as validated state. Errors use locally authored messages rather than source text.

Inspection continues after invalid or unreadable individual sources. Duplicate JSON keys, malformed
collections, invalid counters, non-object roots, invalid UTF-8, non-finite values, and parser depth
failures are reported as invalid. Personal identities cannot escape their root or collide with shared
memory. File aliases resolving outside the requested root are reported unreadable without reading their
target. Returned state and references are detached copies, so caller mutation cannot alter the report.

`StructuredMemoryContext.reset(memory_root=...)` requires an explicitly requested experimental root.
It returns created for a newly initialized directory, already_empty for an existing empty directory,
rejected for an unsuitable root, or failed for an I/O failure. It rejects normal memory, descendants
and ancestors of normal memory, populated directories including hidden files, non-directories, and
root symlinks. It deletes nothing and does not replace an existing context's cache. The explicit
operator request supplies ownership for this first implementation, without adding a root registry.

`context.consolidate()` returns an immutable unsupported result without storage access or model calls.
It does not substitute retrieval or the existing environment-scheduled summary workflow. Reset and
consolidation share a small `MemoryControlResult` record with operation, status, root and reason.

### Verification and limits

- Each new operation had an initially failing interface regression, then passed after implementation.
- A deeply nested JSON regression exposed loss of the complete inspection report through an uncaught
  parser depth error. It now passes with an invalid personal source and a valid shared-source report.
- Focused memory suite: 110 passed in 0.11 seconds.
- Full offline suite: 610 passed in 10.16 seconds.
- Compilation: 54 Python files passed.
- Certified historical inventory: 49 valid bundles, zero issues, inspected file bytes unchanged.
- All three normal memory files retain their preceding checkpoint hashes.
- Direct public-API smoke passed with synthetic temporary files, without mocks or providers.
- All 32 local links in the three living documents resolve. `git diff --check` passed.

These operations return local results. They do not yet emit a versioned policy-operation event
contract, and startup still constructs the policy after external loading. Unit 4C.6 must review those
remaining boundaries before the second policy is introduced. Source inspection is per file, not a
transactional snapshot across files. Root checks do not exclude concurrent external mutation. A failed
nested directory creation may leave newly created parent directories, which are not silently removed.

Only `village/memory.py`, its tests, and the three living status documents changed in this unit.
No runtime lifecycle wiring, task fixtures, budgets, provider calls, dependencies, or commits changed.
Existing dirty work and historical evidence were preserved. The ordinary interactive workflow remains
available through its existing configuration and regression coverage.


## Unit 4C.6A approved scope and results (2026-09-09)

The user approved splitting 4C.6 into startup-interface integration (4C.6A) and a separately reviewed
versioned-evidence unit (4C.6B). This unit moves source declaration and startup loading behind the
selected policy without changing event schemas, task semantics, or existing storage behavior.

`StructuredMemoryContext.requested_sources(agent_ids, memory_root=...)` declares personal and shared
paths without reading files or creating directories. Manifest construction uses the class returned by
the existing pure policy resolver to obtain this declaration. Only the structured policy is registered.

`StructuredMemoryContext.load(...)` performs the existing observed loading, constructs the owned
context, validates it, and returns that initialized instance. The structured adapter retains `load_all`
internally. Ordinary migration and controlled-run rejection of legacy or non-isolated input preserve
their prior behavior. Existing module-level compatibility loaders remain available.

`main.run_session` resolves the policy, creates the manifest and recorder, and calls the selected
policy's loader before constructing providers. It no longer calls the structured loader directly or
passes loaded dictionaries into `ChatRoom`. The same initialized policy reaches room construction,
where roster, window, and root consistency checks remain intact. Manifest construction also resolves
the class independently through the same pure lookup so standalone manifest callers retain the same
source declaration behavior. Neither resolution reads memory or constructs providers.

The room's `memories` argument is now optional and is used only when no policy was supplied. Existing
explicit dictionary callers remain supported. Omitting both inputs is a memory-context error, not an
implicit empty-memory condition. As with other direct-construction memory errors, the room defers the
error into `run` so available evidence can be finalized and provider calls and writes are suppressed.

Verification:

- Source declaration and policy-loading interface regressions failed before implementation and passed
  after the new entry points were introduced.
- A missing-input regression exposed an implicit empty context after making `memories` optional.
  It now passes with an explicit memory failure before model work.
- Focused memory, startup, and room tests: 193 passed in 1.57 seconds.
- Full offline suite: 615 passed in 10.28 seconds.
- Compilation: 54 Python files passed.
- Certified historical inventory: 49 valid bundles, zero issues, inspected bytes unchanged.
- All three normal memory files retain their preceding checkpoint hashes.
- All 32 local documentation links resolve. `git diff --check` passed.
- Provider-free pilot planning passed with the existing $0.80 declared maximum and $1.25 ceiling.
  Its temporary plan is diagnostic only and is not approved for execution.
- A two-agent room regression proves use of the supplied loaded instance without a dictionary or
  reload, preserving private ownership and the loaded snapshot despite a later disk edit.
- Ordinary legacy migration retains its before/after hash evidence through the policy factory.
  Controlled loading rejects the same legacy input unchanged.
- Existing startup ordering, one-loader-call, isolation, failure-finalization, interactive wiring,
  and dictionary-compatibility regressions remain passing. Wiring expectations were updated for
  explicit migration arguments and removal of dictionaries from the normal room call.

No second policy, new dependency, event-schema change, budget change, task-fixture change, paid call,
or commit was introduced. Existing dirty work was preserved. The new factory still implements only
the structured policy. This does not certify the remaining common evidence contract or establish a
memory-policy comparison. 4C.6B must review exact payload fields, lifecycle records, strict validation
requirements and historical compatibility before any evidence-format implementation.


## Unit 4C.6B approved contract and results (2026-09-10)

The approved unit introduces experiment schema `1.7.0` with required manifest memory-evidence version
`1.0`. Historical schema versions through `1.6.0` retain their original readers and validation rules.
Frozen Phase 3 fixture manifests remain unchanged at `1.6.0`. Synthetic tests that manually construct
historical Phase 3 records now declare that version explicitly. Current runtime integration tests
exercise `1.7.0`, including the provider-free scripted development sequence.

The existing `memory_operation` event now has `payload_version`, `phase`, and a shared operation ID
for its start and terminal records. Operation type, scope, purpose, actor and declared policy must
agree. Loads are observed per source, including compatibility migration. Missing state is distinct
from present empty state and failed loading. Read-only inspection additionally distinguishes empty,
structured, legacy, invalid, unreadable and missing sources with outcome-appropriate identities.
Ordinary startup no longer creates an unnecessary directory during reads. Writes create storage only
after their durable start. Compatibility save helpers observe potentially mutating source loads first.

Successful retrieval records the exact contribution text and SHA-256, ordered item references,
canonical reference bytes, rendered bytes, recipient and content/empty selection. The same immutable
contribution passes through context measurement, prompt construction and provider recording.
Provider-start evidence links to the preceding successful retrieval and repeats its exact text,
references and byte count. Tool follow-ups retain that contribution and require a preceding matching
parent. Context-budget rejection records the retrieval identity even when no provider call follows.
Shutdown preserves the existing `No prior sessions.` rendering with an explicit lifecycle omission.
This omission cannot carry arbitrary memory text. Evidence establishes prompt delivery, not faithful
model reasoning or proof that a model used the memory.

Write evidence keeps preparation, budget rejection, stale state, authorization failure, storage
failure and accounting failure distinct. Persistence is unchanged, persisted or unknown. Unknown
persistence requires unknown growth. Confirmed growth must match the prepared proposal. Accounting
and cache updates precede terminal recording, so a subsequent recorder failure cannot erase already
persisted memory or its local accounting. A failed evidence sink stops further recording and runtime
work, preserving the available prefix rather than claiming a finalized valid bundle.

Both EventRecord validation and the live recorder reject contradictory evidence before authorizing
later work. The recorder validates relationships against previously synchronized events. The
independent read-only inspector checks pairing, ordering, policy identity, recipient ownership,
retrieval application and follow-up links. Open operations are reported in interrupted bundles and
are errors in finalized bundles. Nested inspection JSON rejects duplicate keys and nonfinite values.

`inspect`, `reset` and `consolidate` accept an optional external versioned recorder. They never create
a run bundle themselves. The recorder must be outside the target memory root, so inspection does not
write into inspected storage. An explicitly supplied historical recorder is rejected instead of
silently omitting requested operator evidence. Unrecorded operator use remains available.

Implementation touches schema, recorder, inspector and artifact-reader version allowlists, memory
operations, agent application evidence, room retrieval/context gates, startup manifest construction,
and their regression tests. It adds no dependency, provider, policy or policy-comparison result.
The existing interactive room and optional human participation remain available.

Verification:

- Focused schema, recorder, inspection, historical-reader, memory, adapter, room and startup suite:
  388 passed in 2.55 seconds. Full offline regression suite: 646 passed in 10.53 seconds.
- New evidence suite: 30 passed, including all six operations, lifecycle corruption, invalid claims,
  failed starts before effects, external operator sinks and malformed nested inspection JSON.
- All three real provider adapters were exercised with mocked SDK responses and a tool follow-up.
  Recorded prompts matched actual SDK request prompts and retained the same retrieval contribution.
  These checks made no provider or network calls.
- Independent read-only review found and helped close start-before-effect, validation and linkage
  gaps. Its final targeted re-review passed 30 evidence tests with no remaining blocker in that scope.
  The primary agent also added an offline forged-parent regression after that review.
- Compilation: 55 Python files passed. Certified historical inventory: 49 valid bundles, zero issues,
  with inspected bytes unchanged. All three normal memory files retain their prior checkpoint hashes.
- All 32 local documentation links resolve. `git diff --check` passed.
- Provider-free five-step Haiku planning passed without constructing provider clients. It retains
  the $0.80 declared maximum and $1.25 ceiling. The temporary plan under
  `/private/tmp/4c6b-provider-free-plan/` is diagnostic, predates this final documentation update,
  and is not approved for execution.

This is an offline implementation checkpoint, not Phase 4 certification. Only the structured policy
is registered. No live-provider validation, second policy, held-out comparison, fixture tuning,
ordinary-memory content edit, commit or external transmission was performed. Paired records and
repeated exact contributions add local evidence bytes. This unit does not benchmark that overhead.
Historical evidence remains subject to the guarantees of its recorded version.


## Unit 4D.A approved scope and results (2026-09-10)

The user approved two steps: standalone no-persistence operations and evidence in 4D.A, followed by
configuration, shutdown and matched cooperative integration in 4D.B. This checkpoint completes only
4D.A. The current runtime selector deliberately continues to reject `no-persistence`.

`NoPersistenceMemoryContext` is a separate concrete class in `village/memory.py`. It stores only the
recipient roster, window configuration and scoped root identity. It does not inherit the structured
policy or retain offered observations. It adds no dependency, registry framework or alternate
conversation-history mechanism. Current history and allowed artifacts remain environment-owned.

| Operation | Implemented standalone behavior |
|---|---|
| `requested_sources` | Empty list. Existing files are not policy inputs |
| `load` | Validate an empty session-owned instance, with paired session-level evidence. No inherited-content reads, migration or directory creation |
| `retrieve` | Validate the recipient, return `No prior sessions.`, empty references, zero reference bytes and 18 rendered bytes. Observed retrieval records explicit disabled retention |
| `write` | Validate the destination owner/scope, then report `policy_declined`. No proposal, no retention, no budget callbacks, zero actual growth and unchanged storage |
| `inspect` | Return a policy-level `MemoryInspectionResult` reporting `retention_disabled` and no managed sources. This does not assert that the supplied directory is empty |
| `reset` | Use the shared safe root initializer, preserving rejection of populated, linked or normal-memory roots. Never delete files |
| `consolidate` | Explicit unsupported result without substituting generation or retention |

Structured inspection retains its existing tuple of source reports. The additional policy-level
inspection record avoids inventing a missing source when the policy manages no files. Standalone
inspection requires an explicit root and any supplied recorder remains outside the target root.
Reset is an explicit operator action, not an automatic side effect of loading the policy.

Schema `1.8.0` requires memory-evidence `1.1`. It adds explicit disabled-retention load/inspection
outcomes and policy-declined writes. A declined write has no proposed growth or before/after state
hashes, zero actual growth, no written references and accounting `not_applied`. Failure payloads
cannot carry successful outcomes or retained contributions. Invalid configuration or operator input
produces paired failure evidence when the sink is usable. Recording failure prevents further work.

The current runtime writer stays at schema `1.7.0` with evidence `1.0`. New validation dispatch is
explicitly versioned. A regression protects the old reader's treatment of policy names as metadata,
so introducing executable no-persistence semantics does not retroactively reinterpret old records.
The new policy itself rejects old or mismatched recorders. Schema 1.8 operation relationships retain
the live recorder's attribution checks and the inspector's envelope-version checks.

Implementation changed `village/memory.py`, schema and recorder/inspector version handling, the
historical artifact-reader allowlist, schema-version tests and the new standalone policy tests.
The root initializer was extracted as a shared helper, with structured reset behavior preserved.
No runtime selector registration, agent adapter, room shutdown, startup writer, configuration default,
frozen task fixture or experimental budget was changed in this unit.

Verification:

- Standalone policy tests: 28 passed. Tests cover all six operations, unread invalid inherited files,
  explicit non-retention, safe reset, recording independence, start-recording failures, invalid
  recipients, rejected contradictory outcomes, linked provider evidence and historical version rules.
- Focused policy, schema, recorder, inspection and historical-reader suite: 254 passed in 1.52 seconds.
- Complete offline suite: 674 passed in 10.57 seconds.
- Independent read-only review identified failure-payload contradictions and an inspection-failure
  recording gap. Both were reproduced and repaired. Its targeted re-review passed 27 standalone
  tests with no remaining blocker. The primary agent subsequently added the old-metadata reader
  regression and restricted the new policy-specific meanings to evidence 1.1. A final independent
  check verified that version isolation and passed all 28 standalone tests.
- Compilation: 56 Python files. Historical inventory: 49 valid bundles with zero issues and unchanged
  inspected bytes. The three normal memory files retain their previous checkpoint hashes.
- All 32 local documentation links resolve. `git diff --check` passed.
- Provider-free Haiku planning passed without provider-client construction, preserving the $0.80
  declared maximum and $1.25 ceiling. The temporary plan under `/private/tmp/4da-provider-free-plan/`
  predates this final documentation update, is diagnostic only, and is not approved for execution.

This is not runtime integration or Phase 4 certification. The structured policy is still the only
selectable implementation. No live calls, cooperative performance claims, memory fallback, temporary
within-session memory store, held-out inspection/tuning, commits or external transmissions occurred.
The next checkpoint is approval to implement 4D.B's shutdown declaration, configuration/identity
checks and matched multi-agent integration tests. Unit 4E remains the separate acceptance audit.


## Unit 4D.B approved integration and results (2026-09-10)

The user approved proceeding from standalone operations to configuration, shutdown and matched
cooperative integration. `resolve_memory_policy` now selects either `phase2a-structured` / `1.0`
or `no-persistence` / `1.0`. Unknown names or versions still fail before provider construction.
The checked-in configuration continues to select structured memory.

Each concrete policy declares its exact identity and `requires_persistence_shutdown`. The room
checks that the supplied instance implements the configured policy and that the recorder declares
the same identity. An explicit legacy dictionary remains a structured-memory compatibility input.
It cannot silently substitute structured memory into a no-persistence session. Mismatches stop before
model calls and suppress subsequent memory work while preserving available failure evidence.

The environment remains responsible for shutdown timing and budgets. When the selected policy does
not need persistence shutdown, the room records each personal summary, decision extraction, merge,
personal write and shared write stage as skipped by policy. With two agents this produces eight
attributed stage records and five aggregate stage results. It does not invoke summary-generation
calls, call `write` merely to fabricate an operation, or present skips as completed zero-cost calls.
Direct policy-declined write outcomes are distinguished from budget rejection in room reporting.
Structured shutdown retains its existing generation and storage path.

Both runtime policies now write schema `1.8.0` with memory-evidence `1.1`. Old schema 1.7 / evidence
1.0 remains readable under its existing rules. Controlled no-persistence startup also requires an
explicit isolated root before constructing providers, even though its loader ignores inherited
contents. Ordinary no-persistence operation may use the normal scope identity without reading or
writing normal memory. There is no automatic fallback, alternate history store or memory erasure.

The matched integration uses the actual `run_session`, both actual provider adapters and the real
recorder, room, budget controller and artifact protocol. Only SDK clients return scripted responses.
The same two configured models run a synthetic development revision task with identical authoritative
inputs, model roster, communication settings, declared budgets and prior-artifact bindings. Conditions
have distinct IDs and fresh run IDs, run storage, transcript locations and memory roots. Both roots
start with the same distinguishable private and shared source content. The task definition, instance
and grader declarations remain identical. No frozen fixture or held-out data is used or changed.

The script submits canonical JSON, then uses candidate IDs and hashes actually supplied in the prompt
to approve it. Both models produce attributed approvals across two rounds. Both conditions retain the
same captured artifact hash and revision lineage to the exact allowed source. Prior-artifact text
reaches both models under both policies. Structured retrieval exposes only each recipient's private
records plus shared records. Structured shutdown persists private and shared updates with producer
links. No persistence leaves inherited bytes unchanged and records no writes or shutdown model calls.
These checks exercise protocol invariants, not grader scores or model reasoning quality.

Additional integration checks cover configured/instance/recorder mismatches before SDK calls,
controlled-root rejection before the agent builder, and an ordinary interactive no-persistence
session using the real input boundary. A user contribution reaches the next model round. The
ordinary real-time village remains available. No change to the discussion/submission protocol or
strict artifact acceptance was introduced.

Verification:

- Eight integration tests passed, including the matched two-model/two-round task.
- Focused integration, no-persistence, memory, agent, room, startup and schema suite: 382 passed
  in 2.03 seconds.
- Full offline suite: 682 passed in 10.85 seconds.
- Independent read-only review passed 116 integration, standalone, startup and room tests with no
  outstanding findings. The primary agent subsequently added an explicit revision-lineage assertion,
  which also passed in the eight-test integration suite.
- Compilation: 57 Python files. Historical inventory: 49 valid bundles, zero issues, inspected bytes
  unchanged. All three normal memory files retain their prior checkpoint hashes.
- All 32 local documentation links resolve. `git diff --check` passed.
- Provider-free five-step Haiku planning passed without provider-client construction. The declared
  maximum remains $0.80 with a $1.25 ceiling. Its temporary plan under
  `/private/tmp/4db-provider-free-plan/` predates the final documentation update, is diagnostic only,
  and is not approved for execution.

This completes Unit 4D.B, not the separate Unit 4E acceptance audit or Phase 4 certification. No live
provider/network call, model judge, paid experiment, held-out comparison, budget increase, commit,
external transmission or Phase 5 implementation occurred. The pre-existing dirty worktree remains.


## Unit 4E acceptance checkpoint (2026-09-10)

The [acceptance audit](PHASE4_ACCEPTANCE_AUDIT.md) passes all twelve criteria under the accepted offline
contract. Verification passed 424 focused tests, 682 full-suite tests, compilation of 57 Python files,
and unchanged read-only inspection of 49 certified bundles. Four archived diagnostic bundles also
remain readable with unchanged bytes, including their one known invalid interrupted operation.
Independent review found no material blocker. Normal memory retains its checkpoint hashes.

The audit corrected stale current-status text in the documentation index and agent guide. It also
made the matrix's reset wording agree with the already accepted operator-supplied ownership boundary.
It changed no runtime source, tests, task fixtures or budgets. Phase 4 is technically complete in the
current dirty worktree, with live-provider, reproducibility and research limitations recorded in the
audit. No new paid experiment is necessary to satisfy this gate. Phase 5A design, implementation,
repository commits and external actions remain separate authorization boundaries.
