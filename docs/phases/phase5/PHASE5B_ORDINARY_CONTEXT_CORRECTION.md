# Phase 5B ordinary task-context correction

Implemented on 2026-09-14 following the user's approval. This is an instruction-boundary
correction, not an attempt to require a particular collaboration outcome.

## Evidence and cause

The four September 11 evening runs were ordinary sessions, but their recorded system
prompts included an authoritative instruction to produce a new primary artifact, followed
by submission-envelope and JSON serialization guidance. These instructions reached the
models even when no primary artifact role or media type was declared. The renderer's
conditional wording did not prevent models from adopting the format.

The console displays the model's message directly. It did not introduce the JSON.
The prompt provides a plausible explanation for the observed envelopes, but these runs
cannot isolate the influence of the prompt from model choice or inherited memory.

Affected evidence remains unchanged:

- `49c34291-746f-4379-a3c6-d1e09f90178b`: first raven poem, one round.
- `550977be-6132-498f-ad65-ecc47d667033`: explicit draft-and-discuss poem, four rounds.
- `bb01cb5b-685c-4edc-87fe-a386866118bb`: initial book-club plan, four rounds.
- `e8c0f6f0-0c9b-41b7-bef6-396cf4ec5b7a`: book-club adaptation, four rounds.

The first run started without personal or shared memory. The remaining runs loaded
previous sessions' memory. All four recorded completed maintenance stages and passed
bundle inspection. These facts do not establish the quality or causal benefit of memory.

## Implementation

`TaskContract.context_format` is an additive optional manifest field. New ordinary
sessions explicitly use `conversation-v1`. Missing or null values preserve the historical
renderer. This distinction is necessary because saved manifests validate the hash of the
rendered context. Changing historical rendering would invalidate existing evidence.

`main.py` selects the new format when no formal run plan is supplied.
`experiment/schema.py` renders the current request and its relationship to prior work
without artifact-production, submission-envelope, or JSON-output instructions. Declared
prior content still requires exact references and matching hashes. Current-request
precedence over conflicting memory remains explicit.

A conversation format cannot be combined with declared artifact roles, serialization,
structured task inputs, or bound artifact contracts. Formal task plans continue to use
the original renderer, capture rules, and candidate approvals. A historical artifact-test
fixture now selects that formal format explicitly when adding its artifact contract.

The console renderer, raw-response recording, completion rule, personas, and memory
policies are unchanged. No forced minimum number of rounds or agreement behavior was
introduced. Existing memories are preserved and may still contain earlier artifact cues.
Removing our instruction does not guarantee that models never choose JSON themselves.

## Acceptance checks

- New ordinary startup context and the SDK-bound system prompt contain no artifact
  production or submission-envelope instructions.
- All five ordinary task semantics retain their meaning and declared-reference checks.
- Old manifests without the new field retain their original context rendering.
- Changing a recorded context format without updating its hash is rejected.
- Explicit artifact tasks retain their existing submission instructions and runtime tests.
- A real session with the provider mocked preserves exact model-chosen JSON in raw output.
- Historical bundles remain valid without rewriting their manifests, logs, or events.

No live provider calls, memory resets, commits, pushes, or external reports are included.

## Verification result

Focused checks: **136 passed in 2.04 seconds**. Full offline suite: **829 passed,
3 failed in 18.59 seconds**. The remaining failures are the historical-log assertions
`TestTokenCollapse.test_clean_across_all_logs`,
`test_all_historical_logs_are_read_only_and_mark_unknown_facts`, and
`test_legacy_adapter_preserves_detector_inputs_and_results`. The log-count assumption
now sees 34 files rather than its expected 27. Logs and detector outputs were not altered.

An independent reviewer accepted the scoped criteria after running 76 focused checks
and confirming all four supplied historical bundles remain valid with zero inspection
issues. Local links and `git diff --check` passed. Provider behavior after this prompt
change remains untested until a subsequent user-run session.
