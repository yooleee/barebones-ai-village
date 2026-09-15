# Phase 5C kickoff: broader cooperative task coverage

Prepared 2026-09-14. This is the next-session anchor, not authorization for implementation
or provider runs. The user chose to close Phase 5B exploratory work and move to 5C rather
than run more 5B task pairs. A controlled memory-policy comparison remains deferred.

## Reading order

1. Repository `AGENTS.md`, then [README](../../../README.md).
2. [Roadmap](../../ROADMAP.md), especially Phase 5B, 5C, and Phase 6.
3. [Research realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md) and
   [user-run scope](PHASE5B_USER_RUN_MEMORY_SCOPE.md).
4. Read the [expanded task-pair observations](PHASE5B_TASK_PAIR_OBSERVATIONS.md) in full.
   This is required handoff context, including interaction sequences, memory errors,
   unresolved assumptions, user interpretations, and limits of the evidence. Consult the
   [Pair 1 analysis](PHASE5B_PAIR1_POEM_ANALYSIS.md) and
   [Pair 2 analysis](PHASE5B_PAIR2_BOOK_CLUB_ANALYSIS.md) for the dated records.
5. Inspect current Git state and relevant source before proposing changes.

## Settled direction

The user and assistant design ordinary collaborative tasks together. The user launches
`main.py`, and results are analyzed afterward. Personas are tendencies, not exclusive
roles. Do not force agreement, minimum rounds, predetermined action sequences, or clean
outcomes to simplify analysis. Preserve raw evidence and distinguish termination, task
usefulness, collaboration, and memory quality. No new task runs belong to this closing
session. Provider runs, commits, pushes, and external reports need specific approval.

Phase 5A is concluded under its revised boundary. Its failed historical formal gate stays
failed. Phase 5B produced exploratory evidence and supporting runtime changes, not a
causal memory comparison. Move into 5C by user direction without claiming that deferred
comparison is complete. Roster-flexibility architecture remains a separate future session.

## Final four-session review

The [expanded observation record](PHASE5B_TASK_PAIR_OBSERVATIONS.md) is part of this
kickoff, not optional background. The table below is only an index to that record.

Reviewed all four conversation logs again before handoff:

| Task | Session timestamp | Rounds | Main observation |
| --- | --- | --- | --- |
| Raven poem | 20260914_160629 | 2 | Luna drafts before preliminary form agreement, Haiku accepts |
| Family adaptation | 20260914_161013 | 3 | Source poem absent, motifs reconstructed, iron-gate revision adopted |
| Founding book club | 20260914_161903 | 7 | Duration negotiated, inline completion markers prolong repetition |
| Club expansion | 20260914_163915 | 3 | Trial, guide, and staffing contingency negotiated and revised |

The poem follow-up's one-line revision was relative to its newly reconstructed draft,
not the unavailable original. Book-club memories preserved specific operational details.
Neither pair establishes a causal memory benefit, a stable model role, or that objective
tasks inherently produce better collaboration. Speaker order and task type remain factors.
All four runs used prose rather than JSON artifact envelopes. Flash's personal contribution
extraction remained incomplete despite completed maintenance. These observations remain
research evidence, not instructions to make future runs conform.

Important details to carry forward: Haiku's missing-source concern disappeared without
resolution, and the reconstructed poem became the reference for claims of preservation.
Luna's memory misattributed Haiku's structural proposal. Flash's contribution extraction
failed in all four sessions despite completed maintenance. In the club follow-up, Haiku
challenged premature closure and accepted Luna's alternative to its proposed meeting merger.
The club's attendance balance, fallback permissions, and varied-interest tradeoff remained
unresolved despite consensus. These are research observations, not automatic repair tasks.

## Final bounded patch

`village/agent.py::_parse_complete_vote` now accepts a terminal marker after a finished
prose sentence as well as a standalone final-line marker. Conditional closing sentences,
quotation syntax, code fences, nonterminal mentions, and missing markers have negative
checks. This is a conservative syntax heuristic, not an exhaustive natural-language
classifier. A standalone final line remains recommended by the prompt. Same-round voting
and formal candidate approvals are unchanged.

Offline replay changes exactly Luna's rounds 3–6 in founding-club session 1. No other
votes change across the four logs. That would satisfy the recorded round-3 quorum, but
is not evidence of an actual shorter live run. Historical logs and stored votes were
not rewritten. Active personal and shared memories remain from the book-club pair.

Verification: the new regression failed before the patch. Focused agent/chat-room/formal
protocol checks passed (209). The full offline suite returned 837 passed and 3 failed.
These are the existing local-log collection failures: token-collapse calibration sees
additional September observations, the historical file count is 38 rather than 27, and
the detection count is 23 rather than 21. No evidence was deleted to satisfy those tests.
After the prompt wording update, the 209 focused tests passed again. No paid check ran.

## First scope proposal

Start with a small Phase 5C coverage proposal, not implementation or a task launch.
Recommend one ordinary multi-stage task where prior decisions, a rejected option, and
an unresolved assumption matter later. Choose the topic jointly with the user. Define
what information is provided directly, retained as an artifact, or available only through
memory. Assess usefulness, concrete uptake, revision, lost information, and stopping
overhead separately. Longer conversations are not an outcome requirement.

Open decisions to resolve with the user:

- Which coverage gap comes first? Recommend retaining and revising earlier decisions
  rather than another near-identical poem or club pair.
- What prior work is available? For exact editing, recommend explicitly providing the
  source artifact. For memory recall, declare what is withheld and why.
- What is the initial memory state? Existing book-club memories remain. Recommend a
  declared fresh baseline if unrelated exposure is unwanted, but obtain reset approval.
- Do tasks require file writes? If so, scope an isolated workspace and file permissions
  first. Do not assume a safe code/document sandbox already exists.

## Source map and state cautions

- `main.py::_build_run_manifest`: ordinary task context and recorded conditions.
- `village/agent.py`: response parsing, completion recognition, provider settings.
- `village/chat_room.py`: conversation loop, same-round stopping, maintenance.
- `village/memory.py`: persisted memories. Inspect selected policy before changing access.
- `experiment/schema.py`: task and evidence contracts. Keep formal and ordinary paths distinct.
- `tests/test_agent.py` and `tests/test_chat_room.py`: existing runtime checks.

Parser and stopping behavior were inspected directly in this closing session. Broader
source-map responsibilities come from the prior work and must be rechecked before a
new implementation. The worktree contains extensive pre-existing tracked and untracked
changes. Preserve them. Nothing was committed or pushed for this closing patch. Read
configuration and current memory state afresh instead of treating this document as proof
of unchanged settings. Link checks and `git diff --check` are the documentation checks.
