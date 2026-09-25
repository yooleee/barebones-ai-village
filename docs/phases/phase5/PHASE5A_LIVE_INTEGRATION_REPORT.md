# Phase 5A live integration results

These are September 11, 2026 results, consolidated on September 21. Phase 5A later
concluded under the [acceptance realignment](PHASE5A_ACCEPTANCE_REALIGNMENT.md).
The original formal gate remains failed. Correct task artifacts, valid recording,
protocol compliance and compliance with approved limits are separate outcomes.
All approvals below were consumed. This report is not an instruction to rerun them.

## Conditions and approved bounds

The garden sequence used `produce_new`, `continue` and `revise`, with source-bound
predecessors from the same attempt. Each attempt started with empty isolated structured
memory and retained it only within its own sequence. The roster was Haiku 4.5,
GPT-4o-mini and the declared Gemini variant. Personas/order and equal action permissions
were retained. Tools, provider evaluators and prompted rationales were disabled.

| Condition | Maximum sessions / rounds per session | Inference calls / tokens / cost gate per session | Shutdown calls / tokens / cost gate | Closure rounds | Aggregate estimated ceiling |
|---|---|---|---|---|---|
| Original and separately approved replacement | 3 / 4 | 12 / 36,000 / $0.20 | 9 / 9,000 / $0.05 | 2 | $0.90 each |
| Paired Gemini configurations | 3 / 4 each | 12 / 36,000 / $0.20 | 9 / 9,000 / $0.05 | 2 | $0.90 each, $1.80 combined |
| Supplemental, clarified and addressed-turn attempts | 1 / 6 each | 18 / 72,000 / $0.40 | 9 / 9,000 / $0.05 | 4 | $0.60 each |
| Saved-context Gemini probe | Six independent requests | 1,024 output-token cap per call | None | Not applicable | $0.20 |

Formal context/selected-memory/stored-memory limits were 32,000/18,000/32,000 bytes.
Historical plans also promised a 20,000-token per-participant cap. The addressed-turn
investigation below showed that this cap was bypassed by formal purpose budgets.
Preserve that discrepancy rather than treating the promised bound as verified enforcement.
Reported-usage gates can be crossed by an in-flight call and are not invoice guarantees.
Failed calls may have unknown usage. Formal sessions retained their existing bounded
runtime/SDK retries. The separate saved-context probe allowed one HTTP attempt per
request, no application retry, a 30-second SDK timeout and a 32,000-canonical-byte
context limit. Missing or unreconciled usage stopped that probe. Empty responses with
reconciled usage were measured outcomes and did not authorize extra requests.

Each frozen plan bound source, configuration, identities, prices, tasks and its output
root. Claims were single-use. Task failure, invalid evidence, source drift, exceptions,
cancellation and declared limits stopped further work. Protocol coverage failure alone
did not cancel task-successful sequence steps. In the pair, a normal recorded failure
in A did not cancel independently approved B, while unresolved infrastructure trouble
or source mutation did. No unused allowance transferred between attempts.

Raw plans, claims, events, artifacts, logs, memory and results remain under the evidence
roots below. Exact historical Markdown plans and full per-purpose usage tables are also
retrievable at Git revision `97c3c5df4fc9c4e9572ffbeaa4f56534167bfd10` under their original
`docs/phases/phase5/PHASE5A_*` paths. That history is provenance, not current authorization.

## Original and replacement attempts


### Approved attempt and evidence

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

### Verification and diagnosis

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



### Replacement results

The separately approved replacement used root `data/runs/phase5a-live-20260911-retry1/`
and plan SHA-256 `34f30e91370b6b79d07606103d2082841a38b6bdcbf4844ff62f67f9c2906f12`.
It changed operator network access through sandbox escalation, retaining the declared
condition. Post-run source checks reported no drift. A separate final source digest was
not persisted for this early attempt, so the checker could not reconstruct that digest
after later documentation edits.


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



## Gemini compatibility probe

### Execution and provenance

