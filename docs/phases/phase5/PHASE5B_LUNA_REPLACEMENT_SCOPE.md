# Phase 5B Luna replacement scope

Status: Implemented offline on 2026-09-11 after user approval. Luna starts with fresh
personal memory. The user revised the cap decision to model-specific sizing. No provider
request or account-access test was made. This replaces the earlier opt-in-only sequencing
in the [5A proposal](PHASE5A_LUNA_MIGRATION_PROPOSAL.md). It does not reopen the 5A gate.

## Implemented change

Replace the active OpenAI participant with `gpt-5.6-luna` for ordinary user-run tasks.
Keep Haiku, Flash, their settings, and the recently implemented memory budgets unchanged.
Use participant ID `luna` and display name Luna so subsequent records distinguish this
roster from 4o-mini. Preserve the creative persona's substance, changing its self-name.
No exclusive role, new conversation format, or agreement requirement is introduced.

The [official model page](https://developers.openai.com/api/docs/models/gpt-5.6-luna),
checked on 2026-09-11, identifies Luna as a reasoning model supporting Chat Completions.
Standard text prices are $0.20 input and $1.20 output per million tokens, with separate
cache/long-context rules. This verifies documentation, not account access or live behavior.

Retain Chat Completions for the current tools-disabled workload. Use explicit
`reasoning_effort: low` and configurable `max_completion_tokens: 4096` on Luna calls,
including maintenance. Low provides native reasoning with a bounded starting cost.
The [API parameter](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
includes visible output and reasoning in this completion limit. Raising the per-call cap
from the legacy 1,024 gives reasoning more room. The 4,096 value is a provisional operating
allowance, not the model maximum or an assertion of cross-family output equivalence. It does not raise the conversation or
maintenance allocation totals, though existing soft gates can be crossed by one call.
Adequacy remains observational, not guaranteed. Values can be reviewed after user-run tasks.
The installed OpenAI SDK 2.24.0 exposes both parameters. No dependency upgrade is needed.

Reject tools-enabled Luna reasoning configurations before calls in this initial unit.
The [family migration guidance](https://developers.openai.com/api/docs/guides/upgrading-to-gpt-5p6-sol)
identifies a Chat Completions reasoning/function-tool limitation. Responses migration is
separate work if a future task needs reasoning with tools. No automatic fallback to a
non-reasoning mode or another model is included.

## Memory decision

Use the user-approved fresh personal memory for `luna`, leaving `gpt4o_mini.json` untouched. Existing
shared memory remains shared under its current ownership rules, so Luna would not have
a completely fresh context. Haiku and Flash retain their own memory. This is a roster
transition with asymmetric personal history, not a matched comparison of model quality.

The user rejected personal-memory inheritance. No memory files were renamed, reset, or
copied. Future sessions persist Luna's own history under its new identity.

## Components and limited implementation scope

- `village/config.py` and `config.yaml`: explicit Luna reasoning/output settings and
  an active Luna entry. Keep legacy configuration loading available. Record verified
  prices by provider/model, with the existing price fields retained for older setups.
- `village/agent.py`: Luna request parameters, settings evidence, and nullable reported
  reasoning-token details. Aggregate completion usage already includes reasoning and
  must not be charged twice. Keep raw responses and existing parser behavior.
- `village/cost_controller.py` and `main.py`: one shared price-resolution path used by
  both live accounting and manifest snapshots. Current accounting keys by historical
  participant name while manifests choose rates by provider. A Luna entry must resolve
  the same model-specific rate in both places, not inherit Mini's rates silently.
- Focused config, adapter, accounting, and recorded-session tests plus README and pricing
  provenance updates. Add schema changes only if existing settings/finish metadata are
  insufficient. Historical bundles and task fixtures remain unchanged.

This is a small model-specific migration with a needed pricing seam, not the complete
roster-flexibility architecture project. Preserve historical operators' declared roster
and model expectations. They must fail clearly or use explicitly pinned old configuration,
never silently substitute Luna into a historical comparison.

## Acceptance and validation

Offline checks must verify that the configured village constructs Luna, sends explicit
reasoning and the correct completion parameter, records actual settings and usage, prices
calls consistently, and reads/writes only its declared memory. Exercise personal summary,
extraction, and merge calls as well as conversation. Preserve legacy Mini requests and
old evidence readability. Record empty output and length finishes without claiming that
all responses will be useful. No formal approval-cycle success is required.

Run focused tests and the full offline suite. The current checkpoint has three known
historical-log collection assertions affected by the two local book-club sessions. Report
those separately rather than altering the user logs or detector results. Live access and
request compatibility remain unverified until a user-run session or separately approved
provider check. Do not make paid probes, commits, pushes, or external reports in this unit.

## Offline implementation checkpoint

- Configured `luna` / `gpt-5.6-luna`, native low reasoning, and a 4,096-token combined
  completion cap. Haiku and Flash retain their existing caps. Conversation and protected
  maintenance budgets are unchanged.
- No existing personal or shared memory files were modified. The current memory directory
  has no Luna file. Luna's first session therefore starts with no personal history.
- A common provider/model price resolver supplies runtime accounting and manifest prices.
  Nullable reasoning-token details supplement aggregate completion usage without double counting.
- Historical 5A operators reject the new roster. Their offline regression tests explicitly
  load a pre-Luna configuration fixture to retain their original experimental condition.
- Focused runtime/regression checks: 251 passed. Final Luna-specific checks: 17 passed,
  including a real recorded session with only the SDK boundary mocked.
- Full offline suite: 798 passed, 3 failed in 18.62 seconds before the final five additional
  invalid-configuration cases, which passed separately. The three failures remain
  `TestTokenCollapse.test_clean_across_all_logs`,
  `test_all_historical_logs_are_read_only_and_mark_unknown_facts`, and
  `test_legacy_adapter_preserves_detector_inputs_and_results`. They concern the additional
  local book-club logs, not newly changed detector or reader behavior.
- An independent Codex reviewer accepted the migration criteria. Its earlier full-suite
  snapshot reported 796 passed and the same three failures, before two final integration
  checks and five configuration rejection cases were added.
- Live model access and compatibility remain unverified. No provider calls, commits, pushes,
  or external reports were made. Subsequent ordinary tasks remain user-launched through
  `python main.py` and analyzed afterward.
