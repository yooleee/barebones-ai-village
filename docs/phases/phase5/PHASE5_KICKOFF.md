# Phase 5 current entry point

Status: updated on 2026-09-11 after the user's research-direction correction. Phase 5A
is concluded under an explicitly revised boundary. Its former live protocol gate remains
failed. Phase 5B starts with analysis of existing book-club sessions. This document supersedes the earlier kickoff's requirement
to achieve a full live approval cycle before memory work. No runtime change is implied.

## Reading order

1. [Project instructions](../../../AGENTS.md), [README](../../../README.md), and
   [documentation index](../../README.md).
2. [Roadmap](../../ROADMAP.md), particularly Phases 5 and 6.
3. [Phase 5A acceptance realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md), including the
   book-club example and preserved distinction between behavioral and infrastructure failures.
4. [Phase 5B user-run memory scope](PHASE5B_USER_RUN_MEMORY_SCOPE.md).
5. [Phase 4 memory contract](../phase4/PHASE4_MEMORY_POLICY_SCOPE.md) and
   [acceptance audit](../phase4/PHASE4_ACCEPTANCE_AUDIT.md) when examining policy behavior.
6. [Latest formal live report](PHASE5A_ADDRESSED_TURN_LIVE_REPORT.md) for the known
   budget-plan mismatch. Consult the [formal protocol scope](PHASE5A_COOPERATIVE_PROTOCOL_SCOPE.md)
   only as needed for that optional mode and its historical evidence.

Inspect the current source and dirty worktree before proposing changes. Preserve existing
edits, user memory, and all historical runs. Dated test counts are checkpoint evidence,
not current verification.

## Immediate objective

Begin with the [book-club analysis](PHASE5B_BOOK_CLUB_ANALYSIS.md), including missing
persisted details and repeated questions despite disabled user input. Budget reservation
and participation framing are separate proposed follow-ups, not implemented fixes.

Prepare ordinary user-run collaboration under declared memory conditions. The user and
assistant design reasonable tasks together. The user launches `python main.py`, then the
saved session is analyzed afterward. Models share a problem with equal action permissions,
without exclusive roles or a required conversation sequence. Agreement, disagreement,
repetition, incomplete work, and unexpected approaches are observations.

Start with existing no-persistence and structured-memory policies. Check how the ordinary
launcher selects configuration and isolated memory, records task and user participation,
and enforces budgets. If a small change is needed, explain it and obtain implementation
acknowledgment. Do not build a collection framework before establishing that need.

Do not rerun formal approval probes, implement action-metadata redesign, or require four
policies as a prerequisite. No provider execution, new policy, launcher patch, commit,
push, or external report is authorized by this kickoff. Initial collaborative runs are
performed by the user. Assistant-run provider tests require separate explicit approval.

## Responsibilities and acceptance

`main.py` starts sessions. `village/chat_room.py` owns conversation and lifecycle,
`village/agent.py` prepares requests, and `village/memory.py` owns policy state and selection.
`experiment/` records and inspects evidence. Analysis consumes saved evidence afterward
without modifying raw records or steering the completed session.

| Subphase | Current boundary |
|---|---|
| 5A | Concluded by explicit scope revision. Existing conversation/recording supports next-stage preparation. Formal live approval reliability remains unproven. |
| 5B | User can run agreed tasks under declared memory conditions, locate reliable evidence, and analyze outcomes. Start with two existing policies and add alternatives incrementally. |
| 5C | Extend ordinary tasks with meaningful cross-session dependencies under separately reviewed designs. No prescribed roles or universal approval requirement. |

Keep task quality, collaboration observations, termination, and evidence integrity separate.
Preserve strict artifact capture and candidate-hash effects when formal artifact mode is
selected. Do not retroactively relabel rejected controls as approvals. Enforce actual
access and spending contracts. The known formal per-participant-cap mismatch remains
an infrastructure issue to resolve before promising that bound in another formal run.

For comparisons, declare prior exposure, available context, memory policy/access, roster,
personas, budgets, and user participation. Keep relevant factors comparable or report
differences. Record unexpected findings as well as predeclared questions. Memory citations
or consensus alone do not establish memory benefit. A single run is exploratory evidence.

Retain the lightweight roster. The dedicated roster-flexibility and Luna review remains
separate deferred work. Phase 6 supports a deliberate comparison study when readiness and
task design justify it. It does not prohibit exploratory analysis during Phase 5.
