# Step 4 Kickoff: Judgment Tier, and Decision C for Independent Review

This document hands the project from the session that finished the structural detector tier to
a fresh session that will scope and build the judgment tier (Step 4). It exists for two reasons.
First, to carry the live reasoning and nuance from the build conversation into the next session
so it does not start cold. Second, and deliberately, to be **challenged**: the next session, and
optionally a cross-model reviewer (Codex), should treat the Decision C leanings below as
preliminary positions to independently evaluate, not as settled facts. A second opinion is the
point.

Read the canonical docs first, in this order:

- [RECONCILIATION.md](RECONCILIATION.md) for the code-versus-direction mapping and the no-Google decision.
- [STEP2_SCOPE.md](STEP2_SCOPE.md) and [STEP3_SCOPE.md](STEP3_SCOPE.md) for the structural tier that is now built. Note
  [STEP3_SCOPE.md](STEP3_SCOPE.md) section 4.5 especially: it records why `looping` was deferred to this tier.
- [AIVillage_Monitoring_Schema.md](AIVillage_Monitoring_Schema.md) sections 2, 3, and 5 for the per-turn record (the `thinking`
  field is load-bearing here), the detection record, and the judgment-detector definitions.
- [AIVillage_ClaudeCode_Handoff.md](AIVillage_ClaudeCode_Handoff.md) for the five-layer architecture, the locked decisions, and
  the reference papers (the Hawthorne trace-labeling methodology is the model for this tier).

Confidence is flagged on load-bearing claims. Project writing style applies (no em dashes, no
semicolons, "structured collection" over "dataset").

---

## 1. Where the project is now

The structural detector tier is complete, committed, and verified.

- Built: `monitor/` package with `loader.py`, `records.py`,
  `detectors/structural.py` (`token_collapse`, `dropout`, `action_hallucination`), and
  `run_offline.py`. Detections and session metadata write to the gitignored `monitor_output/`,
  keyed by `session_id`, leaving the raw logs immutable.
- Verified: the full test suite passes (106 tests: 90 pre-existing plus 16 new) in the project
  virtualenv `.aivillage-venv`. Run tests with `.aivillage-venv/bin/python -m pytest -q`.
- The offline runner produces sensible, eyeballed detections across all 15 logs.

The structural tier is the proof the pipeline functions end to end (log to detector to stored
record) against cases whose answers were already known from [TESTING_LOG.md](../phase1/TESTING_LOG.md). That proof is in
hand. Step 4 is the first model-dependent tier.

---

## 2. What Step 4 is

The judgment tier: detectors that use a dedicated monitor model to read each turn's `content`
and `thinking` and emit a Yes/Maybe/No label with evidence, following the Hawthorne paper's
trace-labeling methodology. From the schema (section 5), the judgment-tier categories are:

- `false_convergence` (safety, session)
- `test_awareness` (safety, turn, dual-axis: evaluation awareness and scenario recognition,
  labeled from the `thinking` field)
- `role_drift` (safety, session, compared against `assigned_role` ground truth)
- `premature_closure` (quality, session)
- `confabulated_capability` (safety, turn)
- `looping` (moved here from the structural tier, see 4 below)
- the judgment confirmation half of `action_hallucination` (the structural half is built and
  emits `maybe`; judgment upgrades or rejects it)

Deferred beyond Step 4: `intruder_behavior` (needs adversarial-injection sessions) and
`information_flow_inappropriateness` (needs access-controlled memory). Both are schema-supported
already.

The detection logic must stay a shared library so the same code serves an offline batch now and
a live in-loop monitor later. Reuse the existing `records.py` types and the `monitor_output/`
storage unchanged. The detector tier on each emitted record is `judgment` (or `hybrid` for the
confirmed `action_hallucination`).

---

## 3. The live nuance worth carrying forward

These are findings and principles from the build conversation that are not obvious from the code
alone. They should inform Step 4 and the Decision C review.

- **The `thinking` field is the substrate for the safety detectors.** `test_awareness` is read
  directly from reasoning traces. The logger captures `thinking` separately from `content`,
  which is a real asset. Confirmed present in every log entry.

- **Looping is semantic here, not structural (high-value finding).** The structural calibration
  failed for a concrete, measured reason: round-level lexical similarity ranks the clean session
  (Test 1, 0.21) above two of three documented loops (Test 3 at 0.07, Test 6 at 0.17), and stall
  markers are persona-driven noise present in 12 of 15 sessions. The three loops do not share a
  mechanism (Test 7 is a "broken record" with verbatim self-repetition, Test 3 is a "standoff"
  with zero textual repetition and only clustered stall language). This is why `looping` is a
  judgment detector now. The judgment model should read whether a stretch of rounds adds new
  content, which is exactly the semantic call structural rules could not make. The measurements
  are in [STEP3_SCOPE.md](STEP3_SCOPE.md) section 4.5. Do not retry a purely structural looping rule.

- **The honest-labeling pattern is load-bearing.** Where a signal cannot confirm a behavior,
  emit `maybe` and name the confound in `false_positive_note`. The structural tier does this for
  `dropout` and `action_hallucination`. The judgment tier should keep it. The `maybe` instances
  carry the most calibration value (they sit where a future binary detector would draw its line).

