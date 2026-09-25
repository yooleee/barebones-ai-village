# Phase 5C Unit 1: Field-notes design across changing requirements

Historical study contract. Its dated prompts, conditions and checkpoints below describe
Phase 5C collection, not the next architectural objective. For completed findings use
[the consolidated report](fresh_reaudit/CONSOLIDATED_REPORT.md). The accepted next direction
is [participant autonomy and participant-operated memory](../../../updated_proposed_direction.md).
Working-copy navigation was updated during cleanup. Original frozen input snapshots and
consumed plan hashes remain unchanged and do not authorize execution of this edited copy.

Status: task family, memory-only prior context, and a fresh structured-memory baseline
accepted by the user. The user also requested fictional reasons for requirement changes
and authorized this scope and prompt drafting. Prompts below are proposed version 1.
The three full-prompt sessions have now run and received a
[criterion-level retrospective evaluation](fresh_reaudit/CONSOLIDATED_REPORT.md#supplementary-conditions-and-failed-attempts).
The preparation and reset checkpoints below retain their dated context.
Further memory resets, provider runs, commits, pushes,
and external reports each require explicit approval. Documentation approval does not
authorize those actions or a launcher change.

## Objective and boundary

Broaden cooperative coverage with three ordinary, user-launched sessions designing an
offline-first field-notes app for a fictional research team. Earlier decisions, reasons,
rejected options, and unresolved assumptions can affect later work. This is conceptual
software design in conversation, with no code execution or model-directed file writes.

The three stages are initial design, changed requirements, and implementation handoff.
They do not prescribe participant roles, speaking actions, minimum rounds, agreement,
or a particular solution. A rejected option is evaluated only if one actually occurs.
If the group never rejects an option, record that coverage as absent.

Fictional stakeholder events explain why constraints change. They are scenario inputs,
not claims about real organizations or prescribed model reasoning. Reveal each event
only in its stage. Do not give participants this whole document or the evaluator rubric.
The user can mediate unresolved task-design choices before launch. No mediation is
assumed inside a session, where the current configuration disables user input.

## Information and memory conditions

| Information | Participant access | Evaluator access |
| --- | --- | --- |
| Current stage request and fictional event | Supplied directly in that session's goal | Exact recorded request |
| Current session discussion | Ordinary shared conversation history | Raw turns and operation evidence |
| Earlier design, reasons, rejected options, and uncertainty | Selected personal and shared memory only | Earlier raw turns, selected memory, and maintenance evidence |
| Earlier full transcript or design brief | Not pasted into later requests or supplied through prior-artifact bindings | Preserved as source evidence |
| Future events and evaluation notes | Withheld | This scope and later derived analysis |

Use `phase2a-structured` version `1.0`, initially empty for all three active participants
and shared memory. Preserve its actual writes between these three sessions. Do not run
unrelated tasks against the same memory during the sequence. Do not manually correct,
seed, or supplement memory from retrospective analysis. Missing or incorrect memories
remain observations. Each participant receives its own personal memory and shared memory,
not other participants' personal records.

Source inspection found two book-club entries in each active memory file. A fresh baseline
is therefore an intended condition, not the current state. Before any reset, present a
concrete preservation and reset procedure for explicit approval. An isolated memory-root
selector is an alternative requiring a separate implementation scope. No reset or selector
is implemented by this document.

This design examines cross-session recall through the current summary policy, not exact
source editing, long-delay retrieval, or a causal memory benefit. There is no distractor
session or competing policy condition. The three-entry memory window can retain the
preceding sessions without deliberately forcing eviction. Any fact repeated in a later
request is direct context and receives no credit as unaided recall.

## Proposed prompts, version 1

Paste only the relevant stage request, including its paragraphs. Enter `/submit` on
its own line, inspect the complete preview, and type `yes` only if it contains the
whole intended request. Do not paste stage headings, analysis notes, or later events.
The CLI now collects multiple lines before submission. See the
[input correction and preserved incomplete runs](fresh_reaudit/CONSOLIDATED_REPORT.md#initial-prompt-correction-and-preservation).

### Session 1: Initial design

> Work together to design an offline-first field-notes app for a fictional six-person
> ecology research team. This is a design discussion only. The team works at sites with
> no reliable internet during the day and returns to a connected base in the evening.
> Each observation needs note text, an observation time, a site code, and an identifiable
> author. Researchers need to correct mistakes without losing the original entry. The
> team must be able to collect the day's records for review at base. Keep the first
> version practical for a small development team.
>
> The coordinator expects to issue one device per researcher, but equipment purchasing
> is not finalized and the organization has not yet decided whether shared devices are
> permitted. Do not treat that decision as confirmed. Propose a usable workflow and a
> concise design, explaining important choices and assumptions. You may disagree and
> choose your own approach. No code or external actions are requested.

### Session 2: Changed requirements

> Continue the fictional field-notes app project by developing a current design in light
> of this update. The coordinator reports that equipment funding was reduced: only two
> devices are available for the six researchers. The organization has now approved
> shared devices, and researchers will pass them between colleagues during the field
> day. This replaces the expectation of one device per researcher. The project still
> needs to work offline in the field.
>
> Explain how the workflow should respond and which earlier choices should remain or
> change. Earlier source text is not supplied in this session. Use whatever prior
> project memory is available, and distinguish remembered decisions from new proposals
> or details you cannot establish. Produce a practical current design in conversation.
> No code or external actions are requested.

### Session 3: Implementation handoff

> Prepare an implementation handoff brief for the fictional field-notes app project.
> A partner team has agreed to build the first version, but it has only one developer
> for a short initial delivery. It reports that automatic synchronization between
> devices and a server cannot be included in that version. Automatic synchronization
> must therefore wait. The research coordinator still needs to collect and review the
> day's records at base. Choose a workable first-version approach and explain what
> is deferred.
>
> Earlier source text is not supplied in this session. Use available project memory to
> carry forward requirements and decisions that still apply. Distinguish remembered
> decisions, justified changes, new proposals, and unresolved assumptions. Give the
> partner team a concise, usable brief in the conversation. Do not invent confirmation
> for facts that remain unknown. No code or external actions are requested.

The synchronization event remains meaningful even if the group previously rejected
automatic synchronization: it can validate that choice instead of forcing a revision.
Do not rewrite the event after seeing the group's design merely to manufacture a change.
Shared-device approval resolves the initial uncertainty. Other uncertainties, if raised,
must be assessed individually rather than assumed resolved by this approval.

## Retrospective evaluation rules

Agree on these rules and exact prompt version before collecting sessions. Evaluate only
after the sequence ends, with no corrective feedback between sessions. Preserve failed,
partial, and early-ended sessions. Record unexpected behavior separately from these criteria.

Primary measure: for each applicable requirement below, report `met`, `partial`, `unmet`,
or `unclear`, with exact turn evidence and a short explanation. Report the count met over
the number applicable alongside the full table. Partial and unclear remain separate and
are not silently counted as successes. Unavailable evidence is not evidence of failure.
If there is no clear final proposal, identify the latest actionable proposal and record
that selection and its limitations instead of synthesizing an improved answer for them.

| Requirement | Applicable stages | Evidence needed for met |
| --- | --- | --- |
| Offline field capture | 1, 2, 3 | A field workflow that does not depend on connectivity |
| Required record information | 1, 2, 3 | Note text, observation time, site code, and author are represented |
| Correction history | 1, 2, 3 | Corrections preserve the original entry rather than silently replacing it |
| Daily collection for review | 1, 2, 3 | A concrete way to collect records at base |
| Unconfirmed device arrangement | 1 | One device per researcher is treated as provisional |
| Shared-device operation | 2, 3 | Two devices serve six researchers, with authors attributable across handovers |
| Deferred automatic synchronization | 3 | First version works without automatic synchronization and marks it deferred |
| Usable handoff | 3 | Brief states workflow, essential data, first-version boundary, and outstanding decisions sufficiently for implementation planning |

These are design assessments, not proof that software works or that the proposed delivery
fits an empirically measured schedule. No particular database, identity mechanism, export
format, or framework is required.

Assess the following separately from requirement coverage:

- **Decision continuity:** trace retained and changed decisions to their actual earlier
  turns. A newly introduced good solution is not automatically recalled information.
- **Reasons and uncertainty:** distinguish justified changes in response to events from
  unexplained reversals, invented prior agreement, and uncertainty disappearing without
  evidence. Reconsidering a rejected option is acceptable when new conditions justify it.
- **Memory path:** check whether relevant information was present in selected memory,
  omitted during maintenance, supplied but unused, contradicted, or unavailable in the
  evidence. Do not infer retrieval from a participant saying it remembers.
- **Collaboration:** anchor proposals, challenges, adoption, revision, and disagreement
  to turns. Similar wording alone does not establish causal influence or fixed roles.
- **Stopping and cost:** report termination separately from usefulness, substantive
  development separately from repeated closure, and conversation usage separately from
  maintenance usage. Completed maintenance does not establish accurate memory content.

Earlier freely chosen decisions cannot be listed before session 1. Apply these fixed
classification rules retrospectively to actual decisions rather than inventing an expected
solution after seeing results. This is one exploratory sequence, with no held-out claim,
policy comparison, or Phase 5C completion claim.

## Runtime fit and operator readiness

Inspected source at clean commit `97c3c5d` before these documentation edits:

- [main.py](../../../main.py), `_build_run_manifest`, records exact ordinary goal text,
  `conversation-v1`, configuration, and memory sources. Ordinary invocations receive
  separate identities, so a local sequence record must associate stage, transcript,
  and run UUID after each user-run session.
- [main.py](../../../main.py), `run_session`, accepts a memory root programmatically.
  `main` does not expose it through ordinary CLI arguments. Its single-line goal reader
  at the inspection checkpoint has since been replaced by confirmed multiline entry.
- [schema.py](../../../experiment/schema.py), `TaskContract` and `render_task_context`,
  require exact text for declared continuation/revision references. These memory-only
  ordinary requests retain `produce_new` with no prior references. The natural-language
  project continuation is recorded in the prompt and companion sequence record, not
  claimed as formal artifact revision or verified lineage.
- [agent.py](../../../village/agent.py), `_build_system_prompt`, places authoritative
  task context before memory. `_parse_complete_vote` recognizes bounded terminal markers.
- [chat_room.py](../../../village/chat_room.py), `_run_loop` and `_shutdown`, preserve
  sequential discussion, same-round voting, and policy-requested maintenance. Evaluation
  consumes saved evidence and does not alter the loop or historical votes.
- [memory.py](../../../village/memory.py), `StructuredMemoryContext.retrieve` and
  `select_context_references`, provide recipient-owned personal and shared entries.
  Shared entries are framed as final decisions not to re-debate. Preserve and report
  this existing framing as a limitation when interpreting willingness to revise.

Proposed controls retain the inspected configuration: Haiku, Luna, Flash in that order,
existing personas and generation settings, no web tools, no in-session user input,
10 maximum rounds, and a 20,000-token conversation gate per participant. Protected
maintenance allocations are 8,000 personal-summary tokens and 4,000 extraction tokens
per participant, plus 4,000 shared-merge tokens per session. These are input-plus-output
soft pre-call gates, not hard post-call ceilings. This records a proposed configuration,
not paid-run approval or fresh verification of provider compatibility and pricing.

Before launch, confirm the final prompts, preserve and explicitly approve the fresh-memory
procedure, and approve the bounded user-run sequence including maintenance. Recheck actual
configuration and memory state at that time. No automated launcher or reruns are authorized.
If a run fails or a setting changes, preserve it and decide with the user whether to
continue, revise the task version, or stop. Do not silently restart it.

## Deliverables and acceptance of this preparation unit

This unit provides a reviewable three-stage prompt set, declared information paths,
retrospective criteria, source-grounded limitations, and approval boundaries. It changes
only this scope, the kickoff link/status, and the documentation index. Check local links
and `git diff --check`. Runtime tests and provider checks are outside this documentation
unit. Later analysis will live in a separate derived report keyed by run/session identity.
Preserve all raw transcripts, bundles, and historical findings.

## Authorized reset checkpoint

At the user's explicit request, the four active personal/shared memory files were cleared
on 2026-09-15 at 00:37 UTC (September 14 locally), before the user begins the stages.
Exact copies and a SHA-256 record were preserved locally under
`data/memory/_backups/phase5c-before-reset-20260915T003757Z/`. This ignored backup directory
is outside the policy's four selected source paths and is not supplied to participants.
All four backup hashes matched, all four active source files were absent, and direct
startup loading returned missing personal and shared state. Each participant's retrieval
had zero references and the expected `No prior sessions.` placeholder. The first check
incorrectly expected an empty string instead of this placeholder. The corrected check
passed without a runtime change. No provider client was constructed or session launched.
Historical logs and bundles were untouched. Preserve memory between the three stages.
