# Phase 5A live integration attempts, 2026-09-11

Status: the first attempt stopped after sandbox connection failures. The separately
approved replacement completed all three tasks successfully, but did not meet the full
cooperative protocol gate. The live gate remains open.

## Approved attempt and evidence

The user explicitly approved the bounded three-session plan with a $0.90 aggregate
estimated-cost ceiling. Its frozen SHA-256 was
`d8ff232a72175f5035c9ff850ba2d681a6c0eaac769d7bf30fc8910c45667f74`.
The original plan, execution claim, result, logs, isolated memory, and run bundle remain
under `data/runs/phase5a-live-20260911/`. They have not been repaired or reset.

Run `55e61a32-9b22-4450-8d1b-7c597f0fb368` recorded three failed Haiku inference
operations, followed by one failed shutdown-memory operation per participant. All six
operations failed without usage. No provider response, completed round, or artifact was
recorded. The single committed turn is the runtime's initial user instruction.
Shutdown used the existing fallback memory behavior only in the isolated attempt root.

The runtime recorded termination as `budget_exhausted`. Artifact disposition is
`missing`, and deterministic evaluation recorded `failure`. The sequence stopped on
that outcome before steps 2 and 3. These labels do not establish a model capability
failure: the observed initiating problem was provider connectivity. The wrapper's
`error_category: null` means no exception escaped the runtime into the wrapper, not
that no provider errors occurred.

The execution result reports $0.00 in known usage. Failed requests have unknown usage,
so this is not proof of zero billing. All eight live coverage criteria are false.

## Verification and diagnosis

Read-only inspection command:

```text
.aivillage-venv/bin/python scripts/inspect_run_bundle.py data/runs/phase5a-live-20260911/runs/55e61a32-9b22-4450-8d1b-7c597f0fb368 --json
```

Result: **valid**, finished lifecycle, **48 events**, **zero issues**, six failed model
operations, zero captured artifacts, and one deterministic grader result.

Credential-free `socket.getaddrinfo(host, 443)` checks were performed for
`api.anthropic.com`, `api.openai.com`, and `generativelanguage.googleapis.com`.
All three failed with `gaierror` in the restricted sandbox and resolved successfully
with sandbox escalation. The launch used the restricted sandbox. This identifies an
execution-environment connectivity problem, consistent with the recorded connection
errors. It does not verify credentials or successful authenticated provider requests.
The assistant should have checked network access before consuming the approved attempt.

The execution's post-run source check reported no source drift. Documentation was
updated afterward. Existing memory and source were protected by the sequence controller.
At that checkpoint, no second provider attempt had occurred. No commits, pushes, or
external reports were made.

## Recovery plan and subsequent approval

Preserve the consumed attempt. Prepare a fresh plan under
`data/runs/phase5a-live-20260911-retry1/`, with fresh identities and empty isolated memory.
Use the same three tasks, roster, personas, permissions, memory policy, budgets, and
single-use stop rules in the [bounded plan](PHASE5A_LIVE_INTEGRATION_PLAN.md).
The only execution-environment change is to request sandbox escalation for network
access when launching the approved operator. DNS resolution is verified, but live
authentication and protocol behavior remain unverified.

The user subsequently explicitly approved the replacement plan and its $0.90 estimated-cost
ceiling. Its frozen SHA-256 is
`34f30e91370b6b79d07606103d2082841a38b6bdcbf4844ff62f67f9c2906f12`.
The operator executed once with sandbox escalation for provider network access.

## Replacement results

The attempt stopped at its declared three-step limit. Total recorded estimated cost was
**$0.05742295**, below the approved $0.90 gate. All 42 recorded model operations completed
with usage. Three of those responses contained no text and did not produce turns.
There were no `model_operation_failed` events in this replacement attempt.

| Step and run ID | Task result | Runtime termination | Estimated cost |
|---|---|---|---:|
| `produce_new`, `4d24571f-54ec-49c1-96e6-d5a61db28a99` | success, produced | `protocol_repair_exhausted` | $0.02233805 |
| `continue`, `4e8a808b-5340-4afd-bca3-9938b9da4414` | success, produced | `protocol_repair_exhausted` | $0.02068740 |
| `revise`, `c052a36d-8288-4bf6-a904-c4af6b90a3d8` | success, revised | `budget_exhausted` | $0.01439750 |

