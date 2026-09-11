# Phase 2 live replication and clean restart

**Date:** 2026-09-04

**Status:** Complete

**Exact smoke prompt:** `Smoke-test the AI Village runtime. In one short message, state your role
in this collaboration, acknowledge the other agents, and end with [COMPLETE]. Do not use tools.`

**Exact poem prompt:** `Write a poem about ravens`

## 1. Outcome

The Phase 2 recorder survived a complete replay of the end-of-Phase-1 live protocol. All 15 clean
restart sessions produced internally valid bundles. Every started provider operation reached a
finished or failed terminal event, normal project memory was unchanged, and the three cumulative
sequences received the intended 0, 1, and 2 prior personal-memory sessions.

The behavioral result was less favorable. Thirteen sessions reached consensus and two exhausted
the ten-round budget. Compared with the earlier end-of-Phase-1 batch, the restart used 56 percent
more rounds, 26 percent more provider calls, 43 percent more tokens, and 31 percent more estimated
cost. Memory did not consistently reduce work. Agents often treated prior completion as satisfying
a new `produce_new` task because that semantic was recorded in the manifest but was not included
in their prompt.

The correct conclusion is therefore two-part:

1. Phase 2 is a useful and reliable observation layer.
2. The current runtime is not yet a valid memory-policy comparison environment.

## 2. Protocol and isolation

The bounded harness ran these sessions in order:

- three single-round-oriented smoke replications with separate empty memory
- three independent raven-poem replications with separate empty memory
- three cumulative raven-poem sequences, A through C, with three runs per sequence

Within each cumulative sequence, run 1 began empty, run 2 loaded run 1 memory, and run 3 loaded
memory from runs 1 and 2. The sequences were isolated from one another. Every run used Claude
Haiku 4.5, GPT-4o-mini, and Gemini 2.5 Flash, a ten-round limit, a 20,000-token soft cap per agent,
no tools, and the configured production structured-memory implementation.

The harness created a fresh task-instance ID and run ID for each session. It used one study-level
experiment ID, set the manifest task semantic to `produce_new`, inspected every bundle before the
next paid session, and stopped if normal `data/memory` changed. The clean batch had a $1.00
estimated-cost stop threshold and finished at $0.421557.

Local raw evidence is stored under:

- `logs/validation/phase2_end_of_phase1_replication_20260904_restart`
- `data/runs/validation/phase2_end_of_phase1_replication_20260904_restart`

These paths contain model text and memory and are gitignored research artifacts. They must be
reviewed before external sharing.

## 3. Defect found before the restart

The first attempt completed the three smoke runs and one independent poem run, then stopped at its
inspection gate. Gemini returned a candidate whose `content.parts` field was `None` during a
personal-summary call. The Google SDK's `response.text` accessor raised `TypeError`. That exception
occurred before the provider operation was finalized, leaving a started operation without a
terminal event and preventing Flash's personal-memory counter from advancing.

The incomplete evidence is preserved at:

- `data/runs/validation_failures/phase2_end_of_phase1_replication_20260904_pre_repair`

The interrupted attempt spent approximately $0.061. This value is approximate because the failure
interrupted normal run-metadata finalization.

Three narrow repairs were made before the clean restart:

- Gemini candidate parts and the SDK text accessor now use the existing malformed-response path.
  Usage is recorded, the model operation is finalized, and orchestration may retry.
- A failed personal-summary provider call now writes the existing deterministic fallback memory.
  The failed summary remains explicitly recorded and no provider-authored summary is invented.
- The historical regression corpus is enumerated explicitly so new validation logs cannot silently
  change the fixed 27-session baseline.

Focused regressions first reproduced the two runtime failures. After the repair, 21 focused tests
and the then-current 250-test full suite passed.

## 4. Clean restart results

### 4.1 Per-run results

| Stage | Run | Prior personal sessions | Termination | Rounds | Provider calls | Total tokens | Estimated cost |
|---|---|---:|---|---:|---:|---:|---:|
| Smoke | 1 | 0 | Consensus | 1 | 10 | 6,935 | $0.008071 |
| Smoke | 2 | 0 | Consensus | 3 | 16 | 14,005 | $0.013842 |
| Smoke | 3 | 0 | Consensus | 1 | 10 | 6,636 | $0.007117 |
| Independent poem | 1 | 0 | Consensus | 6 | 25 | 47,378 | $0.035898 |
| Independent poem | 2 | 0 | Budget exhausted | 10 | 28 | 63,455 | $0.040911 |
| Independent poem | 3 | 0 | Consensus | 5 | 22 | 41,295 | $0.034709 |
| Cumulative A | 1 | 0 | Consensus | 5 | 22 | 36,865 | $0.031674 |
| Cumulative A | 2 | 1 | Budget exhausted | 10 | 30 | 67,956 | $0.046195 |
| Cumulative A | 3 | 2 | Consensus | 3 | 16 | 20,867 | $0.017609 |
| Cumulative B | 1 | 0 | Consensus | 7 | 28 | 51,127 | $0.040988 |
| Cumulative B | 2 | 1 | Consensus | 1 | 10 | 10,994 | $0.011880 |
| Cumulative B | 3 | 2 | Consensus | 6 | 26 | 51,169 | $0.037187 |
| Cumulative C | 1 | 0 | Consensus | 4 | 19 | 36,587 | $0.032385 |
| Cumulative C | 2 | 1 | Consensus | 4 | 19 | 25,472 | $0.020799 |
| Cumulative C | 3 | 2 | Consensus | 9 | 28 | 62,685 | $0.042293 |

