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

## Scripted autonomy evidence (schema 2)

The offline autonomous coordinator writes a separate `2.0.0` contract through
`experiment/autonomy_recording.py`. Schema-1 manifests and events retain their existing
round, provider, artifact and evaluation semantics. Schema 2 declares a scripted backend,
exact task and roster, scheduling and byte/request limits, store UUID and lineage,
initial active memory snapshots and copy provenance, and current-principles delivery.
It does not fabricate provider usage, rounds, grades, or formal artifact approvals.

Events distinguish preparation from dispatch, action intent from result, queued tool
results from later observation, confirmed memory changes from shared notification, and
request resolution from session termination. Observations contain exact permitted context.
A claimed request holds termination open during memory effects. Durable intent precedes
mutation. Durable result evidence precedes shared notification and request settlement.
Each event links to the previous event's hash. Finalization binds the terminal event count
and hash. These hashes detect inconsistency, not malicious rewriting of an entire bundle.

Inspection reconstructs participation and delivery state and checks memory access, exact
revisions, content hashes, journal charges, receipts and operation identities. A running
manifest or interrupted tail is incomplete. Contradictory evidence is invalid. A finalized
stopped session can be valid evidence of a storage failure, including an unknown persistence
outcome. Validity establishes record integrity, not successful persistence or task success.

SQLite and the event stream are separate durability domains. A commit can survive a missing
terminal event. The optional Python `inspect_run_bundle(..., memory_store=store)` comparison
checks receipts against a matching operator-owned store and reports additional commit
evidence without rewriting records or replaying mutations. Missing result and delivery
evidence remain missing. There is no automatic restart protocol in this unit.

Initial memory and its provenance are declared starting conditions, not proof of earlier
sessions. Observation and action limits are UTF-8 byte bounds, not billing controls. Real power-loss behavior remains
filesystem-dependent. Raw evidence contains private material and is never a participant
retrieval surface. The round-oriented HTML exporter, compatibility loader/monitor, and
evaluator reject schema 2 rather than interpret it as an empty round session.

## Provider action evidence (schema 2.1)

Schema `2.1.0` adds a declared OpenAI Chat Completions execution contract. Version `2.0.0`
remains scripted and keeps its original event vocabulary. New manifests record the model,
SDK and adapter versions, capability/tool hashes, generation settings, timeout, attempt
limits, full-input byte cap, and reserved completion-token budget. The operator declares
whether the transport is simulated or live. Inspection checks consistency of that declaration
with the evidence format, not the truth of a network destination.

`request_dispatched` means the observation reached the local executor. It does not prove
remote exposure. `provider_request_prepared` contains the entire application body, including
instructions and tool schemas. `provider_attempt_started` durably records the reservation
before SDK submission. A crash after that event may leave submission itself uncertain.
`provider_response` preserves decoded successful HTTP response text, its interpretation and
reported usage before action execution. `provider_failed` records a bounded error category,
not exception strings, credentials, HTTP headers or potentially sensitive error bodies.
These are application-level records, not packet captures or hidden provider reasoning.

Invalid, refused and truncated responses resolve through `request_without_action`, retaining
operational feedback without fabricating a Continue or Finish decision. Responses after
stopping can settle reported usage but cannot act. Missing or invalid usage retains the full
completion reservation and stops execution. Reported usage exceeding the declared cap is
recorded as a provider-limit violation and also stops execution. A completed failure run can
be valid evidence. A recording interruption stays incomplete and cannot authorize effects.

The inspector rebuilds prepared requests from recorded observations, checks reservations
and usage, and links each applied action to the exact recorded provider response. Native
function calls carry operation arguments only. Participant and operation identities remain
host-owned. Tool content stays free-form. Each request is a fresh complete observation,
without an opaque provider conversation continuation or implicit tool follow-up.

SDK retries are disabled. Timeouts apply to SDK network operations and do not establish
remote cancellation. Completion reservations bound admission under the provider's declared
cap behavior, not total billing. Input usage and uncertainty are recorded separately. No
prices, fabricated zero-cost outcomes, or formal task grades are supplied by this unit.
The existing inspector CLI supports these autonomy versions. The round-oriented exporter,
monitor and evaluator continue to reject them explicitly.

