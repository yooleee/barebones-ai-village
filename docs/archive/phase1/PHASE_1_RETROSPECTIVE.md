# Early runtime and replication findings

This record summarizes the February 28–March 2, 2026 prototype and subsequent poem
replications through Phase 2 on September 4. These are historical observations, not
claims about the current runtime or controlled estimates of memory benefit.

## What the early work established

The prototype connected three providers through a common generation interface and a
sequential shared conversation. Provider-specific request rules stayed in adapters.
Participants produced poems and design proposals, sometimes taking different conversational
roles. These observations did not establish stable emergent roles or group superiority.

Early failures involved incompatible provider requests, empty Gemini text, misleading
speaker attribution and shutdown calls failing after silencing. Repairs improved runtime
reliability. The initial report's stronger claims about reliable cost control and genuine
collaboration should be read in this limited prototype context.

Memory summaries carried decisions forward, but sometimes carried forward only a belief
that work was complete. Without exact artifacts and explicit task semantics, a participant
could not reliably distinguish a new request from reuse or revision. Longer conversations
also frequently repeated agreement after producing a plausible answer.

## Poem replications and the Phase 2 restart

Independent poem runs began with separate empty memory. Cumulative sequences repeated
“Write a poem about ravens” three times, with separate memory roots between sequences and
retained memory within each sequence. The original cumulative batch reached consensus in
all nine sessions, but only the three empty-memory sessions produced poems. The six later
sessions mainly reaffirmed prior completion. Shorter runs therefore did not show improved
creative performance.

The September 4 Phase 2 restart repeated three smoke runs, three independent poems and
three three-session cumulative sequences with Haiku 4.5, GPT-4o-mini and Gemini 2.5 Flash.
All 15 bundles passed integrity inspection. Thirteen sessions reached consensus and two
exhausted their round allowance. Mean cumulative-sequence rounds were 5.33, 5.00 and 6.00
at zero, one and two prior sessions. This did not reproduce the earlier declining-round
pattern. Stochastic responses, code changes and provider defaults prevent attributing the
difference to instrumentation.

Four of six memory-assisted sessions supplied no poem. Other outputs reconstructed prior
poems from summaries rather than retrieving exact text. Although manifests said
`produce_new`, that semantic had not reached the model prompts. Phase 3 subsequently
introduced authoritative task delivery and artifact records to address this distinction.

## Reliability and evidence limits

The first Phase 2 attempt stopped when Gemini's text accessor raised on missing response
parts during shutdown, leaving an open provider operation. The repair finalized malformed
responses and retained explicit fallback memory. The clean restart reconciled all 309
provider operations, preserved normal memory and passed the then-current 250-test suite.
Those are dated verification results, not a fresh check.

Completion syntax also mattered. A standalone final-line marker protected attribution,
but visible agreement did not always produce a valid same-round vote. Conversation and
shutdown competed for budgets, sometimes leaving fallback personal memory and missing
shared updates. Normalized response fields still contained malformed text and were not
ready-made training data. Valid evidence did not establish task success.

Original logs remain under `logs/phase_1/` and `logs/phase_2a/`. Replication evidence includes
`logs/validation/phase2_end_of_phase1_replication_20260904_restart` and its corresponding
`data/runs/validation/` directory. The interrupted attempt is under
`data/runs/validation_failures/phase2_end_of_phase1_replication_20260904_pre_repair`.
Some evidence is local and ignored, so availability must be checked before claiming
reproducibility. Full testing logs, prompts, run tables and repair histories remain in
private checkpoint `5e17f5a` under the original Phase 1 and Phase 2 documentation paths.

Historical data paths above now resolve beneath local `archive/2026-09-25/` at the
repository root, except regression log collections retained in place.
