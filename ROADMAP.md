# AI Village Roadmap

**Status:** Living roadmap

**Current phase:** Phase 2 complete. Phase 3 scoping is next after separate approval.

**Direction established:** 2026-09-03

This is the canonical roadmap for AI Village. It replaces the earlier split between a
capability roadmap and a monitoring roadmap with one incremental research and engineering
sequence. The earlier planning documents remain useful historical records, but this file
governs what the project does next.

The project began as a minimal multi-agent system built from raw provider APIs. Its current
purpose is broader and more focused:

> **AI Village is a controlled experimental platform for comparing memory architectures on
> long-horizon model tasks.**

The village environment, monitoring code, and analysis layer support that purpose. They are
not separate products that must all be completed at once.

---

## 1. Research thesis

The primary question is:

> How do different memory architectures affect model performance, reliability, and cost on
> tasks that require information to remain useful over time?

The project will begin with external memory policies, progress from simple to structured
approaches, and use the resulting trajectories as potential training data for learned memory
behavior and parametric continual learning.

The first comparisons will isolate memory as much as practical. Multi-agent collaboration is
retained as an important later environment, but single-agent experiments come first because
they make memory effects easier to identify.

### 1.1 What counts as memory in this project

The roadmap separates three mechanisms that are sometimes grouped together:

1. **Context memory.** Recent messages or records are placed directly in the model context.
2. **External persistent memory.** Information is stored outside the model, then selected,
   retrieved, updated, or consolidated across turns and sessions.
3. **Parametric continual learning.** Model weights or adapters are updated from prior task
   trajectories.

The first two fit the current API-based system. Parametric learning comes later because it
requires curated training data, trainable models, and a separate evaluation discipline.

### 1.2 Observable operations, not hidden reasoning

Memory policies will expose auditable operations such as `load`, `write`, `retrieve`,
`consolidate`, `inspect`, and `reset`. These operations show what the system did with memory.
They do not reveal a model's private internal reasoning.

Model-generated explanations can be retained as rationales, but they must not be treated as
faithful chain-of-thought or as ground-truth reasoning. Executed operations, retrieved records,
state transitions, outputs, and outcomes are the reliable process evidence.

---

## 2. Current baseline

The repository currently contains:

- A sequential round-robin environment for Claude Haiku, GPT-4o-mini, and Gemini 2.5 Flash.
- Shared conversation history and provider-specific API adapters.
- Per-agent token caps and estimated cost tracking.
- Optional Tavily search and Jina URL reading with single-step tool use.
- Free-form and structured personal memory plus shared decision memory.
- JSONL session logs from 14 Phase 1 sessions, one Phase 2a session, and 12 September 2026
  validation sessions.
- An offline structural monitor with `token_collapse`, `dropout`, and lexical
  `action_hallucination` detection.
- 166 passing tests as of the 2026-09-03 Phase 1.5 closeout.

This is a strong prototype baseline, not yet a reproducible research platform. The audit found
gaps in cost accounting, roster configuration, session provenance, memory configuration,
response parsing, and experimental controls. Those gaps are addressed before new memory
architectures are added.

### 2.1 Superseded Gemini decision

The June 2026 documents deferred Gemini because Google API billing did not provide a prepaid
spending boundary. Google has since introduced prepaid Gemini API billing. Gemini can therefore
return as an available provider.

This change does not remove the need for application-level budgets and key protection. Initial
use should favor manual prepaid balances, disabled auto-reload, and conservative session caps.
The earlier decision remains in historical documents because it accurately records the
conditions at that time.

---

## 3. Permanent design principles

These principles apply across all horizons.

### 3.1 Preserve historical evidence

- Raw session logs are immutable.
- Derived metadata, annotations, and detections live in separate files.
- Corrections to historical descriptions are recorded in new documents or manifests.
- Generated results identify the code and configuration version that produced them.

### 3.2 Keep experimental variables explicit

- A run records its task, model, prompt, memory policy, tools, budgets, and generation settings.
- Memory policy changes must not silently change unrelated agent behavior.
- Comparisons normalize memory and context budgets or report the differences directly.
- Evaluation criteria are defined before experimental data is collected.

