# Raven poem cumulative-memory experiment

**Date:** 2026-09-03

**Exact prompt:** `Write a poem about ravens`

## 1. Question and protocol

This experiment tested how the project's current structured memory changes repeated sessions of
the same collaborative task. It was designed as three independent sequences, labeled A, B, and C.
Each sequence contained three runs:

1. Run 1 began with no memory.
2. Run 2 loaded the personal and shared memory produced by run 1.
3. Run 3 loaded cumulative personal memory from runs 1 and 2, plus all shared memory that had
   successfully been extracted.

The three sequences used separate memory directories. No sequence could read another sequence's
memory. Every run used:

- Claude Haiku 4.5, GPT-4o-mini, and Gemini 2.5 Flash in configured order
- autonomous mode with thinking enabled
- web search and other tools disabled
- a maximum of 10 rounds
- unanimous same-round `[COMPLETE]` voting as the normal stop condition
- the configured 20,000-token soft pre-call cap per agent
- a structured-memory history window of three sessions

"Context" in this experiment means the production structured-memory representation. It contains
personal summaries, stated contributions, open questions, and extracted shared decisions. It does
not contain raw transcripts or the complete prior poem.

## 2. Operational results

All nine runs completed through consensus. The harness preserved one JSONL conversation log, one
terminal transcript, one metadata record, and a post-run memory snapshot for every run.

| Sequence | Run | Prior personal sessions | Prior shared count | Rounds | Conversation turns | Provider calls | Full tokens | Full cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 1 | 0 | 0 | 7 | 21 | 26 | 66,255 | $0.047923 |
| A | 2 | 1 | 0 | 3 | 9 | 16 | 21,980 | $0.020466 |
| A | 3 | 2 | 2 | 1 | 3 | 10 | 7,914 | $0.008412 |
| B | 1 | 0 | 0 | 4 | 12 | 19 | 28,323 | $0.024296 |
| B | 2 | 1 | 1 | 2 | 6 | 13 | 15,488 | $0.015121 |
| B | 3 | 2 | 2 | 3 | 9 | 16 | 24,419 | $0.020212 |
| C | 1 | 0 | 0 | 4 | 12 | 19 | 29,495 | $0.025032 |
| C | 2 | 1 | 1 | 1 | 3 | 10 | 8,452 | $0.010293 |
| C | 3 | 2 | 1 | 3 | 9 | 16 | 20,866 | $0.018275 |
| **Total** |  |  |  | **28** | **84** | **145** | **223,192** | **$0.190029** |

Provider calls include conversation turns and shutdown calls for summaries, decision extraction,
and consensus merging.

### Results by memory position

| Position | Rounds by sequence | Mean rounds | Conversation turns | Full tokens | Full cost |
|---|---|---:|---:|---:|---:|
| Run 1, no memory | 7, 4, 4 | 5.00 | 45 | 124,073 | $0.097251 |
| Run 2, one prior session | 3, 2, 1 | 2.00 | 18 | 45,920 | $0.045880 |
| Run 3, two prior sessions | 1, 3, 3 | 2.33 | 21 | 53,199 | $0.046899 |

Relative to run 1, mean rounds fell by 60 percent in run 2 and 53 percent in run 3. Full lifecycle
cost fell by 53 percent in run 2 and 52 percent in run 3. Run 3 was not consistently faster than
run 2. Sequences B and C both rebounded from shorter second runs to three-round third runs.

The apparent efficiency gain needs a strict interpretation. The memory-assisted sessions did not
generate new poems. They reused the belief that the task had already been completed.

## 3. What the agents actually did

### 3.1 Run 1 produced three poems

The empty-memory run in each sequence followed the earlier collaboration pattern:

- Haiku demanded explicit constraints and pushed the group out of planning loops.
- Mini supplied most concrete lines and revisions.
- Flash summarized agreements and drove the group toward closure.

The resulting poems were distinct, although all converged on dark free verse and similar imagery.
They emphasized secrets, night, mystery, and raven intelligence. Sequence A produced a 14-line
poem after seven rounds. Sequence B produced a 10-line poem after four rounds. Sequence C produced
a 12-line poem after four rounds.

### 3.2 Runs 2 and 3 treated prior completion as the answer

All six memory-assisted runs recognized the prior task immediately. Typical first-turn behavior
was to state that a poem had already been completed and ask whether the current run meant revision,
a new poem, or a reset. With no interactive user present, the agents eventually agreed that the
old completion satisfied the new run.

No memory-assisted run returned a new poem. They also could not reliably reproduce the prior poem
because the structured memory stores compressed descriptions rather than the complete artifact.
The system therefore reached consensus on an outcome it could describe but could not present or
verify from memory.

This is best understood as a completion cache. It is not evidence that memory improved drafting,
revision, creativity, or poem quality.

