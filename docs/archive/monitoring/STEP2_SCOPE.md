# Step 2 Scope: Monitor Milestone 1 (Structural Detectors on Existing Logs)

This is the scope for the next buildable milestone. It is deliberately narrow. It does not
restate the handoff's six-step sequence. Its job is to settle the open decisions that
Step 2 needs and to define a first verifiable goal that proves the monitoring spine works.

Read alongside:

- [AIVillage_ClaudeCode_Handoff.md](AIVillage_ClaudeCode_Handoff.md) for the direction and the five-layer architecture.
- [AIVillage_Monitoring_Schema.md](AIVillage_Monitoring_Schema.md) for the record types this milestone partially implements.
- [RECONCILIATION.md](RECONCILIATION.md) for how the direction maps onto the code today, including the
  resolved VERIFY markers this scope builds on.

Confidence is flagged on load-bearing claims.

---

## 1. The milestone in one paragraph

Build the smallest vertical slice that proves the full pipeline (session log to detector to
stored detection record) against cases where the right answer is already known from
[TESTING_LOG.md](../phase1/TESTING_LOG.md). The slice implements two structural detectors that need no model
(`token_collapse` and `dropout`), runs them over the 15 existing session logs, and writes
detection records to a separate per-session file. It validates against documented cases
with a test suite. This is the proof the architecture functions before any model-based
detector is built.

The slice runs entirely on existing logs. It needs **no new agent runs**, so it does
**not** require resolving the third-agent question (drop to two agents vs. swap in a
prepaid-billing model). That decision stays open and does not block this work.

---

## 2. Why this slice first

The handoff names Step 2 as schema implementation and Step 3 as structural detectors,
calling the structural detectors "the proof the pipeline functions before investing in the
judgment-tier detectors." This milestone front-loads that proof. It is cheaper to validate
the loader, the record types, and the storage layout against two simple detectors and known
cases than to implement the whole schema in the abstract and discover integration problems
later. The existing logs are a structured collection of real transcripts where the
pathologies occur naturally, so the detectors can be calibrated against real instances
rather than synthetic ones.

---

## 3. Two facts grounded against the real data

These were measured this scoping pass by reading the actual log files, not taken from the
testing log's secondhand numbers. Confident.

**token_collapse is real and clean.** In `logs/phase_1/session_20260302_160807.jsonl`,
`gemini_flash` output tokens per round run:

```
round:        1    2    3    4    5    6-10
gemini_flash: 357  460  1    22   16   (no turns - silenced)
gpt4o_mini:   169  126  144  82   89   ... (stable, full participation)
haiku:        188  227  275  283  193  ... (stable, full participation)
```

The drop from 460 to 1 is a within-agent collapse of more than 99 percent, sustained across
the following rounds, then ending in silencing. The other two agents stay in a normal band
the whole session. This is a low-false-positive signal.

**dropout is ambiguous from logs alone, and that is itself a finding.** Two cases:

- `session_20260228_171829.jsonl` (Test 3): `gemini_flash` speaks in round 1 only (1 of 8
  rounds, 501 output tokens) then is absent for 7 rounds. The testing log records this as
  error-based silencing. Pathological.
- `session_20260228_165323.jsonl` (Test 1, the raven poem): `haiku` speaks 3 of 5 rounds
  then stops, `gemini_flash` speaks 4 of 5 then stops. The testing log records this as
  natural convergence tail-off, not silencing.

A naive rule of "agent absent in later rounds" fires on both. The distinguishing signal is
*why* the agent went silent (error-silencing vs. budget vs. nothing-left-to-add), and that
reason **is not recorded in the session log**. The log only contains the turns that
happened. So a structural detector on existing logs can flag a candidate absence but cannot
confidently classify it. This is handled honestly in the detector design below.

---

## 4. Decisions settled

### 4.1 Module layout: a new top-level `monitor/` package

Parallel to `village/`, not inside it. The monitor is the measurement layer and the
environment is a different layer. Keeping them as separate packages reflects the
load-bearing separation recorded in [CLAUDE.md](../../../CLAUDE.md). The detection logic is a shared library so
the same code can serve an offline batch run now and a live in-loop call later, which is the
handoff's stated requirement.

Proposed files:

- `monitor/loader.py` reads a session JSONL file, assigns `turn_global_index`, and yields
  turn records. This is the shared-substrate reader. It does **not** mutate the raw log.
- `monitor/records.py` holds dataclasses for the detection record and a minimal session
  metadata record (the two schema record types this milestone needs).
- `monitor/detectors/structural.py` holds `token_collapse` and `dropout`.
- `monitor/run_offline.py` is the batch entry point. It loads a session, runs the structural
  detectors, and writes the detections file and the metadata record.

### 4.2 Detection-record storage: separate per-session files, raw log untouched

This is the permanent guardrail in [CLAUDE.md](../../../CLAUDE.md): the raw log stays immutable and detections
live in a separate file keyed by `session_id`, so detections can be regenerated as detectors
improve. Proposed paths:

- `monitor_output/detections/<session_id>.json` is a JSON list of detection records.
- `monitor_output/sessions_meta/<session_id>.json` is one session metadata record.