## Concurrent runner evidence (schema 2.2)

Schema `2.2.0` adds an explicit concurrency cap, an active scheduling duration, and one
`runner_started` event before provider work. Schema 2.0 scripted sessions and schema 2.1
single-request sessions retain their contracts. The existing inspector CLI routes all three.

Network requests can overlap, with at most one outstanding request per participant. One
coordinator owns memory, state and evidence. Admission and response application remain
serialized, including each action's intent, effect, result delivery and resolution.
After durable response recording, a stop/deadline checkpoint precedes action admission.
An elapsed deadline at that checkpoint records a clock advance and immediate duration stop.
An action already admitted completes its serialized effect/result sequence before the next
stop checkpoint.
Response queue arrival order determines application order and is preserved in the event
stream. A replay verifies that observed order, not deterministic timing across live runs.

Reservations bind to unique attempt identities. Known usage settles only that attempt.
Unknown usage retains its full allowance and stops further effects, while other calls drain.
Temporary contention for held allowance defers dispatch without spending a request or
marking the participant exhausted. Available actors retain least-recently-dispatched order.

Recorded clock advances use monotonic seconds since runner start. Timed waits wake at
coordinator boundaries. Reaching the duration limit records `duration_limit` and stops
admission and effects. Operator stop has the same effect boundary. Submitted calls drain
before finalization, so the duration is not a hard network cancellation or process-exit
limit. A stopped attempt known not to have reached a worker records
`provider_not_submitted`, releases its reservation, and retains its admitted attempt count.
This is a host assertion of no submission, not an inferred zero-cost provider response.

Inspection validates concurrent identities, fair dispatch, reservation settlement, timer
transitions and uninterrupted coordinator operations. Recording failure leaves unfinished
evidence, and interruption never authorizes automatic resubmission or memory reset.

## Participant-specific execution evidence (schema 2.3)

Schema `2.3.0` separates `execution.settings.limits` from
`execution.settings.participants`. The participant mapping exactly covers the authorized
roster, with a model identifier, optional reasoning effort, timeout, input-byte cap,
completion cap and attempt limit per participant. Shared mode, total attempts and completion
allowance remain session conditions. The runner contract is optional. Without it, the
single-step path permits one outstanding request. Existing schema 2.0–2.2 formats and
uniform callers retain their contracts.

Each prepared request is reconstructed from its participant's recorded settings and permitted
observation. The requested model appears in that request and the assignment. The raw response
retains the provider-reported model, which may differ from the requested identifier.
Inspection does not silently substitute one for the other or certify provider identity or
model capability. Adapter bindings are validated by the trusted host before execution.
Credentials, clients and headers are not recorded configuration.

Reservations retain participant, attempt identity and actual reserved amount. Usage snapshots
include `participants`, keyed by participant ID, with known input/completion usage, held
completion allowance and unknown-usage attempt counts. The existing aggregate fields and
attempt counts remain available. Out-of-order settlement releases only the matched amount.
Unknown usage retains that amount and stops execution. Known-unsent cancellation releases
only that attempt's allowance without refunding its attempt count.

Temporary contention defers dispatch without consuming a request. With unequal caps, a
smaller request may be admissible while a larger one waits. Fair ordering applies among
currently admissible participants. Token totals are operational accounting, not equal-dollar
or equal-compute experimental controls. The operator must declare such controls separately.
Participant identity remains the authority for memory, observations and action attribution,
including when several participants use the same model. Settings are fixed for a session.
Changing models between sessions is a new recorded condition, not a memory ownership change.

## Historical acceptance

The September 4 restart produced 15 valid bundles, reconciled all 309 provider operations
and left normal project memory unchanged. A preceding malformed-provider shutdown failure
was retained separately. The then-current full suite passed 250 tests. The
[early findings](../phase1/PHASE_1_RETROSPECTIVE.md) explain why this recording success did
not validate the poem task comparison. Detailed construction plans and replication tables
remain in private checkpoint `5e17f5a` under this directory's original paths.