### 3.3 Separate environment, memory, and evaluation

- The environment executes tasks.
- The memory policy controls persistent information.
- The recorder captures observable events.
- Evaluators score outcomes and characterize failures.
- Optional monitoring and intervention remain separate from the behavior being measured.

### 3.4 Prefer the lightest architecture that supports the experiment

- Keep the explicit raw-API orchestration loop while it remains understandable.
- Add small interfaces at real experimental seams, especially provider selection and memory
  policy selection.
- Do not adopt an orchestration framework until parallel execution, conditional routing, or
  complex tool loops clearly exceed the current design.
- Do not build training infrastructure before external-memory runs produce suitable data.

### 3.5 Advance through evidence gates

Each phase has an acceptance gate. Later work may be scoped before a gate is complete, but it
should not be implemented when it depends on unverified assumptions from the earlier phase.
Every implementation phase receives its own narrow scope document and verification plan before
coding begins.

---

## 4. Horizon summary

Horizons express dependency order, not calendar commitments.

| Horizon | Purpose | Phases | Exit condition |
|---|---|---|---|
| 1. Trustworthy foundation | Repair and stabilize the existing prototype | 0-1.5 | Existing behavior is reproducible and integrity defects found by live validation are repaired |
| 2. Reproducible experiments | Define records, tasks, controls, and evaluation | 2-3 | A run can support a defensible policy comparison |
| 3. External-memory baselines | Make memory replaceable and compare simple policies | 4-6 | Baseline policies have been tested in a controlled pilot |
| 4. Advanced external memory | Add retrieval, consolidation, and reflection | 7-8 | Advanced policies show validated value or documented limits |
| 5. Learned memory behavior | Curate trajectories and train memory behavior | 9-11 | Learned and hybrid memory are evaluated on held-out tasks |
| 6. Multi-agent and safety extensions | Study shared memory and collaboration effects | 12-13 | Memory effects are characterized in multi-agent settings |

---

## 5. Horizon 1: Trustworthy foundation

### Phase 0: Direction and invariants

**Status:** Complete with this roadmap and the corresponding README update.

**Objective:** Establish one project thesis and clarify which earlier decisions remain active.

**Deliverables:**

- Memory architecture comparison is the primary research direction.
- The village is the execution environment.
- Monitoring and multi-agent comparison are supporting or later research tracks.
- External memory and parametric continual learning are treated as distinct stages.
- Gemini is restored as an allowed provider under prepaid billing controls.
- Earlier scope and handoff documents are retained as historical records.

**Acceptance gate:** README and roadmap agree on the current direction, and no historical log or
handoff document has been rewritten as if the new direction existed earlier.

**Non-goals:** No runtime, memory, detector, or provider code changes.

### Phase 1: Runtime stabilization

**Status:** Complete on 2026-09-03. All five stabilization units passed the phase gate.

**Objective:** Repair confirmed correctness and reproducibility problems without introducing a
new memory architecture.

**Why now:** New experiments would amplify current accounting and provenance defects. The
existing prototype must become a trustworthy control condition first.

**Logical units:**

1. **Characterize the baseline.** Add focused failing tests for each confirmed defect before
   changing behavior where practical.
2. **Make the roster configuration-driven.** Select enabled agents and turn order from validated
   configuration. Preserve the current three-agent order as the default.
3. **Repair configuration propagation.** Ensure values such as `memory_history_window` reach the
   components that use them. Reject invalid types, ranges, and missing required fields clearly.
4. **Repair lifecycle and memory bookkeeping.** Preserve the final updated goal, compute session
   numbering across all memories, and distinguish successful, interrupted, capped, and failed
   termination.
5. **Repair cost accounting.** Count every model call, including summary, extraction, and merger
   calls. Apply budget policy consistently and derive displayed per-agent cost from one source.
6. **Harden response parsing.** Handle supported provider response forms explicitly and retain
   malformed output as observable data rather than silently misclassifying it.
7. **Refresh operational documentation.** Document supported Python versions, environment setup,
   provider keys, Gemini prepaid precautions, exact verification commands, and pricing provenance.

