# Phase 4 post-phase replication diagnostic

Initial attempt: 2026-09-10. Latest status: the final 15-session retry is complete and user-accepted.
The earlier stopped attempts below remain diagnostic evidence. The Unit 4E offline acceptance
result remains separate. Repository stabilization and Phase 4 closure are pending.

## Approved workload and evidence

The approved historical workload comprises three smoke sessions, three independent raven-poem
sessions and three cumulative sequences of three poem sessions. Haiku, Mini and Flash cooperate
under the structured-memory policy. The retained legacy startup loader feeds the current policy-backed
runtime. This does not test no-persistence live or compare memory-policy performance.

The plan retains ten rounds, 20,000 tokens per agent as a soft pre-call gate, thinking enabled,
tools and user input disabled, and a three-session memory window. The $1.25 estimated-cost threshold
is checked between sessions. It is not a hard billing ceiling. Ordinary interactive use is unchanged.

Local, gitignored evidence:

- Plan: `data/runs/phase4-end-phase-plans/20260910T211617Z-a0981751/replication-plan.json`
- Approved SHA-256: `f2b34b199d36ff265940a59d80a7713cdb5f71511c83b1b98f073bc8f8b10a32`
- Result: `replication-result.json` beside the plan
- Study: `logs/validation/phase4_end_of_phase_replication_20260910T211617Z-a0981751/study_manifest.json`
- Bundles: `data/runs/validation/phase4_end_of_phase_replication_20260910T211617Z-a0981751/`

Execution verified the approved source fingerprint before credentials and checked it around sessions.
Source and normal memory remained unchanged during the attempt. The run used a dirty checkout at
HEAD `6383111`, not an independently checkoutable Phase 4 commit.

## Observations and stop failure

Seven sessions completed with valid bundles and consensus termination. The eighth was manually
interrupted after discovering a missed stop condition. Sessions 9 through 15 did not start.

In cumulative sequence A, session 1, Gemini conversation operations 7, 8 and 9 returned empty text
consecutively. Their terminal evidence is at event indices 120, 124 and 128 in bundle
`a04eea72-c930-4240-b642-fa848211279e`. The provider operations completed, but the adapter rejected
empty text. The runtime silenced Gemini with `provider_error`. The cause of the empty responses
is unknown. No provider-policy explanation is established.

The historical harness checked the string `provider_failures`, which does not match the runtime's
`provider_error`. The session reported consensus despite the silenced provider, so the harness
allowed session 8 to start. Consensus is a runtime state, not proof of task success or provider health.
The operator interrupted the batch after identifying the mismatch.

The interrupted bundle `b0cabfb9-8f05-4b55-8be1-1c6d95cb6356` is finalized as interrupted but invalid:
one started provider operation has no terminal event. Its evidence remains unchanged. The study's
`usage_accounting_complete: true` means its local attempt accounting was available. It does not prove
that usage or billing for this open external operation is known.

Recorded totals reconcile across 150 completed provider operations: 243,093 input tokens,
29,178 output tokens and $0.2150676 estimated cost. The interrupted operation's usage and billing
remain unknown. Recorded response formats comprise 57 structured, 47 recovered and 46 malformed
responses. These include conversation and shutdown calls and do not imply clean training data.
There was no formal artifact capture or task-quality evaluation in this historical workload.

## Approved narrow repair and offline verification

The harness now compares against `SilenceReason.PROVIDER_ERROR.value`, the runtime's existing enum.
No runtime consensus rule, provider handling, budget, artifact protocol or memory policy changed.

A regression first failed on the old code because a second session was started. With the repair,
a provider silenced through the real cost controller prevents successors even when the simulated
session reports consensus or budget exhaustion. The test retains usage and valid inspection evidence
for the stopped attempt. It uses the existing accounting fixture and does not reproduce SDK behavior.

Verification after the repair:

- Focused harness, cost-controller and chat-room tests: 99 passed in 1.54 seconds.
- Complete offline suite: 684 passed in 11.04 seconds.
- Compilation: 57 Python files passed.
- Read-only inspection: 61 bundles inspected unchanged, 59 valid and two invalid.
  The invalid bundles are the known historical diagnostic `dd56cbd9-5136-441f-bfe9-2bb0558d84ea`
  and this attempt's interrupted eighth bundle. Both report `open_model_operation`.
- All three normal memory files retain their approved hashes.
- Module CLI help (`python -m scripts.run_phase2_live_validation --help`) and
  `git diff --check` passed without provider calls. Direct script execution without
  the repository on `PYTHONPATH` fails to import `main`, an existing invocation limitation
  outside this repair. The approved execution wrapper adds the repository to `sys.path`.

No paid retry, cleanup or commit is part of this repair. Any retry needs a fresh source-bound plan
and separate approval of its exact hash. This attempt must not be resumed or relabeled as successful.

## Subsequent retry and accepted final batch

The first repaired-harness retry used plan
`data/runs/phase4-end-phase-plans/20260910T214424Z-b6661ee0/replication-plan.json`, SHA-256
`cad1503a21f58001f280368ea850fd341b666efeda65feaed1fcee82d24ccbf0`.
Ten sessions completed before session 11 stopped with `agent_failures` after three consecutive
Gemini `ConnectTimeout` failures. All 11 bundles were valid, with 227 completed and three failed
provider operations and no open operation. Recorded cost was $0.34949515. One isolated empty-text
response occurred earlier in cumulative A, session 1. Its next Gemini response contained text.
Source and normal memory were unchanged. The timeouts and empty response have unestablished causes.

The user then explicitly authorized one new plan and retry without another approval pause. The
final plan is `data/runs/phase4-end-phase-plans/20260911T001608Z-62ea9758/replication-plan.json`,
SHA-256 `f4eba41e009eeda68e0096be86b350e79cef54e8841a2073c2234d813e2c1a5d`.
Each plan directory contains its exact `replication-result.json`. These paths remain local and ignored.

The final batch completed all 15 sessions. Independent read-only inspection found all 15 bundles
valid with zero integrity issues. All 307 provider operations completed, with no failed or open
operations. Recorded totals were 619,274 input tokens, 60,679 output tokens and $0.5003223 estimated
cost across 82 rounds. Terminations were 10 consensus and five budget-exhausted. All expected
personal-memory boundaries passed, and source and normal memory remained unchanged during execution.
Shared memory can lag personal counters when no merge succeeds. Its counts are preserved in the result.

One isolated Gemini conversation response was empty in the final session, cumulative C, session 3.
It was Gemini operation 7, event 120, in bundle `be5df582-f2e0-4f77-a07d-afe10e0350b6`.
The preceding and following Gemini responses contained text. The cause remains unknown.
Response-format counts were 111 structured, 86 recovered and 110 malformed. These counts cover
conversation and shutdown responses and do not establish task quality or clean training data.

The user accepted this final batch and chose repository cleanup audit over further focused Gemini
diagnostics. Retain unexplained empty-text responses as a limitation. No additional run is authorized
by that acceptance. The accepted evidence supports live historical compatibility, not a memory-policy
comparison. It neither erases earlier failures nor establishes their frequency or cause.
