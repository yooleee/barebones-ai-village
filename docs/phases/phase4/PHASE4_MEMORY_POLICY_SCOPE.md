# Memory-policy contract

Phase 4 separated memory selection and persistence from provider adapters and recording.
Two policies are implemented: structured recent-history memory and no persistence. The
[acceptance record](../../archive/phase4/PHASE4_ACCEPTANCE_AUDIT.md) covers their offline validation. Participant-operated
memory in the accepted new direction is proposed work, not an existing capability.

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