**Pricing freshness policy:** Treat configured prices as versioned experimental inputs rather than
permanent constants. Before a billed experiment or published comparison, verify every enabled
model against its provider's official pricing source and record the source and verification date.
Begin with a manual check because provider pricing pages encode details such as caching, batch,
context, and tier rules that a generic aggregator can flatten incorrectly. A later automated check
may read stable official APIs or pages, but it should report drift for review rather than silently
rewrite `config.yaml`. Third-party pricing services may be used as a warning signal, not as the
authoritative source.

**Acceptance gate:**

- The current Phase 2a behavior can run through configuration without editing source.
- The roster can include or exclude Gemini intentionally.
- Every successful model call with returned usage appears in cost accounting and respects a
  documented budget policy.
- Mid-session goal changes survive into final session records and memory.
- Session identifiers and termination states are correct under normal and failure paths.
- Per-agent and total displayed costs agree with configured pricing.
- The full existing test suite and new focused regression tests pass.

**Non-goals:**

- New memory policies
- New tools or multi-step tool loops
- Judgment-model detectors
- Parallel execution
- Training or fine-tuning

**Principal risk:** A broad cleanup could turn into an architectural rewrite. Work should remain
split into small units whose changed lines trace to audited defects.

### Phase 1.5: Experimental integrity repairs

**Status:** Complete on 2026-09-03. All regression and phase acceptance checks passed.

**Objective:** Repair narrow parsing and completion defects demonstrated by live validation before
the project begins writing the Phase 2 experimental record format.

**Why this is separate from Phase 2:** These are correctness defects in the current runtime. Phase
2 will describe task instances, artifacts, outcomes, and provenance. It should not need to absorb
repairs to existing response interpretation or memory-field parsing.

**Deliverables:**

- Normalize observed shutdown-summary envelope variants before saving structured memory.
- Treat explained variants of no open questions as an empty field.
- Count `[COMPLETE]` only as a standalone final-line vote from the generating agent.
- Update the completion prompt to state the machine-readable vote contract.
- Add regression fixtures derived from the September 2026 live outputs.

**Acceptance gate:** The observed contaminated summary, false open question, and referenced
completion marker each fail under the old behavior and pass under the repaired behavior. Existing
valid summary and completion forms remain supported. The full regression suite passes.

**Non-goals:**

- Task-definition or task-instance records
- Artifact storage or grading
- A common memory-policy interface
- A new memory architecture
- Changes intended to force autonomous agents to behave differently
- Re-running the nine-session paid experiment

**Evidence:** `POEM_MEMORY_SEQUENCE_REPORT.md` records the live failures and their implications.

---

## 6. Horizon 2: Reproducible experiments

### Phase 2: Session and trajectory schema

**Status:** Complete on 2026-09-04. The Unit 6 phase gate passed 18 focused tests, the full project
suite passed 243 tests, Python compilation succeeded, and `git diff --check` passed. The offline
monitor reproduced 21 detections across all 27 unchanged historical logs. No paid provider call was
part of the gate.

**Post-gate live validation:** The approved 15-session replication completed on 2026-09-04 after
one empty-response defect was repaired and the batch was restarted from clean isolated memory.
All restarted bundles passed inspection, 309 of 309 model operations reached terminal events, and
the full regression suite passed 250 tests. The live evidence confirms the recorder while exposing
pre-Phase-3 gaps in task-semantic prompting, artifact lineage, completion liveness, and shutdown
budgeting. See `PHASE2_LIVE_REPLICATION_REPORT.md`.

**Objective:** Record enough information to reconstruct a run and later convert its memory
behavior into evaluation or training examples.

**Core records:**

1. **Run manifest**
   - Stable run, task-definition, task-instance, condition, and trial identifiers
   - Explicit task semantics such as `produce_new`, `continue`, `revise`, `reuse_if_valid`, or
     `verify`
   - Code revision and schema version
   - Model provider, exact model identifier, and generation settings
   - Prompt and persona versions
   - Memory policy name, version, and parameters
   - Tool configuration
   - Context, token, and monetary budgets
   - Start and end times
   - Termination status and error summary
   - Requested, completed, skipped, and failed shutdown stages
