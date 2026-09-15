# Phase 5B first observation: the two book-club sessions

Status: retrospective analysis begun on 2026-09-11 at the user's request. These are
existing user-run sessions, not a newly controlled memory comparison. No runtime change
or provider call was made for this analysis. Original records remain unchanged.

## Evidence

| Session | Transcript | Run ID | Termination | Estimated cost |
|---|---|---|---|---:|
| Initial design | [14:12 transcript](../../../logs/phase_2a/session_20260911_141206.jsonl) | 59778330-f221-41c8-914b-c6e9c725763e | budget_exhausted, six rounds | $0.04489100 |
| Adaptation | [14:40 transcript](../../../logs/phase_2a/session_20260911_144052.jsonl) | df178516-6ecb-43e7-8ed7-12df46041b80 | consensus, five rounds | $0.05164165 |

Both bundles passed fresh read-only inspection with zero issues. The first has 18
conversation operations and no provider-backed shutdown operations. The second has 15
conversation operations and three personal-summary operations. These are usage records,
not quality scores. No deterministic grading of this open-ended design is claimed.

The first prompt allowed a longer meeting if justified. The follow-up described growing
interest and conflicting book preferences across age groups, suggested possible grouping,
and requested brainstorming. It did not restate the original meeting schedule or duration.

## Changes in the work produced

| Element | Initial design | Follow-up design |
|---|---|---|
| Participants | One club | Teens/young adults alternate with a middle-aged group |
| Meeting time | Wednesday evenings | Tuesday at 7 PM |
| Reading cadence | New short book, approximately 150–180 pages, weekly | Cohort nominations and voting on a monthly selection |
| Duration | 90 minutes, including 60 minutes of discussion | Regular meeting duration not restated, reunion discussion approximately 30 minutes |
| Facilitation | Facilitator with prepared questions | Cohort curator sends picks and questions by email |
| Shared gathering | Every weekly meeting | Proposed month-end fifth meeting |

The group produced an adaptation, but the record does not show an explicit decision to
replace Wednesday or the original duration after recalling those decisions. Do not score
these automatically as violations: the follow-up permits reorganization. Instead record
whether changes are motivated, whether continuity is considered, and what context was
available to support those decisions.

## Collaboration observations

In the first session, Mini proposes a one-hour structure, Flash proposes 90 minutes,
and Haiku challenges reading-pace assumptions. They settle on short books, a meeting day,
and facilitated discussion. By round five all express completion, though the runtime
continues and eventually records budget exhaustion. Useful content coexists with malformed
format labels. Agreement alone does not substantiate their strong claims about the minimum
discussion time needed.

In the follow-up, Haiku initially challenges age-only segmentation (turn 1). Mini and
Flash offer grouping and thematic alternatives (turns 2–3). Repeated requests for roster
numbers lead Haiku to introduce an explicitly assumed 25-person roster (turn 7), which
Mini and Flash adopt. Haiku then pushes decisions forward while Flash repeatedly asks
for confirmation. They converge by turn 15.

Open analytical questions include whether these assumptions were productive scaffolding
or premature closure, and whether agreement reflected assessment or repetition. The
proposed age/genre associations are assumptions, not observed member preferences. Haiku's
initial objection to age-only grouping is not clearly reconciled with the final age split.
A fifth weekly meeting does not occur every month. The proposal also alternates monthly
and quarterly reunion language before settling on month-end. These are output findings,
not reasons to invalidate the recorded interaction or automatically patch the software.

## Memory availability explains an important limit

First-session shutdown events 106, 110, and 114 record that personal summaries were skipped
because token budgets were exhausted. Fallback personal records were written, but shared
decision extraction and merge were skipped. Those fallback records contain a completion
snapshot rather than the actual Wednesday, 90-minute, short-book design.

The follow-up's recorded initial memory contributions contain those fallback records and
older raven-poem memories. Its initial system prompts do not contain the original meeting
day or agreed duration. The opening user message also does not supply them. Consequently,
this is not evidence that the models retrieved the original details and then forgot or
rejected them. The relevant information was lost in the persistence path before these
requests. The causal effect of a richer memory is untested. Older unrelated memory was
available, but availability alone does not establish interference.

The follow-up generated all three personal summaries. However, decision extraction was
then budget-denied for all participants (events 108, 110, 112), so no new shared decisions
were written. Personal summarization and shared-memory maintenance are distinct stages.
Protecting only personal summaries would not by itself guarantee updated shared memory.

## User participation was already disabled

Recorded system prompts in both sessions explicitly state that no active user is present,
that models must not ask or wait for user input, and that decisions must be made among
participants. Current configuration also sets `user_input_enabled: false`. There are no
human follow-up messages in these transcripts. The existing flag already disables actual
interactive input after task entry.

Repeated requests therefore occurred despite the declared mode, rather than because a
missing flag permitted interaction. Possible influences include the user-directed task
wording, personas that encourage clarifying questions, and ordinary round transitions
that say the user is observing. These are hypotheses about mixed cues, not established
internal causes. The opening task remains a legitimate user-defined problem even when
the user takes no part in the ensuing discussion.

## Recommended next unit, not yet implemented

Protect a bounded memory-maintenance allowance that conversation cannot consume. The
ordinary path currently uses one per-participant cap across purposes. Formal budgets
already separate inference and shutdown, but have a different per-participant-cap contract.
Do not route ordinary tasks through formal artifact mode merely to obtain budget separation.
Do not increase conversation allowance as a substitute for reserving maintenance capacity.

The design should distinguish conversation stopping from eligibility to summarize. Budget
exhaustion in conversation may still allow a summary from its reserved allowance. Provider
failure or other stop reasons must not silently become unlimited retries. Count both input
and output tokens, record all maintenance cost, preserve no-persistence behavior, and state
that reported-usage limits permit an in-flight overshoot. Reserve selection must account for
summary input length and any desired later shared-decision work. Numeric allowances and
whether to repartition or increase the total require a reviewed implementation proposal.

For participation, retain the initial task-setting role and optional interactive mode.
Use the existing no-input flag for model-only discussion. Prefer consistent framing that
no clarification will arrive and that models may state uncertainty, offer conditional
options, or make clearly labeled assumptions. Do not require them to invent facts or reach
agreement. A neutral round-transition message could remove the contradictory observer cue.
Do not infer permanent non-participation from one skipped input opportunity. No new prompt
wording, persona change, or CLI flag is implemented by this analysis.

The two issues are separate: budget reservation protects memory availability, whereas
participation framing may influence conversation behavior. Do not change both silently
and attribute subsequent differences to memory alone. These sessions remain the original
baseline observations regardless of later changes.
