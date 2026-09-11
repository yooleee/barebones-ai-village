# Raven poem live replication

**Date:** 2026-09-03

**Exact prompt:** `Write a poem about ravens`

## 1. Purpose and protocol

This validation repeated the creative task used by the Phase 1 and Phase 2a historical sessions.
It tested whether the stabilized runtime still produces a poem through multi-round collaboration
and whether earlier behavioral patterns remain visible.

Each of the three new runs used:

- Claude Haiku 4.5, GPT-4o-mini, and Gemini 2.5 Flash in configured order
- a fresh empty memory directory, isolated from the other runs and project memory
- autonomous mode with thinking enabled
- web search and other tools disabled
- a maximum of 10 rounds
- unanimous same-round `[COMPLETE]` voting as the normal stop condition
- the configured 20,000-token soft pre-call cap for each agent

Conversation logs were retained. Generated memories were isolated in temporary directories and
were not added to the project's research memory.

## 2. Historical baselines

| Session | Rounds | Conversation turns | Conversation tokens | Cost at current rates | Final poem |
|---|---:|---:|---:|---:|---|
| Phase 1 Test 1 | 5 | 12 | 15,827 | $0.013449 | 8 lines |
| Phase 2a replication | 4 | 12 | 26,694 | $0.022370 | 16 lines |

The Phase 1 run predates structured completion voting. Participation became uneven as agents
naturally stopped contributing. The Phase 2a run is the closer software baseline because it used
the same three model IDs and structured stopping. Its first Gemini turn simulated a long dialogue
among the other agents rather than contributing only as Flash.

Historical sources:

- `logs/phase_1/session_20260228_165323.jsonl`
- `logs/phase_2a/session_20260305_220204.jsonl`
- [TESTING_LOG.md](TESTING_LOG.md), Test 1 and Test 13

## 3. New run results

### Conversation behavior

| Run | Termination | Rounds | Turns | Input tokens | Output tokens | Conversation cost | Final poem |
|---|---|---:|---:|---:|---:|---:|---|
| 1 | Consensus | 8 | 24 | 41,099 | 4,441 | $0.033953 | 15 lines, 3 stanzas |
| 2 | Consensus | 6 | 18 | 23,451 | 3,456 | $0.022526 | 9 lines, 3 sections |
| 3 | Consensus | 3 | 9 | 7,814 | 2,013 | $0.009892 | 10 lines, 3 sections |

### Full lifecycle usage

These totals also include personal summaries, decision extraction, and the consensus merger when
the budget allowed them.

| Run | Provider calls | Input tokens | Output tokens | Total tokens | Estimated cost |
|---|---:|---:|---:|---:|---:|
| 1 | 29 | 61,324 | 5,941 | 67,265 | $0.049655 |
| 2 | 25 | 41,827 | 5,276 | 47,103 | $0.038584 |
| 3 | 16 | 19,715 | 3,453 | 23,168 | $0.021316 |
| **Total** | **70** | **122,866** | **14,670** | **137,536** | **$0.109555** |

Run logs:

- `logs/validation/poem_replication/run_1/session_20260903_174125.jsonl`
- `logs/validation/poem_replication/run_2/session_20260903_174333.jsonl`
- `logs/validation/poem_replication/run_3/session_20260903_174528.jsonl`

## 4. Findings

### 4.1 The runtime completed reliably, but task efficiency varied substantially

All providers participated in every conversation round. All runs ended through unanimous
same-round completion voting rather than the turn limit. Run 1 had one transient Gemini error in
round 8 and recovered on the built-in retry. No conversation agent was permanently silenced by a
provider failure.

Completion ranged from 3 to 8 rounds, 9 to 24 conversation turns, and $0.021316 to $0.049655 for
the full lifecycle. The most expensive run cost 2.33 times as much as the least expensive run for
the same prompt and configuration. The system therefore works operationally, but one execution is
not a stable estimate of task efficiency.

### 4.2 The historical role pattern remains visible

The earlier critic, executor, and organizer pattern appeared in every run:

- Haiku challenged vague planning and repeatedly forced concrete decisions.
- Mini supplied most draft lines and revisions.
- Flash summarized state, formalized agreements, and requested the next decision.

This broad behavior matches the earlier sessions. The roles are stylistically distinct, although
they still converge readily and do not represent genuinely independent positions.

### 4.3 Process negotiation remains the main source of delay

Run 1 spent roughly three rounds selecting and confirming an opening, then repeated the pattern at
the stanza level. A complete poem appeared in round 7. Because only Flash voted complete in that
round, all three agents restated or reconfirmed the finished poem in round 8 so their votes aligned.

Run 2 also spent two rounds selecting an angle and another two comparing openings before Haiku
explicitly called out the loop. It completed in round 6. Run 3 moved directly from an initial
stanza, to a second stanza, to a closing and completed in round 3.

The structured stop prevents unlimited post-decision discussion, but same-round unanimity can
still require a redundant confirmation round when agents recognize completion at different times.

### 4.4 Speaker attribution remains unreliable at the content level

