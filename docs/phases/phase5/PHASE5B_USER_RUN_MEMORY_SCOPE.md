# Phase 5B: User-run collaboration and simple memory baselines

Status: Phase 5B retrospective analysis started on 2026-09-11 using the two existing
user-run book-club sessions. See the [first analysis](PHASE5B_BOOK_CLUB_ANALYSIS.md). The subsequent protected-budget unit is implemented as recorded below. No new memory
policy, launcher, analysis tool, or provider run is authorized by this scope. Phase 5A's revised boundary is recorded in the
[acceptance realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md).

## Objective and workflow

Study how available prior information affects models working together on ordinary shared
tasks. The group can choose its approach, disagree, revise, or stop without reaching a
unified answer. Do not prescribe discussion/submission/review/approval stages or assign
exclusive stakeholder roles. Existing personas remain tendencies with equal permissions.

1. The user and coding assistant design a task and identify the research question.
2. Before a planned comparison, record task wording, memory condition, permitted context,
   roster, budgets, and the intended extent of user participation.
3. The user launches the village, currently `python main.py`, and supplies the task.
4. The runtime saves the conversation and supporting run evidence. Preserve incomplete
   and unsuccessful sessions as well as apparently successful ones.
5. After the session ends, the user and assistant analyze the work and interaction.
   Analysis does not send corrective feedback into the completed session.

User control of launch is distinct from participation during discussion. User messages
are allowed, but must be retained and considered when comparing conditions. A controlled
comparison may agree on observation after the opening prompt. This is not imposed on all
exploratory sessions. If findings motivate revised wording, record that as a new task
version rather than silently pool the runs as identical conditions.

## Smallest useful first unit

Begin with the two implemented Phase 4 policies:

| Condition | Existing implementation | Interpretation |
|---|---|---|
| No persistence | `no-persistence`, version `1.0` | Within-session conversation remains available, prior-session memory does not. |
| Current structured memory | `phase2a-structured`, version `1.0` | Existing personal/shared retrieval and maintenance, including its actual access and cost behavior. |

These are initial conditions, not a claim that the current structured policy represents
all episodic or semantic memory designs. Do not implement all four proposed memory
alternatives before the first useful study. Recent transcript and free-form summary
remain later incremental units, each with its own implementation scope and verification.
Roster migration, vector search, learned retrieval, model judges, and automated batches
are outside this initial unit.

The user has already run a book-club design followed by adaptation to a new constraint.
Analyze those saved sessions first. They are retrospective observations, not a matched
policy comparison. A future jointly designed pair could use the same general shape. Both conditions receive the same initial task and follow-up
wording. The structured condition may retain the first session through its declared
policy. The no-persistence condition starts the follow-up without that memory. Do not
paste the old transcript or final plan into one condition accidentally. If such context
is deliberately provided, declare it as an additional condition. This is an example for
joint task design, not a finalized experiment or mandatory successful interaction chain.
The two initial conversations may reach different decisions. Analysis must compare each
follow-up against its own recorded earlier decisions, not assume identical prior outputs.

A community-garden task is not intrinsically unsuitable. Predetermined model roles and
scripted stages change the question being studied and are excluded initially. Task choice
should support meaningful joint work, not maximize the chance of a clean formal artifact.

## Readiness before the first planned comparison

Inspect the ordinary entry point and prepare a small, concrete operator procedure before
changing software. `main.py:main` loads `config.yaml` and asks for a goal.
`main.py:run_session` supports an explicit memory root programmatically, but the ordinary
launcher has no documented command-line memory-root selector. Do not invent flags or
silently reuse accumulated personal memory for a fresh comparison. Preserve existing
user memory. If safe selection/isolation requires a small launcher change, propose that
separately and obtain implementation acknowledgment first.

Check these essentials in the actual user-run path:

- Policy, initial memory state, task text, roster/personas, user messages, and usage are
  recoverable from saved evidence or a small local companion record.
- The selected policy reads and writes only the intended state. A fresh condition does
  not inherit unrelated sessions. Related sessions retain only the declared prior exposure.
- Budget and stop behavior matches the limits stated to the user. The known formal-path
  cap mismatch stays tracked separately and must not be described as enforced.
- The user can locate the JSONL transcript and corresponding run bundle after finishing,
  including a partial or budget-terminated run. No new export format is required merely
  to make qualitative analysis convenient.

`village/memory.py` owns policy behavior. `village/agent.py` prepares provider requests.
`village/chat_room.py` manages conversation and lifecycle. `experiment/` records and
inspects evidence. Offline analysis consumes saved evidence without influencing routing
or altering the original monitor result. Reuse these responsibilities rather than add a
new orchestration framework or a mandatory analysis service.

## Analysis after the session

Keep task outcome, collaboration observations, runtime termination, and evidence integrity
separate. Start with human-readable analysis referencing exact turns. A structured table
may be produced afterward as derived analysis, never as a replacement for raw records.

Before running, agree on broad questions, such as whether the proposal is useful and
respects the user's constraints, whether contributions change later proposals, and
whether prior decisions are retained, challenged appropriately, forgotten, or invented.
Afterward, also record unexpected behavior without forcing it into predefined categories.
An exploratory finding is not a predeclared metric or a causal result.

Potential observations include proposals adopted or rejected, reasoned challenges,
repetition, premature consensus, unresolved disagreement, remembered constraints,
contradictions, and irrelevant carryover. More agreement, more turns, or more references
to memory are not inherently better. Agreement does not establish correctness. A model's
rationale is generated text, not access to its internal reasoning.

For memory comparisons, keep task wording, model roster/personas, within-session context,
participation policy, and relevant allowances comparable or document differences. Record
memory representation separately from access/placement. Include memory-maintenance usage
in policy cost. Different representation and placement together support a comparison of
whole configurations, not a representation-only claim. A single pair is exploratory.
Trial counts and repeated-study claims require a later agreed design. Phase 6 remains
the place for a more deliberate comparison study, not the first opportunity to inspect
memory-related behavior.

## Acceptance and sequence

5B begins with analysis of the existing book-club sessions. Readiness and joint task
design precede any new user-run comparison, with analysis before deciding what to add. No new policy is required to reach that first
checkpoint. Later transcript and summary policies are added only through reviewed units.

A unit is usable when the user can select the declared condition, run the agreed task,
find attributable evidence, and analyze the result, including failure, without silently
changing memory access or budgets. Policy implementation checks cover ownership,
persistence, retrieval, reset, malformed state, and cost accounting as applicable.
These test infrastructure behavior. Live runs need not produce unanimity, a formal
artifact, or the full 5A action cycle to count as observations.

Decisions still to settle with the user before the first planned comparison: exact task
pair, participation during discussion, fresh versus deliberately seeded memory, practical
run limits, and any minimal launcher change revealed by readiness inspection. Do not
turn these decisions into a large collection harness. No provider calls, fixed batch,
policy implementation, commit, push, or external report is authorized by this scope.

## Protected maintenance follow-up

The user accepted scoping protected memory budgets and emphasized that allocations should
evolve with tasks, models, and observed stage requirements. The
[budget proposal](PHASE5B_MEMORY_BUDGET_SCOPE.md) separates conversation, personal summaries,
decision extraction, and shared merge using existing operation purposes. The user selected a retained 20,000-token conversation allowance per participant,
8,000 for personal summaries and 4,000 for decision extraction per participant, and
4,000 for shared merge per session. These are adjustable starting values. The protected
budget configuration is implemented. No live validation was run. This is not an automatic adaptive allocator.