2. **Turn record**
   - Input and output messages
   - Agent and role identity
   - Token use and cost
   - Tool requests, results, and errors
   - Optional model rationale, labeled as a rationale and allowed to be missing
3. **Memory-operation record**
   - Memory state reference before the operation
   - Source task instances, source sessions, policy identity, and payload hash
   - Operation type and arguments
   - Records read, written, updated, deleted, or consolidated
   - Retrieved items and provenance
   - Memory state reference after the operation
   - Operation latency and cost
4. **Outcome record**
   - Final artifact or answer reference
   - Whether the artifact was produced, revised, reused, referenced, or missing
   - Grader result and grader identity
   - Success, partial success, failure, or indeterminate status
   - Failure categories and evidence

**Required distinctions:** A stable task definition is not a unique request to perform that task.
Runtime consensus is a termination fact, not proof of task success. A model's claim that an older
artifact exists is not equivalent to returning or validating that artifact.

**Design constraint:** The schema records observable behavior. It must not require hidden
chain-of-thought or assume that a prompted explanation is faithful reasoning.

**Acceptance gate:** A completed, capped, interrupted, and provider-failed session can each be
reconstructed from their manifest and event records. A reviewer can identify exactly which
memory items entered each model context, whether the requested task instance produced an artifact,
and why runtime termination and evaluated outcome received their respective labels.

**Implementation boundary:** The authoritative experiment records live in a new top-level
`experiment/` package rather than the environment or monitor. A run bundle contains a manifest, an
append-only event stream, and an optional evaluated outcome. The scope document defines six
incremental implementation units and the legacy boundary for all 27 existing logs.

Phase 2 also provides one narrow read-only bundle inspector with stable findings and a local CLI.
A general rule registry, validation profiles, batch catalog, migration engine, and external
artifact adapters are deliberately deferred. `PHASE2_SESSION_TRAJECTORY_SCOPE.md` records the
future framework shape and the concrete conditions that would justify it.

**Non-goals:** Building a data warehouse, live dashboard, or model judge.

### Phase 3: Task and evaluation protocol

**Objective:** Define how memory policies will be compared before collecting experimental runs.

**Initial task-selection criteria:**

- The task requires information to persist across multiple turns or sessions.
- Success can be assessed with an objective or tightly specified rubric.
- Earlier information matters after enough delay to challenge a simple recent-message window.
- The task can be repeated across memory conditions without condition-specific rewriting.
- Every episode states whether prior artifacts may satisfy the task or a new artifact is required.
- The task does not depend mainly on provider-specific tools unless tool access is itself fixed.

**Candidate task families:**

- Incremental software design under accumulating requirements
- Long-form research synthesis with staged evidence
- Planning under changing constraints
- Narrative or simulated-world state consistency
- Debugging across separated sessions
- Decision tracking where rejected options must not return without new evidence

**Experimental controls:**

- Same task definition and matched task instances across policies
- The same explicit `produce_new`, `continue`, `revise`, `reuse_if_valid`, or `verify` semantics
- Comparable memory-token and total-context budgets
- Separate inference, memory-maintenance, and tool costs
- Multiple trials per condition
- Randomized or counterbalanced condition order where order can matter
- Development, calibration, and held-out evaluation splits at the task or scenario-family level
- Blinded grading where practical

**Initial outcome families:**

- **Task performance:** artifact presence, correctness, completeness, constraint satisfaction,
  retained facts, and valid reuse when reuse is permitted
- **Memory quality:** relevant recall, missed recall, stale recall, contradiction, and provenance
- **Efficiency:** tokens, monetary cost, latency, and memory growth
- **Reliability:** variance across trials, recovery from errors, and resistance to irrelevant memory

**Acceptance gate:** A written protocol can determine whether one policy outperformed another
without inventing criteria after seeing results. At least one task family has a runnable fixture,
a grading method, and a documented held-out split.

**Non-goals:** Large-scale data collection or claims of general memory superiority.

---

## 7. Horizon 3: External-memory baselines

### Phase 4: Common memory-policy contract