Self-labels such as `[Mini]:` and `[Flash]:` appeared frequently even though ChatRoom adds its own
speaker label to shared history. This creates entries such as `[Mini]: [Mini]: ...` in later model
context.

More seriously, Haiku generated dialogue attributed to Mini and Flash inside its own response in
run 1 round 7 and run 3 round 3. In run 3, the simulated Flash speech contained `[COMPLETE]`, so
Haiku's physical turn was counted as Haiku's completion vote. The current vote counter does not
credit multiple agents from one response, but it cannot distinguish the generating agent's own
vote from a completion marker inside quoted or simulated speech.

This resembles the Phase 2a baseline's simulated multi-agent dialogue, although that historical
case was longer and was generated by Gemini. The behavior has therefore not disappeared. It moved
between providers and became less extreme in these runs. The nonexistent `Opus` participant seen
in two short smoke tests did not recur in the poem replications.

### 4.5 Parsing normalization worked, while format compliance remained inconsistent

| Run | Structured | Recovered | Malformed | Raw response retained | Marker leaks |
|---|---:|---:|---:|---:|---:|
| 1 | 6 | 7 | 11 | 18 | 0 |
| 2 | 7 | 6 | 5 | 11 | 0 |
| 3 | 4 | 3 | 2 | 5 | 0 |

No `[THINKING]`, `[MESSAGE]`, or closing envelope markers leaked into normalized thinking or
message fields. Recovered and malformed responses retained their raw text as designed.

Most malformed classifications came from GPT-4o-mini returning direct `[Mini]: ...` messages
without the requested thinking and message sections. Gemini usually supplied recoverable variants,
often with a leading `[Flash]:` label. Haiku was normally structured, but its late simulated
dialogue in run 1 was malformed. The parser is behaving honestly. The high malformed count is a
provider-format-compliance result, not silent data loss.

### 4.6 Long conversations compete with shutdown for one shared soft budget

Run 1 reached consensus after eight rounds, then its shutdown calls pushed all three agents over
their 20,000-token caps. Personal summaries were saved, but Flash decision extraction was skipped
and no consensus merger could run. Run 2 and run 3 completed every shutdown stage.

This is consistent with the documented soft pre-call policy, but it means longer conversations can
lose structured shared-memory output precisely when there is more history to summarize. A research
protocol should either reserve a shutdown allowance or treat partial shutdown as an explicit run
outcome.

### 4.7 The poems did not converge on one stable form

- Run 1 produced 15 lines across three five-line stanzas.
- Run 2 produced nine lines arranged as four, three, and two lines.
- Run 3 produced the requested 10-line minimum.
- Runs 1 and 3 declared free verse as a constraint but used conspicuous end rhyme, so their output
  did not fully follow their own stated form.
- Runs 2 and 3 narrowed the plural prompt to a single raven. Run 1 also centered a singular raven.

The current results span the two historical lengths rather than reproducing either poem exactly.
They consistently retain dark, contemplative, watchful, and mythic imagery. Structural details,
drafting speed, and adherence to the agents' own constraints remain variable.

## 5. Comparison conclusion

The current system matches the most important historical result: three differently styled agents
can negotiate constraints, draft and revise a concrete poem, and converge without user input. It
improves on the Phase 1 baseline by ending through an explicit consensus signal, maintaining full
participation, normalizing response envelopes, and accounting for shutdown usage.

It does not reproduce a stable round count, token cost, poem length, or collaboration trajectory.
The three new runs were both faster and slower than the four-round Phase 2a baseline. Simulated
speech, confirmation loops, duplicated self-labels, and inconsistent format adherence remain.
Those behaviors matter for memory experiments because they can contaminate attribution, completion
labels, and stored trajectories.

## 6. Recommended repairs before Phase 2 implementation

1. Give each agent an authoritative participant list and prohibit speaking on behalf of another
   agent.
2. Normalize redundant self-labels before adding messages to shared history, while retaining the
   original response in provenance.
3. Count `[COMPLETE]` only when it is an unambiguous terminal vote by the generating agent.
4. Distinguish provider-error silencing from token-cap silencing in terminal output.
5. Reserve shutdown budget or record skipped shutdown stages explicitly in the future trajectory
   schema.
6. Add explicit sampling parameters and run identifiers before treating repeated runs as a formal
   experiment.

The existing structural detector suite produced no detections for these three logs. That is
expected because its current categories do not cover confirmation loops, speaker impersonation,
format noncompliance, or shutdown incompleteness.

## 7. Verification record

- All three JSONL files loaded successfully through `monitor.loader.load_session`.
- Every logged conversation round contained one physical turn from each configured agent.
- Normalized response fields contained zero thinking or message envelope-marker leaks.
- All generated personal and shared memory artifacts were valid JSON when present.
- The existing structural detectors returned no findings for all three sessions.
- Full regression suite after the runs: 160 passed.
- `git diff --check`: passed.
- Project memory and `.env` were unchanged by the validation harness.
- Paid usage recorded by the application across the three runs: $0.109555 estimated.
