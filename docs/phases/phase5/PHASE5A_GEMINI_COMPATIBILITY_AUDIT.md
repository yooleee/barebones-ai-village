# Gemini adapter compatibility audit, 2026-09-11

Status: offline audit complete. The user subsequently approved the compatibility patch
described below, and the opt-in request profile is implemented. A subsequent
[live probe](PHASE5A_GEMINI_LIVE_CHECK_REPORT.md) returned six valid controls without empty
responses. Full cooperative migration remains unvalidated. The configured roster,
dependencies, and budgets remain unchanged.
Existing worktree changes and both live attempts remain intact. The audit evidence below
describes the pre-patch checkpoint.

## Verified findings

1. **Final turn needs adaptation.** `GeminiAgent.generate` in
   [agent.py](../../../village/agent.py) collapses consecutive assistant messages and
   converts them to a Gemini model turn. The failing step-3 request has roles
   `user, model`. Google's [3.8 migration checklist](https://ai.google.dev/gemini-api/docs/generate-content/latest-model)
   requires removing model-prefill turns and ending with nonempty user text. Merely
   changing the model name preserves the incompatible request shape.
2. **Native reasoning is implicit.** The adapter sends a 1,024-token output limit
   but no `thinking_config`. The village's `thinking_enabled` flag governs prompted
   rationale formatting, not Google's native reasoning. Gemini 3.8 supports low,
   medium, and high thinking levels, defaults to medium, and does not support minimal.
   A comparison must record native reasoning separately from prompted rationales.
3. **The installed SDK represents the required text settings.** Pinned
   `google-genai==1.65.0` accepts `ThinkingConfig(thinking_level=...)` for all three
   levels and serializes them as LOW, MEDIUM, HIGH. This verifies local schema
   support only. It does not establish server acceptance, model access, or complete
   SDK compatibility with every new feature. No SDK upgrade is justified solely by
   the local text-config check.