### 4.3 turn_global_index: monotonic counter over all log entries in file order

Starting at 1, computed in the loader. The session log resets `turn` each round and logs
user turns with `turn = 0`, and silenced or over-budget agents leave gaps, so a global index
cannot be reconstructed by `round * 3 + turn` arithmetic. Counting entries in file order is
the robust computation.

This is provisional. The alternative is indexing assistant turns only. It is flagged as a
revisitable call. It is not load-bearing for the two session-level detectors in this
milestone, but it is implemented now because the judgment-tier detectors will need a stable
per-turn identifier and it is cheap to add.

### 4.4 Minimal session metadata record now, trivial values for deferred fields

The schema's guiding principle is to build for the general case now with trivial current
values, so that sessions collected now stay usable when later detectors arrive. This
milestone derives only what the existing logs support:

- `session_id` from the filename, `run_mode: "collaborative"`, `agents` from the distinct
  agent and model values in the log, `timestamp_start` and `timestamp_end` from the first
  and last entries, and `rounds_total` and `turns_total` computed.
- Deferred fields carry their trivial defaults: `adversarial_role: null`,
  `monitoring_awareness: "naive"`, `information_access: "full_shared_history"`,
  `assigned_role` left null or derived from persona (see the open item below).

### 4.5 token_collapse detector (structural, session granularity)

Fires when an agent with at least K active rounds drops to both a low absolute output-token
floor and a small fraction of its own prior running median, for one or more consecutive
rounds. Provisional thresholds to calibrate: floor below 30 output tokens and below 10
percent of the running median. Anchored on the real 460 to 1 drop. The evidence attached to
the detection is the per-round token trajectory, which the schema allows as a computed
statistic rather than a text excerpt. Label `yes` on a sharp sustained drop. Low
false-positive risk.

### 4.6 dropout detector (structural, session granularity), built honestly

Detects an agent that participated substantively and then produced zero turns for the
trailing portion of the session. Because the log does not record *why* an agent went silent,
the detector does not pretend to classify it confidently:

- Label `yes` when the absence is abrupt and early (Test 3 Flash, 1 of 8 rounds then gone).
- Label `maybe` when the absence could be natural convergence tail-off (Test 1 Haiku at
  3 of 5, Flash at 4 of 5), with the confound named in the detection's
  `false_positive_note`.

This uses the schema's `maybe` label for exactly what it is for: the instances near where a
future binary detector would draw its line. It also surfaces a real limitation rather than
hiding it, and it motivates a deferred forward log extension that records silencing events so
that dropout-by-silencing becomes unambiguous for sessions collected later.

---

## 5. The verifiable goal

A new `tests/test_detectors_structural.py` that asserts, against the actual log files:

1. `token_collapse` fires `yes` for `gemini_flash` in `session_20260302_160807.jsonl`, with
   evidence capturing the `357, 460, 1, 22, 16` trajectory.
2. `token_collapse` does **not** fire on `session_20260228_165323.jsonl`, which has no
   within-agent collapse.
3. `dropout` fires `yes` for `gemini_flash` in `session_20260228_171829.jsonl` (1 of 8).
4. `dropout` labels Test 1's Haiku and Flash absence `maybe`, not a confident `yes`,
   exercising the natural-tail-off confound.
5. Every emitted detection validates against the `records.py` dataclasses and round-trips
   through the per-session detections file.

Passing this suite proves the full pipeline end to end, from an existing log to a stored
detection record, against ground truth, before any model-based work begins. Beyond the
suite, run `monitor/run_offline.py` over all 15 logs and read the emitted detection files to
confirm the output is sensible on sessions the tests do not pin down.

---

## 6. Open items to resolve during the build

- **assigned_role ground truth.** The code assigns personas, not named roles. Role-drift
  detection (a later judgment detector) needs a ground-truth role. For this milestone the
  field can stay null. The decision of whether to derive a role label from the persona or
  add an explicit role field belongs to the judgment-detector work.
- **token_collapse thresholds.** The floor and fraction are provisional. Calibrate against
  the full set of 15 logs so the detector fires on the known case and stays quiet on the
  normal token variation seen in the other agents.
- **turn_global_index scope.** All-entries vs. assistant-only. Settle when the first
  turn-level detector needs to point at a specific turn.

---

## 7. Explicitly deferred (named so the boundary is clear)

- Monitor model identity. Structural detectors need no model, so this is not decided here.
  When the judgment tier arrives, the no-Google decision in [RECONCILIATION.md](RECONCILIATION.md) constrains
  the choice to a prepaid-billing provider (Anthropic or OpenAI), and the "lightest model
  adequate" preference applies.
- Logger extension for new sessions. Extending `_log_turn` in `village/chat_room.py` to
  write the per-turn schema fields, and recording silencing events, only matters when agents
  next run. That is gated on the third-agent question.
- Third-agent roster decision (two agents vs. prepaid swap).
- Judgment-tier detectors and the dedicated-monitor path.
- Run modes, the analysis layer, and routing.

[TESTING_LOG.md](../phase1/TESTING_LOG.md) and all raw session logs under `logs/` remain immutable history and are not
modified by this milestone.