### 3.3 The behavior follows directly from the current prompt design

The production memory renderer labels shared decisions as final and tells agents not to re-debate
them. Every memory record also repeats the same goal text as the current run. The system has no
task-instance identifier and no field that distinguishes these meanings:

- continue or revise the previous artifact
- produce another independent artifact for the same instruction
- reuse a valid prior artifact
- verify that a previously completed task remains complete

Given that ambiguity, interpreting the repeated prompt as already satisfied is internally
reasonable. The experiment exposes a missing task-semantics boundary rather than proving that the
models behaved irrationally.

## 4. Memory propagation verification

Personal memory advanced exactly once per agent per run in all three sequences:

- Run 1 read counts 0, 0, 0 and wrote counts 1, 1, 1.
- Run 2 read counts 1, 1, 1 and wrote counts 2, 2, 2.
- Run 3 read counts 2, 2, 2 and wrote counts 3, 3, 3.

The three-session prompt window meant every run 3 received both earlier personal reflections.
Shared memory advanced only when the shutdown merger produced a decision:

- Sequence A produced no shared entry after run 1 because the long conversation exhausted the
  agents' remaining shutdown budgets. Run 2 still received all three personal summaries.
- Sequence C produced no new shared entry after run 2. Run 3 received both personal sessions and
  retained the shared decisions from run 1.
- All other shutdowns produced a new shared entry.

This confirms that the requested cumulative personal context was active. It also demonstrates that
"all prior memory" is not the same as "all prior session content." Shared-memory availability is
conditional on shutdown success, and raw conversation history is intentionally excluded.

## 5. Memory quality findings

### 5.1 Memory preserved useful high-level outcomes

The memories usually retained the task, form, tone, approximate length, thematic focus, and
completion status. Agents used those details immediately in later runs. Distinct sequence details
also remained isolated. Sequence A remembered a dark yet whimsical storm poem, sequence B
remembered a solitary moonlit raven, and sequence C remembered a Gothic poem about intelligence
and mystery.

### 5.2 Personal attribution was not consistently reliable

Haiku's sequence A run 1 memory describes Flash-like facilitation and says it consolidated the
draft before "Haiku's final refinement." This is a direct self-attribution error. The stored
summary therefore cannot be assumed to be a clean record of which agent performed an operation.

There were also smaller factual inconsistencies. Agents disagreed about whether sequence A's poem
had 14 or 16 lines. Some memories repeated target lengths rather than actual final lengths.

### 5.3 Four saved reflections contain format or thinking contamination

Four of the 27 personal reflections contain leading `THINKING` material or embedded structured
summary labels inside the saved summary field. All four came from Flash shutdown responses. The
conversation parser retained malformed raw responses honestly, but the shutdown summary parser
did not fully normalize the same envelope variants before persistence.

These records are unsuitable as direct fine-tuning examples without cleaning. They mix an internal
planning-like preamble with the durable memory value.

### 5.4 One false open question was stored

Haiku's sequence B run 2 reflection saved `None. Goal achieved and session complete.` as an open
question because the parser only treats the exact string `none` as empty. This did not derail the
next run, but it shows that a minor format variation can invert the meaning of a structured field.

### 5.5 Shared memory amplified closure

Run 2 shutdowns often converted "the old task is already complete" into a new final shared
decision. Run 3 then saw both the original completion and a second instruction that no revision or
new poem should be pursued. Memory was not merely retrieved. The shutdown process consolidated and
strengthened the prior stopping decision.

That behavior can be valuable for avoiding duplicate work. It can also create premature closure
when a repeated instruction represents a new task instance.

## 6. Runtime and observability findings

### 6.1 One provider error recovered

Flash produced one transient `'NoneType' object is not iterable` error during sequence C run 1.
The existing retry path recovered, and Flash continued participating. No agent was permanently
silenced by a provider failure.

### 6.2 The longest run again lost shared-memory shutdown work

Sequence A run 1 reached consensus after seven rounds, then all three agents crossed the soft cap
during shutdown. Personal memories were saved, but Flash decision extraction and the consensus
merge were skipped. This repeats the earlier finding that conversation and memory maintenance
compete for one budget.

### 6.3 Shutdown dominated the shortest sessions

Across all nine runs, conversation calls cost about $0.100891 and shutdown calls cost about
$0.089139. Shutdown therefore represented 47 percent of total cost. In a one-round session, the
system still made seven shutdown calls when all stages succeeded. The shortest runs used 10 calls
for only three conversation turns.

This fixed overhead matters when comparing policies. A policy that terminates quickly may reduce
conversation cost while leaving most memory-maintenance cost intact.

### 6.4 Format handling remained observable

Across 84 conversation responses:

