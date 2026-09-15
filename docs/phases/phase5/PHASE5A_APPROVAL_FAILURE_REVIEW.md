# Phase 5A focused final-approval failure review

Status: offline diagnosis completed on 2026-09-11. No provider call, implementation
change, or historical evidence mutation occurred. The full-cycle gate remains open.

## Finding

The immediate failure is isolated: Mini generated a correct candidate-bound approval
with a forbidden speaker prefix. Raw provider output, normalized output, and committed
turn agree. The adapter did not add the prefix to that response, the parser did not
misidentify a valid whole-message control, and the recorder did not lose an approval.

The leading upstream explanation is imitation of the shared transcript's speaker-label
format. The final output is exactly the most recent history message with the leading
`[Haiku]: ` changed to `[Mini]: `. All 13 assistant messages in that request have speaker
labels. The current OpenAI request ends on another participant's assistant message,
while the latest identity, grammar, and repair guidance appear in the earlier system
message. This is strong trace evidence for an input-presentation problem. It does not
prove the model's internal cause or guarantee that changing presentation will fix it.

## Evidence and reproduction

Evidence is the unchanged bundle
`data/runs/phase5a-clarified-live-20260911/runs/30bce538-d576-4020-9cb0-55b6283124d3/`.
The [live report](PHASE5A_CLARIFIED_LIVE_REPORT.md) contains its provenance, hashes,
all acceptance criteria, and cost. Relevant final Mini events:

| Event | Meaning |
|---|---|
| 101 | Model request, correct candidate and missing-approval list, prefix hint present |
| 102 | Provider response, prefixed approval, STOP, 69 output tokens |
| 103 | Same complete text committed without label removal |
| 104 | Rejected as malformed_action, no approval effect |

The last history message in request 101 is Haiku's correctly attributed approval of
candidate `3a1fb304-794a-4112-a195-e4fdda618525`, with hash
`c521fc2fe5867385a74dfbd0b42ab2f3f9eb16e3df7ebf4dc6f03aff05469245`.
Its text begins `[Haiku]: [APPROVE ...]`. Mini returns the same remainder with
`[Mini]: [APPROVE ...]`. This exact equality was checked on the strings, not inferred
from a rendered terminal excerpt.

A temporary provider-free replay asserted that the final response parses as an approval
for the recorded final candidate. It failed on the original bytes and passed after
removing only `[Mini]: ` from an in-memory copy. Both variants verified equality between
raw response, normalized output, and committed text before parsing. The command used was
`PYTHONPATH=. .aivillage-venv/bin/python /private/tmp/phase5a_approval_replay.py`, with
`--remove-prefix` for the diagnostic counterfactual. This temporary harness reproduces
the rejection, not the stochastic generation process. The durable reproduction inputs
are events 101 through 104 and `experiment.cooperation.parse_task_action`.

## Ranked explanations and checks

| Explanation | Evidence and status | Falsifiable next check |
|---|---|---|
| Transcript-format imitation | Strongest supported hypothesis. Every assistant exemplar is labeled. Final output equals the latest exemplar after changing the name. Earlier responses also copy labels, sometimes naming another participant. | Compare the same saved context with an explicit final user turn or a transcript representation that separates attribution from output examples. Persistent prefixes would weaken the proposed remedy. |
| Turn identity and request placement are insufficiently distinct | OpenAI receives all participants as assistant-role messages with attribution only in content, and all five Mini conversation requests end on another participant's message. Its persona identifies Mini, so identity is present but competed with conversation examples. | Keep content and settings fixed while adding a final request explicitly addressed to Mini. This tests placement/turn framing, not a new persona. |
| Missing approval state or repair feedback | Ruled out for the final turn. Correct ID/hash, Mini as sole missing approver, and specific prefix feedback are present. Mini ultimately used the correct reference. | Already checked in request 101. No extra provider request needed to establish delivery. |
| Adapter mutation, truncation, budget, or persistent memory | Ruled out as the immediate final-prefix cause. Raw and committed text agree, finish is STOP, output is 69 of the 1,024-token cap, and all five Mini conversation requests retrieve No prior sessions. | Already checked in events and source. This does not rule out within-session history effects. |

The initial Mini response was a valid unprefixed draft submission despite already seeing
one labeled assistant message. Therefore labeled history is not a deterministic cause
of rejection, and this review does not claim that all models fail under that layout.
The configured creative persona does not instruct Mini to print a speaker label.

## Source path and reinforcing behavior

`ChatRoom` appends `[{display_name}]: {response.message}` to shared history after every
participant response, including rejected ones. This supplies attribution, but also
makes the forbidden next-response prefix universal in assistant-role history. When a
provider already emits a label, the history acquires nested labels. Raw committed turns
remain exact and are separate from that decorated request history.

