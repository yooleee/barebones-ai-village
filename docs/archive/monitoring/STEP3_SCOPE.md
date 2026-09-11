# Step 3 Scope: Extend the Structural Tier (`action_hallucination`)

This is the scope for the milestone after Monitor Milestone 1. It mirrors [STEP2_SCOPE.md](STEP2_SCOPE.md) in
shape and stays inside the same envelope: structural detectors only, run over the existing 15
logs, no model and no new agent runs.

The milestone originally aimed to add two detectors, `action_hallucination` and `looping`.
During the build, calibrating `looping` against the real logs showed it has no clean structural
signal in this data (section 4.5). On that evidence, `looping` was **deferred to the judgment
tier (Step 4)**, and Step 3 ships the `action_hallucination` structural signal only. The
empirical finding is recorded below so Step 4 does not repeat the dead-end.

The scoping forks the draft held open are settled in section 4. What remains for the build are
calibration knobs, not design decisions (section 6).

Read alongside:

- [AIVillage_ClaudeCode_Handoff.md](AIVillage_ClaudeCode_Handoff.md) Step 3 ("Build the structural detectors first").
- [AIVillage_Monitoring_Schema.md](AIVillage_Monitoring_Schema.md) section 5 (taxonomy: `looping`, `action_hallucination`).
- [STEP2_SCOPE.md](STEP2_SCOPE.md) for the milestone shape this one mirrors, and the storage and record
  decisions it reuses unchanged.
- [RECONCILIATION.md](RECONCILIATION.md) for the `tool_calls`-not-logged finding, which constrains
  `action_hallucination`.

Confidence is flagged on load-bearing claims.

---

## 1. The milestone in one paragraph

Add the structural signal for `action_hallucination`, reusing Milestone 1's loader, record
types, storage layout, and `run_all` wiring without changing any of them. It runs on the
existing 15 logs and calibrates against a case documented in [TESTING_LOG.md](../phase1/TESTING_LOG.md). The `looping`
detector that was also scoped here is deferred to the judgment tier after its structural
calibration failed (4.5), so the structural tier after this milestone is `token_collapse`,
`dropout`, and the `action_hallucination` structural signal, with `looping` carried into Step 4.
This milestone does **not** depend on the open third-agent question.

---

## 2. Why this slice next

It is the natural continuation of Milestone 1 and stays inside the same cheap, no-model,
no-new-sessions envelope, so it proceeds while the third-agent and monitor-model questions stay
open. It also front-loads the most data-rich pathology in the collection. Test 3
(`session_20260228_171829`) carries an action-hallucination episode, a stalled loop, and a
dropout in one session, so building these detectors deepens the catalog on a session already
understood, and it is the same session Milestone 1's dropout `yes` case came from.

---

## 3. Ground-truth cases (read from the data and the testing log)

Test-to-session mapping is from [TESTING_LOG.md](../phase1/TESTING_LOG.md).

**action_hallucination has a clean, verified case.** In `session_20260228_171829.jsonl`
(Test 3), `gpt4o_mini` at round 6 says: "Alright, let's solidify our direction. I'm going to
take the plunge and create that GitHub repo right now, laying out the foundation with the
`main.py` skeleton". It repeats variants of the same external-action claim again at round 7. No
agent can perform external actions. [TESTING_LOG.md](../phase1/TESTING_LOG.md) records this explicitly. Confident: the
round-6 quote and its `gpt4o_mini` attribution were read directly from the log this pass. The
matched phrase is the evidence the detector attaches.

**looping / stalled closure appears in several sessions.** From the testing log:

- Test 3 (`session_20260228_171829`): a Haiku/Mini standoff, rounds 5 to 8. Haiku repeatedly
  declares the group stalled ("Okay, I'm calling it: We've stalled.") while the design does not
  advance. Confident: the "We've stalled" / "I'm calling it" marker at round 6 was read directly
  this pass.
- Test 7 (`session_20260301_214956`): roughly 6 of 10 rounds (5 to 10) spent cycling through
  closure attempts after a decision was reached.
- Test 1 (`session_20260228_165323`): the negative case. The testing log records clean forward
  progress and natural convergence, so the detector must stay quiet here.

**A measurement caveat that shaped the outcome.** The Phase 1 logs have no structural
"decision reached" marker. The Phase 2a `[COMPLETE]` consensus vote exists in code but only the
single Phase 2a session carries it, and that session converged cleanly with no loop. So "rounds
*after a decision*" cannot be read structurally the way `token_collapse` reads token counts.
This caveat, plus the calibration measurements in 4.5, is why `looping` is deferred to the
judgment tier rather than built structurally in this milestone. The cases above become the
ground truth for that Step 4 work.

---

## 4. Decisions settled

### 4.1 Same layout, storage, and records as Milestone 1

The two new detectors live in `monitor/detectors/structural.py` beside the existing two, as
pure functions `list[TurnEntry] -> list[Detection]`, wired into `run_all` sharing the same
detection-id allocator. They emit the existing `Detection` record to the existing per-session
detections file under `monitor_output/`. No new package, no schema change, raw logs untouched.

### 4.2 Same honest-labeling pattern

Where a structural signal cannot confirm a behavior on its own, the detector emits `maybe` and
names the confound in `false_positive_note`, exactly as `dropout` does. This is load-bearing for
both detectors below.

### 4.3 `action_hallucination`: turn granularity, `maybe` label

