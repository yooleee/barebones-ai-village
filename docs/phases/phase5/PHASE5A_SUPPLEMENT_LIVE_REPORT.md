# Phase 5A supplemental live result, 2026-09-11

Status: the explicitly approved one-session attempt completed and is consumed.
**The final schedule passed grading, but the supplemental cooperative gate failed.**
Phase 5A remains open. No additional provider run is authorized.

## Provenance and bounds

The user approved the [frozen live plan](PHASE5A_SUPPLEMENT_LIVE_PLAN.md).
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

## Task correctness and cooperative evidence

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

## Usage and shutdown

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

## Disposition

Do not rerun this task automatically or claim 5A closure. The accepted historical
three-task results remain intact, but the missing full cycle is still unvalidated.
The run gives useful evidence of attributed review, replacement, correct final grading,
and live repair-feedback delivery. It also shows persistent format and approval-state
confusion. Further design should consider those observations and the user's concern
about overconstraining expressive content, rather than treating format adherence as
collaboration quality.

The user requested a dedicated [roster-flexibility architecture session](PHASE5_ROSTER_ARCHITECTURE_REVIEW.md)
in place of proceeding directly with the Luna-specific opt-in patch. That review will
scope model addition/removal and model-by-memory conditions. It does not itself close
5A or authorize implementation, provider runs, commits, pushes, or external reports.

## Verification

The primary agent inspected the bundle and counted raw actions, approvals, usage,
finish metadata, and feedback-bearing requests. The independent checker separately
confirmed zero inspection issues, matching plan/claim/final-source hashes, the one-session
cost bound, all five passed grading criteria, and the failed cycle criteria. It also
verified that feedback appeared at final prompt position for its owners and was not
misdirected to Flash. Neither inspection used provider calls.

## Follow-up failure analysis

The user requested clarity on the criterion failures before shifting focus away from
5A. The roster-flexibility review remains separate and lower priority than resolving
this gate.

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
The next proposal should address request and feedback clarity for formal sessions
without prescribing reasoning style, inventing approvals, or broadening this into a
roster migration. Another unchanged live run would not distinguish these explanations.

Review prose is also imperfect: the original cleanup [580,595] abuts the practical
session [550,580], so the claim that those two intervals already overlap is incorrect.
Cleanup needs to move when practical shifts later. The valid final schedule does not
establish that every statement in the review was correct.
