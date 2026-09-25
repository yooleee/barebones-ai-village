# Phase 5B collaboration and memory conditions

Phase 5B ran exploratory user-led tasks on September 11–14, 2026 after the
[Phase 5A realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md). This document records its
research conditions and implementation decisions. [Task-pair observations](PHASE5B_TASK_PAIR_OBSERVATIONS.md)
contains the findings. Current commands and settings belong in the
[README](../../../README.md) and configuration, with dated prices in
[pricing provenance](../../reference/PRICING.md). September 11 defaults and empty-memory
checkpoints below are historical states, not claims about today's memory or roster.

## Research objective and workflow

Study how available prior information affects different models working together on
shared tasks. They may disagree, revise or stop without a unified answer. Personas are
tendencies rather than exclusive stakeholder roles. The user and assistant designed
tasks, the user launched sessions, and analysis followed saved conversations. Initial
user-run collection was a phase choice, not a permanent prohibition on separately
approved automation. Phase 5C subsequently broadened task coverage and operator support.

Task wording, permitted context, roster/personas, budgets, initial memory and extent of
user participation define the condition. Revised prompts are new task versions.
Exploratory tasks and rosters may vary. Attribution to memory requires explicit controls
or matched conditions rather than treating different trajectories as interchangeable.
A follow-up must be assessed against its own preceding decisions, not an assumed common
answer across conditions. Pasting earlier work into a no-persistence follow-up changes
that condition and must be declared.

The initial available policies were `no-persistence` 1.0 and `phase2a-structured` 1.0.
No persistence retains within-session context while excluding prior-session memory.
Structured memory uses the existing personal/shared retrieval, access and maintenance
rules. It does not represent every episodic or semantic design. Transcript and free-form
summary policies remained later units. No new policy was needed for these exploratory
observations, which did not establish a controlled policy comparison.

Analysis separates task quality, collaboration, runtime termination and evidence
integrity. Record visible uptake, challenge, disagreement, repetition, lost constraints,
invented memories and irrelevant carryover. More agreement, turns or memory references
are not inherently better. Generated rationales are not faithful hidden reasoning.
Broad questions can precede a run without turning retrospective observations into
predeclared metrics. Memory representation, access and placement are separate factors,
and policy costs include maintenance.

Before new collection, verify the actual operator can isolate the declared memory state,
recover task/roster/usage evidence and enforce promised limits. Preserve existing memory
unless its reset is specifically approved. The early ordinary CLI had no documented
memory-root flag, so the initial scope required checking isolation rather than inventing
one. Use current operator documentation for later capabilities. Incomplete runs remain
evidence. Analysis does not modify completed sessions or feed back into their monitoring.

## Protected maintenance budgets

The first two book-club runs exposed maintenance starvation: conversation consumed the
old common allowance, preventing useful persistence. The first lacked provider summaries.
The second completed summaries but could not perform shared extraction. Successful
conversation therefore did not guarantee later availability of its decisions.

The implemented ordinary-run allocation separates conversation, personal summary per
participant, decision extraction per participant and one shared consensus merge. The
September 11 starting values retained 20,000 conversation tokens per participant and
added 8,000 summary, 4,000 extraction and 4,000 shared-merge tokens. Three participants
therefore had 60,000 conversation plus 40,000 maintenance tokens available. This is a
historical starting allocation, not an automatic allocator or permanent research budget.

`cost_controls.memory_token_budgets` requires all three nonnegative integer fields when
enabled. Zero disables that stage's provider calls. Omitting the mapping preserves the
legacy all-purpose participant cap. With reserves enabled, the participant cap covers
ordinary conversation and tool follow-ups. Summary/extraction reserves belong to their
participant and cannot consume another participant's share or another stage's reserve.
Conversation-budget silence permits funded maintenance. Provider-error silence still
blocks calls and has a distinct skip reason. No-persistence skips maintenance rather
than spending a reserve merely because it exists.

These are pre-call reported input-plus-output usage gates. A call can cross its gate,
including the first eligible call. They do not strictly bound billing. The initial 4,000
summary idea was too small for observed calls: Haiku used 4,803 input/332 output, Mini
4,267/150 and Flash 4,546/438. The selected 8,000 reserve allowed headroom. Changing
allocations later is a declared condition change. Equal tokens across models are not
equal costs or equal effective reasoning. Reserves increase possible spend even if a
particular session uses less.

