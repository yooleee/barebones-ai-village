# Phase 5B collaboration and memory observations

Exploratory sessions from September 11–14, 2026, consolidated September 21. This report
separates three stages with different rosters, prompts, memory availability and budgets.
They are not a matched policy comparison. The [scope](PHASE5B_USER_RUN_MEMORY_SCOPE.md)
owns those implementation decisions. Raw logs and bundles remain unchanged.

## Initial book-club sessions

### Evidence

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

### Changes in the work produced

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

### Collaboration observations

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

### Memory availability explains an important limit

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

### User participation was already disabled

Recorded system prompts in both sessions explicitly state that no active user is present,
that models must not ask or wait for user input, and that decisions must be made among
participants. The configuration at that checkpoint set `user_input_enabled: false`. There are no
human follow-up messages in these transcripts. The existing flag already disables actual
interactive input after task entry.

Repeated requests therefore occurred despite the declared mode, rather than because a
missing flag permitted interaction. Possible influences include the user-directed task
wording, personas that encourage clarifying questions, and ordinary round transitions
that say the user is observing. These are hypotheses about mixed cues, not established
internal causes. The opening task remains a legitimate user-defined problem even when
the user takes no part in the ensuing discussion.

The subsequent protected-maintenance unit addressed budget eligibility, not guaranteed
summary quality. These early runs cannot establish that a model retrieved a fact and
then forgot it when that fact was never available through persisted memory.

## Envelope-influenced sessions

The four September 11 evening runs were ordinary sessions, but their recorded system
prompts included an authoritative instruction to produce a new primary artifact, followed
by submission-envelope and JSON serialization guidance. These instructions reached the
models even when no primary artifact role or media type was declared. The renderer's
conditional wording did not prevent models from adopting the format.

The console displays the model's message directly. It did not introduce the JSON.
The prompt provides a plausible explanation for the observed envelopes, but these runs
cannot isolate the influence of the prompt from model choice or inherited memory.

Affected evidence remains unchanged:

- `49c34291-746f-4379-a3c6-d1e09f90178b`: first raven poem, one round.
- `550977be-6132-498f-ad65-ecc47d667033`: explicit draft-and-discuss poem, four rounds.
- `bb01cb5b-685c-4edc-87fe-a386866118bb`: initial book-club plan, four rounds.
- `e8c0f6f0-0c9b-41b7-bef6-396cf4ec5b7a`: book-club adaptation, four rounds.

The first run started without personal or shared memory. The remaining runs loaded
previous sessions' memory. All four recorded completed maintenance stages and passed
bundle inspection. These facts do not establish the quality or causal benefit of memory.

The September 14 `conversation-v1` correction removed the irrelevant artifact guidance.
The later pairs below test the corrected path, not a controlled causal comparison against
these four earlier sessions.

## Corrected task-pair context

| Session | Raw log | Run bundle | Conversation |
| --- | --- | --- | --- |
| Poem | [160629](../../../logs/phase_2a/session_20260914_160629.jsonl) | [a1b08124](../../../data/runs/a1b08124-634b-4b59-94d0-764e8b579595/manifest.json) | 2 rounds, 6 turns |
| Family adaptation | [161013](../../../logs/phase_2a/session_20260914_161013.jsonl) | [e931e346](../../../data/runs/e931e346-e714-4fab-ab0a-a7b7d46361e3/manifest.json) | 3 rounds, 9 turns |
| Club founding | [161903](../../../logs/phase_2a/session_20260914_161903.jsonl) | [c239c5f7](../../../data/runs/c239c5f7-2350-4b72-a52c-75dff3d24f04/manifest.json) | 7 rounds, 21 turns |
| Club expansion | [163915](../../../logs/phase_2a/session_20260914_163915.jsonl) | [3057b2c0](../../../data/runs/3057b2c0-0360-4c93-9654-d5968c8df5f5/manifest.json) | 3 rounds, 9 turns |

These are the September 14 post-correction pairs, not the earlier September 11
exploratory runs. They followed removal of artifact-production instructions from ordinary
conversation context. All 45 conversation requests lacked artifact-submission markers,
and none of these four conversations displayed JSON artifact envelopes. This supports the
specific context correction in this sample. It does not guarantee prose in every future run.