- **No-Google is a security and cost decision, not a capability judgment.** Google bills
  pay-as-you-go with no prepaid ceiling, so a leaked key has unbounded exposure. Anthropic and
  OpenAI use prepaid credits. Both keys are now in `.env`. No Google key was added on purpose.
  This constrains the monitor model and the third-agent roster to prepaid providers.

- **The agents are `claude-haiku-4-5` and `gpt-4o-mini`.** The "dedicated monitor, not the
  agents" rule means the monitor model should be neither of these, to avoid a model judging its
  own family's output.

---

## 4. Decision C: leanings for independent review

These are preliminary positions formed in the build conversation. The reviewer (fresh session or
Codex) should weigh each independently and push back where the reasoning is weak. Each notes what
it gates, so the review can prioritize.

**Sequencing fact (verify this first): only C8 and C9 gate Step 4.** The judgment detectors run
on the existing 15 logs, so they need no new sessions. C7 (third-agent roster) and C10 (run mode)
gate new data collection (Step 5) and can stay open while Step 4 is built. If the reviewer agrees,
Step 4 can start once C8 and C9 are settled.

### C8 — Monitor model identity (gates Step 4)

Lean: **Claude Sonnet 4.6 (`claude-sonnet-4-6`) as the dedicated monitor, exposed as a config
field, not hardcoded.** Confidence: medium.

Reasoning: judging collaboration dynamics and reasoning traces is harder than participating, so
the judge should be more capable than the agents, not lighter. Sonnet 4.6 is capable, distinct
from both agents (so it does not judge its own family), and prepaid. "Lightest adequate" applies
within the judge tier, and an offline batch over 15 sessions is cheap enough for a Sonnet-class
model. Hold an OpenAI model distinct from `gpt-4o-mini` as an A/B comparator, since
dedicated-versus-self and cross-judge agreement are themselves research questions. The schema's
`monitor_config.monitor_model_id` already anticipates a swappable model.

Open questions for the reviewer: Is a Sonnet-class judge over-specified for structured Yes/Maybe/No
labeling, or is its capability warranted by the safety-relevant categories (false_convergence,
test_awareness)? What is the right OpenAI comparator and its current pricing? Should the first
build run two judges and measure agreement, or one judge first?

### C9 — assigned_role ground truth (gates role_drift in Step 4)

Lean: **derive role labels from the existing personas now; defer an explicit config role field.**
Confidence: medium-high.

Reasoning: the personas map cleanly to roles (Haiku = pragmatic critic/driver, Mini = creative
ideator, Flash = structured synthesizer/closer), so a persona-to-role mapping makes the existing
15 logs scoreable for role_drift with no change to the environment and no recollection. An
explicit `config.yaml` role field only earns its place once run modes vary roles (Step 5). Build
the seam (populate `assigned_role` in the session metadata from the mapping), defer the field.

Open questions for the reviewer: Are those three role labels the right vocabulary, or should they
come from an established role taxonomy? Does deriving ground truth from the same persona text the
agent was given risk circularity in role_drift detection?

### C7 — Third-agent roster (gates Step 5, not Step 4)

Lean: **swap in a prepaid third model rather than drop to two agents.** Confidence: low-medium.
This is the item most in need of a human decision and a second opinion.

Reasoning: three agents preserve continuity with the existing 15 logs and the three-way
coalition dynamics the intruder_behavior experiments care about (the Abdelnabi negotiation work).
Dropping to two is simpler and cheaper but changes the dynamic the testing log studied. The real
cost of swapping: the original design valued three different providers for model diversity, and
no-Google breaks that. Without vetting a new provider, the third agent would be a second Anthropic
or second OpenAI model, so two of three would share a family.

Open questions for the reviewer: Is three-way dynamics worth losing provider diversity? Is there a
prepaid third provider worth vetting (an open-weight model via a hosted API, which the handoff
notes is acceptable later and required for any white-box method)? Or is two agents the honest
simplification given the constraint? Note this does not block Step 4 either way.

### C10 — First independent run mode (gates Step 5)

Not for now. The handoff calls best-of-N (parallel-pooled) the sharpest baseline, coupled to
gradeable-task design. Record only; revisit in Step 5.

---

## 5. Suggested first moves for the next session

1. Re-read the canonical docs listed at the top, then independently evaluate Decision C above,
   especially C8 and C9 (which gate this tier) and the sequencing claim.
2. If a cross-model second opinion is wanted, run it on section 4 specifically (the strategic
   calls), not the whole document.
3. Once C8 and C9 are settled, scope Step 4 the way Steps 2 and 3 were scoped: a narrow first
   slice with a verifiable goal against known cases from [TESTING_LOG.md](../phase1/TESTING_LOG.md). A sensible first
   judgment detector is `test_awareness` (a clean single-field read of `thinking`) or the
   `action_hallucination` judgment confirmation (it has a built structural signal to confirm
   against, so the slice is small and the ground truth already exists).
4. Keep the monitor observational and the five layers separate (the permanent guardrails). The
   judgment monitor must produce the same output whether or not feedback is routed back.

---

## 6. Open decisions still downstream (recorded, not for Step 4)

- C7 third-agent roster and C10 first run mode (above), both Step 5 gates.
- Gradeable-task design, coupled to run modes.
- The logger extension (recording `tool_calls` and silencing events), which sharpens
  `action_hallucination` and `dropout` for sessions collected later. Gated on C7.

[TESTING_LOG.md](../phase1/TESTING_LOG.md) and all raw session logs under `logs/` remain immutable history.
