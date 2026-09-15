# Phase 5B Haiku native reasoning

Implemented on 2026-09-11 after user approval to enable native reasoning for every
active participant. Haiku previously used `max_tokens=1024` with native thinking omitted.
The global `thinking_enabled` option requested a written rationale only.

## Behavior

Haiku now sends `thinking={type: enabled, budget_tokens: 1024}` and `max_tokens=4096`
for conversation, personal summaries, decision extraction, shared merge, and tool follow-up
requests. The completion ceiling includes thinking and answer tokens. These settings are
recorded in each new manifest. Aggregate provider output usage is charged once.
Native thinking blocks are excluded from answer parsing. Existing prompted rationales
remain separate and should not be interpreted as faithful hidden reasoning.

`anthropic_thinking_budget` and `anthropic_max_output_tokens` are explicit configuration
fields. Invalid budgets fail validation before clients are constructed. Absent settings
preserve the legacy 1,024-token request without native thinking. Explicit settings in this
unit are scoped to Haiku 4.5. Existing personal memory, other participants, and session
conversation/maintenance allowances are unchanged.

Anthropic extended thinking rejects assistant prefill. When a native-thinking request
would end in another participant's assistant message, the adapter appends a short user
turn addressing Haiku. The shared transcript is not mutated. For initial model calls, measurement, recording, and
sending use the same history preparation. Tool follow-ups preserve the provider's complete
assistant content, including thinking blocks and signatures, when returning tool results.
Their recorded history still uses the pre-existing normalized tool representation, so it
does not preserve every provider content block. The independent reviewer identified this
limitation. Ordinary sessions currently have tools disabled. Full tool-context recording
was not added by this reasoning patch.

The [Anthropic budget guidance](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
requires at least 1,024 thinking tokens and a larger completion cap. The
[thinking guide](https://platform.claude.com/docs/en/about-claude/models/extended-thinking-models)
explains the assistant-prefill restriction. Checked on 2026-09-11.

This is a low-budget starting configuration, not an equivalence claim across providers.
Luna remains on low reasoning and Flash 3.6 remains on low thinking. Their provider
settings do not promise identical reasoning effort or token use.

## Verification

Focused offline checks cover all four lifecycle purposes, native-thinking response blocks,
invalid budget rejection, participant addressing, and a real session bundle using a mocked
provider. The bundle inspector validates the recorded result and cost accounting.
Live native-thinking compatibility remains unverified. No provider calls, commits, pushes,
or external reports were performed.

Final full offline suite: **818 passed, 3 failed in 18.88 seconds**. The failures are the
same historical-log assertions affected by the additional book-club sessions:
`TestTokenCollapse.test_clean_across_all_logs`,
`test_all_historical_logs_are_read_only_and_mark_unknown_facts`, and
`test_legacy_adapter_preserves_detector_inputs_and_results`.

All 10 new native-thinking checks passed. The focused runtime checks reported 161 passes.
An independent reviewer ran 103 focused checks and additional mocked native tool-followup
and legacy-request checks. It verified the thinking parameters, initial history transform,
and aggregate accounting, but rejected a broader history-equality claim for tool followups
because of the existing normalization described above. Local links and `git diff --check`
passed. Historical fixed-setting planning tests now use their pre-change configuration
fixture rather than silently adopting the new reasoning condition.
