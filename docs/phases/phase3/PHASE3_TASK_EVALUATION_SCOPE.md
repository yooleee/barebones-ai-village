# Task and evaluation contract

Phase 3 established explicit task semantics, attributed artifacts and evaluation independent
of runtime termination. These contracts remain available for formal experiments. Ordinary
conversation does not require formal artifact mode. The [acceptance record](../../archive/phase3/PHASE3_CERTIFICATION_REPORT.md)
describes the historical validation and its limits.

## Planning and task delivery

`experiment/protocol.py` separates task definitions, concrete instances, sequences,
conditions and resolved run plans. Definitions specify permitted artifact operations and
evaluation. Instances contain exact objectives and structured inputs. Conditions declare
models, memory and resource controls. Trial identity ties matched runs together.

Validation rejects unsupported semantics, invalid budgets, duplicate identities, overlapping
fixture splits and invalid sequence references. Required predecessor artifacts resolve
before provider construction. A matched comparison fixes the factors declared as controls
and varies the intended condition. This does not require all future studies to use the same
tasks, participants or policies.

Every task-facing participant receives the authoritative task context, structured inputs
and authorized exact prior artifacts. Memory cannot override the task by claiming it was
already completed. The recorded context and request hashes support delivery checks.

## Artifact semantics

| Operation | Meaning |
| --- | --- |
| Produce new | Deliver a new artifact for this task instance. |
| Continue | Extend a declared predecessor with explicit lineage. |
| Revise | Change a declared prior artifact under the current request. |
| Reuse | Copy an authorized exact artifact with a new identity and source binding. |
| Verify | Evaluate or report on the declared subject artifact. |

Reconstructed text from a summary is not exact reuse, even when it resembles a prior
answer. Memory state is not the artifact store. Artifact records retain identity, role,
media type, canonical serialization, bytes, hash, producer event and applicable lineage.

Strict whole-response JSON capture rejects surrounding prose and malformed submissions.
The optional trailing standalone completion marker does not grant candidate approval.
An absent artifact, rejected capture and interrupted capture are different states.
A committed submission without durable capture must not be silently treated as success.

## Candidate state and termination

Approvals bind the generating participant to an exact candidate ID and content hash.
They persist across rounds and are invalidated by changed candidate content. Copying
another participant's control text cannot create that participant's approval. Reuse and
withdrawal must also identify their exact target.

The later [cooperative protocol](../phase5/PHASE5A_COOPERATIVE_PROTOCOL_SCOPE.md) adds
optional discussion and review and selects the final candidate for evaluation. Replacing
a candidate within a run does not change the task's declared semantic or lineage.

Termination records why execution stopped. Artifact disposition records what was retained.
Evaluation records how that artifact met declared requirements. An unapproved candidate
can grade successfully, and consensus cannot turn an incorrect artifact into a success.

## Budgets and evaluation

Formal plans separate inference, shutdown, evaluation, context and memory-growth limits.
Token and cost gates are soft pre-call checks. A final call may exceed its allowance.
Call counts and local byte gates have their own enforcement. Formal purpose budgets do
not additionally enforce the legacy per-participant cap, despite some old live-plan prose.
Resolve that discrepancy before relying on both limits in another formal study.

Deterministic graders operate on finalized evidence with fixed criterion definitions.
Human rubrics retain assessor identity, criterion-level judgments and exact reviewed hashes.
Finalization requires the approved assessment. It does not reopen execution or replace
old execution records. Model-generated rationales are not faithful hidden reasoning.

Development, calibration and held-out fixtures are separated by identity, provenance and
normalized content hashes. These checks detect exact overlap, not arbitrary semantic
near-duplicates. `tasks/phase3/frozen-fixtures.json` binds the historical fixture bytes.
A changed fixture needs an explicitly versioned replacement, not an updated historical seal.

## Implementation and use

`experiment/planning.py` resolves sequences, `artifacts.py` captures and binds artifacts,
`evaluation.py` grades them, and `inspection.py` checks evidence integrity. `village/`
executes the participant turns. `scripts/run_phase3_pilot.py` provides provider-free
planning, approved execution and human-review preparation/finalization. Current commands
belong in the root README.

These interfaces support controlled comparisons but do not establish memory effectiveness,
adequate sample sizes or live approval reliability. The original implementation units,
stabilization plans and detailed gate matrix remain in private checkpoint `5e17f5a` at their
original Phase 3 paths.