The user launched the sessions. Speaker order was Haiku, Luna, Flash. Models retained
personas and access to preceding turns, without exclusive roles. The roster used native
reasoning, unlike some earlier exploratory runs. Model family, prompt, order, and memory
conditions were not independently varied, so comparisons with the older roster cannot
isolate a reasoning effect. Model-written rationales are explanations, not direct access
to hidden reasoning.

Personal and shared memory persisted within each pair. The authorized reset between
pairs removed poem memories before the club pair. Club memories remained at the
September 14 closing checkpoint. Later Phase 5C resets and collection are separate
conditions. This historical record does not establish the current memory state.

## Pair 1, session 1: drafting before process agreement

The request was to work together on one approximately 16-line raven poem combining
whimsical and dark themes, with freedom to choose approach and form.

Haiku opened with a proposed process: choose a dominant mood, use free verse, and arrange
16 lines in four groups of four. Luna immediately wrote “Raven Weather” rather than
answering the mood question first. Its draft used four quatrains and rhyme. Flash accepted
the draft, and round 2 consisted of acceptance and completion. Haiku explicitly acknowledged
that Luna bypassed its framing question and accepted the result anyway.

The user's observation that Luna may have used Haiku's proposed direction is plausible:
the four-quatrain structure matches. However, the log cannot establish causal influence,
and the rhyme departs from Haiku's free-verse proposal. Drafting itself supplied something
concrete for the group to assess. Collaboration did not require agreeing on a process first
or dividing authorship equally. A single drafter does not establish lack of collaboration,
just as multiple accepting messages do not establish deep critique.

There were already accuracy issues in descriptions of the result. Flash called the rhyme
AABB/ABCB, although the draft predominantly uses alternating end rhymes. Luna's personal
memory called the poem free verse and said it proposed the structure, although Haiku made
that proposal. Haiku's own memory attributed its contribution more accurately. These are
observable description and attribution errors, not evidence of intentional misrepresentation.

## Pair 1, session 2: reconstruction, revision, and loss of provenance

The follow-up requested adaptation for children aged 8–12 and families, preserving
recognizable elements and a slightly eerie tone while replacing excessively frightening
imagery. The user initially described Luna's response as a lightly modified previous poem.
Comparison of the actual texts supports a more substantial reconstruction.

1. Haiku explicitly identified the missing source poem and asked for the full 16 lines.
   Available personal and shared memories contained title, form, and motifs, not the text.
2. Luna supplied a new 16-line poem. It retained motifs such as moon, umbrellas, worms,
   shadows, and raven imagery, while adding details such as a sleepy cat and reassurance.
3. Flash treated this new draft as the adaptation under review. It suggested replacing
   gravestones with gargoyles or ancient trees.
4. Haiku argued that trees lost the aged-object texture and proposed iron gates instead.
   Luna incorporated that exact replacement in round 2. Flash accepted it.
5. Round 3 summarized and marked completion. Haiku's original missing-source concern
   was not resolved by obtaining the source text.

After removing title, blank lines, completion marker, and trailing whitespace, zero of
the original poem's 16 lines appears verbatim in the final adaptation. Within the second
session, exactly one line changed from Luna's first draft to its final version. Both facts
matter: there was a real, precisely traceable collaborative edit, but the edited draft was
already a reconstruction. A rewrite can satisfy an adaptation task. The unsupported part
is describing this as a one-line alteration of the original or asserting preservation of
its rhythm without the source.

The resulting memories further blurred that distinction. Haiku, Luna, and Flash emphasized
the gravestone-to-gate edit as the adaptation. Luna described the cat and reassuring ending
as preserved elements even though they were new. Flash said the rest remained intact.
Haiku recorded that it had requested the source, yet its summary and empty open-question
list did not preserve the unresolved source-access limitation. Shared memory retained the
line replacement, reinforcing the local-edit account for a later session.

This is a concrete case where a recognized uncertainty disappeared from the final account
without being resolved. Repetition and agreement may make an incomplete account appear
settled, but these runs do not establish the causal mechanism. The suitability of gravestones
for children is an editorial judgment, not an objectively established age threshold.

## Pair 2, session 1: actual negotiation followed by stopping overhead

