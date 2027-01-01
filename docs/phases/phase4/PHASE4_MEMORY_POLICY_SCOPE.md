# Memory-policy contract

Phase 4 separated memory selection and persistence from provider adapters and recording.
Two policies are implemented: structured recent-history memory and no persistence. The
[acceptance record](../../archive/phase4/PHASE4_ACCEPTANCE_AUDIT.md) covers their offline validation.
An offline participant-owned SQLite store now implements the new memory lifecycle,
and is connected to the recorded offline autonomous coordinator. It is separate from
the legacy runtime policies. The new provider action step uses this same coordinator.

## Participant-owned SQLite store

[`village/participant_memory.py`](../../../village/participant_memory.py) provides an
independent storage boundary. Trusted host code explicitly creates a new file or opens
an existing compatible file, supplying its memory lineage and authorized participant
identities. Ownership persists across tasks. Run and request IDs record provenance rather
than determining which task owns the memory. No existing memory is imported or reset.

A participant-bound interface explicitly lists or reads active records and can create,
revise, discard, or publish an owned personal record as a shared copy. Listing currently
returns complete active snapshots in stable record-ID order. Shared records remain
author-owned. Publishing captures the exact source revision, with source lineage visible
only in operator audit. Later source edits or deletion do not alter the shared copy.
Revisions and discards require the current revision number. Stale writes are rejected.

Working principles use the same lifecycle, with at most one active personal principles
document per participant. Absence differs from intentionally empty content. There is no
required initial document, summary, reflection, or consensus merge. The offline coordinator
delivers the exact current own principles snapshot on each dispatch, labeled as editable
participant guidance. An outstanding observation never changes after later revisions.

SQLite transactions commit the active pointer and immutable revision/operation journal
together. Identical retries return content-free receipts without another write or charge.
Reusing an operation ID with different arguments or a different actor is rejected. Receipts
contain hashes and provenance, not old memory text, so replay cannot retrieve discarded
content. Participant reads expose only current active versions. Missing, inaccessible,
and discarded IDs all return `not_available` to avoid revealing private record existence.
Empty content returns a found record. Failed reads raise an explicit storage error.

Discard preserves operator-only history, which is excluded from all participant queries.
It cannot erase previously delivered context or independently published copies. This is
an API access boundary, not protection against arbitrary filesystem access by model tools.
Only trusted host code may hold the store or invoke audit inspection.

Limits are persisted per store. Each revision's content plus label is bounded in UTF-8
bytes. Retained logical bytes count each canonical operation snapshot, including its
revision content and provenance, plus its 64-byte request fingerprint. This is not the
SQLite file size. Rejected writes add no history. Discard retains prior charges and adds
a tombstone revision, so it can itself be rejected if the retained-byte limit is full.

After a write error the handle closes. A separate read-only connection reconciles the
operation receipt and reports persistence as `persisted`, `unchanged`, or `unknown`.
The probe must match the original database UUID and file identity. A replacement file
with the same memory-lineage label cannot establish the original write's outcome.
Unknown outcomes must not be treated as failed writes or retried with fresh identities.
Reopening validates schema, revision history, active pointers, hashes, copy lineage, and
logical-byte accounting without repair or migration. These checks detect inconsistency,
not malicious rewriting of the database and its hashes together.

Tests use temporary real databases and SQLite-boundary fault injection. They do not
establish power-loss guarantees for every filesystem. The operation journal does not
replace canonical run recording, record every read/rejection, or prove model exposure.
The offline coordinator records reads, rejections and mutations under schema 2. It queues
results privately and notifies shared revisions only after a confirmed completed commit
has been recorded, before settling the request. Previously delivered contents remain
explicitly historical context after discard. Operator-only receipt lookup can reconcile
incomplete run evidence without replaying writes. The single-request provider adapter uses
the same permitted observations and memory actions. Live behavior and more advanced memory
policies remain separate work.

## Policy responsibilities

`village/memory.py` owns policy resolution, loading, retrieval, writes, inspection and
safe initialization. The session owns the selected policy context. Providers consume its
selected contributions rather than loading another private copy of memory.

Structured memory supplies the participant's permitted personal records and shared
records in a stable order and configured recent-session window. Another participant's
private records are not retrieved implicitly. Personal writes retain the owner's identity,
and shared writes remain a separate operation with their own provenance.

No persistence loads no inherited state and skips policy maintenance and retained writes.
It still permits current conversation history and authorized task artifacts. It is not
within-session amnesia. Lower actual shutdown usage is expected under this policy, even
when matched conditions declare the same budgets.

## Delivery and recording

Retrieved contributions are immutable snapshots. Selection, measurement, recorded request
and actual provider delivery must agree, including tool follow-ups. Records distinguish
canonical reference bytes from rendered context bytes. The legacy memory-byte allowance
uses the former. Comparing different future representations requires reviewing that
measurement choice.

The recorder observes selection and persistence without determining them. Enabling or
disabling recording must not change retrieved content, write results or stored bytes.
Optional evidence extends historical formats without rewriting existing bundles.

Delivered memory is evidence of access, not proof of correct recall or reasoning. Automatic
summaries can lose uncertainty or attribution. Neither policy grants participants autonomous
control over when and how to retain, revise or discard memory.

## Writes, failures and lifecycle

Writes prepare exact bytes and account for persistent growth before mutation. Budget
rejection preserves storage and cached retrieval. Commit rejects stale source state, including
changed or deleted files, rather than overwriting an unreviewed basis.

Missing, empty, invalid, unsupported, declined, skipped, rejected and failed states remain
separate. A successful storage write followed by recording failure is not a known failed
write. If persistence cannot be established after interruption, its status remains unknown.

Provider failure and ordinary conversation-budget exhaustion have different shutdown
consequences. Available maintenance reserves do not justify treating a failed provider as
healthy. The ordinary configuration separates conversation, personal summary, decision
extraction and shared-merge allowances so conversation does not consume all maintenance
funding. These are soft pre-call token checks, not hard guarantees of final usage.

## Inspection, initialization and compatibility

Inspection is read-only. It does not create files, migrate schemas or call providers.
Reset initializes a suitable fresh isolated root and deletes nothing. Protected, populated,
linked or otherwise unsuitable roots are rejected. An operator's explicit request supplies
ownership of an eligible empty root. There is no concurrent ownership registry or general
filesystem transaction.

Controlled runs reject legacy memory that would require migration. Ordinary compatibility
loading may migrate it with recorded evidence. Neither path may silently mix experimental
conditions or mutate normal memory while initializing an isolated study.

Unsupported consolidation is explicit. Richer retrieval, backup strategies, cross-participant
private-memory access and performance comparisons are not supplied by the interface alone.

## Integration

`main.py` selects and validates the policy before paid execution. `village/chat_room.py`
uses it for session retrieval and shutdown. Provider adapters receive the same recorded
selection. Experiment inspection checks the resulting attribution and lifecycle evidence.
Formal task semantics, exact artifacts, candidate approvals and evaluation remain independent
of the selected memory policy.

The original unit plans, acceptance matrix, reset discussion and compatibility measurements
remain in private checkpoint `5e17f5a` under the Phase 4 documentation paths.
