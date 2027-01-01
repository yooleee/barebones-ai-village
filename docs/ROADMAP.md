# AI Village roadmap

## Direction

Build an environment in which different models can develop their own ways of collaborating
and managing external memory. Study the resulting behavior, its continuity across tasks,
and whether it improves outcomes. The [accepted proposal](../updated_proposed_direction.md)
owns this direction. Detailed interfaces and implementation scope remain open.

Earlier work concentrated on recording, formal task protocols, interchangeable memory
policies and repeatable task sequences. Those foundations remain useful. The next priority
is a minimal combination of independent participation and participant-controlled memory,
not completing every previously numbered advanced-memory phase in order.

## Implemented foundation

| Area | Implemented capability | Limit |
|---|---|---|
| Runtime | Existing provider loop plus independent participation and a concurrent single-provider runner with participant-specific models | Default CLI uses fixed rounds. New provider path has only offline verification |
| Recording | Versioned manifests, observable events, exact artifacts, inspection and readable companions | Record integrity does not establish task success |
| Formal tasks | Task semantics, source-bound artifacts, candidate approvals and evaluation | Optional strict workflow, with known live compliance and formal budget limits |
| Memory | Legacy policies plus participant-owned SQLite lifecycle and working principles in the offline coordinator | New provider path reaches memory through recorded participant actions. Live behavior is unverified |
| Studies | Isolated single-use plans, stage snapshots and review between blocks | Existing runners encode historical study conditions |
| Monitoring | Offline structural signals | Not a measure of collaboration value or faithful hidden reasoning |

Phases 1–4 established these foundations. Phase 5A added formal discussion/review actions,
then explicitly retired successful full-roster protocol compliance as a prerequisite for
memory research. Phase 5B explored short related tasks. Phase 5C collected 18 matched
standalone and 36 cross-task sessions, alongside earlier exploratory and failed attempts.
The observations establish neither causal memory benefit nor group superiority.

The private repository retains completed plans and historical narratives from the
`pre-audit` checkpoint, commit `5e17f5a`, and earlier Git history. Current documentation
explains supported behavior and consequential findings rather than replaying each patch.

The offline coordinator now joins independent work, waiting/resumption, directed messages,
owned SQLite memory, and current participant-authored principles. Version-2 evidence records
exact observations, action intent, receipts, private result delivery, and shared-change
notifications. Scripted tests cover permission boundaries and interrupted persistence.
A serial OpenAI Chat Completions action step now connects provider responses to that
coordinator. Schema 2.1 captures the complete prepared application request, response,
reported usage and action attribution. Attempt/byte/completion limits and stop behavior
are verified with simulated HTTP responses, not live provider calls. A bounded runner
now overlaps requests through the existing adapter while serializing memory, state and
recording on one coordinator thread. Schema 2.2 records the concurrency/duration contract
and independently attributed attempts. Timer resumption, temporary reservation deferral,
graceful stop/drain and interleaved evidence inspection are verified offline. This establishes
infrastructure capabilities, not evidence that models use them effectively.
Participant-specific execution plans now separate model settings and limits from shared
session allowances. Schema 2.3 records the immutable roster assignments, unequal reservations
and participant usage. Offline checks cover routing, memory isolation and limit enforcement,
including two participants using the same model. Additional providers and live qualification
remain pending.

## Next sequence

### 1. Define participant autonomy

Specify what a participant can observe and choose. The initial questions are communication
recipients, shared versus personal context, memory operations, working-principle revision,
and how changes become visible when a participant resumes. Distinguish waiting, completion,
unavailability and exhausted resources. A waiting participant must not force every other
participant to stop, and a scheduler should execute choices rather than prescribe rounds.

Reduce behavioral prescriptions while retaining operational boundaries. Natural-language
communication does not require unrestricted side effects. Memory content can be free-form
while ownership, operation identity and revisions remain structured evidence. Deleting an
active memory may leave a research audit record that is inaccessible to participants.

The owner sets tasks and initial conditions and observes results. Coaching, manual memory
changes or other interventions during a study must be identified rather than treated as
participant learning. Minimal initial personas are a proposal for this architecture review,
not an already implemented or empirically validated condition.

