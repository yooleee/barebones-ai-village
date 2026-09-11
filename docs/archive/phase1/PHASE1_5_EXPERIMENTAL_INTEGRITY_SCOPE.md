# Phase 1.5 Scope: Experimental Integrity Repairs

**Status:** Complete on 2026-09-03

**Roadmap phase:** Phase 1.5, Trustworthy Foundation

**Evidence source:** [POEM_MEMORY_SEQUENCE_REPORT.md](POEM_MEMORY_SEQUENCE_REPORT.md)

## 1. Outcome

Repair three deterministic integrity defects exposed by the cumulative-memory live experiment.
After this phase, malformed shutdown envelopes must not pollute structured memory, an explained
`none` value must not become an open question, and prose that merely references `[COMPLETE]` must
not count as the generating agent's vote.

This phase repairs the current baseline. It does not introduce the task-instance schema or any
interchangeable memory-policy architecture.

## 2. Evidence

The nine-session experiment produced three concrete failures:

1. Four of 27 personal reflections saved thinking-like preambles and repeated field labels inside
   the `summary` value.
2. `OPEN_QUESTIONS: None. Goal achieved and session complete.` became a nonempty question.
3. A response saying that all agents had marked `[COMPLETE]` counted as the current agent's vote,
   even though it did not contain a distinct terminal vote.

These are parser and protocol-boundary defects. They can be reproduced with local fixtures and do
not require more paid model calls.

## 3. Files in scope

- `village/agent.py`
- `village/chat_room.py`
- `tests/test_agent.py`
- `tests/test_chat_room.py`
- [ROADMAP.md](../../ROADMAP.md)
- [PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md](PHASE1_5_EXPERIMENTAL_INTEGRITY_SCOPE.md)

No provider adapter, memory storage schema, configuration file, or experiment log should change.

## 4. Unit 1: Durable planning boundary

Record Phase 1.5 in the living roadmap and refine later phase contracts without changing their
order:

- Phase 2 owns task identity, task-instance semantics, artifact disposition, and the separation of
  termination from outcome.
- Phase 3 owns task streams, matched instances, and artifact-level evaluation.
- Phase 4 receives task-instance context at the environment boundary.
- Phase 5 applies identical task semantics to every memory condition.
- Phase 9 requires validated outcomes and clean parsed fields before trajectory curation.

**Acceptance check:** The roadmap assigns each new requirement to one phase and preserves the
existing dependency order.

## 5. Unit 2: Structured summary normalization

The summary parser will recognize the requested ordered field block even when a provider joins an
uppercase field label directly to a preceding sentence. Text before the final structured block is
treated as envelope or rationale contamination and is not stored as the summary.

The parser will continue supporting plain fallback summaries when no structured block exists.

**Acceptance checks:**

- A live-derived `THINKING] ... SUMMARY:` fixture returns only the actual summary field.
- Existing well-formed, Markdown-decorated, and plain fallback cases remain unchanged.
- Parsed summary fields do not retain protocol markers.

## 6. Unit 3: Empty open-question normalization

An open-question field beginning with an unambiguous absence value, including `none`, `n/a`, or
`no open questions`, is stored as an empty list even when followed by explanatory prose.

**Acceptance checks:**

- The observed `None. Goal achieved and session complete.` value becomes an empty list.
- Genuine comma-separated questions remain separate entries.

## 7. Unit 4: Unambiguous completion votes

`[COMPLETE]` becomes a small machine-readable protocol. A vote is valid only when the tag appears
on its own final nonempty line, with optional Markdown bold markers and case differences. The
system prompt will state this requirement directly.

This rule intentionally rejects inline, quoted, conditional, and referenced tags. It favors a
simple deterministic boundary over semantic guessing.

**Acceptance checks:**

- A standalone final-line `[COMPLETE]` counts.
- A lowercase or bold standalone final-line tag counts.
- `All agents marked [COMPLETE].` does not count.
- `[COMPLETE] if the group agrees` does not count.
- A standalone tag followed by later prose does not count.
- ChatRoom still terminates when every active agent supplies a valid vote in the same round.

## 8. Verification sequence

1. Add regression tests that fail against the pre-repair behavior.
2. Implement the smallest parser and prompt changes that satisfy those tests.
3. Run focused agent and chat-room tests.
4. Run the complete test suite.
5. Run `git diff --check`.
6. Update this scope and the roadmap to completed status only after every check passes.

No live API validation is required. The failures are deterministic and the stored outputs provide
the necessary fixtures.

## 9. Completion record

- The regression-first run produced the expected six failures and 18 passes against the old
  behavior.
- The final focused suite passed all 29 prompt, summary, decision, and completion tests.
- All four contaminated live-derived summary values normalized without thinking or field-label
  leakage.
- The full suite passed with 166 tests.
- `git diff --check` passed.
- No provider calls or paid validation runs were made for Phase 1.5.

## 10. Non-goals

- Adding task-definition or task-instance classes
- Adding an artifact store or grader
- Reserving or changing shutdown budgets
- Correcting model-authored factual or attribution errors with another model
- Preventing every instance of user-addressing in autonomous mode
- Normalizing speaker labels
- Implementing configurable memory policies
- Re-running or relabeling historical experiments