Read-only inspection of each run with `scripts/inspect_run_bundle.py <bundle> --json`
returned **valid**, finished lifecycle, and **zero issues**. Event counts were 99, 100,
and 72. Each bundle contains one captured artifact and one deterministic grader result.
All required task criteria passed, including predecessor lineage and the source-bound
revision. No evaluator provider was used. Cross-session revision is distinct from
replacing a candidate during one discussion session.

Protocol evidence:

- Step 1 accepted Haiku's discussion and Mini's submission. Seven later actions were
  rejected as malformed. Haiku's attempted review included a speaker prefix, and Mini's
  attempted approval included extra prose and labels. Neither counted as a formal action.
- Step 2 accepted Haiku's submission, Mini's exact candidate-hash approval, and Haiku's
  discussion. Six other actions were rejected as malformed.
- Step 3 accepted Haiku's submission and Mini's exact approval. Flash returned three
  empty-text responses with usage, exhausted the existing response attempts, and the
  runtime entered shutdown. The empty-response usage is included in recorded costs.

The recorded gate passes discussion, submission, all three task semantics, and grading.
It fails attributed review, within-session candidate replacement, unanimous final
approval, and the complete ordered cycle within one session. Task correctness therefore
does not close the cooperative gate. Speaker-label repetition and unsupported completion
markers are observed symptoms. Their underlying prompt/context causes remain unproven.
The Gemini empty-text response recurs from earlier phases and remains a separate issue.

The `budget_exhausted` label in step 3 does not demonstrate a token or cost cap being
reached. The existing formal loop also uses that label when response attempts end with
no usable response. Each empty-text operation recorded 2,444 input tokens, zero output
tokens, and $0.0007332 estimated cost.

Original memory, configuration, fixtures, and source were protected during execution.
The post-run source check recorded no drift. All new memory and evidence remain under
the replacement attempt's isolated root. Documentation was updated only after execution
finished. No further provider run is authorized.

An independent checker reran all three inspection commands, reconciled costs against
all 42 finished operations, and checked the frozen plan hash against the claim and result.
It confirmed the incomplete gate from accepted actions and candidate transitions.
The source-preservation conclusion relies on the controller's protected-state checks and
the wrapper's successful post-run check. A separate final source digest was not persisted,
and the checker could not reconstruct it after the subsequent documentation edits.
Documentation verification resolved 81 local links in the changed guidance and report.
`git diff --check` passed. No runtime code changed during these live attempts.

## Sandbox requirement recorded from the user

The user requested a proper sandbox design before models take on more complex tasks,
especially writing or modifying code and documentation. The first attempt failed because
the operator sandbox denied hostname resolution. Allowing this operator network access
enabled provider requests, but does not establish a sandbox for model-directed tools.
The current protected-path snapshots detect mutation after execution. They do not prevent
unauthorized filesystem access or constrain arbitrary generated code.

Before introducing file-writing or command-execution tools, review a separate design for:

- An isolated workspace per run, with declared inputs and explicit writable paths.
  Shared versus participant-private workspaces must follow the task's collaboration and
  access contract, without imposing fixed model roles.
- Separate network and filesystem permissions. Provider authentication belongs to the
  host adapter, outside the model's workspace. Tool network access must be declared.
- Resource limits and process termination, including subprocesses. A chosen enforcement
  mechanism must be tested on supported hosts rather than inferred from path checks.
- Recorded file changes, tool calls, checks, and an inspectable diff. Applying changes
  back to the original project or publishing them requires explicit authorization.
- Credential-free environment preflight before consuming a paid attempt, plus negative
  checks showing that disallowed writes and network access are actually blocked.

This is a recorded requirement, not an implemented sandbox or a selection of containers,
virtual machines, or an operating-system mechanism. It is a prerequisite for the first
file-editing task, not an unreviewed expansion of Phase 5A.
