# Phase 5B Pair 2: reading club expansion

Read-only analysis on 2026-09-14. No provider calls, runtime changes, or memory resets.

## Evidence

- Session 1: `session_20260914_161903.jsonl`, run
  `c239c5f7-2350-4b72-a52c-75dff3d24f04`, 7 rounds and 21 conversation calls.
- Session 2: `session_20260914_163915.jsonl`, run
  `3057b2c0-0360-4c93-9654-d5968c8df5f5`, 3 rounds and 9 conversation calls.

Both bundles passed the read-only inspector with zero issues. All 11 shutdown stages
completed in each. The first run loaded missing personal and shared memories. The
follow-up loaded persisted memories, including the six shared decisions from session 1.
All 30 conversation requests lacked artifact-submission markers in their system prompts.
Neither transcript displayed JSON artifact envelopes. These are bounded observations,
not a guarantee of future formatting or evidence of complete memory quality.

## Completion and repetition

The parser in `village/agent.py::_parse_complete_vote` requires a standalone final-line
marker. `village/chat_room.py` resets votes each round. Replaying the parser against
recorded messages agrees with the recorded completion flags.

| Rounds | Haiku | Luna | Flash |
| --- | --- | --- | --- |
| 1–2 | No vote | Accepted vote | Accepted vote |
| 3–6 | Accepted vote | Inline marker rejected | Accepted vote |
| 7 | Accepted vote | Accepted vote | Accepted vote |

Luna therefore did vote successfully before round 7. In rounds 3–6 its marker follows
prose on the same line, for example `The plan is complete and ready for launch. [COMPLETE]`.
This is a mismatch between expressed completion and the accepted syntax, not a lost
provider response or corrupted recording. Same-round voting makes that mismatch costly.

The main duration decision settled in round 2: a 60-minute official slot, optional
15-minute social buffer, and multiple meetings for dense books. Round 3 added launch
steps. Rounds 4–7 largely repeated the plan, with some small review suggestions. Those
12 calls consumed 41,840 of 59,867 reported conversation input-plus-output tokens
(69.9%). This includes repeatedly supplied context. It is not a measured counterfactual
saving or evidence that all these tokens had zero value. Content degradation on future
coding or document tasks remains a hypothesis.

Luna also labeled itself `[Flash]` in rounds 4 and 5. The recorded speaker remains Luna.
Haiku called the agenda “Proven” in round 6 without an operational test, and in round 7
explicitly objected to continued repetition. Additional rounds are not automatically
additional collaboration or validation.

## Collaboration, memory, and remaining assumptions

- Haiku initially preferred 75–90 minutes. Luna defended the requested hour, Haiku
  proposed retaining it, and Luna accepted multi-week discussion instead of extensions.
  This is visible negotiation, rather than simple agreement from the start.
- In the follow-up, Haiku challenged Flash's round-1 completion as premature. It asked
  for a trial decision, an unstaffed-slot contingency, and a discussion guide. Luna
  adopted the trial and guide, but replaced Haiku's proposed merger with an informal
  reading/social check-in. Haiku explicitly accepted that alternative in round 3.
  This is concrete proposal, critique, revision, and acceptance across participants.
- Follow-up memory supplied the original agenda, roles, selection process, and duration.
  These details appear in the revised plan without the source-text problem seen in the
  poem pair. This demonstrates available and reused information, not a causal estimate
  of memory benefit.
- The group deferred different-book tracks until after a two-month shared-book trial.
  This trades immediate accommodation of varied interests for simpler administration.
  It is a defensible design choice, but does not yet demonstrate satisfaction of those
  varied interests. Avoiding age-based grouping follows the user's stated constraint.
- Ten people per slot is assumed despite members choosing their preferred slot. No
  overflow or balancing procedure is specified. Flash also calls the slots “concurrent”
  once, although the prompt does not establish that. The informal fallback still assumes
  the library permits a meeting without confirmed co-leads. These are unresolved practical
  assumptions, not reasons to force further rounds in the completed experiment.
- Flash's personal contribution field is again `Not parsed from response.` in both runs.
  Completed maintenance does not imply successful extraction of every memory field.

## Phase and roadmap assessment

Together with [Pair 1](PHASE5B_PAIR1_POEM_ANALYSIS.md), this completes the two requested
post-correction exploratory task pairs. Visible JSON artifact leakage did not recur.
Both pairs show collaborative uptake, while the book-club pair contains more explicit
operational negotiation. Task type, speaker order, and a sample of one pair per type
prevent attributing that difference to objectivity alone.

Phase 5A remains closed under its revised acceptance boundary, with historical failures
preserved. Phase 5B now has usable exploratory evidence. A controlled comparison of
`phase2a-structured` and `no-persistence` remains outstanding. Neither these pairs nor
successful maintenance establish a memory-policy advantage. Broader task coverage belongs
to Phase 5C and broader comparisons to Phase 6 as already scoped.

Before another comparison, discuss a small ordinary-session completion change separately.
A candidate is accepting an unquoted terminal marker after prose while retaining negative
checks for quoted or conditional mentions. This relaxes syntax, not the consensus rule.
Persistent votes or a different stopping policy require a separate decision because they
change the experiment and can preserve stale approval after later substantive revisions.
No such changes are implemented or approved by this analysis.

## Closing addendum

The user approved the narrow terminal-marker patch and chose Phase 5C as the next
session. The historical analysis above describes the parser in force during these runs.
The [Phase 5C kickoff](PHASE5C_KICKOFF.md) records the implemented relaxation, offline
replay, test results, and final review of all four sessions. No historical evidence or
memory was changed. The controlled memory-policy comparison remains deferred.
