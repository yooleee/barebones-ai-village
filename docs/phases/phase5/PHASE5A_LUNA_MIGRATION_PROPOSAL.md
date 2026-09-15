# Phase 5A Luna adapter assessment and migration proposal

Status: proposed, 2026-09-11. This is an adapter and roster assessment only. It
does not change the configured roster, send a provider request, change pricing,
or authorize a paid run, commit, push, or external report.

The user subsequently requested a dedicated [roster-flexibility architecture review](PHASE5_ROSTER_ARCHITECTURE_REVIEW.md). Defer this model-specific patch until that review establishes the appropriate boundary for adding and removing models.

Current direction: the user selected Luna as the replacement after the 5A research
realignment. The [5B scope](PHASE5B_LUNA_REPLACEMENT_SCOPE.md) supersedes this document's
opt-in-only sequencing. The original assessment below is retained as historical context.

## Decision context

The current OpenAI participant is `gpt-4o-mini`, named `gpt4o_mini` in
`config.yaml`. The user asked to assess `gpt-5.6-luna` as a possible eventual
replacement after observing that Mini had substantially lower reported cost than
the other two participants. Cost alone is not evidence that Mini is unsuitable,
and Luna's current model description is for cost-sensitive, high-volume work. It
does not establish that Luna will be stronger on this cooperative protocol or
that a roster substitution improves collaboration.