### 2. Build the smallest useful environment

Introduce independent execution and participant-operated memory incrementally. Reuse the
recording and provider boundaries where suitable, but do not force the new behavior through
an old round-based contract simply to preserve the implementation shape. Decide scheduling,
state ownership, concurrent updates and message delivery explicitly before coding them.

Participants should be able to retain, retrieve, revise and discard experience, and revise
their own working principles. This does not require vector search, a learned controller,
a new framework or every advanced-memory operation at once. A principles file remains
external context, not a change in model weights or evidence of a stable personality.

The new architecture needs its own reviewed implementation units. Retiring an old runner,
changing provider capabilities or adding filesystem tools requires identifying its callers,
recording consequences and verification needs. Historical records must remain interpretable.

### 3. Verify offline

Test observable capability contracts: independent work, waiting/resumption, attributable
messages, owned memory transitions and declared budget/permission enforcement. Verify that
stale state, conflicting changes, crashes and unavailable participants remain distinguishable.
Do not make all participants agree or follow a preferred strategy merely to pass a test.

Preserve the separation of runtime termination, artifact disposition and evaluated outcome.
A model's description of what happened is not a substitute for recorded state changes.
Use scripted provider responses to test infrastructure before buying live observations.

### 4. Observe bounded behavior

Choose tasks that give the capabilities a meaningful use, then observe whether participants
exercise them. Retain mistakes, non-use, disagreement and unsuccessful sessions. Memory
references and longer conversations are not goals in themselves. Questions include what
participants choose to save, whether they retrieve relevant experience, how they revise
beliefs or procedures, and whether working principles affect subsequent behavior.

Live collection requires a newly approved bounded condition. Record prompts, versions,
access, initial state and resource accounting. Existing approvals and preserved plans do
not authorize execution against a changed source tree.

### 5. Compare conditions

After the minimum environment works, use single-model controls and selected coordination
or memory comparisons. A common evaluation framework should cover outcome quality,
collaboration contribution, memory use, resources and variation, with task-specific checks
for correctness. A benchmark suite, scoring method and resource-matching rule remain to
be chosen. One pooled cooperation score is not assumed.

Tasks and rosters can change across studies. Claims about a particular factor require
matched conditions or other explicit controls. Historical fixed-round studies cannot
serve as automatically matched controls for a new autonomous environment.

## Later possibilities

Selective retrieval, consolidation, reflection and forgetting may become useful as actual
behavior reveals a need. Learned retrieval or retention policies, curated training data,
parametric continual learning and richer monitoring remain optional research directions.
They are not prerequisites for the immediate autonomy objective. Avoid implementing them
merely to preserve the old Phase 6–13 numbering.

File-editing or command-execution tasks additionally require a reviewed sandbox with
separate filesystem/network access, credential separation, resource limits and attributable
changes. Existing protected-path snapshots detect mutation but do not prevent unauthorized
operations. Provider network access does not itself sandbox model tools.

## Current constraints and next decision

The current runtime still has sequential rounds, automatic structured maintenance and
soft pre-call usage gates. Formal plans do not simultaneously enforce the legacy
per-participant cap, contrary to earlier plan prose. That guarantee must be resolved
before it is promised for a new formal run. Tool compatibility and complete tool-context
recording are not established across all provider settings.

Next, scope additional provider adapters around the verified participant-specific
configuration and runner. Operator CLI startup remains separate from the programmatic
interface. Review how each adapter preserves complete input, usage, timeout and action
contracts. Graceful draining does not supply a hard shutdown deadline or crash resumption.
Qualify concrete model capabilities and a bounded live pricing/resource contract before
any live observation. The new path enforces attempt, request-byte and reserved completion
limits. It does not equate input bytes with tokens or claim a hard monetary ceiling. The existing round runtime remains available. Keep the accepted proposal
as the direction owner rather than create a new kickoff for each checkpoint. Use the [documentation index](README.md) for technical references and bounded
research findings. No provider run, memory reset or architecture implementation is
authorized by this roadmap alone.