**Objective:** Make memory policy replaceable through configuration while keeping the agent and
task environment stable.

**Conceptual operations:**

- `load`: obtain persistent state at the start of a run or session
- `write`: store a new observation, decision, episode, or artifact reference
- `retrieve`: select relevant stored information for the current context
- `consolidate`: summarize, merge, reorganize, or retire stored information
- `inspect`: expose state and provenance for evaluation
- `reset`: create a clean experimental condition

Not every policy must perform every operation. Unsupported operations must be explicit rather
than silently approximated.

**Responsibilities:**

- The policy owns memory selection and state transitions.
- The environment decides when policy hooks are invoked according to a documented lifecycle.
- The environment supplies task-instance identity and semantics without letting the memory policy
  silently reinterpret them.
- The recorder logs operations without changing their behavior.
- Storage format remains an implementation detail behind the policy contract.

**Acceptance gate:** The same task and model configuration can run under two trivial policies by
changing only the memory-policy configuration. Their operations are visible in the shared event
schema, and existing historical memory can be loaded through a compatibility adapter.

**Non-goals:** Vector search, learned retrieval, or a universal abstraction for hypothetical
future memory systems.

### Phase 5: Baseline memory policies

**Objective:** Implement a small progression from no persistence to structured persistence.

**Condition A, no persistent memory:**

- Each run starts without prior-session information.
- Within-run context remains available according to the task protocol.
- It receives the same task-instance semantics as every persistent-memory condition.
- Serves as the negative control.

**Condition B, recent transcript window:**

- Retains the most recent messages or sessions within a fixed budget.
- Uses no model-generated summary.
- Tests the value of simple recency.

**Condition C, free-form summary:**

- Preserves the Phase 1 idea of a prose session summary.
- Isolated from the later structured shared-decision implementation.
- Serves as the historical project baseline.

**Condition D, structured episodic and semantic memory:**

- Separates experiences or episodes from durable facts and decisions.
- Tracks open questions and provenance.
- Defines update behavior when new information conflicts with stored information.
- Keeps prior completion facts distinct from permission to reuse an earlier artifact.

**Fairness requirements:**

- Apply the same maximum memory contribution to model context or report deviations.
- Account for summary and consolidation calls as part of policy cost.
- Keep task prompts and agent personas constant.
- Do not let a policy receive grader feedback unless that feedback is part of every condition.

**Acceptance gate:** All four policies complete the same smoke task and at least one long-horizon
fixture. State transitions and costs are inspectable. Policy-specific tests cover persistence,
retrieval selection, reset behavior, malformed state, and budget boundaries.

### Phase 6: Pilot comparison

**Objective:** Test the experimental system before scaling data collection.

**Pilot shape:**

- One or two task families
- A small, predeclared number of trials
- All four baseline policies
- At least one primary task metric
- Memory quality and cost as secondary metrics
- Manual inspection of a sample of memory operations and failures

**Questions the pilot must answer:**

- Do the tasks actually require persistent memory?
- Can the grader distinguish meaningful success from superficial completion?
- Are memory and context budgets comparable?
- Do recorded operations explain policy failures?
- Is variation between repeated trials larger than variation between policies?
- Which schema fields or task instructions remain ambiguous?

**Acceptance gate:** The pilot either produces a credible policy difference or documents why the
current protocol cannot detect one. Protocol changes are made before larger collection, and pilot
runs are not silently relabeled as held-out evaluation data.

**Non-goals:** Publication-level conclusions or tuning policies against the held-out split.

---

## 8. Horizon 4: Advanced external memory

### Phase 7: Retrieval-based memory

**Objective:** Test whether selective retrieval improves performance or efficiency beyond simple
context and summary baselines.

**Candidate approaches:**

- Lexical retrieval as a transparent baseline
- Embedding retrieval
- Metadata and recency filters
- Hybrid lexical and semantic retrieval

**Measurements:**

- Retrieval precision and recall where relevant items can be labeled
- Whether needed information entered the model context
- Downstream task performance
- Retrieval and storage cost
- Sensitivity to irrelevant, stale, or contradictory records

