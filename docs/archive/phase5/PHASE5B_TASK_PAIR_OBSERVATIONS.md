# Phase 5B collaboration and memory findings

Exploratory sessions from September 11–14, 2026 used book-club and poem tasks. Rosters,
prompts, memory availability and budgets changed between stages. These were not matched
policy comparisons. The main result is a set of observable collaboration and memory
failure modes, not a causal benefit from persistent memory.

## Maintenance failures preceded some apparent forgetting

The initial book-club session (`59778330-f221-41c8-914b-c6e9c725763e`) produced a meeting plan through proposal, challenge and compromise. Conversation exhausted the available budget before provider-backed memory maintenance. Fallback personal records omitted the actual Wednesday, 90-minute, short-book design, and shared maintenance was skipped.

The follow-up (`df178516-6ecb-43e7-8ed7-12df46041b80`) adapted the club structure but did not receive those original details in its initial memory or task prompt. This is not
evidence that participants retrieved and then forgot them. The persistence path had
already lost them. Its personal summaries succeeded, but shared decision extraction was
again budget-denied. Separating maintenance allowances addressed resource competition,
not the quality or fidelity of generated summaries.

Interactive input was already disabled. Models still requested clarification or confirmation,
so their requests cannot be explained by a missing user-input flag. Task wording, personas
and transition prompts were possible influences, not proven internal causes.

## Task continuity was useful but unreliable

Later sessions showed concrete uptake of collaborators' proposals and changes to a shared
design. Models also introduced assumptions, repeated closure language and sometimes
converged without resolving earlier objections. For example, an assumed club roster helped
move discussion forward, but its membership preferences were not observed facts.

Poem follow-ups lacked the exact old poem. Producing a plausible reconstruction from a
summary is different from editing the original. Confident authorship and provenance claims
were not always supported. Memory could retain a conclusion while losing uncertainty,
attribution or the distinction between an earlier proposal and an agreed change.

In a later book-club analysis, roughly 70% of reported conversation input-plus-output tokens
occurred in rounds 4–7, the identified closure portion. That includes repetition and some useful refinement. It is not a measured proportion of wasted work or a counterfactual saving from stopping sooner. Longer discussion alone did not demonstrate deeper collaboration.

## Parser and condition qualifications

Response normalization, completion parsing and memory maintenance are separate stages.
An offline replay verified a completion-marker repair. It was not a rerun of earlier live
sessions. The repaired parser accepts a terminal unquoted marker, including inline after prose,
while preserving speaker attribution. A Flash memory contribution that failed parsing after maintenance cannot be treated as a clean measure of what the model retained.

The later Luna roster change and removal of ordinary artifact/envelope instructions
changed the environment. Prompted rationales remained. Improvements across these checkpoints cannot be attributed to memory alone. The provider adapter implementation is current source behavior, not an experimental model ranking or a requirement to add larger models now.

## Evidence and carryover

Raw sessions remain under `logs/phase_2a/`, with corresponding `data/runs/` bundles and
retained memory snapshots. Original tables, exact run mappings, parser-replay results and
configuration history are recoverable from private checkpoint `5e17f5a` at this report and the
former `PHASE5B_USER_RUN_MEMORY_SCOPE.md` path.

These observations motivated broader tasks and explicit provenance checks in Phase 5C.
They continue to justify distinguishing available context, retained memory, model claims
and delivered results. They do not demonstrate that shared memory is better than personal
memory, that apparent forgetting has one cause, or that a participant-controlled policy
will necessarily solve the observed problems.

Historical data paths above now resolve beneath local `archive/2026-09-25/` at the
repository root, except regression log collections retained in place.