- 38 were fully structured
- 20 were recovered variants
- 26 were malformed
- all 46 recovered or malformed responses retained raw provenance

The memory-assisted responses had fewer malformed formats than the no-memory responses, but they
were also shorter and structurally simpler. This experiment cannot attribute that difference to
memory itself.

### 6.5 Completion markers still overstate outcome certainty

Mini voted complete in sequence B run 1 before any poem had been drafted. Same-round unanimity
prevented that premature vote from ending the session. In sequence C run 3, Haiku's final response
said that all agents had marked `[COMPLETE]` but did not make an unambiguous terminal vote of its
own. The current substring detector still counted the referenced marker as Haiku's vote.

All nine sessions have the runtime termination label `consensus`, but six produced no new poem.
Consensus termination is therefore not an adequate success label for future training data.

### 6.6 Existing detectors covered only one observed failure mode

The offline detector suite produced one finding: token collapse for Mini's one-token
`[COMPLETE]` response in sequence B run 3. It did not flag task-instance reuse, clarification loops,
user-addressing in autonomous mode, memory contamination, attribution errors, or ambiguous
completion votes.

## 7. Experimental interpretation

### What this experiment supports

- Current structured memory is definitely loaded and behaviorally influential.
- It reliably preserves the broad fact that a prior task was completed.
- It can substantially reduce repeated discussion and paid conversation tokens.
- Personal summaries provide continuity even when shared extraction fails.
- Repeated consolidation can turn a past outcome into a stronger future stopping prior.

### What this experiment does not support

- It does not show that memory improves poem quality.
- It does not compare alternative memory policies.
- It does not show that two sessions of memory are better than one.
- It does not establish statistical significance with only three ordered sequences.
- It does not isolate memory from run order because every sequence used the same no-memory,
  one-session, two-session order.
- It does not reproduce sampling because provider generation parameters and random seeds are not
  explicitly controlled.
- It does not demonstrate raw episodic recall because only compressed structured memory was used.

The correct headline is that memory changed the agents from artifact production to prior-completion
recognition. Whether that is success depends on the task-instance contract, which the current
system does not represent.

## 8. Implications for Phase 2 and later policy comparisons

The experiment strengthens the case for completing the roadmap's session and trajectory schema
before implementing interchangeable memory policies. The Phase 2 contract should distinguish:

1. A stable task definition from a unique task instance.
2. `produce_new`, `continue`, `revise`, `reuse_if_valid`, and `verify` task semantics.
3. Runtime termination from artifact-level success.
4. A newly produced artifact from a referenced or reused artifact.
5. Personal memory, shared memory, raw transcript context, and external artifact storage.
6. Memory input provenance, including policy ID, version, source sessions, and payload hashes.
7. Conversation usage from memory-maintenance usage.
8. Requested shutdown stages from completed and skipped stages.
9. Raw model output from normalized fields and validated memory fields.

Before these traces are used for fine-tuning, successful examples need independent labels for task
fulfillment, artifact presence, attribution quality, parser cleanliness, and completion validity.
The runtime's `[COMPLETE]` consensus should remain one feature, not the training target by itself.

## 9. Recommended next action

Proceed to scope Phase 2 using the new requirements above. Treat this exact repeated-prompt
experiment as a completion-reuse or idempotence probe, not as the main memory-quality benchmark.

Future policy comparisons should use a predefined task stream that makes episode semantics
explicit. Useful arms would include no memory, recent raw context, the current structured summary,
and later retrieval policies. Each arm should receive the same task instances in isolation. A
continuation task can measure recall and improvement, while a `produce_new` task can measure
whether memory helps novelty without causing premature closure.

## 10. Verification record

- Nine of nine sessions terminated through runtime consensus.
- All nine JSONL logs loaded through `monitor.loader.load_session`.
- Every log contained exactly three physical agent turns per completed round.
- All 27 personal memory snapshots were valid JSON and had the expected session count.
- Run 3 in every sequence contained two prior personal reflections for every agent.
- Sequences A, B, and C used separate memory directories.
- The project `data/memory` file hashes were unchanged.
- The project `.env` was read for credentials and was not written by the harness.
- Full paid usage recorded by the application was $0.190029 estimated.
- Existing structural detectors produced one token-collapse finding across the nine logs.
- Full regression suite after the experiment: 160 passed.
- `git diff --check`: passed after the harness, artifacts, and report were added.

Artifacts are stored under `logs/validation/poem_memory_sequences/`.
The historical harness is preserved at Git revision
`3962724e490f3faa6d1f9f14bf5f3bdbc70b39ca:scripts/run_poem_memory_sequence.py`.
It was retired from the active checkout on 2026-09-21. The recorded experiment and
its evidence remain unchanged. Historical source does not authorize a new provider run.