Formal plans take precedence and use their own purpose budgets, ignoring ordinary-run
reserves. This did not fix the [formal per-participant-cap discrepancy](PHASE5A_LIVE_INTEGRATION_REPORT.md#usage-and-the-plan-enforcement-mismatch).
The optional additive `execution.memory_token_budgets` manifest field records effective
ordinary limits. Existing owner/purpose/usage events support reconstructing stage costs.
Old manifests remain readable. Cost-controller eligibility, chat-room stage order and
recording responsibilities stayed separate, without a new budget framework.

## Luna migration

The original Phase 5A assessment proposed an opt-in Mini-to-Luna compatibility probe,
initially preserving the default roster and a 1,024-token ceiling. It was a proposal,
not an executed comparison or proof of superiority. Its sequencing was superseded when
the user selected a bounded Phase 5B replacement after acceptance realignment. The full
proposal remains at Git revision `97c3c5df4fc9c4e9572ffbeaa4f56534167bfd10`, path
`docs/phases/phase5/PHASE5A_LUNA_MIGRATION_PROPOSAL.md`. Broader roster-flexibility design
and a Responses migration were not completed by this model-specific change.

The implemented participant was `luna` / `gpt-5.6-luna`, using Chat Completions with
explicit low reasoning and a 4,096-token combined completion cap through
`max_completion_tokens`. This was a provisional adequate budget, not the model maximum
or an equivalence claim with other families. Existing Mini requests remained compatible.
Tools-enabled Luna reasoning configurations were rejected before calls in this unit.
No dependency upgrade, stronger fallback or automatic mode substitution was introduced.

One shared provider/model price resolver supplied runtime accounting and manifest price
snapshots, preventing Luna from silently inheriting Mini's legacy rates. Nullable reported
reasoning-token details supplement aggregate completion usage without double charging.
Configuration, generation evidence and actual request controls had to agree across
conversation, summary, extraction and merge.

The user rejected personal-memory inheritance. Luna received a fresh identity and no
copied Mini personal history. Initially Haiku/Flash and shared memory were retained,
so this was asymmetric history rather than a matched model comparison. The later common
reset below superseded that retention decision. Historical operator tests use pinned
pre-Luna configuration and reject an unexpected new roster instead of silently changing
a historical condition.

## Flash 3.6 replacement

On September 11 the ordinary roster gained `gemini_36_flash` with fresh personal memory,
explicit low native thinking and a 4,096-token output ceiling including thinking.
Shared history was initially retained, then superseded by the common reset. The
`text-v1` request profile appends an addressed user turn without formal action guidance.
It remains distinct from `cooperative-text-v1`, used in the historical formal comparison.
The ordinary profile's initial supported boundary had tools disabled.

Request preparation and generation settings apply consistently across conversation and
maintenance. Reported output including native reasoning is charged once. Prices were a
dated promotional snapshot, not evergreen pricing. Model-specific request compatibility
was tested offline, without establishing general tool support or guaranteed output
adequacy.

## Haiku native reasoning

The September 11 implementation sends `thinking={type: enabled, budget_tokens: 1024}` and `max_tokens=4096`
for conversation, personal summaries, decision extraction, shared merge, and tool follow-up
requests. The completion ceiling includes thinking and answer tokens. These settings are
recorded in each new manifest. Aggregate provider output usage is charged once.
Native thinking blocks are excluded from answer parsing. Existing prompted rationales
remain separate and should not be interpreted as faithful hidden reasoning.

`anthropic_thinking_budget` and `anthropic_max_output_tokens` are explicit configuration
fields. Invalid budgets fail validation before clients are constructed. Absent settings
preserve the legacy 1,024-token request without native thinking. Explicit settings in this
unit are scoped to Haiku 4.5. Existing personal memory, other participants, and session
conversation/maintenance allowances are unchanged.

Anthropic extended thinking rejects assistant prefill. When a native-thinking request
would end in another participant's assistant message, the adapter appends a short user
turn addressing Haiku. The shared transcript is not mutated. For initial model calls, measurement, recording, and
sending use the same history preparation. Tool follow-ups preserve the provider's complete
assistant content, including thinking blocks and signatures, when returning tool results.
Their recorded history still uses the pre-existing normalized tool representation, so it
does not preserve every provider content block. The independent reviewer identified this
limitation. The studied ordinary sessions had tools disabled. Full tool-context recording
was not added by this reasoning patch.

The [Anthropic budget guidance](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
requires at least 1,024 thinking tokens and a larger completion cap. The
[thinking guide](https://platform.claude.com/docs/en/about-claude/models/extended-thinking-models)
explains the assistant-prefill restriction. Checked on 2026-09-11.

This is a low-budget starting configuration, not an equivalence claim across providers.
Luna remains on low reasoning and Flash 3.6 remains on low thinking. Their provider
settings do not promise identical reasoning effort or token use.

## Common memory reset and startup diagnostics

The user authorized a complete active personal/shared reset on September 11 after the
roster/reasoning changes. Haiku, Mini, old Flash and shared files were removed. No Luna
or new Flash personal files existed. Startup checks confirmed missing personal/shared
state at that checkpoint. This was an empty persisted-memory baseline, not equal model
knowledge or personas. It is not a claim that active memory remains empty today.
Historical logs and bundles were preserved. No recovered memory was installed.

The preceding startup failure came from an unterminated Haiku JSON summary at line 14,
with SHA-256 `f1405126634260b805cf35959e0654660e7971e5a2f3d84b89cb43b0bed0b4d5`.
Its modification cause was unknown. A complete earlier summary existed in recorded
context, but restoration became unnecessary after the requested reset.
`village/memory.py` distinguishes source-read and JSON errors. Startup diagnostics report
path and line/column without exposing content. Unexpected errors retain a generic message.
Tests preserved source bytes and prevented provider construction on startup failure.

## Ordinary context correction

`TaskContract.context_format` is an additive optional manifest field. New ordinary
sessions explicitly use `conversation-v1`. Missing or null values preserve the historical
renderer. This distinction is necessary because saved manifests validate the hash of the
rendered context. Changing historical rendering would invalidate existing evidence.

`main.py` selects the new format when no formal run plan is supplied.
`experiment/schema.py` renders the current request and its relationship to prior work
without artifact-production, submission-envelope, or JSON-output instructions. Declared
prior content still requires exact references and matching hashes. Current-request
precedence over conflicting memory remains explicit.

A conversation format cannot be combined with declared artifact roles, serialization,
structured task inputs, or bound artifact contracts. Formal task plans continue to use
the original renderer, capture rules, and candidate approvals. A historical artifact-test
fixture now selects that formal format explicitly when adding its artifact contract.

The console renderer, raw-response recording, completion rule, personas, and memory
policies are unchanged. No forced minimum number of rounds or agreement behavior was
introduced. Existing memories are preserved and may still contain earlier artifact cues.
Removing our instruction does not guarantee that models never choose JSON themselves.

This September 14 correction followed four ordinary sessions whose prompts wrongly
included artifact/envelope instructions. Their separate evidence and confounds are in
[the observations](PHASE5B_TASK_PAIR_OBSERVATIONS.md#envelope-influenced-sessions).
Model-chosen JSON is still valid discussion content. The correction removes an irrelevant
instruction, not expressive freedom or an unwanted research outcome.

## Historical verification and remaining limits

The maintenance, Luna, Flash, Haiku, reset and context-correction units used focused
SDK-mocked runtime/recording checks. Full-suite checkpoints reported respectively
786, 798, 808, 818, 820 and 829 passes, each with three historical-log discovery failures
caused by later local sessions entering the old calibration/count corpus. The Luna full
run preceded five final invalid-configuration cases, which passed separately. These
counts describe those checkpoints, not current verification. The discovery failures
were repaired separately on September 21 using an explicit historical corpus, preserving
all logs rather than changing detector expectations.

Independent reviews checked protected-stage eligibility, no-persistence skips, additive
manifest recording and accounting, model-specific request controls and initial history
preparation. Haiku review explicitly rejected a broader tool-history equality claim:
provider follow-ups preserve thinking/signature blocks, but normalized recorded history
omits some of them. Tools were disabled in these ordinary studies. Successful offline
checks did not establish live compatibility at each patch checkpoint. Later user runs
supply bounded live observations, not comprehensive validation.

Phase 5B concluded with exploratory evidence and deferred the controlled structured-versus-
no-persistence comparison. Phase 5C broadened tasks. Future access, roster or policy work
requires a declared research condition and scoped implementation rather than treating
these historical settings as universal requirements.