The official [Luna model page](https://developers.openai.com/api/docs/models/gpt-5.6-luna)
currently lists model ID `gpt-5.6-luna`, Chat Completions and Responses support,
text input and output, a 1,050,000-token context window, 128,000 maximum output
tokens, native reasoning, and standard synchronous rates of $0.20 per million
input tokens and $1.20 per million output tokens. It lists native reasoning
efforts `none`, `low`, `medium`, `high`, `xhigh`, and `max`, with `medium` as the
default. Those are provider-published capabilities, not evidence that this
project's account has access or that the existing request shape is accepted.

The installed `openai==2.24.0` SDK exposes both `reasoning_effort` and
`max_completion_tokens` on `chat.completions.create`. This is a local client
schema check only. No authenticated model-list request, generation request, or
account-access check was made.

## Current adapter boundary and gap

`OpenAIAgent` in `village/agent.py` uses Chat Completions. It builds a system
message plus shared transcript and sends `model`, `messages`, and the legacy
`max_tokens=1024` parameter. It does not supply a native reasoning effort. Its
tool follow-up uses the same legacy output parameter. `main.py` selects one
pricing pair by provider, so an OpenAI model swap continues to use the fields
currently named `gpt4o_mini_input` and `gpt4o_mini_output`. The operation
recorder already preserves the provider, exact model ID, input messages, system
prompt, raw text, normalized output, aggregate input/output token totals, and
finish metadata.

This gives a useful seam. The adapter, cost controller, recorder, artifact
capture, candidate-hash approvals, and participant identity do not need a new
provider class to try Luna. The compatibility gap is that the current request
is a GPT-4o-mini request, not a verified Luna request. In particular:

- `max_tokens` must be replaced or explicitly justified by a documented Luna
  output parameter before a live call. The SDK exposes `max_completion_tokens`,
  but local signature acceptance does not prove server behavior.
- Native reasoning must be explicit and recorded. The existing
  `thinking_enabled` field only asks for an application-level `[THINKING]`
  section. It neither configures nor measures Luna's native reasoning.
- Current output accounting records aggregate `completion_tokens`. A Luna probe
  should retain aggregate cost accounting and add a nullable, provider-reported
  native reasoning-token field when the response provides one. It must not
  derive that field from visible text.
- The active 5A controlled path has tools disabled. Luna's tool support therefore
  is not part of the first migration. The existing Chat Completions tool loop,
  including its follow-up request, needs a separate compatibility check before
  enabling tools with Luna.

OpenAI's current [model catalog](https://developers.openai.com/api/docs/models)
and Luna page confirm the endpoint and reasoning capability. They do not certify
the local persona prompt, shared-history convention, strict whole-message action
parser, or tool follow-up behavior.

## Recommended smallest opt-in migration

Add an OpenAI-specific opt-in request profile, analogous in scope to the
existing opt-in Gemini comparison profile. Keep `gpt4o_mini`, the default
profile, current price fields, and historical run evidence unchanged. The
profile should be usable only for the exact model `gpt-5.6-luna` and should
require all of the following before adapter construction:

1. An explicit `openai_reasoning_effort`, initially `low` for the compatibility
   probe. This provides a declared native setting without assigning a fixed
   collaboration role or requesting a particular writing style.
2. An explicit positive `openai_max_output_tokens` sent through the Luna-verified
   output parameter. Start with the existing 1,024-token ceiling unless the
   bounded plan justifies a different ceiling. Native reasoning means the cap
   deserves a live adequacy check rather than an unrecorded increase.
3. A frozen price snapshot for Luna, $0.20 input and $1.20 output per million
   tokens as published on 2026-09-11, in the isolated comparison condition. Do
   not silently overwrite the checked-in Mini prices or relabel historical
   costs.
4. Generation evidence that records the selected profile, exact Luna model ID,
   native reasoning effort, output limit, aggregate provider usage, nullable
   native reasoning usage, and finish reason when returned.

The model continues to receive the same task contract, participant identity,
shared transcript, formal feedback, available actions, artifact rules, and
personas as Mini. It remains free to discuss, submit, review, revise, approve,
or decline an action based on the task. The proposal does not add an action
template, prescribe a response voice, normalize malformed controls, or reserve
any role for Luna. Strict syntax stays at the small state-changing boundaries:
whole-message submissions, candidate-hash reviews, and approvals.

Likely implementation files are `village/config.py`, `village/agent.py`,
`main.py`, focused adapter/config tests, the Phase 5A comparison planner, and
pricing provenance documentation. `experiment/schema.py` need only change if
the existing flexible `finish_metadata` object cannot carry the nullable
provider-reported usage detail. Historical bundles must remain byte-stable.

## Alternatives and recommendation

**Change only `config.yaml` from Mini to Luna.** This is the smallest textual
edit, but it leaves reasoning, output-parameter compatibility, pricing identity,
and request evidence ambiguous. Do not use it.

**Migrate the OpenAI adapter to Responses before evaluating Luna.** Responses is
supported by Luna and may be desirable for future tool work. It changes the
request, response, tool, and recording boundary simultaneously, so a failure
would be difficult to attribute. Defer it.

**Keep Mini as the default and run an isolated Luna compatibility probe.** This
is recommended. It isolates one provider/model condition, protects the existing
roster, and establishes whether an eventual roster experiment has a sound
adapter boundary.

**Replace Mini permanently after a successful probe.** A probe can establish
request compatibility, not superiority or a collaboration effect. A permanent
replacement should wait for a separately reviewed, matched roster comparison.

## Offline acceptance checks

Before any paid request, use SDK-mocked responses to demonstrate that:

- Legacy Mini construction and its exact `max_tokens=1024` request remain
  unchanged.
- The Luna profile rejects a missing or unsupported reasoning effort, a
  nonpositive output limit, a non-Luna model, and accidental profile use with
  tools enabled.
- A Luna request uses the model-specific output parameter and explicit native
  reasoning effort, while preserving system prompt, task contract, transcript,
  memory contribution, and participant attribution.
- Recorder events contain the actual request inputs and effective settings.
  Finish events retain aggregate usage and nullable native reasoning usage
  without inventing absent provider fields.
- A finish with no text, a provider exception, and a tool request remain
  observable and correctly accounted under their existing contracts.
- Frozen comparison pricing reaches the cost controller and no historical
  configuration or run bundle is altered.

Run focused config, adapter, cost, planning, and cooperative-protocol tests,
then the full offline suite because the OpenAI adapter and recorded execution
contract are shared runtime surfaces. Independently inspect a mocked bundle.

## Bounded future live compatibility proposal

Only after the offline unit is reviewed and explicitly approved, prepare a new
immutable plan for a small Luna probe. A reasonable first shape is six
credentialed text controls: two independently prepared conversation contexts,
each attempted once at `low` and once at `medium` reasoning, plus two shutdown
or approval-shaped controls. Tools stay disabled, memory roots are fresh and
isolated, and the three-participant roster is not changed. The exact tasks,
provider-call ceiling, token ceiling, price snapshot, dollar ceiling, stop
conditions, source hash, and plan hash must be reviewed before execution.

The probe should report request acceptance, nonempty text, finish reasons,
usage reconciliation, strict action validity where an action is requested, and
bundle inspection. It should not claim response quality, live review/revision
coverage, a permanent model replacement, or a cost-performance comparison. A
separate matched study would be needed for those claims.

## Decision needed later

This assessment recommends an opt-in Luna compatibility unit, not a permanent
migration. The next design decision is whether to keep the existing Chat
Completions seam for that unit or deliberately scope a Responses migration. The
former is smaller and better isolates Luna behavior. The latter is justified only
when a selected task needs modern OpenAI tool or conversation features.