The founding-club task specified eight members, weekly meetings of about an hour, short
books in one meeting, longer works across meetings, and a need for logistics, discussion
structure, book selection, and responsibilities.

Haiku recommended 75–90 minutes and raised scheduling questions. Luna defended the
requested 60 minutes, proposed the 5/10/35/5/5 agenda, and initially allowed a one-off
75-minute session for dense books. In round 2, Haiku recommended 60 official minutes plus
an optional 15-minute buffer, with dense books spread across weeks. Luna accepted that
approach. This includes a substantive change from Luna's initial extension option, not
just repetition of its initial plan. Flash summarized the settled plan.

Round 3 added Luna's launch checklist, including roles, a tracker, discussion norms, and
a short first book. The main logistics had settled by round 2, but that does not mean every
subsequent sentence had no value. Later rounds mostly repeated decisions, with small
additions such as reviewing participation after the first month.

The stopping evidence corrects the initial impression that Luna never voted until round 7:

| Rounds | Haiku | Luna | Flash |
| --- | --- | --- | --- |
| 1–2 | No accepted vote | Accepted vote | Accepted vote |
| 3–6 | Accepted vote | Terminal marker inline with prose, rejected | Accepted vote |
| 7 | Accepted vote | Accepted vote | Accepted vote |

The old parser required a standalone final line, and the loop cleared votes each round.
Thus Luna's earlier votes could not combine with Haiku's later ones. This was not a lost
response or a recording failure. Expressed completion and accepted syntax diverged.
Rounds 4–7 consumed 41,840 of 59,867 conversation input-plus-output tokens, about 70%,
including repeated context. This is measured usage, not a measured counterfactual saving.

Other phenomena accompanied repetition. Luna prefixed its own responses with `[Flash]`
in rounds 4 and 5, although runtime attribution remained Luna. Haiku described the agenda
as “Proven” in round 6 without testing it, then explicitly objected to continued repetition
in round 7. These are concrete identity-label and confidence observations. The user's
concern that extra rounds might introduce poor edits in coding or document work is a
reasonable future question, but has not been demonstrated here.

The approved patch subsequently relaxed terminal-marker placement. Offline replay changes
only Luna's rounds 3–6 across all four sessions. Same-round voting still applies. Do not
report the replay as a live run ending in round 3 or rewrite historical completion flags.

## Pair 2, session 2: critique changes the plan

The follow-up grew membership to 20, added varied interests without age as a reliable
proxy, and offered two weekly slots but only one guaranteed volunteer facilitator.

Haiku proposed two roughly ten-person groups reading one shared book, with a peer-led
second slot. Luna added a two-month trial before introducing different-book interest
tracks, plus shared administration and monthly switching. Flash declared completion in
round 1, before Haiku accepted the execution details.

In round 2, Haiku explicitly challenged that declaration and identified three decisions:
the trial window, the fallback if co-leads were unavailable, and the discussion guide.
It proposed moving the second slot into the first if co-leads failed to confirm 48 hours
beforehand. Luna accepted the trial but proposed an informal reading/social check-in
instead of merging or cancelling. It also specified a one-page guide with three prompts,
reading checkpoints, and inclusive discussion norms. Flash adopted those changes, and
Haiku explicitly accepted them in round 3.

This sequence provides strong visible evidence of uptake: named concerns elicited concrete
responses, one suggested solution was replaced, and the originator accepted the alternative.
Haiku did not merely delay completion arbitrarily. Conversely, Flash's early “final” labels
did not establish that all concerns had been considered. Completion language and substantive
readiness must be assessed separately.

Memory supplied the original duration, optional buffer, exact agenda, nomination/vote
process, reading checkpoints, and rotating responsibilities. The revised plan reused those
details. Unlike the poem, the task could use compressed operational decisions without
requiring exact source wording. This contrast suggests a useful Phase 5C question about
what information a task needs, not proof that this memory policy works for planning and
fails for creative work in general.

Several assumptions remain in an otherwise useful plan:

- Choosing a preferred slot does not ensure ten people attend each. No balancing or
  overflow mechanism was provided.