4. **Tool compatibility is a separate gap.** The current function response includes
   name and result but omits the originating call ID. Google's
   [GenerateContent migration example](https://ai.google.dev/gemini-api/docs/generate-content/whats-new-gemini-3.5)
   passes matching `id` and `name`. The installed FunctionResponse type has an `id`
   field. The existing follow-up retains the original candidate content, but the
   ordinary shared transcript is text-only. Tool IDs and thought-signature handling
   need their own tests before tool-enabled migration. Tools were disabled in 5A.
5. **Generation evidence needs to follow actual configuration.**
   [main.py](../../../main.py) `_generation_settings` hardcodes the output limit and
   records prompted thinking, but not explicit native thinking settings. Adapter,
   configuration, run-condition evidence, and comparison planning must agree.

The [thinking documentation](https://ai.google.dev/gemini-api/docs/thinking) describes
output limits that include thinking tokens and can cut off visible output. The current
page primarily documents Interactions, while this project uses GenerateContent.
Do not transfer its exact response-status names into this adapter. A 1,024-token cap
deserves an explicit budget review for the new reasoning model. It is not a proven
explanation for the observed STOP responses with zero reported output tokens.

## Recorded evidence and offline checks

Evidence comes from the three bundles under `data/runs/phase5a-live-20260911-retry1/`,
especially step 3, run `c052a36d-8288-4bf6-a904-c4af6b90a3d8`.

Across the replacement attempt, nine Gemini conversation requests ended in assistant
role in recorded provider-input history. Six returned text, and three returned empty
text. The latter are repeated attempts at one context, not three independent failing
contexts. All six shutdown requests ended in user role and returned text. This small,
confounded sample cannot establish the cause of the empty responses.

A temporary inline Python harness ran the real adapter with its SDK client mocked.
It used the recorded failing input messages and system prompt, selected the proposed
3.8 model name locally, and supplied a real SDK response object reconstructed with
STOP, empty model parts, and 2,444 input tokens. No authentication or network occurred.
It verified that request text and system prompt matched the recorded inputs.

```text
PASS: captured STOP/empty response shape raises explicit error offline
Request roles: ['user', 'model']
3.8 final-user preflight: FAIL (model-name-only swap)
Explicit native thinking: None
Output limit: 1024
PASS: malformed provider response remains accounted
```

This reproduces response handling and the request-shape mismatch. It does not reproduce
the remote generation process or prove why Google produced empty text.

Existing focused regression command:

```text
.aivillage-venv/bin/python -m pytest -q tests/test_agent.py -k 'Gemini or Collapse' --tb=short
11 passed, 71 deselected in 0.44s
```

The existing empty-parts test uses MAX_TOKENS and thinking usage. The inline check
additionally covered the observed STOP/empty-parts shape. No full suite was rerun for
this documentation-only audit. No new permanent tests or runtime patches were added.

## Reviewed implementation scope

Keep the explicit GenerateContent adapter and tools disabled for the initial comparison.
Do not migrate APIs or replace both provider models at once.

- Add a versioned, runtime-authored next-turn user message after the transcript in
  the comparison's Gemini request path. Identify the responding participant and ask
  for one action under the existing contract. Preserve transcript bytes and speaker
  attribution. Record the additional message as actual provider input and account
  for it in context limits. This is a prompt condition change, not a model-only swap.
- Expose explicit native thinking and output limits for that condition. Recommend low
  native thinking for the first 3.8 text probe. Review a numeric output allowance with
  the paid plan rather than silently increasing it. Preserve historical 2.5 defaults
  as a named baseline, and declare differing reasoning settings between versions.
- Record effective settings and useful response metadata, including finish reason and
  separate thinking usage where available, without changing historical bundles.
- Add offline request-boundary tests for final-user text, unchanged history, exact
  recorded inputs, native settings, and STOP/empty response accounting. Keep existing
  strict action parsing, candidate-hash approvals, and equal participant permissions.

Likely files: `village/agent.py`, `village/config.py`, `main.py`, focused adapter/config
tests, and the comparison planner and documentation. Any evidence-schema changes must
be scoped additively after inspecting the existing metadata contract.

The larger alternative is to redesign how every participant sees peer messages as
external conversation input rather than assistant history. That may address attribution
and speaker-label repetition more directly, but changes all providers' context and
should be reviewed separately. The smaller final-user adaptation establishes the new
API's turn boundary without claiming to fix the broader control-format problem.

Acceptance: captured comparison requests satisfy the documented final-user requirement,
configured native settings match evidence, historical defaults remain reproducible,
and malformed or empty responses remain rejected with usage recorded. A subsequent
paid comparison requires a new bounded plan. This audit authorizes no provider runs.

The later GPT-5.6 Luna migration also needs its own adapter review. The OpenAI path
currently sends legacy `max_tokens=1024` and no explicit reasoning effort. Luna's
[model page](https://developers.openai.com/api/docs/models/gpt-5.6-luna) alone does not
certify that unchanged request. No OpenAI adapter compatibility claim is made here.

## Implemented opt-in profile

Correction from live-plan preparation: GenerateContent does not support `thinking_level`
on Gemini 2.5. The newer-model setting cannot be used unchanged for a 2.5 control.
The subsequent [paired-run preparation](PHASE5A_PAIRED_LIVE_PLAN.md) adds the mutually
exclusive `gemini_thinking_budget` field for 2.5, with `-1` selecting dynamic thinking.
Both variants retain the same request profile and record their effective native settings.

An isolated comparison configuration can set these fields on its Google participant:

```yaml
gemini_request_profile: cooperative-text-v1
gemini_thinking_level: low
gemini_max_output_tokens: 1024
```

The checked-in configuration does not enable them. `legacy` remains the default and
preserves the old request, output cap, native-thinking omission, and generation evidence.
Custom thinking/output settings require the explicit comparison profile. Accepted native
levels for newer models are low, medium, high. Gemini 2.5 requires an explicit budget
from -1 through 24,576 instead of a level. Output limits must be positive integers at most 65,536.
These validation bounds are not permission to increase a run's budget.

The comparison profile adds a runtime-authored user request identifying the participant
after the attributed transcript. Consecutive user turns are combined by the existing
collapse helper, preserving their text. Empty history also gets a nonempty user request.
The shared history is never mutated. The same prepared history is used for provider
input evidence and context-byte measurement, including lifecycle calls. The profile
does not grant any participant extra actions or change artifact parsing.

Native thinking and output settings are sent through GenerateContentConfig and recorded
in `execution.generation_settings`, which existing pilot planners also use to construct
their conditions. Recorded comparison responses additionally preserve finish reason and
separate thinking-token count. Missing thinking usage stays null rather than becoming
zero. The existing metadata object accommodates these fields without a schema change.
Empty responses remain malformed operations with usage accounted before raising.

Both YAML loading and direct adapter construction reject this profile with tools enabled.
Tool ID and signature support, changing the runtime model, a live comparison launcher,
and any paid run remain separate work. No new dependency or framework was introduced.

Patch verification on 2026-09-11:

- The first request-boundary test failed before implementation because the comparison
  configuration fields did not exist, then passed with the new profile.
- Full offline suite: `.aivillage-venv/bin/python -m pytest -q --tb=short`,
  **731 passed in 13.13s**.
- Independent checker ran `.aivillage-venv/bin/python -m pytest -q tests/test_config.py
  tests/test_agent.py tests/test_cooperative_protocol.py --tb=short`,
  **150 passed in 1.54s**, and accepted the patch against the offline criteria.
- Compilation passed for the changed Python files. All 58 local links in the README,
  documentation index, and this audit resolved. `git diff --check` passed.
- Provider responses were mocked. Live compatibility and any reduction in empty-text
  frequency remain unverified. No provider runs, commits, pushes, or external reports
  occurred during this implementation unit.
