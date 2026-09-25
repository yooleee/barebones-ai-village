# AI Village Roadmap

## Direction update after Phase 5C

The [accepted proposed direction](../updated_proposed_direction.md) supersedes the old
immediate-next-action and simple-memory-first sequencing below. After documentation
cleanup, define participant autonomy, build the smallest environment for independent
participation and participant-controlled memory, verify it offline, observe bounded
behavior, and then compare conditions. Model-authored working principles are part of
that proposed capability boundary, not an implemented feature or prescribed personality.

Existing phase descriptions retain the foundation and historical evidence. Advanced
retrieval/consolidation components are not all prerequisites for this minimal next unit.
Phase numbering and detailed interfaces remain open for architecture scoping. The
[Phase 5C report](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md) preserves the completed
studies and later interpretations without treating old collection rules as future requirements.


**Status:** Living roadmap

**Current position:** Phase 5C collected 18 matched standalone and 36 cross-task sessions.
The [consolidated report](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md) distinguishes
original audit findings, later collection and subsequent conversation assessments. The
accepted next direction prioritizes autonomy and participant-controlled memory after
cleanup. It does not claim that historical studies established causal memory benefit,
collaboration superiority or a controlled memory-policy comparison. Saved review records
and consumed approvals retain their original meanings.
[Phase 5A is concluded under a revised acceptance boundary](phases/phase5/PHASE5A_ACCEPTANCE_REALIGNMENT.md).
Its formal live approval gate failed and is explicitly retired as a prerequisite for memory
research, not relabeled as passed. The latest run also exposed a formal budget-plan mismatch.
The [Phase 5B scope](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md) starts with jointly designed
ordinary tasks, user-launched sessions, and analysis afterward, using the existing no-persistence
and structured-memory policies. No implementation or experiment is authorized by this status.
Phase 4 remains complete and user-accepted. See its [acceptance audit](phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md)
and [live replication report](phases/phase4/PHASE4_LIVE_REPLICATION_REPORT.md).

**Direction established:** 2026-09-03

**Cooperative-memory realignment:** 2026-09-09, Unit 4A.1. This approved documentation revision
supersedes the earlier single-agent-first priority. It does not revise historical evidence or
authorize runtime implementation.

This is the canonical roadmap for AI Village. It replaces the earlier split between a
capability roadmap and a monitoring roadmap with one incremental research and engineering
sequence. The earlier planning documents remain useful historical records, but this file
governs what the project does next.

The project began by exploring how different models work together through raw provider APIs.
Its research focus remains model collaboration:

> **AI Village studies how models collaborate on tasks and goals, and how memory structures
> and memory access affect their results and collaboration over time.**

Here, model collaboration means participants working together, not a prescribed
orchestrator/subagent hierarchy. Existing agent terminology in code does not impose that hierarchy.

The village environment, monitoring code, and analysis layer support that purpose. They are
not separate products that must all be completed at once.

---

## 1. Research thesis

The primary question is:

> How do memory structures and access to prior experience affect how models work together,
> complete tasks, preserve decisions, resolve disagreements, and coordinate over time?

The collaborating group is the primary experimental subject. Single-model and independent-agent
runs are controls and diagnostic tools when they answer an explicit question. Relevant directions
include sequences of subtasks toward a larger goal, transfer or interference between distinct
goals, and the effects of access to personal, shared, or another participant's memory. These are
examples of research questions, not a requirement to implement every scenario in the next phase.

Tasks, model rosters, and memory configurations may change between studies or declared conditions.
Each study states its varied factors, controls, and limits on interpretation. To attribute an effect
specifically to memory, use matched conditions or another design that separates relevant effects.
Changing multiple factors can be intentional, but does not by itself identify which caused a result.
The initially matched baselines below are scoped experimental choices, not permanent platform limits.
Memory policies may adapt within their supported interface, with configuration and consequential
changes recorded. Adaptability does not permit silent changes to a run's task or access contract.