`OpenAIAgent.generate` prepends the system prompt to that history and sends it directly
to Chat Completions. It neither moves the next-turn instruction after history nor gives
another participant a distinct role at this boundary. `_parse_model_text` preserves
formal whole-message text. The candidate parser rejects the entire prefixed response.
This preserves the approved contract, even when the embedded approval looks correct.

The unsupported candidate reference in Mini's earlier output first appears at event 43,
then appears in subsequent history and Haiku responses. Authoritative system context
continues to provide the correct reference. This is a second observed case of conversation
content being followed despite contrary runtime state, but is not the final blocker:
Mini had recovered to the correct reference by event 102.

Gemini's opt-in profile already appends a final user request identifying the next
participant. OpenAI has no equivalent preparation in this run. Gemini's successful
approval is not a controlled comparison because the models and request histories differ.
The code difference only identifies an existing local pattern worth testing.

## Recommended next unit

Scope a small cooperative OpenAI request-preparation change: append an explicit final
user turn identifying the current participant and referring to the authoritative task
and candidate state. Preserve the existing transcript for attribution, raw outputs,
strict parsing, action permissions, and free discussion/review prose. Apply it only at
the formal request boundary, not to ordinary chat or tool follow-ups without separate
review. Measure, record, and send the identical prepared request so context accounting
and evidence remain truthful.

This is the smallest next test of the observed assistant-message continuation pattern.
Do not add more copies of the same system warning, strip labels into executable controls,
or replace Mini merely to obtain a passing gate. If a final user turn does not resolve
this behavior, consider the already deferred separation of action metadata from expressive
content, or explicit transcript-as-context framing, through a dedicated protocol review.

Offline SDK-boundary tests can establish request construction, accounting, raw-response
preservation, and unchanged parser effects. They cannot establish improved live compliance.
Any live comparison or full-cycle validation requires a new bounded plan and approval.
A successful replayed approval is diagnostic output and cannot approve a historical artifact.

## Phase disposition

The failure is localized enough to propose a targeted request-boundary change. The
upstream mechanism remains a testable hypothesis, and this review does not manufacture
full-cycle success. Under the existing Phase 5A gate, validation of recorded full-roster
approval is still required before closure. Phase 5B may be scoped, but implementation
that relies on successful cooperative closure should follow resolution or an explicit
user-approved change to the acceptance boundary. The roster-flexibility session remains
separate from this immediate 5A issue.

## Independent verification

The checker independently verified response provenance, final-request state, the exact
history/output string match, rejected-versus-prefix-removed parser results, finish
reasons, token usage, and empty memory references. It accepted the bounded diagnosis
and explicitly could not verify a model-internal cause or the effectiveness of another
request layout. It made no edits or provider calls. No full test suite was rerun for
this diagnosis-only documentation change.

## Approved request-boundary patch

The user approved the proposed patch after this diagnosis. The OpenAI adapter now
appends a final user turn identifying the current participant and directing it to the
authoritative task, candidate, and approval state. This applies only to conversation
calls with task context and cooperative completion controls disabled. Ordinary chat,
legacy task calls, and lifecycle calls keep their existing request layout.

The same preparation method supplies context-byte measurement and the initial request
history used for recording and sending. Shared transcript attribution is unchanged.
Tool follow-ups inherit the initial request without appending another addressed turn.
The parser and raw-response handling are unchanged. No model receives an exclusive role
or a new restriction on discussion or review prose.

The SDK-boundary regression first failed because the request ended with an assistant
message. After the patch it verifies the final addressed user turn, unchanged shared
history, exact measured/recorded/sent history agreement, and unchanged rejection of a
prefixed approval whose unprefixed counterpart is valid. Additional cases protect
ordinary, legacy, summary, and direct tool-follow-up calls. The focused agent, chat-room,
and protocol checks passed: 198 tests. The full offline suite passed with 779 tests
in 17.88 seconds. All 59 local links in the changed documentation resolve, and
`git diff --check` passed. No provider call was made. Live effectiveness
remains unverified and Phase 5A remains open.

An independent checker accepted the patch against the request-layout and preservation
criteria and reran the focused suite: 198 passed in 2.57 seconds. The checker also
inspected tool-follow-up construction and confirmed it extends the prepared request
without adding another addressed turn. This review does not establish live compliance.

## Subsequent live evidence

The separately approved [addressed-turn live attempt](PHASE5A_ADDRESSED_TURN_LIVE_REPORT.md)
was consumed on 2026-09-11. All six Mini requests contained the new final user turn, but
speaker labels recurred and Mini did not approve. The patch is therefore not a verified
remedy for the approval failure. The result also records a separate mismatch between
formal budget enforcement and the per-participant cap stated in the live plan.
