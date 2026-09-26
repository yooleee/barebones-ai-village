# Run recording reference

Phase 2 introduced versioned run bundles on September 4, 2026. Later phases extended
that format. The current implementation lives in `experiment/schema.py`, `recorder.py`
and `inspection.py`. This reference explains the evidence boundary, not every schema field.

## Identity and contents

A run is one execution of a concrete task under a condition. A trial groups matched
repetitions, while an experiment groups a study. Task definitions, task instances,
conditions and runs have distinct identities. Sequence positions connect related tasks
without conflating their artifacts or outcomes.

A bundle contains a manifest and append-only events, plus applicable artifacts,
evaluation records and outcomes. It records the resolved task, roster, configuration,
code-state qualifications, memory selection, provider requests and responses, usage,
retries and lifecycle stages. Event indices identify operations within a run. A provider
operation can fail without producing a committed conversation turn.

Provider-operation start and terminal records distinguish completed, failed and interrupted
work. Shutdown evidence distinguishes requested, skipped, failed and completed stages.
Recorded memory contributions and writes describe what reached context and storage.
They do not establish that a model used that information correctly.

## Boundaries

Recording observes runtime operations without choosing participant behavior. The monitor
reads evidence and stores derived findings separately. Evaluation judges a declared task
and artifact. Neither may rewrite raw records to make a result appear successful.

Runtime termination, artifact disposition and evaluated outcome remain independent.
Consensus is not a task-success grade. A valid bundle can contain an unsuccessful task,
and an interrupted bundle can retain useful but incomplete evidence.

Inspection is read-only. `scripts/inspect_run_bundle.py` reports valid, incomplete or
invalid records and their findings. Unknown persistence or a missing terminal operation
must remain unknown, rather than being inferred from a plausible transcript. Modern
compatibility is additive. Legacy logs are exposed through an explicitly incomplete view
without fabricating missing identities, conditions or outcomes.

Exact recorded inputs and hashes make drift inspectable. They do not reconstruct a dirty
working tree or guarantee deterministic provider replay. Tool and provider capture limits
must be checked before treating a record as a complete action trace.

## Historical acceptance

The September 4 restart produced 15 valid bundles, reconciled all 309 provider operations
and left normal project memory unchanged. A preceding malformed-provider shutdown failure
was retained separately. The then-current full suite passed 250 tests. The
[early findings](../phase1/PHASE_1_RETROSPECTIVE.md) explain why this recording success did
not validate the poem task comparison. Detailed construction plans and replication tables
remain in private checkpoint `5e17f5a` under this directory's original paths.
