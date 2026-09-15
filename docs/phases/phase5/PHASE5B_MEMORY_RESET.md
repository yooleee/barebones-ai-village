# Phase 5B common memory reset and startup diagnostics

On 2026-09-11, the user requested deletion of all active personal and shared memories
following the Luna replacement, Flash 3.6 replacement, and Haiku native-thinking change.
This supersedes the earlier plan to retain Haiku and shared memory across the transition.

## Reset

Removed `data/memory/haiku.json`, `gpt4o_mini.json`, `gemini_flash.json`, and `shared.json`.
No Luna or Flash 3.6 personal files existed. The active memory directory is empty.
A direct structured-memory startup load verified missing personal state for `haiku`,
`luna`, and `gemini_36_flash`, and missing shared state. No provider client was constructed.
Historical session logs and experiment bundles were preserved. The unused temporary
Haiku recovery candidate was deleted. No recovered memory was installed.

This supplies an empty persisted-memory baseline, not identical model knowledge or personas.
The current roster and native-reasoning settings still differ from the earlier book-club
sessions. Future comparisons must identify those changes explicitly.

## Diagnosed failure and fix

The reported startup failure was caused by an unterminated JSON summary string at line 14
of the old Haiku memory. The prompt was unrelated. Other active memory files parsed.
The damaged file had SHA-256
`f1405126634260b805cf35959e0654660e7971e5a2f3d84b89cb43b0bed0b4d5`.
The cause of the modification was not established. A complete earlier summary existed in
recorded session context, but restoration became unnecessary after the requested reset.

`village/memory.py` now raises a distinct source error for JSON parse and file-read failures.
JSON errors report the source path and line/column, without quoting source content.
`main.py` preserves those safe diagnostics in the console-facing startup exception and
terminal run event. Unexpected errors retain the generic message. Existing validation
rules and controlled-run migration restrictions remain unchanged.

Regression checks verify that malformed JSON identifies its location, stored sentinel
text is not exposed in errors or events, the source file is unchanged, and providers are
not constructed. A separate check verifies unknown exception text remains hidden.

## Verification result

Focused startup and memory checks: **170 passed in 1.21 seconds**.
Full offline suite: **820 passed, 3 failed in 18.26 seconds**. The same historical-log
assertions remain: `TestTokenCollapse.test_clean_across_all_logs`,
`test_all_historical_logs_are_read_only_and_mark_unknown_facts`, and
`test_legacy_adapter_preserves_detector_inputs_and_results`. These concern the additional
book-club logs, which were preserved.

Local documentation links and `git diff --check` passed. The active memory directory was
confirmed empty after verification. No live provider calls, commits, pushes, or external
reports were made.
