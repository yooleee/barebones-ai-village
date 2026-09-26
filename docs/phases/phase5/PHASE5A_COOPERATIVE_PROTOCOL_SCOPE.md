# Optional cooperative artifact protocol

Phase 5A implemented this formal protocol on September 11, 2026. It is available when
a task needs exact artifacts and attributed controls. Ordinary collaboration does not
require it. The [live results](../../archive/phase5/PHASE5A_LIVE_INTEGRATION_REPORT.md) preserve its failed
reliability gate and the subsequent research-scope decision.

## Actions

All participants have equal permissions on their ordinary sequential turns. Personas
assign no exclusive proposer, reviewer or approver role. Schema `1.9.0` formal runs use
cooperative protocol `1.0`.

| Whole-response action | Effect |
| --- | --- |
| `[DISCUSS]` on the first line, then nonempty prose | Shared discussion, no artifact or approval effect. |
| Complete `[ARTIFACT_SUBMISSION]` JSON envelope | Strict artifact capture and candidate selection. |
| `[REVIEW candidate=<UUID> sha256=<hash>]` on the first line, then nonempty prose | Attributed review of the current exact candidate. |
| Exact `[APPROVE candidate=... sha256=...]` | The generating participant approves that candidate. |
| Exact `[WITHDRAW candidate=... sha256=...]` | Remove that participant's approval. |
| Exact `[REUSE_ARTIFACT reference=... artifact=... sha256=...]` | Copy an authorized source when permitted by the task. |

Discussion and review bodies are opaque. Embedded controls remain text. Formal adapters
preserve complete provider text, ignoring boundary whitespace only. Legacy response-field
recovery cannot strip a formal prefix into a valid action. A trailing standalone
`[COMPLETE]` after a submission is compatible syntax, not artifact approval.

## State and evidence

Capture does not imply approval. Changed content replaces the candidate and invalidates
old approvals. Same-content capture retains the selected candidate and its approvals,
although each capture has its own artifact identity. Stale controls and malformed actions
leave state unchanged. A review is optional before approval, and criticism does not
implicitly withdraw a vote.

The closure allowance starts with the first candidate and does not restart on replacement.
Budget or closure exhaustion retains the final candidate or explicit absence. Evaluation
grades that selected target even without consensus. Within-session replacement does not
change the task's declared operation or prior-artifact lineage.

`task_action_recorded` binds action, participant, acceptance/rejection and source turn.
Review prose remains in that turn. `evaluation_target_selected` binds the final artifact
ID and hash. Inspection replays provider output and candidate effects independently.
Grader persistence rejects substitution of an earlier candidate. Interrupted capture
retains uncertainty rather than inventing a successful write.

## Requests and implementation

Rejected-action feedback belongs to its participant and clears only after an accepted
action by that participant. Requests expose current candidate and approval state.
Copied display-name prefixes are rejected with a hint, not normalized into controls.
Neutral transitions avoid prescribing discussion as the next action. OpenAI formal
conversation additionally receives an addressed user turn from the same preparation
used for request measurement and recording.

The opt-in Gemini `cooperative-text-v1` profile supplies nonempty final user text and
explicit native reasoning/output settings. Native thinking differs from the application's
prompted rationale. Small output allowances may truncate controls, but do not explain
all historical empty-text responses. Tools were disabled in those compatibility checks.

`experiment/cooperation.py` owns grammar and evidence replay. `village/agent.py` preserves
provider boundaries, `chat_room.py` dispatches actions, and `experiment/` records, inspects
and evaluates their effects. Scripted three-provider tests cover discussion, submission,
review, replacement, stale approval and eventual approval. They verify implementation,
not reliable spontaneous model behavior.

Formal purpose budgets bypass the legacy per-participant cap. Resolve that contract
before promising both limits in a paid plan. Future file-editing tools also require an
approved sandbox design. Detailed patch chronology and the seeded schedule-repair exercise
remain in private checkpoint `5e17f5a`.