[AI Digest's AI Village](https://theaidigest.org/village/goal/improve-your-memory) is an inspiration:
its human-written memory-task kickoff asks participants to reflect on experience from earlier goals.
This motivates questions about continuity and memory use here. It does not establish causal evidence
for a memory policy or require adopting that village's tools, scale, or model roster.

This clarification preserves the phase sequence: protocol integration, simple memory baselines,
and initial task coverage precede a bounded comparison. It does not authorize broader experiments.

Simple external-memory comparisons come first. Retrieval and consolidation can extend those
baselines. Learned controllers and parametric continual learning remain optional later research
approaches, justified by evidence and suitable training data. They do not delay basic cooperative
memory experiments or define the project's entire research direction.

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

## 2. Baseline and current evidence

The Phase 3 certification baseline passed 501 tests and read-only inspection of 49 bundles with
zero integrity issues. These are prior verification results. The village supports multi-model
interaction, while the successful formal five-step pilot used one agent. Their live integration
into a graded cooperative workflow remains future validation. Phase 4 has since begun with
Unit 4C.1, which passed 513 offline tests. This is not a completed memory-policy contract.
See the [certification report](phases/phase3/PHASE3_CERTIFICATION_REPORT.md) for limitations.

The following is the historical 2026-09-03 Phase 1.5 baseline, not the current test inventory:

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

At that checkpoint, the prototype audit found gaps in cost accounting, roster configuration,
session provenance, memory configuration, response parsing, and experimental controls. Phases 1
through 3 subsequently established the runtime, evidence, and task-protocol foundation. Replaceable memory and cooperative evaluation remain the next integration work.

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
- Declare task, roster, communication, memory-access, and policy factors for each study.
  Changes across conditions or within an adaptive policy must be explicit and recorded.
- When isolating memory effects, control other relevant factors or limit the causal claim.
  A run's authoritative task, permissions, and budgets remain binding.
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
| 3. Cooperative memory baselines | Make memory replaceable, integrate cooperative tasks, and compare simple policies | 4-6 | A bounded cooperative comparison reports outcomes and limitations |
| 4. Advanced external memory | Add retrieval, consolidation, and reflection | 7-8 | Advanced policies show validated value or documented limits |
| 5. Optional learned memory behavior | Curate suitable trajectories and evaluate learned approaches when justified | 9-11 | Learned and hybrid approaches have separately scoped evidence |
| 6. Advanced cooperation and safety | Extend established cooperative comparisons | 12-13 | Richer information boundaries and monitoring have evaluated evidence |

---

## 5. Horizon 1: Trustworthy foundation

### Phase 0: Direction and invariants

**Status:** Complete with this roadmap and the corresponding README update.

**Objective:** Establish one project thesis and clarify which earlier decisions remain active.

**Deliverables:**

- Memory architecture comparison is the primary research direction.
- The village is the execution environment.
- Cooperative memory comparison is primary under the 2026-09-09 realignment. Monitoring supports evaluation.
  The earlier direction placed multi-agent comparison later and is superseded.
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

**Evidence:** [POEM_MEMORY_SEQUENCE_REPORT.md](archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md) records the live failures and their implications.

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
budgeting. See [PHASE2_LIVE_REPLICATION_REPORT.md](archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md).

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
artifact adapters are deliberately deferred. [PHASE2_SESSION_TRAJECTORY_SCOPE.md](archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md) records the
future framework shape and the concrete conditions that would justify it.

**Non-goals:** Building a data warehouse, live dashboard, or model judge.

### Phase 3: Task and evaluation protocol

**Experimental certification:** Unit 6F satisfied all fifteen criteria on 2026-09-08.
[The certification report](phases/phase3/PHASE3_CERTIFICATION_REPORT.md) records 305 focused tests, 491 full-suite
tests, 54 compiled files, and 29 valid historical bundles with zero issues. A separate skeptical
agent approved the gate evidence. No runtime or fixture changes were required. The local freeze,
dirty-source limitations, absent live approvals, and unmeasured calibration difficulty are explicit.
Stabilization, approved cleanup, focused commits, push preparation, and the reviewed report
remain prerequisites to Phase 4.

**Implementation history:** Units 1 through 5, Unit 6A, Unit 6B.1, Unit 6B.2, Unit 6B.3, Unit 6C.1,
Unit 6C.2A, Unit 6C.2B, Unit 6C.2C, Unit 6D.1, Unit 6D.2, Unit 6D.3, Unit 6D.4, Unit 6D.5, Unit 6D.6, and Unit 6D.7 are complete as of
2026-09-06. The five-instance development sequence, deterministic graders, sequence preflight,
isolated runtime seam, bounded controller, hash-confirmed operator boundary, and provider-free
human-review finalization path are implemented in the current dirty worktree. Later Units 6E.1
and 6E.2 populated calibration and held-out fixtures and froze their exact records. The five-step live artifact path has passed deterministic grading and its human
review has been finalized as success. The
first network-enabled development attempt stopped at Step 1 after showing that model-visible task
context omitted the structured instance inputs. Its valid failure bundle is diagnostic evidence
only. Schema 1.6 now delivers those exact inputs and supplies malformed-envelope repair feedback,
with offline and historical compatibility checks passing. A later paid attempt verified exact
input delivery, but Step 1 still failed because the strict parser rejected a blank line between the
closing envelope marker and the optional `[COMPLETE]` marker. The repair feedback reached the next
call, but the agent did not resubmit before the inference budget ended. Unit 6D.3 now accepts
whitespace-only separation before the optional marker, retains strict rejection of outside prose,
and requires immediate resubmission in rejection feedback. This correction is verified offline but
has not yet produced a successful provider run. The next paid attempt again delivered the exact
inputs, but Haiku placed explanatory prose before its correct envelope and ignored repair wording in
the following two calls. The recorded system prompts show that generic conversational formatting
remained the final output instruction after the earlier repair section. Unit 6D.4 now routes that
repair text through a provider-neutral call-specific seam as the exact final system-prompt section.
The same bytes are included in pre-call context accounting and exact provider-operation evidence.
The correction passed 458 offline tests and read-only inspection of all four historical Phase 3
live bundles. The first separately approved post-Unit 6D.4 plan stopped at Step 1 because all three
conversation attempts and the personal-summary attempt ended with recorded `APIConnectionError`
failures. Its valid 20-event bundle cost `$0.00`, and no successor started. This environment failure
did not exercise the repair seam, so live provider confirmation remains outstanding. A suspected
provider-policy cause remains unproven. Unit 6D.5 replaces the development inventory fixture with
fictional community-garden planning, including explicit verification-report vocabulary. Strict
protocol rules, graders, and budgets are unchanged. The focused suite passed 138 tests, the full
suite passed 468 tests, and all five Phase 3 and 15 Phase 2 restart bundles passed read-only
inspection with zero issues and unchanged bytes. A fresh provider-free plan must replace every old
inventory plan and receive separate hash approval before execution. The experimental Phase 3 gate
remains open. After certification, repository stabilization and reviewed commit preparation are
separate checkpoints before Phase 4 can begin.

The first separately approved garden pilot stopped at Step 1 with a valid 33-event bundle,
`missing` artifact disposition, and `failure` outcome. All six provider calls completed at a total
estimated cost of `$0.013097`. Both repair prompts ended with the intended rejection instruction,
but Haiku claimed completion without resubmitting a valid whole-message artifact. Inference
crossed its 6,000-token soft cap at 6,593 tokens. The monetary ceiling was not approached. This
confirms live instruction delivery but leaves reliable protocol compliance unresolved. No successor,
human review, or retry ran, and project memory remained unchanged. The next implementation requires
a narrow approved scope for formal task response framing, followed by a fresh hash-approved plan.

Unit 6D.6 implements explicit formal-task response framing from the first call and preserves the
ordinary interactive village. Version 1.1 task definitions increase inference tokens to 18,000 per
step with user approval. Call, repair, shutdown, context, and monetary limits are unchanged. Focused
checks passed 207 tests and the full suite passed 470 tests. All six Phase 3 and 15 Phase 2 restart
bundles remain valid and unchanged. A fresh provider-free plan is the next checkpoint, followed by
separate exact-hash execution approval. The next run tests the combined framing and budget change.

The first post-Unit 6D.6 execution passed artifact grading in Steps 1 and 2 but emitted no candidate
approvals, ending both runtimes at the repair-round limit. Step 3 failed before inference because
6,355 selected-memory bytes exceeded the 6,000-byte allowance. All three bundles passed inspection
with zero issues. Total cost was `$0.024222`, and normal project memory remained unchanged. The
completed steps used 5,184 and 7,084 inference tokens, but later-step usage is still unmeasured.
No reduction from 18,000 tokens or other budget change was made. A separately approved scope must
address memory-contribution limits and live approval behavior before another plan is executed.

Unit 6D.7 implements the approved increase to 18,000 selected-memory bytes per call in task
version 1.2. The 32,000-byte total-context and persistent-memory limits, 18,000 inference tokens,
and all other budgets remain unchanged. The recorded Step 3 context now passes the byte gate.
Focused tests passed 90 cases, the full suite passed 470, and all 24 historical bundles remain
valid and unchanged. Candidate approvals remain a live limitation. Prepare a fresh provider-free
plan and obtain separate exact-hash approval before another execution.

The first post-Unit 6D.7 pilot passed all five deterministic graders and reached
`awaiting_human_review`. All five bundles were valid, total cost was `$0.068577`, and normal project
memory remained unchanged. All runtimes exhausted candidate-approval repair rounds without recorded
approvals, so this is artifact success with a live completion-control limitation. Step 5 used
13,175 inference tokens. Retain 18,000 tokens. The unscored human assessment has been prepared for
review, with finalization requiring separate approval of its completed bytes. Phase 3 certification,
remaining split fixtures, and later repository stabilization were still pending at that checkpoint.

On 2026-09-08, assessor `lace` finalized the development review with evidence specificity 2/3 and
audit clarity 3/3 after separate exact-hash approval. The human grader passed with weighted score
5 against threshold 4, and the final aggregate outcome is `success`. All five run outcomes are now
successful and all five bundles passed post-finalization inspection. Runtime terminations remain
`protocol_repair_exhausted`, with no candidate approvals recorded. At that checkpoint, remaining work included
calibration and frozen held-out fixtures, provider-free validation, and a complete gate audit that
retains this live limitation. No further paid execution, cleanup, commit, or Phase 4 work followed.

Unit 6E.1 is complete as of 2026-09-08. One independently authored museum exhibit-signage
calibration sequence validated with development and the then-empty held-out catalog.
Synthetic evidence exercises all five semantics, preserved unresolved state, supersession,
distractor exclusion, delayed recall, and exact reuse lineage. No provider calls were made.
Focused checks passed 100 tests, the full suite passed 481, and all 29 historical bundles passed
read-only inspection with zero issues. Shared runtime and budgets remain unchanged. Calibration
difficulty is unmeasured. At that checkpoint, Units 6E.2 and 6F still required separate approval.
Both were subsequently completed. Repository stabilization follows certification.

Unit 6E.2 is complete as of 2026-09-08. Two independently authored held-out scenarios add ten
instances and ten oracles. `tasks/phase3/frozen-fixtures.json` binds all three split indexes,
shared controls, and provenance. Provider-free authoring QA validates both complete artifact
chains without model evaluation. Focused tests passed 110, the full suite passed 491, compilation
passed for 54 Python files, and all 29 historical bundles remained valid with zero issues.
The local byte freeze has not yet been anchored in a commit. Independent review and certification
were pending at that checkpoint and were subsequently completed in Unit 6F. No paid runs or Phase 4 work occurred.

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

## 7. Horizon 3: Cooperative memory baselines

### Phase 4: Common memory-policy contract

**Status:** Complete under the approved offline gate on 2026-09-10. See the
[Unit 4E audit](phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md).

**Objective:** Make memory policy replaceable within the cooperative village while keeping the
model roster, task, communication rules, and environment controls stable.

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

**Acceptance gate:** Offline multi-agent integration runs the same concrete task, model roster,
communication rules, and budgets under the current structured-memory adapter and no persistence.
Only policy configuration changes, apart from fresh identities and isolated roots. Evidence ties
retrieval and writes to the correct personal/shared owners and sources. Historical memory loads
through the adapter, and ordinary interactive use remains available. This proves interface
correctness, not policy performance. Discussion/submission integration belongs to Phase 5A.

**Non-goals:** Vector search, learned retrieval, or a universal abstraction for hypothetical
future memory systems.

### Phase 5: User-run collaboration, memory baselines, and task coverage

**Objective:** Observe model collaboration and investigate memory through ordinary shared tasks.
The user and assistant design tasks together. The user launches initial sessions through
`python main.py`, then results are analyzed after recording. Do not require a prescribed
interaction sequence, output format, or unanimous agreement for a session to be research data.
Actual infrastructure defects remain distinct from model behavior.

#### Phase 5A: Completed with an explicit acceptance realignment

The [revised boundary](phases/phase5/PHASE5A_ACCEPTANCE_REALIGNMENT.md) supersedes the former
live full-cycle requirement as a prerequisite for 5B. Conversation and recording capabilities
are sufficient to prepare memory work. Formal syntax reliability remains unproven, and historical
approval gates remain failed. The book-club example demonstrates useful interaction despite
formatting failures and a termination classification that differs from visible agreement.

Existing formal artifact mode retains strict capture, candidate-hash approvals, source-bound
reuse, and invalidation when candidates change. No protocol removal or parser relaxation is
implied. Formal controls are optional task-specific capabilities, not universal measures of
collaboration. More compliance reruns or an action-metadata redesign are not prerequisites.

The [budget-plan mismatch](phases/phase5/PHASE5A_LIVE_INTEGRATION_REPORT.md#addressed-turn-attempt) remains a separate
infrastructure issue. Verify actual limits before promising them in a study. Existing logs can
be analyzed without resolving model-format failures. Retain the lightweight configured roster.
The [roster-flexibility architecture review](phases/phase5/PHASE5_ROSTER_ARCHITECTURE_REVIEW.md)
remains deferred without blocking memory preparation. The user subsequently selected
[Luna replacement](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#luna-migration) as a bounded roster
change. Luna began with a fresh personal-memory identity. This transition
changes the roster and must be declared when comparing later sessions with Mini sessions.
The subsequent [Flash 3.6 replacement](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#flash-36-replacement) also
began with a fresh personal-memory identity. Current ordinary runs use Haiku, Luna, and
Gemini 3.6 Flash, with [native reasoning configured for all three](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#haiku-native-reasoning).
These changes are experimental factors when analyzing later sessions. The user subsequently
[reset all active memories](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#common-memory-reset-and-startup-diagnostics) on September 11. This established an empty persisted-memory checkpoint, not a permanent
claim about the state of later runs.

#### Phase 5B: Simple memory baselines through user-run tasks

The [September 14 two-pair checkpoint](phases/phase5/PHASE5B_TASK_PAIR_OBSERVATIONS.md#pair-2-session-1-actual-negotiation-followed-by-stopping-overhead)
records completed exploratory poem and book-club pairs after the ordinary-context correction.
A controlled memory-policy comparison remains outstanding. Completion-marker placement
and same-round voting produced substantial repetition in one run, with no stopping-policy
redesign approved. A narrow terminal-marker recognition change is implemented at this
checkpoint. Historical votes and runs remain unchanged.

Follow the [initial scope](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md).
The [ordinary-context correction](phases/phase5/PHASE5B_USER_RUN_MEMORY_SCOPE.md#ordinary-context-correction)
removes leftover artifact-production instructions from new ordinary sessions. Record
this prompt change when comparing subsequent runs with the September 11 sessions.
Begin with existing `no-persistence` and `phase2a-structured` policies. Inspect ordinary-run
configuration, isolated memory selection, recording, and enforceable budgets before a planned
comparison. Any necessary launcher change receives its own implementation scope.

Initial tasks give the group a shared problem and allow different approaches. Preserve personas
without exclusive model roles. Record user participation as part of the condition. After the
user completes a session, analyze task usefulness, contributions, disagreement, memory use,
errors, and termination separately. Keep raw logs unchanged and derived analysis attributable.

Recent transcript and free-form summary policies remain subsequent incremental alternatives
through the Phase 4 interface. They need not all exist before a useful exploratory comparison.
The current structured policy is one baseline, not proof of a general episodic/semantic design.

**Comparison discipline:** Declare prior exposure and memory access. Keep task wording, roster,
personas, within-session context, participation, and budgets comparable or state deviations.
Distinguish representation from placement/access. Include memory-maintenance cost. Do not provide
post-run evaluation feedback to only one condition or treat a single pair as causal evidence.

**Acceptance boundary:** The user can run agreed tasks under declared conditions, locate reliable
session and memory evidence, and analyze outcomes afterward. Failed tasks and disagreement are
valid observations when evidence is usable. New policies receive focused ownership, persistence,
selection, reset, malformed-state, and budget checks. No mandatory live approval quorum or
four-policy smoke sequence blocks the first checkpoint. Broader comparisons remain separately
scoped in Phase 6.

#### Phase 5C: Cooperative task coverage

The [baseline audit](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md) covers three
matched repetitions of each task, with the original lower-budget A sequence and
incomplete-prompt evidence kept separate. It finds consistent broad criterion coverage,
real design revisions, memory fidelity problems and completion overhead. It does not
establish a causal memory benefit. Such a benefit is not a Phase 5C acceptance requirement.

The [repeatability protocol](phases/phase5/PHASE5C_REPEATABILITY_PROTOCOL.md) now includes
both A→B and B→A, three repetitions each. All six blocks are collected. The next step
is human review of the final pair, then comparative analysis. The six exposure blocks
alternated, retained memory within each block, and support comparing each task after prior exposure with its
standalone baseline. Source changes for scheduling are disclosed through a new version,
with task and model conditions preserved. Review each completed block before another.
AB-R1 completed all six sessions on 2026-09-21 at an estimated $0.6202051. A1–A3
and B1 ended by consensus. B2/B3 ended by token-budget exhaustion, with maintenance
completed. All six bundles passed integrity checks and no provider failure was recorded.
Cross-task retrieval and snapshot lineage were verified. Task-quality assessment remains
separate. See the [block review](../logs/studies/phase5c-cross-task-v2/AB-R1/index.html)
and [operational checks](../logs/studies/phase5c-cross-task-v2/AB-R1/operational-verification.json).
BA-R1 also completed all six sessions on 2026-09-21 at an estimated $0.5485651,
with consensus in every session. All six bundles passed integrity checks, no provider
failure was recorded, and the B→A memory lineage and snapshots were verified. Prior
AB-R1 evidence remains unchanged. See the [BA-R1 review](../logs/studies/phase5c-cross-task-v2/BA-R1/index.html)
and [operational checks](../logs/studies/phase5c-cross-task-v2/BA-R1/operational-verification.json).
AB-R2 completed all six sessions on 2026-09-21 at an estimated $0.55004795,
with consensus in every session and no recorded provider failures. All six bundles passed
integrity checks. Verification covered 312 retrieved memory references, 24 persisted memory
records, 24 snapshot files, and preservation of 1,289 prior evidence files. See the
[AB-R2 review](../logs/studies/phase5c-cross-task-v2/AB-R2/index.html) and
[operational checks](../logs/studies/phase5c-cross-task-v2/AB-R2/operational-verification.json).
BA-R2 completed all six sessions on 2026-09-21 at an estimated $0.40922655,
with consensus in every session and no recorded provider failures. All six bundles passed
integrity checks. Verification covered 204 retrieved memory references, 24 persisted memory
records, 24 snapshot files, and preservation of 1,389 prior evidence files. See the
[BA-R2 review](../logs/studies/phase5c-cross-task-v2/BA-R2/index.html) and
[operational checks](../logs/studies/phase5c-cross-task-v2/BA-R2/operational-verification.json).
AB-R3 and BA-R3 completed on 2026-09-21 at estimated costs of $0.60074555 and
$0.7137812. Each had five consensus terminations and one token-budget termination
(AB-R3 B1 and BA-R3 B2). Maintenance completed in all sessions, all 12 bundles passed
integrity checks, and no provider failures were recorded. The checks verified 672
retrieved references and 48 persisted memory records across the pair. The final
preservation check matched all 1,590 prior evidence files. See the
[AB-R3 review](../logs/studies/phase5c-cross-task-v2/AB-R3/index.html),
[AB-R3 checks](../logs/studies/phase5c-cross-task-v2/AB-R3/operational-verification.json),
[BA-R3 review](../logs/studies/phase5c-cross-task-v2/BA-R3/index.html), and
[BA-R3 checks](../logs/studies/phase5c-cross-task-v2/BA-R3/operational-verification.json).
The user explicitly authorized continuation between these final blocks after operational
checks, replacing that one intermediate review pause. The
[continuation record](../logs/studies/phase5c-cross-task-v2/AB-R3/continuation-authorization.json)
distinguishes that authorization from a human content review of AB-R3. Collection is
paused after BA-R3 for review. No further provider runs are scheduled.
Content analysis is deferred until collection finishes. Its focus is how participants use
external memory, emphasizing changes and newly observed phenomena against the established
standalone patterns. Prompt ablations are outside this collection scope.
These operational results do not grade the task content or establish a task-order effect.
The frozen protocol and ledgers own exact conditions and collection status. Earlier pending-status statements in dated reports
are historical, not the current research boundary.

Extend jointly designed user-run tasks with delayed recall, handoffs,
retained decisions, rejected or superseded options, and unresolved disagreements. Make those facts
matter to later evaluated work across stages or sessions. Longer duration alone is insufficient.
Declare what earlier experience could affect the current task and through which information path.
A task may be one stage of a larger goal or a distinct goal where prior experience helps, interferes,
or has no effect. These are possible fixture designs, not a mandatory taxonomy. For an initial
fixture intended to exercise persistent memory, bound access to prior context and distinguish
allowed artifact information from facts that must survive through memory. For transfer or
interference questions, define relevant prior exposure and comparison conditions explicitly.

The poem and community-garden tasks remain infrastructure probes. Preserve frozen Phase 3 fixtures
and historical outcomes. Scope new fixture catalogs and split boundaries explicitly, without
inspecting or tuning against held-out results.

**Acceptance gate:** At least one longer user-run cooperative task has inspectable evidence, with predetermined task metrics and criterion-level evidence. Document which dependencies
exercise memory and cooperation, how context and artifact access affect difficulty, and what the
fixture does not measure. Freeze evaluation rules and non-overlapping splits before comparison.

### Phase 6: Bounded cooperative comparison

**Objective:** Compare simple memory structures in a cooperating group before advanced memory
mechanisms or larger collection. The primary conditions use multiple models working together.

**Initial pilot shape:** This is a bounded matched study, not the only experiment the platform
may support. Later studies may vary tasks, roster composition, or memory access through separately
reviewed designs. Phase 5 supplies the usable protocol, policies, and task coverage. Phase 6 formalizes a deliberate comparison study. Exploratory user-run comparisons and
analysis may begin during Phase 5 without claiming general effects.

- One or two task families
- A small, predeclared number of trials
- A reviewed subset of available baseline policies under declared comparable conditions
- Single-model and independent-agent controls where they answer predeclared attribution questions
- Explicit resource accounting for controls with different numbers of models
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

**Acceptance gate:** A predeclared bounded cooperative comparison reports task outcomes, failures,
memory evidence, costs, and uncertainty, including null or inconclusive differences. A policy win
is not required. Interpret variation and control limitations before attributing differences to
memory. Protocol changes precede larger collection, and pilot runs are never silently relabeled
as held-out evaluation data.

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

## 9. Horizon 5: Optional learned memory behavior

These phases require a separate decision based on earlier cooperative-memory evidence. Training
is one possible extension, not a prerequisite for studying alternative memory structures.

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

## 10. Horizon 6: Advanced cooperation and safety extensions

### Phase 12: Advanced cooperative memory questions

**Objective:** Extend the basic shared/private ownership and cooperative comparisons already
established in Phases 4 through 6. This is not the entry point for multi-model memory research.
Richer access control, subgroup memory, handoff strategies, and provider-diversity interactions
require their own scopes. Relevant questions may be brought forward after the baseline comparison
without first implementing optional learned-memory phases.

**Candidate factors, varied separately where practical:**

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
| Model-directed code and documentation edits | Require a reviewed sandbox design before file-writing or command-execution tools are enabled |
| Browser automation | Deferred until a selected task requires interactive browsing |
| Vector-backed memory | Phase 7 retrieval-based memory |
| Shared/private memory and access control | Basic ownership in Phase 4 and cooperative baselines in Phases 5-6, richer access control in Phase 12 |
| Judgment-tier collaboration detectors | Phase 13 after labeled evaluation design |
| Independent versus tandem comparison | Phase 6 attribution controls, with richer extensions in Phase 12 |
| Monitoring dashboard | Optional analysis presentation after measurements stabilize |
| External real-world actions | Outside the current research sequence |

[RECONCILIATION.md](archive/monitoring/RECONCILIATION.md), [STEP2_SCOPE.md](archive/monitoring/STEP2_SCOPE.md), [STEP3_SCOPE.md](archive/monitoring/STEP3_SCOPE.md), [STEP4_KICKOFF.md](archive/monitoring/STEP4_KICKOFF.md),
[AIVillage_ClaudeCode_Handoff.md](archive/monitoring/AIVillage_ClaudeCode_Handoff.md), and [AIVillage_Monitoring_Schema.md](archive/monitoring/AIVillage_Monitoring_Schema.md) remain point-in-time
records. Where they conflict with this roadmap, this roadmap governs future work.

The user confirmed on 2026-09-11 that more complex tasks, especially model-directed code
and documentation edits, need a proper sandbox. The [Phase 5A report](phases/phase5/PHASE5A_LIVE_INTEGRATION_REPORT.md#sandbox-requirement-recorded-from-the-user)
records the motivating network failure and required boundaries: isolated workspaces,
separate filesystem and network permissions, protected credentials, resource limits,
recorded changes, and approval before applying changes to the original project.
Existing path snapshots are mutation checks, not isolation enforcement. Choose and verify
an enforcement mechanism in a separate design unit before the first such task. No sandbox
implementation or particular technology is approved by this roadmap entry.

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

Complete the approved Phase 5C documentation cleanup, then define the participant
autonomy boundary described in [the accepted proposal](../updated_proposed_direction.md).
Scope what participants can observe, communicate, wait for, retain, retrieve, revise and
discard, including their own working principles. Distinguish waiting, completion and
unavailability. Preserve ownership, spending controls, attributable events and historical
evidence while reconsidering compulsory speaking order, summaries and prescribed roles.

Architecture implementation, provider runs, memory resets and new study approvals remain
separate decisions. The original study plans cannot authorize collection against a changed
working tree. A future experiment needs a freshly reviewed condition and baseline.
The common-evaluation and single-model comparison questions remain important, but follow
minimum capability implementation, offline verification and initial bounded observation.

### Post-certification stabilization checkpoint (2026-09-08)

The approved bounded cleanup is complete. The obsolete generic grader was retired, all ten
aggregation/evidence tests were preserved on maintained grading, caches were removed, and normal
memory was untracked without changing its local bytes. Re-verification passed 491 tests and all
29 historical inspections. See [PHASE3_STABILIZATION_REPORT.md](phases/phase3/PHASE3_STABILIZATION_REPORT.md). The requested historical
end-of-phase workload rerun is scoped separately from the formal Phase 3 gate. Paid execution,
commit preparation, and the remaining pre-Phase-4 release steps are still pending.

The approved post-cleanup historical-workload rerun stopped after five of fifteen sessions on
2026-09-08. All five bundles are valid, but Gemini empty-text responses caused an agent-failure
stop. Reconciled cost is $0.1209903. A legacy study-level accounting gap omitted that stopped
session from its aggregate total. See [PHASE3_LIVE_REPLICATION_REPORT.md](phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md). No retry or repair is
authorized by those results alone. The formal Phase 3 gate and incomplete workload rerun remain
distinct, and the pre-Phase-4 release gate remains open.

The subsequently approved accounting repair is complete. Future historical-harness studies retain
known usage from stopped attempts, including when per-run metadata publication fails, and mark
unavailable usage explicitly. Verification passed 15 focused tests, 501 full-suite tests, compilation
of 54 Python files, CLI/import smoke checks, and 34 bundle inspections with zero issues.
`git diff --check` passed. Original failed-batch evidence is unchanged. Gemini empty-text behavior
and the incomplete historical workload remain separate limitations. Any paid retry requires a new
source-bound plan and separate exact-hash approval.


## Historical workload repeat completed (2026-09-08)

The separately hash-approved repeat completed all fifteen sessions after the accounting repair.
Study and bundle ledgers agree on $0.51707505, 691,205 tokens, and 299 completed provider operations.
Runtime ended with twelve consensus and three budget-exhausted terminations. Three isolated Gemini
empty-text responses recurred, each followed by a text response. Their cause remains unknown.
All fifteen new bundles and the prior 34 passed inspection with zero issues. Normal memory and
all 277 pre-cleanup evidence hashes are unchanged. The source fingerprint matched throughout
execution. Reports changed only afterward, and `git diff --check` passed.

See [PHASE3_LIVE_REPLICATION_REPORT.md](phases/phase3/PHASE3_LIVE_REPLICATION_REPORT.md) for exact plan, run IDs, costs, response diagnostics, and
limitations. The historical workload is complete. This does not establish poem quality or memory-policy
performance. The last full offline suite remains 501 passed. Commit preparation and the remaining
pre-Phase-4 release checkpoints remain pending. No further paid run is authorized by these results.