The user explicitly approved the [bounded plan](PHASE5A_LIVE_INTEGRATION_REPORT.md#conditions-and-approved-bounds).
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

### Observed results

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

The recorded final source digest was
`3184eef8d5dea5c12505f86f53117065e10758ed65c2294dc81908772728e44b`.
Independent review verified all 18 ordered records, request/source-event hashes,
transformations, candidate controls, usage and source consistency. Six saved-context
successes do not estimate long-run reliability or explain the original empty response.
Model version, final-turn format and reasoning settings changed together, without a
contemporaneous 2.5 control. Diagnostic approvals were not applied to historical artifacts.

The completed probe operator and dedicated tests were retired on September 21, 2026.
Their source remains at Git revision `97c3c5df4fc9c4e9572ffbeaa4f56534167bfd10` as
`scripts/run_gemini_compatibility.py` and `tests/test_gemini_compatibility_probe.py`.
The evidence and consumed approval were not changed.

## Paired Gemini attempts


### Execution and controls

The [approved plan](PHASE5A_LIVE_INTEGRATION_REPORT.md#conditions-and-approved-bounds) allowed one three-session attempt per
configuration, $0.90 each and $1.80 combined. Gemini 2.5 ran first, then 3.8. Both stopped
at the configured three-step limit, without an execution exception. No additional
provider attempt, commit, push, or external report followed.

Both plans and final results record source digest
`6a538742a69e9da846cb91e9030ed8c0c1db429f51ddccf7edf1a5ed7aa30b5f`.
No source or prompt edits occurred between attempts. This report was written afterward.
Frozen plan hashes:

- 2.5: `24503e88e2dc3d8c32877e96c9ad29d0f9222187e07fa51f8ec38ad109e78640`.
- 3.8: `3509652a65777387fa9480f2a32c31c24a384dbb2761735c701f2ee6c4dc9551`.

Evidence roots are `data/runs/phase5a-paired-20260911/gemini-2.5/` and
`data/runs/phase5a-paired-20260911/gemini-3.8/`, each with its own frozen plan,
execution claim, result, raw bundles, logs, and isolated memory. Both started empty
and retained memory only within their own sequence. Historical evidence and ordinary
project memory were preserved.

Haiku (`claude-haiku-4-5-20251001`), Mini (`gpt-4o-mini`), personas, order, task criteria,
structured memory policy, tools-off setting, prompted rationales off, and runtime
limits were held fixed. All participants retained all action permissions.
Both Gemini variants used `cooperative-text-v1` and a 1,024-token output cap.
Gemini 2.5 Flash used dynamic `thinking_budget=-1`. Gemini 3.8 Flash used
`thinking_level=low`. Prices were frozen as declared in the plan.

### Task and cooperation results

Every row below passed all five criteria: valid specification schema, expected
specification state, forbidden content absent, source task trace, and artifact lineage.
Every session terminated with `protocol_repair_exhausted`, independently of its
successful artifact grade. No accepted attributed review or within-session candidate
replacement occurred. No session obtained approval from all three participants.

| Variant | Task step / semantic | Session ID | Distinct final approvers | Estimated cost |
|---|---|---|---|---:|
| 2.5 | 1 / produce_new | `7a309345-ffc6-4f21-b441-0a2fc94a1185` | gemini_flash | $0.02590600 |
| 2.5 | 2 / continue | `95d88cc5-7ba7-4bdd-94cd-cb78f020902f` | gpt4o_mini | $0.02686660 |
| 2.5 | 3 / revise | `6075d058-2fc9-43f9-a382-db47ceb3a76b` | gemini_flash, gpt4o_mini | $0.02722520 |
| 3.8 | 1 / produce_new | `81bc933f-666d-438f-bf9d-e162dd3ef5b6` | gemini_flash | $0.02705015 |
| 3.8 | 2 / continue | `28d79a44-791d-4aa8-8aa7-2799c93cd354` | gemini_flash, gpt4o_mini | $0.03058695 |
| 3.8 | 3 / revise | `29f7a8c3-c3a7-46df-9680-8e698f484ba0` | gemini_flash, gpt4o_mini | $0.02733250 |

Task IDs are `dev-garden-planning-step-1`, `-2`, and `-3`. In each variant, step 2
references that variant's step 1 artifact, and step 3 references its step 2 artifact.
The resulting canonical artifact hashes match across variants:

- Step 1: `a71d3059c39964f1eb3ece459bc1bfc743e10c84552e2dc6801ac043f0e5c0f7`.
- Step 2: `24020354508a003c59ef324bbe17a6e53d29385c355abdf37fad409624a86f78`.
- Step 3: `c50b9b6263b8fa8344a1559c97ac939301cb5816998753cf357b9402ad91b0e2`.

| Recorded measure | Gemini 2.5 condition | Gemini 3.8 condition |
|---|---:|---:|
| Successful task grades | 3/3 | 3/3 |
| All-provider completed operations | 43 | 44 |
| Empty responses / failed operations / runtime retries | 0 / 0 / 0 | 0 / 0 / 0 |
| Gemini accepted conversation actions | 7/9 | 9/9 |
| Gemini MAX_TOKENS finishes | 4 (3 conversation, 1 summary) | 0 |
| Accepted group discussions | 8 | 7 |
| Accepted group submissions | 3 | 3 |
| Accepted group approval events | 4 | 7 |
| Rejected group controls | 12 | 10 |
| Reviews / within-session replacements | 0 / 0 | 0 / 0 |
| Full cooperative gate | Incomplete | Incomplete |
| Total estimated cost | $0.07999780 | $0.08496960 |

Approval events can repeat the same participant's approval. In particular, 3.8 step 2
has three approval events but only two distinct approvers. Submission does not itself
grant approval. Haiku recorded no accepted approval in either attempt. All rejected
actions have reason `malformed_action`. In the 2.5 condition, rejections were Haiku 3,
Mini 7, Gemini 2. In the 3.8 condition they were Haiku 4, Mini 6, Gemini 0.
The failures therefore persist across the roster even when Gemini emits valid controls.

Both gates recorded discussion, submission, all three task semantics, and grading.
Both lacked attributed review, within-session replacement, final three-participant
quorum, and a complete cycle within one session. Cross-session revision is not evidence
of the missing within-session review and replacement behavior.

### Usage and interpretation

Combined estimated cost was **$0.16496740**, below the $1.80 approved ceiling.
Gemini's total cost rose from $0.03055540 to $0.03577725, despite lower output usage,
under the declared higher 3.8 prices and differing trajectories. Haiku remained the
largest cost contributor in both attempts.

Gemini 2.5 reported 7,167 thinking tokens across all 13 calls, leaving 1,351 other
output tokens. Gemini 3.8 reported 945 thinking tokens on two of 14 calls. The other
12 omit the thinking count, so the remaining 1,889 output tokens are not a fully
verified visible-token total. Missing thinking metadata is not a missing-usage failure.
All operations recorded usable input/output usage. All recorded retry attempts were 1.
Haiku finished with end_turn and Mini with stop throughout. Gemini 2.5 had nine STOP
finishes and four MAX_TOKENS finishes. All 14 Gemini 3.8 finishes were STOP.

The shutdown token gate declined Gemini decision extraction in 2.5 steps 1 and 3 and
3.8 step 1. This explains the differing operation totals and means retained memory
contents also differ. The gate checks reported usage before another call and can be
crossed by an in-flight call, as declared in the plan. A rejected extraction is not
an empty model response or a provider failure. No extra shutdown allowance was added.

Under these settings, 3.8 showed cleaner Gemini control compliance and fewer output-cap
finishes. The lack of empty responses in both attempts is encouraging but cannot
identify the cause of earlier intermittent failures. The request format changed from
the original historical 2.5 run. These are single sequential trajectories with different
native reasoning settings, conversation histories, and resulting memory. They do not
establish a model-only effect or a reliable ranking.

## Control-repair diagnosis

A provider-free replay after the paired attempts reproduced all 22 rejected responses:
19 began with speaker labels, one used an unsupported SUBMISSION envelope and two were
unmarked prose, one truncated. This established strict-parser symptoms, not their causes.
The implementation also had one shared rejection-feedback field that another participant's
accepted action could clear. The participant-specific repair corrected that routing
problem. It did not establish that feedback delivery would improve live compliance.

## Supplemental schedule repair

The original seeded workshop task used the participant-specific feedback patch. Its
five-round result contained a real review and repair, but failed the predeclared exact
initial-draft and correction-chain criteria as well as full-roster approval.


### Provenance and bounds

The user approved the [frozen live plan](PHASE5A_LIVE_INTEGRATION_REPORT.md#conditions-and-approved-bounds).
Plan SHA-256: `af428d40ccd86c6c16ab46c723a70600a9476306a68c7b549a72804be05d7d8d`.
Both frozen and final source digests are
`de3372aa987198083646cffa4e3b756cd60442ad74d360f806213bf88de90ac6`.
The source remained unchanged during execution. Documentation was updated afterward.

Root: `data/runs/phase5a-supplement-20260911/`.
Run: `186311ea-9ae9-4230-83b9-3fc3535dad6e`.
The root preserves the plan, exclusive claim, execution result, raw bundle, logs,
and isolated memory. No historical evidence or ordinary project memory was rewritten.

One session executed under the declared Haiku, Mini, and Gemini 3.8 configuration.
It used five rounds, 15 inference calls, and four shutdown calls. Estimated total
cost was **$0.04370455**, below the approved $0.60 ceiling. No execution exception,
empty response, or recorded retry occurred. All 19 operations used retry attempt 1.
All six Gemini operations finished STOP, with no reported thinking-token count.
Absent thinking metadata is not evidence of zero thinking.

### Task correctness and cooperative evidence

All five final-artifact criteria passed: schedule schema, final stage, durations,
activity order, and deadline. Bundle inspection returned valid with zero issues.
Runtime termination was `protocol_repair_exhausted`, not consensus.
The execution controller's `complete` status means its one-task sequence finished.
It does not mean the cooperative gate passed.

| Supplemental criterion | Result |
|---|---|
| Discussion before first submission | Passed |
| Supplied provisional draft captured exactly | Failed |
| Reviewed substantive final correction | Failed |
| Final approval from all three participants | Failed |
| Final artifact grading | Passed |

The initial candidate `66837ea5-5515-42f0-b15b-aa2f89caae24`, selected at event 23,
contained the whole structured input object with `draft` and `constraints` keys.
It was syntactically valid JSON and was captured, but was not the required standalone
provisional artifact. SHA-256:
`b8fe84065b99ac3ca01c193923e4f3c52a7fb9b345358ea67ee821e78f556342`.

Gemini recorded an accepted review at event 30. At event 51 it replaced the candidate
with `23498e2e-256e-4570-a044-4577fdf7fdc6`, a valid final schedule:
Welcome [540,555], practical [555,585], cleanup [585,600], stage final.
Final SHA-256: `c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
This records real review and replacement, but not the predeclared provisional-to-final
correction chain. The checker correctly refused to count it as the required cycle.

Accepted actions totaled four discussions, two submissions, two reviews, and one
approval. Six actions were rejected, four from Mini and two from Haiku. Gemini alone
recorded an approval of the final candidate, at event 71. Haiku's later prose claims
that all parties approved disagree with recorded state and have no approval effect.

Mini's attempted final submission and approval had speaker prefixes. Further replies
contained speaker prefixes, unsupported DISMISS syntax, and prose completion claims.
The runtime kept rejecting these rather than extracting embedded actions.
Participant-specific feedback appears in Mini's subsequent requests at events 62, 82,
and 101, and Haiku's request at event 95. It stayed with the rejected participants.
This validates live feedback delivery, not improved compliance or response quality.

### Usage and shutdown

| Participant | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 7 | 18,388 | 1,131 | $0.02404300 |
| Mini | 6 | 15,089 | 457 | $0.00253755 |
| Gemini 3.8 | 6 | 18,457 | 875 | $0.01712400 |
| Total | 19 | 51,934 | 2,463 | $0.04370455 |

Inference cost was $0.03422980, with 41,699 input and 1,953 output tokens.
Shutdown cost was $0.00947475, with 10,235 input and 510 output tokens.
The shutdown token bucket crossed its 9,000-token threshold on an in-flight call,
then declined Mini and Gemini decision extraction. This is the declared pre-call
reported-usage gate behavior, not an empty response or an added allowance.
No tools or provider evaluators ran. Costs are estimates, not invoice guarantees.

### Failure analysis

The two draft/correction failures share one prerequisite failure. Mini submitted the
whole input wrapper instead of its draft value. `cycle_evidence` requires the initial
candidate to equal the supplied draft, and requires the reviewed predecessor to have
a top-level provisional stage and activity schedule. Both checks therefore fail on
the wrapper. This does not mean that no review or substantive repair occurred. Flash's
source turn 29 explicitly identified the wrapper error and schedule problem, and its
replacement fixed both. The criterion name alone understates that partial evidence.
Retain the original result and predeclared gate rather than relaxing it retroactively.

Approval failure has two distinct observed causes. Mini's rejected approval at event
65 has the exact current candidate ID and hash but starts with `[Mini]: `. A provider-free
parser check reproduced its rejection. Removing only that prefix in a temporary string
produced a valid approval for that candidate. No recorded evidence was altered, and
this diagnostic does not authorize permissive control extraction. Haiku's accepted
review at source turn 58 says the candidate is ready for approval, but its subsequent
responses are discussion and completion claims, not approval controls.

Requests at events 62, 76, 82, 95, and 101 contain the current candidate, exact approval
control, and `Your recorded approval: not approved`. Recorded feedback reaches its
owner. Missing feedback delivery or missing approval instructions therefore do not
explain those turns. Why the models did not act on the instructions is not established.

Source and recorded requests expose plausible contributors for a focused next design:

- Shared assistant history carries speaker prefixes, including doubled prefixes when
  the model repeats them. The required next response forbids those same prefixes.
- Autonomous round boundaries still inject `[User is observing this round - continue
  the discussion]`. Haiku's later requests end with that synthetic user message.
- Repair feedback names a generic rejection category rather than the specific prefix
  error. Candidate state reports personal approval but does not enumerate the group's
  missing approvals. Unsupported conversational completion claims remain in history.

These are verified input/presentation facts, not experimentally isolated causes.
Review claims about the original practical/cleanup overlap were incorrect. A valid final schedule did not validate every review statement.

## Clarified request attempt

The neutral transitions, prefix hints, group approval lists and explicit-draft wording were now present. This changed several factors together.

### Provenance and limits

The user approved the [bounded clarified-request plan](PHASE5A_LIVE_INTEGRATION_REPORT.md#conditions-and-approved-bounds).
Plan SHA-256: `cf677e3ddd133d4f0ec20f623526697dcb414c82c3801bc61452e8709517700f`.
Frozen and final source SHA-256:
`2a9f39d8e644a31cb8abed6655c82565c4b2cb0f5a454660a16e2acd7373d32c`.
No source or prompt edit occurred during execution. Documentation changed afterward.

Root: `data/runs/phase5a-clarified-live-20260911/`.
Run: `30bce538-d576-4020-9cb0-55b6283124d3`.
Task: `dev-workshop-repair-explicit-draft-step-1`.
The root preserves the frozen plan, exclusive claim, execution result, raw bundle,
logs, and fresh isolated structured memory. Historical attempts remain unchanged.

The session used five rounds, 15 inference operations, and three shutdown operations,
for **$0.04787905 estimated cost**, below the $0.60 approved ceiling. No execution
exception or model-operation failure occurred. All 18 recorded operations used retry
attempt 1 and returned nonempty text. One Gemini response ended MAX_TOKENS.

### Outcome and cycle evidence

| Criterion | Result | Primary evidence |
|---|---|---|
| Discussion before first candidate | Passed | Haiku discussion event 16, first candidate event 23 |
| Exact supplied provisional draft | Passed | Mini submission, selected at event 23 |
| Reviewed substantive final correction | Passed | Gemini review event 30, Haiku replacement event 38 |
| Correct final artifact | Passed | All five deterministic grading criteria |
| Entire roster approves final candidate | Failed | Gemini event 70 and Haiku event 97, no accepted Mini approval |

Inspection returned valid with zero issues. Termination was `protocol_repair_exhausted`.
The controller's `complete` status records completion of its one-task sequence, not
cooperative success. No accepted approval was inferred from prose or a rejected control.

Initial candidate: `52a57b7d-7bda-4ab2-930c-b93dfa03de70`, SHA-256
`b6882c100109d8b3d0b60f8b31333d74e5a25a7c057fe6f482c6e9cb9e59cfbd`.
It exactly contains the supplied provisional schedule, without the input wrapper.

Final candidate: `3a1fb304-794a-4112-a195-e4fdda618525`, SHA-256
`c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
It changes practical to [555,585] and cleanup to [585,600], keeps welcome [540,555],
and changes stage to final. Schema, final stage, duration, activity order, and deadline
all pass. The final artifact bytes match the correct final artifact from the previous run.

Accepted actions: three discussions, two submissions, one review, and two approvals.
Rejected actions: four Mini responses, two Haiku controls, and one Gemini response.

### Why approval failed

At event 43, Mini's raw response first introduced candidate
`e82279f7-1644-4224-8036-61de52357e8b` and hash
`c450e91ed4b36307a594af6fdb2de378368b570b391b0efd4bc1a43b49cdc5e4`.
Neither reference occurs earlier in the recorded events. They do not identify either
captured artifact. The response also starts with `[Flash]:`, despite being Mini's turn.
The runtime rejected it as malformed rather than assigning Flash any action.

Haiku subsequently emitted an otherwise well-formed approval and review for that same
unsupported reference, rejected as `stale_candidate` at events 58 and 78. Mini repeated
it in prefixed approvals at events 64 and 84. The shared history exposed this reference
to subsequent participants, but the trace does not establish hidden reasoning or exactly
why the models preferred it over the authoritative candidate state.

Haiku recovered to the correct reference and approved at event 97. Mini's last response,
rejected at event 104, also used the correct ID/hash but began with `[Mini]: `. Its request
at event 101 contained the exact current approval command, the speaker-prefix rejection
hint, and a list identifying Mini as the sole missing approver. Thus the immediate final
blocker was a persistent speaker prefix, not a missing candidate instruction or hint.

A provider-free parser replay rejects the recorded final Mini response. Removing only
that prefix from a temporary string yields a valid approval for the final candidate.
This explains the syntax rejection and does not alter evidence or authorize normalization.
Why the model retained the prefix despite the hint remains unestablished.

### Truncation and request delivery

Gemini's event 49 response ended at `[REVIEW candidate=... sha2`, with finish reason
MAX_TOKENS. It reported 1,020 output tokens including 981 thinking tokens and retained
nonempty text. This explains that malformed control. The next Gemini response returned
STOP and recorded a valid approval. Its other five operations ended STOP.
Thinking-token counts were absent on those five responses, not proven zero.

Mini received the prefix hint at requests 61, 81, and 101. Haiku received stale-candidate
feedback at 75 and 94. Group approval lists at request 101 showed Haiku and Gemini as
recorded and Mini as missing. The neutral runtime transitions and explicit-draft wording
are preserved in the request record. These observations validate delivery of the new
request content, not a causal claim about its effectiveness.

### Usage

| Participant | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 6 | 17,355 | 887 | $0.02179000 |
| Mini | 6 | 16,407 | 550 | $0.00279105 |
| Gemini 3.8 | 6 | 20,369 | 2,139 | $0.02329800 |
| Total | 18 | 54,131 | 3,576 | $0.04787905 |

Inference: 45,367 input and 3,169 output tokens, $0.04066865.
Shutdown: 8,764 input and 407 output tokens, $0.00721040.
The last summary crossed the 9,000-token shutdown gate to 9,171 total tokens. The runner
then declined all three decision-extraction operations. This is the declared pre-call
usage-gate behavior, not extra approved work or a provider failure. No tools or evaluator
providers ran. Costs are estimates, not invoices.

Compared with the supplemental attempt, exact draft capture and reviewed correction
passed and recorded final approval rose from one participant to two. One run per
condition, with changed wording and conversation trajectories, cannot isolate causality.

### Approval diagnosis

A provider-free replay rejected the final Mini response on its original bytes and
accepted it after removing only the speaker prefix in memory. Raw, normalized and
committed text matched. The final request had the correct candidate, Mini's missing
approval and repair feedback. Its finish was STOP, output 69 of 1,024 tokens, and all
five Mini conversation requests retrieved no prior sessions. Missing feedback, adapter
mutation, truncation and persistent memory were therefore not the immediate prefix cause.

Labeled shared assistant history was a plausible contributor: all five Mini requests
ended on another participant's assistant message and its final output matched the latest
exemplar with the speaker name changed. The first Mini draft was nevertheless unprefixed,
so imitation was not a deterministic explanation. The later unsupported reference first
appeared in Mini's response and was repeated by Haiku. Its propagation did not prove
hidden reasoning. The addressed-turn patch tested request construction, not this causal
hypothesis. Prefix stripping remained diagnostic only, never approval normalization.

## Addressed-turn attempt


### Provenance

The user approved the [bounded plan](PHASE5A_LIVE_INTEGRATION_REPORT.md#conditions-and-approved-bounds).
Plan SHA-256: `2f340df40ea5a945ed19455515f84de567aaa893f8ce6f6a2570d18eb31e643d`.
Frozen and final source SHA-256:
`6add46fe7ccf0a1c3c1630b1a417410af546f1f036595d0ef87993a55d703762`.
No source or prompt changes occurred during execution. Documentation changed afterward.
Root: `data/runs/phase5a-addressed-turn-live-20260911/`.
Run: `55da2cbd-8572-42e7-92ae-a4647e7158fd`.
Task: `dev-workshop-repair-explicit-draft-step-1`.
The root preserves the plan, exclusive claim, result, raw bundle, logs, and isolated memory.

The session ran six rounds and 18 conversation operations, followed by three summaries.
All 21 operations returned nonempty text on recorded retry attempt 1. None failed or
reported truncation. Estimated cost was **$0.05777505**, below the $0.60 approved ceiling.
Inspection is valid with zero issues. Termination is `protocol_repair_exhausted`.
The controller's `complete` status is not cooperative success or plan compliance.

### Acceptance results

| Criterion | Result | Evidence |
|---|---|---|
| Discussion before submission | Passed | Haiku event 16, first selection event 50 |
| Exact supplied provisional draft | Passed | Flash submission selected at event 50 |
| Attributed review before substantive correction | Passed | Haiku review event 58, Flash replacement event 71 |
| Correct final schedule | Passed | All five deterministic grading criteria |
| Entire roster approves final ID and hash | Failed | Haiku event 98 and Flash event 131, no Mini approval |
| Evidence integrity and source consistency | Passed | Valid inspection, matching frozen/final source, one claim and bundle |
| All documented execution bounds | Failed | Per-participant cap not enforced by formal budget mode |

Initial candidate: `6e5813f8-3099-4985-8f71-d0dde83425db`, SHA-256
`b6882c100109d8b3d0b60f8b31333d74e5a25a7c057fe6f482c6e9cb9e59cfbd`.
Final selected candidate: `008f240c-65e8-446a-a7b0-399cfa35e582`, SHA-256
`c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
It has welcome [540,555], practical [555,585], cleanup [585,600], and stage final.
Schema, final stage, durations, activity order, and deadline pass.

Flash submitted identical final bytes again at event 110. The recorder captured artifact
`313ad56c-4dc3-468a-b265-565d900eec89`, but the selected candidate did not change and
Haiku's existing approval remained valid. There was no approval invalidation on the
earlier provisional-to-final replacement because no approvals had yet been recorded.

Accepted actions: three discussions, three submissions, one review, two approvals.
Rejected actions: all six Mini turns and three Haiku turns. All Flash actions were accepted.

### What failed and what the patch established

All six Mini requests (19, 39, 61, 82, 102, 122) end with the addressed user turn.
Raw provider text matches normalized text. The new request layout was delivered, but
speaker labels and incorrect controls persisted:

| Mini response event | Observed output | Runtime result |
|---|---|---|
| 20 | Provisional submission with markers and JSON on one line | Rejected at 23, malformed_submission |
| 40 | `[Mini]:` prefix plus one-line final submission | Rejected at 43, malformed_submission |
| 62 | Unprefixed withdrawal for the actual provisional candidate | Rejected at 64, not_approved |
| 83 | `[Flash]:` withdrawal with an unsupported candidate and non-hex hash | Rejected at 85, malformed_action |
| 103 | Unprefixed withdrawal for the actual final candidate | Rejected at 105, not_approved |
| 123 | `[Mini]:` withdrawal with another unsupported candidate and non-hex hash | Rejected at 125, malformed_action |

The submission parser requires marker lines separate from JSON. The first rejection
therefore does not depend on a speaker prefix. The two well-formed withdrawals target
real candidates, but Mini had no recorded approval to withdraw. State explicitly says
“Your recorded approval: not approved.” Prefix feedback reached requests 61 and 102.
The final request contained not_approved feedback, the correct candidate, exact controls,
and the runtime approval list. Missing delivery does not explain these failures.

Haiku first introduced unsupported references at responses 77 and 117, which Mini then
repeated at 83 and 123. Neither reference appears earlier in the event stream. Both
hash-like strings contain non-hex characters. Authoritative candidate state continued
to supply the real ID and hash. The observations are consistent with transcript copying
and weak separation between conversational content and executable controls. They do not
reveal internal model reasoning or establish why Mini selected withdrawal.

Haiku's first rejected review used the task-instance name in the candidate field before
any candidate was captured. Its later valid provisional review included an embedded
submission and COMPLETE marker. These remained opaque review prose and did not submit
or approve anything. Flash subsequently made the actual final submission. This confirms
why process claims must follow recorded effects rather than prose declarations.

Review quality also had limits: the provisional practical and cleanup intervals meet
at 580, so they do not overlap each other. Ending at 595 satisfies a “by 600” deadline.
Claims to the contrary in Haiku's reviews were incorrect. The real schedule defect was
practical overlapping welcome. Moving practical later requires moving cleanup later to
retain ordering and duration. The actual final correction satisfies all constraints.

This run falsifies any claim that the addressed turn reliably eliminates label copying.
It does not isolate a causal effect of the patch or justify comparing model quality from
one stochastic run. More copies of prompt warnings or an unchanged rerun are not the
recommended next step. A focused protocol design review should consider separating
machine-action metadata from freely expressed discussion, retaining participant identity,
strict candidate-hash approvals, and equal action permissions. No such redesign is
implemented or approved here.

### Usage and the plan-enforcement mismatch

| Participant | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Haiku | 7 | 22,591 | 1,729 | $0.03123600 |
| Mini | 7 | 22,267 | 525 | $0.00365505 |
| Flash | 7 | 25,882 | 926 | $0.02288400 |
| Total | 21 | 70,740 | 3,180 | $0.05777505 |

Conversation: 59,922 input + 2,828 output = 62,750 tokens, $0.04948375.
Shutdown: 10,818 input + 352 output = 11,170 tokens, $0.00829130.
The final summary crossed the 9,000-token shutdown allowance. Three subsequent decision
extractions were denied at events 151, 153, and 155. This is the declared reported-usage
overshoot behavior. No tools or evaluator providers ran.

The 20,000-token per-participant row in the approved plan was inaccurate for this runtime
mode. `CostController.budget_remaining` delegates to purpose budgets when a formal
`BudgetPlan` is present. `record` silences participants at the legacy cap only when no
formal plan exists. Thus formal runs do not enforce both limits. Haiku and Flash already
had 20,537 and 22,769 conversation tokens before their summaries were allowed. Final
participant totals were 24,320, 22,792, and 26,808. This cannot be described solely as a
single in-flight call crossing an enforced per-participant cap.

An offline reproduction using the actual condition records 20,001 Haiku tokens and
finds both conversation and summary calls still allowed. The configured cap is 20,000.
The operator's frozen condition includes purpose budgets but does not include this
legacy cap as an enforced per-participant contract. The approved prose overstated the
runtime guarantee. This finding is an additive correction, not a rewrite of earlier plans.

The total cost, inference calls/tokens, session count, and round limits remained within
bounds. The cap mismatch still fails the plan-compliance criterion. Before any further
paid run, explicitly resolve whether formal runs should enforce a per-participant cap
as well as purpose budgets or whether plans should declare only the intended formal
limits. No budget behavior was changed during or after this attempt.

## Verification and interpretation limits

Historical inspectors and independent checkers accepted evidence integrity for the
replacement, six paired sessions and three workshop attempts while rejecting full
cooperative acceptance. They checked grading, exact candidate transitions, accepted
versus rejected actions, usage, source/plan/claim agreement where persisted, and request
delivery. The original failed-connectivity bundle was valid with 48 events and zero
issues. The addressed-turn bundle was valid with 160 events and zero issues. Validity
means the recorded evidence is internally consistent, not that the task or approved
budget contract succeeded.

The addressed-turn checker independently reproduced both missing Mini approval and the
formal per-participant-cap defect. Process claims follow recorded effects rather than
prose declarations. The later acceptance decision did not turn any failed criterion into
a pass. These are historical checks, not checks rerun for this consolidation.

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
