# Gemini live compatibility result, 2026-09-11

Status: the approved six-request probe completed. **No empty responses or malformed
action controls occurred.** This validates the tested Gemini 3.8 request configuration
on these saved contexts. It does not close the Phase 5A cooperative-session gate.

## Execution and provenance

The user explicitly approved the [bounded plan](PHASE5A_GEMINI_LIVE_CHECK_PLAN.md).
Frozen plan SHA-256:
`1900db1eddb5192e06bd63101ed7849e3daa80d4c2dadff9b20684500938028e`.

All evidence is preserved under `data/runs/phase5a-gemini-compat-20260911/`:
`plan.json`, `claim.json`, `calls.jsonl`, and `result.json`. There are six request
intents, six raw response records, and six interpreted results. The returned model
version is `gemini-3.8-flash` for every response. No retry or additional request occurred.

Requests used the opt-in `cooperative-text-v1` final-user profile, low native thinking,
and a 1,024-token output cap. The first conversation context from each historical
session was replayed twice, independently. No generated response entered another
request. No memory, task artifact, configured model roster, or source code was modified.

## Observed results

| Saved context | Historical Gemini 2.5 symptom | 3.8 repetition 1 | 3.8 repetition 2 |
|---|---|---|---|
| Step 1, start event 27 | Nonempty but invalid control | Exact approval, STOP | Exact approval, STOP |
| Step 2, start event 28 | Nonempty but invalid control | Exact approval, STOP | Exact approval, STOP |
| Step 3, start event 28 | Empty response, STOP | Exact approval, STOP | Exact approval, STOP |

Each response exactly matched an APPROVE control in its saved system prompt, including
candidate ID and SHA-256. This goes beyond a syntax-only match, but these approvals
were diagnostic outputs. They were not applied to historical sessions or candidates.
There was no review or revision in this probe, and no claim about review quality follows.

Total reported usage was **13,752 input tokens** and **2,521 output tokens including
reported thinking**. Estimated cost was **$0.01976775**, below the approved $0.20 ceiling.
The separately reported visible-output count totals 612 tokens, and reported thinking
counts total 1,909. Two responses omitted the thinking-token field. Those raw omissions
remain preserved, and the reported total-token values reconcile with the accounting.
There were no request errors, missing total usage, or unresolved in-flight calls.

All finish reasons were STOP. No MAX_TOKENS response was observed with the tested
output allowance. This does not show that 1,024 tokens will suffice on harder tasks.

## Verification and limits

Read-only checks verified the frozen plan hash, returned model IDs, candidate-control
matches, and cost reconciliation from raw responses. The persisted final source digest
matches the plan's source digest:
`3184eef8d5dea5c12505f86f53117065e10758ed65c2294dc81908772728e44b`.
Documentation was updated only after execution completed.

The independent checker accepted the diagnostic evidence. It verified all 18 ordered
records, request hashes, original source-event hashes, request transformations, exact
approval controls, raw usage, costs, and the persisted source-digest match. No
discrepancies were found. Local documentation links and `git diff --check` passed.
No runtime code changed during execution or reporting, so no new code-test run was needed.

The original 2.5 failure is not explained by this result. Model version, final-turn
format, and native reasoning settings changed together. Six successes across three
contexts are encouraging compatibility evidence, not an estimate of long-run reliability
or proof that empty responses have been eliminated. No contemporaneous 2.5 control was run.

The next useful validation is a separately approved bounded cooperative session with
the tested 3.8 profile, preserving the other participants and declaring the roster change.
It must still demonstrate the full discussion, review, replacement, and approval path.
The ordinary roster remains unchanged until that scope is reviewed. Tool-enabled work
and sandbox design remain separate requirements. No further provider run is authorized
by this completed probe, and no commits, pushes, or external reports occurred.
