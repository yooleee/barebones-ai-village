# Model pricing provenance

The values in `config.yaml` estimate standard, synchronous, first-party API calls in USD per one
million tokens. Pricing is an experimental input, not a permanent constant.

## Current verification

**Verified:** Legacy entries on 2026-09-03. Luna and Gemini 3.6 Flash on 2026-09-11.

| Configured model | Input | Output | Official source |
|---|---:|---:|---|
| `claude-haiku-4-5-20251001` | $1.00 | $5.00 | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| `gpt-5.6-luna` | $0.20 | $1.20 | [OpenAI Luna model page](https://developers.openai.com/api/docs/models/gpt-5.6-luna) |
| `gpt-4o-mini` (legacy) | $0.15 | $0.60 | [OpenAI model page](https://developers.openai.com/api/docs/models/gpt-4o-mini) |
| `gemini-3.6-flash` (through 2026-12-31) | $0.75 | $3.75 | [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.6-flash) |
| `gemini-2.5-flash` (legacy) | $0.30 | $2.50 | [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) |

Luna uses the explicit `openai/gpt-5.6-luna` entry in `pricing.model_rates`.
Both the cost controller and manifest resolve this entry through the same function.
Legacy price fields remain available for historical configurations. Luna completion usage
already includes reasoning tokens, which are recorded separately when reported and are
not added again. The manifest's legacy verification date remains 2026-09-03 because the
other rates have not been rechecked. This page records the later Luna verification.

Gemini 3.6 Flash uses `google/gemini-3.6-flash` in `pricing.model_rates`, with
promotional standard rates through December 31, 2026. Google currently lists $1.50 input
and $7.50 output per million tokens starting January 1, 2027. Recheck and update the
configured rates before running sessions in 2027. This patch does not implement automatic
price scheduling. Historical manifests retain the prices used when they were created.

Gemini's output rate includes native thinking tokens. The adapter counts both
`candidates_token_count` and `thoughts_token_count` as output. It counts
`tool_use_prompt_token_count` as input.

## Refresh procedure

Check pricing before every billed experiment batch or published cost comparison. During active
experimentation, also check at least every 30 days.

1. Open each official source above and locate the exact configured model ID or model family.
2. Read the standard synchronous API rates. Do not substitute batch, priority, regional, cached,
   audio, or long-context rates.
3. Compare those rates with the `pricing` section in `config.yaml`.
4. If a rate changes, update `config.yaml`, update the verification date and table here, and run
   `python -m pytest tests/test_config.py tests/test_cost_controller.py -q`.
5. Record a short note in the active phase checkpoint if changed pricing affects comparable runs.

An automated checker may be added if providers expose stable machine-readable pricing. It should
report drift for human review and must not silently rewrite experimental configuration. A generic
pricing aggregator can be used as an alert, but official provider documentation remains the
authority.

## Estimate limitations

- OpenAI may automatically discount cached input tokens. The current adapter records all prompt
  tokens at the standard input rate, so repeated OpenAI prompts can be overestimated.
- Explicit Anthropic and Gemini context caching is not enabled by this project.
- Search and URL-reading service charges, taxes, account discounts, and provider rounding are not
  included.
- Failed requests without returned usage metadata cannot be estimated reliably and are not added.

These limits make the session report an estimate rather than an invoice. They should be resolved
or measured separately before cost is used as a primary experimental outcome.
