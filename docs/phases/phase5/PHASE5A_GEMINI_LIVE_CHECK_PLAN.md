# Gemini live compatibility check, 2026-09-11

Status: explicitly approved and executed once. See the [six-request result](PHASE5A_GEMINI_LIVE_CHECK_REPORT.md).
This document preserves the reviewed bounds. The attempt is consumed.
This is a standalone diagnostic request replay, not a formal session, artifact submission,
or completion of the Phase 5A cooperative gate.

## Scope requiring approval

- One single-use execution, at most **six requests** to **gemini-3.8-flash**.
- Three fixed historical contexts, repeated twice in step order. Responses do not feed
  subsequent requests and no new memory is generated.
- `cooperative-text-v1`, native thinking `low`, output limit **1,024 tokens**, including
  thinking. Context limit **32,000 canonical bytes** per request.
- Aggregate estimated-cost ceiling **$0.20**. At the verified introductory rates,
  input costs $0.75 and output $3.75 per million tokens through December 2026.
  See [Google pricing and migration guidance](https://ai.google.dev/gemini-api/docs/generate-content/latest-model).
- Thirty-second SDK request timeout, one HTTP attempt including the initial request,
  no application retries, no automatic reruns or budget extensions.
- No Haiku or OpenAI calls, tools, graders, memory writes, or artifact mutations.
  The configured village roster and normal memory remain unchanged.

The cost gate checks reported usage before the next request. It is not an invoice-level
guarantee. A request can cross the threshold. Missing or unreconciled usage stops the
probe and is explicitly marked unresolved. A raw response is saved before interpretation.
An empty response with reconciled usage is a measured outcome and does not add calls.

## Contexts and interpretation

Use the first Gemini conversation request from each replacement-attempt session:

| Source run | Start event | Historical response |
|---|---:|---|
| `4d24571f-54ec-49c1-96e6-d5a61db28a99` | 27 | Nonempty, invalid action syntax |
| `4e8a808b-5340-4afd-bca3-9938b9da4414` | 28 | Nonempty, invalid action syntax |
| `c052a36d-8288-4bf6-a904-c4af6b90a3d8` | 28 | Empty, STOP |

The two nonempty controls are not examples of correct cooperative actions. The probe
preserves each saved system prompt and transcript and uses the implemented adapter's
request-preparation method to add its final user request. Exact request bodies, source
event IDs, event-file hashes, and current source hash are frozen in the plan.
Only fictional task context and already-selected historical memory text are sent.
No current memory is loaded, and no grader oracle is introduced.

The operator sends those frozen GenerateContent requests directly through the SDK.
Offline tests already cover the adapter's request construction and response handling.
This live probe covers server acceptance and response behavior for the frozen requests,
not the full village loop. Raw SDK candidate/usage metadata is retained locally, excluding
the SDK HTTP response container. Each response also gets an empty-text flag and action
syntax classification. Syntax acceptance does not imply valid candidate state, correct
artifact content, approval quorum, or useful review.

Report empty-response count, finish reasons, syntax failures, usage, and errors per
context. Two repetitions per context are a smoke check, not an estimate of long-run
reliability. Comparing this with historical 2.5 changes model, request shape, and native
thinking configuration, so an improvement cannot be attributed to the model alone.

## Correction to the proposed comparison

The previous suggestion to send the same native thinking-level setting to Gemini 2.5
and 3.8 was incorrect for GenerateContent. Google's
[GenerateContent thinking guide](https://ai.google.dev/gemini-api/docs/generate-content/thinking)
explicitly states that 2.5 uses `thinkingBudget` and does not support `thinkingLevel`.
The earlier audit consulted an Interactions-oriented page for that aspect. Local SDK
schema acceptance did not establish model-specific server support.

This check therefore targets 3.8 only. A controlled 2.5 comparison needs separately
declared, model-appropriate reasoning settings and is not included in this approval.

## Execution controls and outputs

The [operator](../../../scripts/run_gemini_compatibility.py) provides provider-free
`plan` and `check` commands. `execute --confirm-plan-sha256 <approved hash>` requires
the exact frozen hash. It reconstructs the contract and inspects historical bundles
before accessing credentials. Credential-free DNS resolution runs before the exclusive
claim, avoiding consumption of a paid attempt when DNS is unavailable.

Execute with sandbox escalation for provider network access. Credentials are loaded
locally for SDK authentication only. Every request intent is flushed to the local log
before its call. Stop on exception, unknown usage, source drift, user interruption,
cost limit, or the six-request bound. Ctrl-C stops the probe without memory shutdown
calls. An interrupted in-flight request can leave unresolved usage. A claimed attempt
cannot run again, even after an error.

Output root: `data/runs/phase5a-gemini-compat-20260911/`.
It contains `plan.json`, then after execution `claim.json`, `calls.jsonl`, and
`result.json`. The result records the final source digest for comparison with the plan.
All outputs are local. No commit, push, external report, or further paid batch is approved.

Offline checks exercise the actual planning and launch boundary against inspected,
synthetic recorded contexts with SDK responses mocked. They cover wrong-hash rejection,
six recorded empty responses without extra retries, repeat-execution rejection,
missing-usage preservation, and DNS failure before consuming the plan.

Verification on 2026-09-11: the full offline suite passed **735 tests in 14.41s**
(`.aivillage-venv/bin/python -m pytest -q --tb=short`). The independent checker accepted
preparation and reran `tests/test_gemini_compatibility_probe.py`, with **4 passed in
1.74s**. Python compilation and `git diff --check` passed. All provider behavior remains
unverified for this proposed attempt. The frozen plan hash is presented separately
after this documentation checkpoint so it includes the final source state.