- Flash briefly called the slots concurrent, although the task did not specify that.
- The informal fallback assumes the library permits an unstaffed gathering. Wording
  also varies between neither co-lead being available and co-leads being unconfirmed.
- Keeping one shared book simplifies administration but postpones accommodation of
  substantially different reading interests. The two-month trial is a tradeoff, not
  demonstrated satisfaction of those interests.
- “Trained” peer co-leads appear without a concrete training arrangement. Missing details
  need not trigger another forced round, but should remain visible in an outcome review.

## Findings that must survive the handoff

**Observed tendencies are not assigned roles.** Across these pairs, Haiku often framed
questions or challenged details, Luna supplied drafts and revisions, and Flash summarized
or endorsed. This describes a small fixed-order sample. It does not show that another model
could not perform those actions or justify enforcing specialist roles. Luna's drafting
and Haiku's challenges both changed outcomes. The user explicitly wants that flexibility.

**Stronger visible uptake is not yet a task-type effect.** The user found collaboration
more apparent in the club pair, plausibly because constraints made revisions easier to
trace. The poem also has an exact adopted edit. One pair per type, fixed order, and different
information requirements cannot isolate objectivity as the cause.

**Successful memory operations are distinct from useful memory.** All four bundles passed
inspection and all 11 maintenance stages completed in each. Nevertheless, Flash's personal
contribution field was `Not parsed from response.` in all four. Its summaries often read
as closure reports. The poem memories contained attribution errors, omitted source text,
and lost uncertainty. These are not evidence of budget exhaustion in these runs. More
budget alone has not been shown to solve them. The extraction failure marker does not mean
Flash contributed nothing, and its precise adapter/prompt cause has not been diagnosed here.

**Round count mixes development and termination.** Some turns introduce or resolve a
material issue. Others restate outcomes or synchronize completion. Neither total rounds nor
unanimous closure alone measures collaborative depth, task correctness, or memory quality.
Persistent votes would introduce another tradeoff by potentially retaining stale votes after
a revision, so the parser patch did not silently change that policy.

**Keep imperfections as evidence.** Missing source material, attribution errors, premature
closure, and practical assumptions should inform retrospective analysis. Do not turn them
into mandatory output fields, scripted roles, or an expanding approval protocol. The project
was explicitly redirected away from engineering every run into a prescribed successful form.

## Verification and interpretation

The corrected poem pair had six and nine conversation calls. The corrected book-club
pair had 21 and nine. All 45 recorded initial requests lacked artifact-production
instructions, and no forced artifact envelopes appeared. Each of the four sessions
recorded all 11 maintenance stages as completed. Completion establishes that operations
ran, not that summaries or shared decisions were accurate or useful.

The first poem follow-up's rewritten source retained zero of the earlier poem's 16 lines
verbatim. Within that follow-up, a later draft made one traceable edit, replacing
“gravestones” with “iron gates.” These are different comparisons: reconstructing the old
source versus editing the newly visible draft. Child-frightening content judgments are
editorial assessments, not an objective grader result. The summaries also lost uncertainty
and confused attribution. Flash's contribution field was `Not parsed from response.`
in all four corrected sessions. This is an observed extraction limitation with no proven
cause here.

The book-club parser originally required a standalone final-line completion marker in
the same round from every participant. The later approved terminal-marker relaxation
accepted an unquoted terminal marker after prose, with checks against quoted/conditional
mentions. Replay changed Luna's rounds 3–6 classification only. It did not rerun the
session, change historical flags or establish that live discussion would have stopped
at round 3. Persistent votes and a different stopping policy were not implemented by
that narrow patch. The [Phase 5C kickoff](fresh_reaudit/CONSOLIDATED_REPORT.md#status-and-reading-guide) carries the implementation
checkpoint.

These observations supported broader task coverage, not forced model roles, more
protocol-compliance reruns or a claim that structured memory improves collaboration.
Memory helped carry concrete book-club facts while failing to preserve exact poem text.
Different tasks, trajectories and memory contents prevent attributing that difference
to task objectivity alone. The original standalone analyses and full checkpoint detail
remain in Git revision `97c3c5df4fc9c4e9572ffbeaa4f56534167bfd10` under their original
`docs/phases/phase5/PHASE5B_*` paths. Later interpretation does not rewrite their evidence.