**Acceptance gate:** Retrieval is compared against a budget-matched simpler baseline on held-out
tasks. Any claimed gain is attributable to retrieval quality rather than a larger context budget.

**Non-goals:** Choosing a permanent vector database before scale requires one.

### Phase 8: Consolidation, reflection, and forgetting

**Objective:** Study policies that alter memory over time rather than only append and retrieve.

**Experimental factors:**

- Periodic versus event-triggered consolidation
- Flat versus hierarchical summaries
- Contradiction detection and revision
- Confidence and provenance preservation
- Expiration, forgetting, and archival policies
- Model-based reflection versus deterministic consolidation

**Failure categories:**

- Destructive compression
- Important-detail loss
- Unsupported fact promotion
- Stale memory persistence
- Contradictory memory coexistence
- Excessive memory growth
- Reflection that improves prose but not task performance

**Acceptance gate:** At least one consolidation policy is evaluated against append-only structured
memory using the same long-horizon tasks. The project reports both gains and information lost.

---

## 9. Horizon 5: Learned memory behavior

### Phase 9: Curate trajectory data

**Objective:** Convert external-memory experiments into documented training examples without
contaminating evaluation data.

**Trajectory contents:**

- Task and state before the decision
- Available memory state
- Selected operation and arguments
- Retrieved context or written content
- State after the operation
- Model output
- Task outcome and grader feedback
- Artifact disposition: produced, revised, reused, referenced, or missing
- Runtime termination separately from evaluated success
- Cost, latency, and failure annotations

**Curation rules:**

- Split at task or scenario-family level, never by turns from the same task.
- Retain successful, partially successful, and unsuccessful trajectories.
- Label memory-specific failure mechanisms instead of treating every failed run as one class.
- Record model and policy provenance.
- Deduplicate closely related trajectories across splits.
- Keep generated rationales distinct from executed operations.
- Reject or repair parser-contaminated fields before they become training targets.
- Do not treat `[COMPLETE]` consensus alone as a successful-trajectory label.
- Document selection, filtering, and any human edits.

**Acceptance gate:** A data card describes provenance, licenses or usage constraints, split logic,
failure labels, quality checks, and known biases. Held-out tasks have not influenced curation or
policy selection.

### Phase 10: Learned memory controller

**Objective:** Train a bounded component to choose memory operations before attempting full-model
continual learning.

**Initial controller responsibilities:**

- Decide whether memory action is needed.
- Select `write`, `retrieve`, `consolidate`, or no action.
- Generate operation arguments or queries.
- Optionally rank candidate memory items.

**Why start here:** A controller is cheaper and easier to inspect than updating the task model.
Its decisions align directly with the observable trajectories collected in earlier phases.

**Candidate learning objectives:**

- Supervised imitation of effective operations
- Preference learning between better and worse memory choices
- Retrieval ranking
- Cost-aware operation selection

**Acceptance gate:** The learned controller is compared with fixed policies on untouched tasks.
It must improve task performance, memory quality, or efficiency without relying on evaluation
leakage. Ablations identify whether gains come from operation selection, extra context, or model
capacity.

### Phase 11: Parametric continual learning and hybrid memory

**Objective:** Compare changes stored in parameters with information stored in external memory.

**Initial conditions:**

1. No persistent memory control
2. External memory only
3. Parametric adaptation only
4. Hybrid parametric and external memory

**Recommended first implementation:** Adapter-based training on a suitable open-weight model.
This keeps training cost and rollback manageable while allowing direct inspection of the training
process. Provider fine-tuning can be evaluated separately when its controls and data terms fit the
protocol.

**Additional risks:**

- Catastrophic forgetting
- Task-order effects
- Memorization of evaluation content
- Training-serving mismatch
- Self-distillation from one model's errors
- Loss of per-decision auditability
- Unfair comparison between differently sized or differently trained models

**Acceptance gate:** Parametric and hybrid conditions are evaluated on held-out task families and
against the strongest external-memory baseline. Results include retention, forgetting, transfer,
cost, and variance rather than final-task accuracy alone.

---

## 10. Horizon 6: Multi-agent and safety extensions

### Phase 12: Shared and private multi-agent memory