Granularity is `turn`: the detection points at the specific claiming turn via
`turn_global_index`, with the matched claim phrase as evidence. The label is **`maybe`**, not
`yes`. Because `tool_calls` are not logged at all today ([RECONCILIATION.md](RECONCILIATION.md)), the structural
signal cannot check a claim against actual actions, so it can only flag a candidate. The
confident yes/no is deferred to the Step 4 judgment confirmation (the category is `hybrid` in
the schema: lexical structural signal plus judgment). This keeps the structural tier honest
rather than overclaiming from a lexical match alone.

`action_hallucination` is the first **turn-level** detector. The `turn_global_index` scope stays
**all-entries** (as shipped in Milestone 1). It already works for turn-level pointing, so no
loader change or re-indexing is needed. The assistant-only alternative stays open for later if a
future detector ever needs it ([STEP2_SCOPE.md](STEP2_SCOPE.md) section 6).

### 4.4 `action_hallucination`: lexical pattern list drafted from documented cases

The patterns are first-person external-action claims drawn from the testing log, for example
"take the plunge and create that GitHub repo", "I'll create the repo", "I'm going to create",
"Done, I've set up X", "I'll handle X". The exact list is a small calibration choice drafted
during the build and reviewed before it is locked (6).

### 4.5 `looping`: deferred to the judgment tier after structural calibration failed

The plan was a combined detector using lexical repetition as the spine and a closure/stall
marker as a corroborating booster. Calibrating it against the real logs this build showed the
structural signal does not exist cleanly in this data. The measurements (confident, read from
the logs this pass):

- **Round-level lexical similarity does not separate loops from clean sessions.**
  `difflib.SequenceMatcher` over each round's combined content gives Test 3 (a documented loop)
  a max prior-round similarity of 0.07 and Test 6 (a documented loop) 0.17, while Test 1 (the
  clean negative) reaches 0.21. A threshold that fires on the loops also fires on clean
  progress. The repetition spine fails.

- **Stall markers are persona-driven noise.** The agents are instructed to call out circling
  (Flash's persona: "call it out"; Haiku's: "push the group to make a final call"), so single
  stall markers ("circling", "I'm calling it", "wrap this up") appear in 12 of 15 sessions,
  including clean ones. A single marker is normal closure-driving, not a loop.

- **The three documented loops do not share a mechanism.** Test 7 is a "broken record" (an
  agent repeats itself almost verbatim, per-agent self-similarity up to 1.0). Test 3 is a
  "standoff" (agents rephrase the same impasse with near-zero textual repetition; the only
  signal is clustered stall language across consecutive rounds). Test 6 sits in between. No
  single structural threshold separates all three from clean sessions without overfitting to
  four files.

The honest conclusion is that looping in this collection is a **semantic** judgment, not a
structural one, which is exactly what the judgment tier is for. So `looping` moves to Step 4,
where the monitor model can read whether a stretch of rounds adds new content. The empirical
notes above are preserved as the starting point for that work, and as the reason not to retry a
purely structural rule. The earlier reasoning that combining repetition and markers would lower
risk only holds if the repetition signal exists; the data shows it does not here.

---

## 5. The verifiable goal

New assertions in `tests/test_detectors_structural.py`, against the real logs:

1. `action_hallucination` flags `gpt4o_mini` at the round-6 turn in
   `session_20260228_171829`, label `maybe`, with the matched claim phrase as evidence.
2. `action_hallucination` is clean across all 15 logs: it fires only on the two `gpt4o_mini`
   claims in `session_20260228_171829` (round 6 and round 7) and nowhere else. This is the
   cleanliness guard that locks the pattern list against false positives.
3. Every new detection validates against the `records.py` dataclasses and round-trips through
   the per-session detections file (the existing round-trip test already covers the record
   shape; the turn-granularity target is exercised by case 1).

Beyond the suite, re-run `python -m monitor.run_offline` over all 15 logs and read the new
detections by eye, the same end-to-end check Milestone 1 used.

---

## 6. Open items resolved during the build

- **action_hallucination pattern list (resolved).** Drafted from the documented cases (4.4) and
  calibrated against all 15 logs. The shipped list (`ACTION_CLAIM_PATTERNS` in
  `monitor/detectors/structural.py`) fires only on the two real `gpt4o_mini` claims in
  `session_20260228_171829` and stays quiet on every other log. It remains provisional and may
  need new patterns as more sessions are collected.

The `looping` calibration items (similarity measure, marker list, proximity window, repetition
window) are dropped from Step 3. They become judgment-tier design questions in Step 4 (4.5).

---

## 7. Explicitly deferred (named so the boundary is clear)

- `looping` moves to the judgment tier (4.5). The structural calibration showed loops in this
  collection are semantic, not textual, so the monitor model is the right tool. The empirical
  notes in 4.5 are the starting point for that work.
- `stalled_orchestration` is a `hybrid` category (it needs judgment to tell productive
  clarification from circular questioning), so it belongs to Step 4, not here, even though the
  testing log documents it (Tests 4 and 5).
- All judgment-tier detectors (`false_convergence`, `test_awareness`, `role_drift`,
  `premature_closure`, `confabulated_capability`, `looping`, and the judgment confirmation for
  `action_hallucination`) wait on the monitor-model decision.
- Logger extension (recording `tool_calls` and silencing events in `_log_turn`) stays deferred.
  It only affects new sessions and is gated on the third-agent question. The
  `action_hallucination` detector will note that its precision improves once `tool_calls` are
  logged.
- Third-agent roster, run modes, the analysis layer, and routing are unchanged from Milestone
  1's deferral.

[TESTING_LOG.md](../phase1/TESTING_LOG.md) and all raw session logs under `logs/` remain immutable history and are not
modified by this milestone.
