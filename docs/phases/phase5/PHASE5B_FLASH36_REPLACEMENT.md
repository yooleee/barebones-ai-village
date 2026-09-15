# Phase 5B Gemini 3.6 Flash replacement

Implemented locally on 2026-09-11 following user approval. Live compatibility remains
unverified. User-run ordinary tasks and analysis afterward remain the Phase 5B workflow.

## Configuration and memory

The active Google model is `gemini-3.6-flash`, with participant ID `gemini_36_flash`
and display name Flash. Its persona is unchanged. The new identity starts without personal
history, with existing shared memory still accessible under the current policy. No existing
memory files were renamed, copied, or deleted. Future runs accumulate Flash 3.6's own history.
Haiku, Luna, conversation allowances, and protected maintenance allowances are unchanged.

Native thinking starts at low, with a provisional 4,096-token combined generation cap.
This is an operating choice to review from observed token use and truncation, not a model
maximum or a requirement to match other families. Google's [model page](https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash)
identifies the stable model and a 65,536 output limit. Its [thinking guide](https://ai.google.dev/gemini-api/docs/thinking)
lists low among the supported levels. Both were checked on 2026-09-11.

## Request and accounting behavior

`village/config.py` accepts `text-v1`, using the existing Gemini adapter's explicit
native-thinking settings and output limit. `village/agent.py` appends a user turn naming
the responding participant and explaining transcript labels. It imposes no formal action
choice. The historical `cooperative-text-v1` profile retains its exact formal instruction.
The new profile is tools-disabled, consistent with the current ordinary configuration.
Conversation and maintenance calls use the same configured request settings.

The explicit `google/gemini-3.6-flash` price entry supplies both runtime cost accounting
and manifest snapshots. Missing model-specific prices fail configuration validation.
The adapter already counts visible output plus reported thinking tokens once.

Google's [standard pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.6-flash),
verified on 2026-09-11, is $0.75 input and $3.75 output per million tokens through
December 31, 2026. Google lists $1.50 and $7.50 starting January 1, 2027. Update the
configuration after rechecking prices before 2027 runs. No automatic price scheduler
was added. Legacy 2.5 rates and historical evidence remain intact.

## Acceptance checks

Offline checks cover the actual SDK request shape, low thinking and output cap,
absence of formal-action instructions, unchanged transcript input, reported thinking
usage, fresh personal-memory ownership, shared runtime/manifest price resolution,
and a valid recorded session with only the provider client mocked.

Historical formal tests retain their pre-Luna/2.5 configuration fixture. Current-roster
assertions now identify Flash 3.6 explicitly. No provider requests, commits, pushes,
or external reports are authorized by this implementation approval.

## Verification result

The final full offline suite reported **808 passed, 3 failed in 18.23 seconds**.
The failures are the same historical-log collection assertions noted in the Luna
checkpoint: `TestTokenCollapse.test_clean_across_all_logs`,
`test_all_historical_logs_are_read_only_and_mark_unknown_facts`, and
`test_legacy_adapter_preserves_detector_inputs_and_results`. They reflect the additional
local book-club sessions. Logs and detector results were not changed.

All five Flash-specific cases passed, including request checks for conversation,
personal summary, decision extraction, and consensus merge. The ordinary recorded-session
bundle passed inspection. Local documentation links and `git diff --check` passed.
The historical probe's provider-free preparation now rejects the changed participant
identity with a clear error. No live compatibility claim follows from these mocked checks.
