# Phase 4 acceptance record

The September 10, 2026 offline gate passed all twelve applicable memory-policy criteria.
This establishes the tested interface and evidence behavior, not a memory-performance gain.
See the [memory contract](../../phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md) for current semantics.

## What was checked

Matched synthetic two-model runs used structured and no-persistence policies while retaining
exact task instructions, prior artifacts, budgets and candidate approvals. Tests checked
private ownership, shared retrieval, identical measured/recorded/sent contributions across
all adapters, budget rejection before writes, stale-source rejection and distinct failure
states. Ordinary interactive use remained available.

Recorded and unrecorded structured runs produced equal retrieval, writes, accounting and
stored bytes in a separate public-API comparison. No-persistence parity was covered by
its tests. Safe reset rejected protected, populated and unsuitable roots without deleting
anything. Ownership of an eligible empty root came from the operator request, not a registry.

Historical bundle inspection found **49 certified bundles valid** and four additional
diagnostics comprising three valid and one already invalid bundle. The latter retained
`open_model_operation` for `dd56cbd9-5136-441f-bfe9-2bb0558d84ea`. All 53 inspected bundles
were byte-unchanged. The known invalid diagnostic was not repaired or excluded to improve
acceptance results.

The full suite passed **682 tests**, the focused selection **424**, and the independent
Codex checker **261**. Provider-free planning and CLI checks also passed. These results
belong to the September 10 worktree based on `6383111`, before its Phase 4 changes were
committed. They are historical acceptance evidence, not fresh verification.

## Live compatibility and limits

A later historical-workload replication used the structured policy. The first attempt
stopped after seven completed sessions and an interrupted eighth. A second encountered
connection timeouts. After a harness stop-check repair, the final 15-session retry completed
and was user-accepted. It retained one unexplained isolated Gemini empty-text response.
Earlier failures remain evidence. The accepted repeat did not test no-persistence live
or compare memory effectiveness.

The runtime is sequential. Exact memory delivery does not prove faithful interpretation.
The synthetic formal revision does not establish reliable live discussion and approval.
Reference-byte accounting is not a representation-neutral memory metric. Future experiments
need their own declared conditions and approvals.

Full criterion links, hashes, commands, replication attempts and cleanup chronology are
recoverable from private checkpoint `5e17f5a` under their original Phase 4 paths. Raw evidence and
normal memory are retained separately from this shortened narrative.
