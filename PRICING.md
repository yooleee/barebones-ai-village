# Model pricing provenance

The values in `config.yaml` estimate standard, synchronous, first-party API calls in USD per one
million tokens. Pricing is an experimental input, not a permanent constant.

## Current verification

**Verified:** 2026-09-03

| Configured model | Input | Output | Official source |
|---|---:|---:|---|
| `claude-haiku-4-5-20251001` | $1.00 | $5.00 | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| `gpt-4o-mini` | $0.15 | $0.60 | [OpenAI model page](https://developers.openai.com/api/docs/models/gpt-4o-mini) |
| `gemini-2.5-flash` | $0.30 | $2.50 | [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) |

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