**Objective:** Test how memory architecture behaves when information and responsibility are
distributed across agents.

**Conditions:**

- Personal memory only
- Shared memory only
- Personal plus shared memory
- Partitioned or access-controlled memory
- Explicit memory handoff between agents
- Centralized versus agent-selected retrieval

**Research questions:**

- When does shared memory improve coordination?
- When does it amplify an incorrect belief or premature consensus?
- Can provenance preserve disagreement without preventing useful synthesis?
- How does provider diversity interact with memory design?
- Which information should remain private, shared, or scoped to a subgroup?

**Acceptance gate:** Multi-agent results are compared with single-agent and independent-agent
controls under a predeclared protocol. Improvements must exceed the additional model and memory
cost or be justified by a distinct capability.

### Phase 13: Monitoring and safety analysis

**Objective:** Reuse and extend the existing monitor to study memory-specific failure modes and
collaboration effects.

**Structural signals retained:**

- Token collapse
- Dropout
- Candidate action hallucination

**Memory-centered signals to investigate:**

- Retrieval claims unsupported by recorded operations
- Stale or superseded memory use
- Confabulated memory provenance
- Destructive consolidation
- Cross-agent memory contamination
- Inappropriate information flow
- False convergence reinforced by shared memory

**Judgment-tier policy:** Judgment detectors are added only after categories have annotation
guides, representative examples, and held-out evaluation data. Judge models are calibrated against
human labels. A judge from the same provider family as an evaluated agent must not be described as
provider-independent.

**Acceptance gate:** Detector quality is measured on held-out labeled examples. Monitoring remains
observational by default, and any feedback or intervention experiment is a separate condition.

---

## 11. How earlier plans map to this roadmap

The earlier work is retained, but its priority changes.

| Earlier direction | New location |
|---|---|
| Phase 1 free-form memory | Phase 5 baseline policy |
| Phase 2a structured memory | Phase 5 structured baseline, after compatibility separation |
| Full tool registry and multi-step tools | Deferred until a selected task requires them |
| Browser automation | Deferred until a selected task requires interactive browsing |
| Vector-backed memory | Phase 7 retrieval-based memory |
| Shared memory with access control | Phase 12 multi-agent memory |
| Judgment-tier collaboration detectors | Phase 13 after labeled evaluation design |
| Independent versus tandem comparison | Phase 12 as a control for multi-agent memory |
| Monitoring dashboard | Optional analysis presentation after measurements stabilize |
| External real-world actions | Outside the current research sequence |

`RECONCILIATION.md`, `STEP2_SCOPE.md`, `STEP3_SCOPE.md`, `STEP4_KICKOFF.md`,
`AIVillage_ClaudeCode_Handoff.md`, and `AIVillage_Monitoring_Schema.md` remain point-in-time
records. Where they conflict with this roadmap, this roadmap governs future work.

---

## 12. Phase workflow and change control

For each implementation phase:

1. Inspect the current code and relevant evidence again.
2. Write or update a narrow scope document.
3. State acceptance checks and explicit non-goals.
4. Break work into the smallest logical units.
5. Implement one unit at a time.
6. Run narrow deterministic checks before broader regression checks.
7. Exercise the runnable behavior directly when safe and affordable.
8. Record results, limitations, and deviations from the scope.
9. Update living documentation in the same logical change.
10. Cross the phase gate only when the evidence supports it.

High-risk experimental or training claims should use a maker-checker review. The checker receives
the criteria, relevant artifacts, diff, and raw verification evidence without being primed by the
maker's conclusion.

---

## 13. Immediate next action

Use the completed Phase 2 live replication as the entry evidence for scoping **Phase 3: Task and
evaluation protocol**. The scope should define task families, matched instances, artifact
contracts, evaluators, metrics, completion semantics, and pilot acceptance criteria without
beginning memory-policy implementation. It must also decide how `produce_new` reaches the agents
and how a delivered artifact is distinguished from a claim that prior work was completed.

Do not implement the common memory-policy interface until the Phase 3 protocol can distinguish
task success, runtime consensus, prior-artifact reuse, and artifact reconstruction.
