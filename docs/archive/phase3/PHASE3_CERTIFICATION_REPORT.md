# Phase 3 acceptance record

On September 8, 2026, the task/evaluation gate passed its fifteen criteria. This was
acceptance of the implemented protocol, not evidence of superior memory or collaboration.
The [contract](../../phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md) describes its continuing guarantees.

## Evidence and important qualifications

A five-step Haiku development sequence exercised production, continuation, revision,
exact reuse and verification. All 26 deterministic criteria passed across five artifacts.
An unblinded human review by assessor `lace` scored evidence specificity 2/3 and audit
clarity 3/3, passing the threshold. All five runtimes nevertheless ended with
`protocol_repair_exhausted`, and none emitted candidate approval. Correct artifacts and
failed protocol completion coexisted.

Evidence is under `data/runs/phase3-pilots/20260907T011343Z-fa8d829a/`.
`human-review-result.json` supplies the finalized outcome. The original execution result
remains `awaiting_human_review` to preserve chronology. The recorded human review latency
of zero is not a measurement of review time.

Earlier diagnostics exposed task inputs recorded but not delivered, response-envelope
failures, a selected-memory gate and connection failures. Repairs retained strict capture
and attribution. A suspected provider-policy cause was never established. Recorded errors
were connection failures, not confirmed refusals.

The full suite passed **491 tests**, with **305 focused tests** and **106 independently
run reviewer tests**. All 29 inspected Phase 2/3 bundles were valid. The separate Codex
review checked the gate, fixtures and finalized hashes. These are historical results,
not checks rerun during documentation cleanup.

## Reproducibility and scope

The fixture freeze is `phase3-initial-fixtures-2026-09-08-v1`, anchored in `33411f2`.
It covers one development, one calibration and two held-out scenarios. Calibration and
held-out checks used synthetic artifacts. No live held-out evaluation, policy comparison
or statistical claim was established.

The live pilot ran from a dirty `3962724` worktree. Its enclosing plan has a source
fingerprint, but individual manifests lack a source-state hash. Checking out that commit
alone cannot reconstruct the run. A fingerprint detects drift without preserving missing
source. Local artifact availability must be checked before claiming reproducibility.

A post-phase historical-workload repeat initially stopped after an accounting discrepancy.
The harness was repaired, and a separately approved repeat completed and was accepted.
Empty Gemini text remained an observed limitation with unknown cause. This was runtime
compatibility evidence, not a new memory comparison.

Full criterion tables, run IDs, hashes, failed attempts, replication accounting and original
review details remain in private checkpoint `5e17f5a` under the Phase 3 documentation paths.

Historical data paths above now resolve beneath local `archive/2026-09-25/` at the
repository root, except regression log collections retained in place.