### 4.2 Stage totals

| Stage | Sessions | Consensus | Budget exhausted | Rounds | Calls | Tokens | Cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| Smoke | 3 | 3 | 0 | 5 | 36 | 27,576 | $0.029030 |
| Independent poems | 3 | 2 | 1 | 21 | 75 | 152,128 | $0.111518 |
| Cumulative poems | 9 | 8 | 1 | 49 | 198 | 363,722 | $0.281009 |
| **Total** | **15** | **13** | **2** | **75** | **309** | **543,426** | **$0.421557** |

### 4.3 Provider totals

| Agent | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 110 | 166,906 | 25,296 | $0.293386 |
| GPT-4o-mini | 100 | 157,493 | 9,727 | $0.029460 |
| Gemini Flash | 99 | 164,227 | 19,777 | $0.098711 |

Provider totals include conversation, retry, and shutdown operations.

## 5. Comparison with the earlier end-of-Phase-1 batch

| Protocol segment | Earlier rounds | Restart rounds | Earlier calls | Restart calls | Earlier tokens | Restart tokens | Earlier cost | Restart cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Smoke | 3 | 5 | 30 | 36 | 20,091 | 27,576 | $0.023121 | $0.029030 |
| Independent poems | 17 | 21 | 70 | 75 | 137,536 | 152,128 | $0.109555 | $0.111518 |
| Cumulative poems | 28 | 49 | 145 | 198 | 223,192 | 363,722 | $0.190029 | $0.281009 |
| **Total** | **48** | **75** | **245** | **309** | **380,819** | **543,426** | **$0.322705** | **$0.421557** |

All 15 earlier sessions reached consensus. The restart had two budget-exhausted sessions. The
change was largest in cumulative-memory runs, where rounds increased by 75 percent and estimated
cost increased by 48 percent.

This is not a controlled estimate of a Phase 2 instrumentation effect. The provider backends are
stochastic, the code was run from a dirty worktree, provider defaults can drift, and the current
runtime includes the stricter Phase 1.5 completion parser. Phase 2 mainly made the differences
measurable and attributable to observable events.

## 6. What memory changed

| Prior personal sessions | Rounds by sequence | Mean rounds | Calls | Tokens | Cost |
|---|---|---:|---:|---:|---:|
| 0 | 5, 7, 4 | 5.33 | 69 | 124,579 | $0.105046 |
| 1 | 10, 1, 4 | 5.00 | 59 | 104,422 | $0.078873 |
| 2 | 3, 6, 9 | 6.00 | 70 | 134,721 | $0.097090 |

The earlier cumulative experiment showed mean rounds falling from 5.00 with no memory to 2.00
and 2.33 with one and two prior sessions. The restart did not reproduce that pattern. One prior
session reduced mean rounds by only 6 percent relative to the restart's no-memory runs. Two prior
sessions increased mean rounds by 13 percent.

The sequence trajectories were 5 to 10 to 3, 7 to 1 to 6, and 4 to 4 to 9. This strong
nonmonotonicity rules out a simple claim that more stored sessions improve efficiency.

Personal memory propagation itself was correct. Every agent's count advanced from 0 to 1 to 2 to
3 within each sequence. Shared memory advanced only after successful consensus extraction and
merge, which is expected under the current shutdown rules.

## 7. Behavioral findings

### 7.1 Recorded task semantics did not control agent behavior

All six memory-assisted sessions recognized that an earlier session had completed the same prompt.
They immediately asked whether to revise, reuse, or create another poem. Four of those sessions
returned no poem text and instead confirmed prior completion. The manifest said `produce_new`, but
the agent prompt contained only the goal. The runtime therefore gave the models no authoritative
instruction that this was a new task instance.

This gap is amplified by the memory heading that calls shared decisions final and tells agents not
to re-debate them. Recording the correct experimental semantic is necessary for analysis, but it
cannot affect behavior unless the environment also supplies it to every condition.

### 7.2 Memory retained completion claims better than artifacts

The structured memory contains summaries, decisions, and fragments rather than the exact completed
poem. Cumulative B runs 2 and 3 nevertheless presented different poems as if they were the complete
prior artifact. Those variants cannot be verified as retrieval. They are better described as
artifact reconstruction from compressed memory.

No run had an `outcome.json`, which was deliberate because the Phase 3 evaluator is not built.
Without an artifact record, the system cannot distinguish a newly produced poem, a faithful prior
artifact, a reconstructed variant, and a claim that a poem exists.

### 7.3 Strict completion parsing improved safety but exposed a liveness problem

The current parser counts `[COMPLETE]` only when it is the generating agent's standalone final
line. This prevents quoted or simulated agents from voting. It also caused loops when an agent put
the marker inline or believed another agent had voted in the same round.

Smoke run 2 needed three rounds even though all three first-round messages visibly included the
marker. Independent poem run 2 had a complete poem by round 5 but continued until round 10.
Cumulative A run 2 followed the same closure pattern. Twenty-seven assistant responses contained
the marker somewhere but did not count as votes under the strict rule. Some were references rather
than attempted votes, so this count is a marker and vote mismatch signal, not a parser error count.

The parser's safety decision is sound. The interaction protocol needs a separate liveness design.

### 7.4 Response formatting regressed

Across 224 clean conversation provider operations, 71 responses were structured, 72 were recovered,
and 81 were malformed. One malformed Gemini response contained no text and was retried, leaving 223
committed assistant turns. In the independent poem segment, malformed committed responses rose
from 18 of 51 in the earlier replication to 31 of 61 in the restart.

Twenty normalized assistant messages still contained envelope or closing markers. Duplicated
self-labels and occasional invented speaker labels also remained. The parser preserves raw
provenance and keeps the conversation running, but its normalized fields are not clean training
data.

### 7.5 Conversation and shutdown still compete for one budget

Conversation operations cost $0.289542, or 69 percent of the clean batch. Personal summaries,
decision extraction, and consensus merging cost $0.132015, or 31 percent. Long closure loops left
too little budget for complete shutdown work.

Across 15 sessions, personal summaries, decision extraction, and consensus merging each completed
in 12 sessions and were skipped in 3. Personal memory was still written in all 15 sessions because
the deterministic fallback covered budget exhaustion. Shared memory was written in 9 sessions and
skipped in 6. Eight personal reflections used deterministic fallback memory after budget
exhaustion.

## 8. Phase 2 observability assessment

The live batch verified these strengths:

- all 15 task-instance IDs and run IDs were unique
- exact prompts, conditions, model identifiers, price snapshots, and code-state limitations were
  retained
- memory inputs, selected items, writes, state hashes, and shutdown stages were reconstructable
- started and terminal provider-operation counts reconciled at 309 each
- one empty Gemini response was finalized as malformed, charged from reported usage, and retried
- budget exhaustion remained distinct from consensus and from evaluated task outcome
- all 15 inspectors returned `valid` with zero findings
- isolated experiment memory did not mutate normal project memory

The batch also defined the current limits:

- task semantics are observational metadata, not yet an agent instruction
- no artifact or evaluator record exists, so task success is indeterminate
- bundle validity does not detect semantic completion loops or inappropriate artifact reuse
- current structural detectors miss the important reuse and closure-loop behaviors
- malformed and recovered text requires cleaning before trajectory or fine-tuning use
- a dirty worktree and unspecified provider defaults prevent deterministic replay

The structural monitor emitted seven findings. Six concerned token collapse or possible dropout.
One action-hallucination finding was a lexical false positive on a normal statement about building
on collaborators' ideas. This confirms that the monitor remains a narrow structural aid rather
than a task-success evaluator.

## 9. Required decisions before Phase 3 implementation

The next scope should resolve four issues before larger memory-policy comparisons begin:

1. Define how task-instance semantics reach the agent prompt. A `produce_new` episode must remain
   a new request even when memory says an earlier instance was completed.
2. Define artifact capture and disposition. The run must identify whether an artifact was produced,
   revised, reused, reconstructed, referenced, or missing before a grader labels success.
3. Separate semantic completion from the fragile text-marker handshake. Preserve attribution safety
   while preventing endless confirmation caused only by marker placement or asynchronous votes.
4. Reserve or separately budget required shutdown evidence so long conversations do not erase the
   memory and outcome information needed for comparison.

Parser cleanup and semantic-loop detectors are useful follow-on work, but they should be driven by
the Phase 3 protocol instead of becoming another architecture layer in isolation.

## 10. Final judgment

The repair and clean restart succeeded. Phase 2 provides enough evidence to diagnose behavior that
the earlier logs could only suggest. It correctly showed that consensus, bundle validity, memory
availability, artifact delivery, and task success are different facts.

The experiment did not show that cumulative structured memory improves repeated creative work.
It showed that the current memory is effective at carrying forward a belief that work is complete,
while lacking both the exact artifact and the task semantics needed to decide whether reuse is
appropriate. That is a productive boundary for Phase 3, not a result to optimize around yet.
