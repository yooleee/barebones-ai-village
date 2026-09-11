# Reconciliation: Direction vs. Code (Handoff Step 1)

This document is the output of handoff Step 1. It brings the project's own documentation
in line with the monitoring direction and reconciles that direction against the code as it
actually exists today. It is the bridge between the aspirational design docs and the
running system.

Read the design docs first for the full picture:

- [AIVillage_ClaudeCode_Handoff.md](AIVillage_ClaudeCode_Handoff.md) is the source of truth for where the project is going:
  the monitoring spine, the five-layer architecture, the locked design decisions, and the
  six sequenced next steps.
- [AIVillage_Monitoring_Schema.md](AIVillage_Monitoring_Schema.md) is the data-structure spec the monitor will read and
  write, with VERIFY markers where it makes assumptions about the code.

This document does not duplicate those. It records three things instead: a short summary
of the adopted direction, the findings from checking that direction against the code, and
the decisions and stale facts that the next step should start from.

Confidence is flagged on load-bearing claims. "Confirmed" means it was read in the code
during this reconciliation pass, with the file named.

---

## 1. The adopted direction, in brief

AI Village is no longer only a multi-agent demo. It is now the environment for a
monitoring system and a benchmark, framed in AI safety with AI security as a parallel
concern. The full treatment is in the handoff. The parts that matter for orienting the
code:

- **Five layers, kept separate.** Environment (AI Village), session log (shared
  substrate), monitor (measurement), analysis (offline cross-session), routing (optional
  feedback). The separations are load-bearing and are also recorded as permanent
  guardrails in [CLAUDE.md](../../../CLAUDE.md).
- **Two research questions drive the current phase.** Independent versus tandem operation
  benchmarked against a best-of-N baseline, and detection of collaboration-health
  pathologies (looping, false convergence, action hallucination, token collapse, and
  others).
- **Safety framing weights the taxonomy.** Safety-relevant detections lead in reporting.
  Quality-relevant detections contextualize them.

The testing log already documents these pathologies with real examples, which means the
monitor can be calibrated against known cases rather than synthetic ones.

---

## 2. The code as it actually is

What the running system does today, confirmed by reading the code this pass.

- **Three agents, sequential round-robin, shared-history message-passing, no framework.**
  Orchestrated in `village/chat_room.py`. Agents do not call each other. All communication
  flows through one shared history list. Confirmed.
- **Models** (`config.yaml`): `haiku` runs `claude-haiku-4-5-20251001`, `gpt4o_mini` runs
  `gpt-4o-mini`, `gemini_flash` runs `gemini-2.5-flash`. Confirmed.
- **Session log** (`_log_turn` in `chat_room.py`) writes one JSON object per line with
  exactly these fields: `timestamp, round, turn, role, agent, model, thinking, content,
  input_tokens, output_tokens`. This matches the schema's "existing structure"
  field-for-field, so the planned extension is low-friction. The `agent` field holds the
  internal name key (for example `haiku`), which matches the schema's `agent_id`.
  Confirmed.
- **Phase 2a features are present.** A `[COMPLETE]` consensus stop, structured personal
  memory plus a three-pass shared-decision consensus at shutdown, web search via Tavily
  and Jina Reader (`village/tools.py`), and a cost controller with a per-agent token cap
  and silencing (`village/cost_controller.py`). Confirmed.
- **Single-step tool use is wired into all three providers** in `village/agent.py`, gated
  on `web_search_enabled`. Confirmed.
- **Only one Phase 2a session has been logged**:
  `logs/phase_2a/session_20260305_220204.jsonl` (web search off, poem task). The Phase 2a
  test plan in [TESTING_LOG.md](../phase1/TESTING_LOG.md) (Tests 13 through 22) is essentially unstarted. The
  monitor will calibrate mostly against the 14 Phase 1 logs plus this one. Confirmed.

---

## 3. Reconciliation findings (resolving schema VERIFY markers)

These resolve, ahead of Step 2, several of the VERIFY markers and open questions in the
schema spec.

| Schema claim or VERIFY marker | Reality in the code | Status |
|---|---|---|
| `assigned_role` per agent (for example `decisive_driver`, `synthesizer`) is ground truth for role-drift | The code assigns **personas**, not named roles (`config.yaml` `agents.*.persona`). Distinct roles (critic, executor, organizer) are **emergent**, documented in [TESTING_LOG.md](../phase1/TESTING_LOG.md) as "emergent role differentiation." No discrete role field exists. | **Stale / needs design.** Role-drift ground truth must be derived from the persona or a new explicit role field. Belongs to Step 2 or Step 5. |
| `turn_global_index` assumes a clean monotonic ordering across round and turn | `round` runs 1..N (the config field `max_turns_per_session` actually counts **rounds**, not turns). `turn` runs 1..3 within a round (the agent index) and resets each round. User turns are logged with `turn = 0`. Silenced or over-budget agents leave gaps in the turn sequence. | **Confirmed.** The global index must be computed by counting assistant entries in log order, **not** by `round * 3 + turn` arithmetic, because participation per round is variable. |
| `content_addressed_to` may be structural or judge-inferred | The logged `content` is the raw, unlabeled message (`response.message`). The `[Name]:` attribution labels live only in the shared history, never in the log's content field. There is no structural "addressed to" signal in the log. | **Confirmed judge-inferred** at first, as the schema suspected. |
| `tool_calls` is empty in the current system | Worse than empty. Tool calls happen inside `generate()` and are **never written to the log at all**, even when they occur. | **Needs logger extension** in Step 2. Action-hallucination detection depends on comparing claimed actions against actual tool calls, so the logger must start recording them. |
| `monitor_config.monitor_model_id` = VERIFY which model | No monitor exists in the code yet. There is nothing to reconcile. | **Deferred to Step 2.** Model choice is a Step 2 decision. |
| Detection-record storage | The schema's clean default (a separate detections file per session keyed by `session_id`, leaving the raw log immutable) matches the permanent guardrail in [CLAUDE.md](../../../CLAUDE.md). | **Confirmed, no conflict.** |

A data artifact worth recording for the monitor: in the one Phase 2a session, Gemini's
collapsed-history turns sometimes embed `[Haiku]:` and `[Mini]:` labels inside a single
logged turn (visible at turn 3 of `session_20260305_220204.jsonl`). This is itself a
self-attribution-failure example, produced by the role-collapsing fix from Phase 1, and a
useful known case for that detector.

---

## 4. The no-Google/Gemini decision

As of 2026-06-23, the project will stop using Google/Gemini models. The code still runs
`gemini-2.5-flash` as the third agent (`gemini_flash`), but the intent is to move off it.

**Why.** Google bills its APIs pay-as-you-go with no prepaid wallet ceiling. A leaked key
can run up large charges with nothing capping the exposure. Anthropic and OpenAI use
prepaid credits, so a leaked key can only spend what was loaded. This is a cost-exposure
and security decision, not a judgment about the model's capability.

**Scope.** Recording the decision is part of Step 1. The actual code change (removing or
replacing the third agent) is a later, separately-scoped task and is **not** part of
Step 1.

**Open question.** Whether to drop to two agents or swap in a third model that uses
prepaid billing is not yet decided. The two-agent path is simpler. A replacement keeps the
three-way dynamic that the testing log studied. This is left open on purpose.

---

## 5. Stale facts found while reconciling

Corrections the next step should start from. The design docs and the testing log are left
as-is per the project guardrails. These are noted here rather than edited in place.

- **[AIVillage_ClaudeCode_Handoff.md](AIVillage_ClaudeCode_Handoff.md)**, "What the existing system has," said
  "Gemini 2.0 Flash." The code runs `gemini-2.5-flash`. Corrected inline in Step 1.
- **[AIVillage_Monitoring_Schema.md](AIVillage_Monitoring_Schema.md)**, session-metadata example, used
  `gemini-2.0-flash`. The code runs `gemini-2.5-flash`. Corrected inline in Step 1.
- **[README.md](../../../README.md)** said "tests/ # 40 unit tests." The actual count is 90
  (`grep` of `def test_` across `tests/`, confirmed this pass). Fixed in the README as
  part of Step 1. The README's config snippet also omitted several `cost_controls` fields
  that exist in `config.yaml` (`memory_history_window`, `web_search_enabled`,
  `log_phase`). Fixed.
- **[ROADMAP.md](../../ROADMAP.md)** framed the future purely as capability phases with no mention of the
  monitoring spine, the five layers, the two research questions, or the safety framing.
  Revised in Step 1 to lead with the research direction while preserving the capability
  phases beneath it.

The [TESTING_LOG.md](../phase1/TESTING_LOG.md) Phase 2a feature description (structured stopping, structured memory,
web search) is accurate against the code and was not changed.

---

## 6. What Step 1 did not touch

Recorded so the boundary is explicit. Building the monitor or the schema, extending the
log format, adding the session-metadata or detection records, removing or replacing the
Gemini agent, choosing the monitor model, adding run modes, and building the analysis
layer are all Steps 2 through 6 and separate scoping passes. [TESTING_LOG.md](../phase1/TESTING_LOG.md) and all raw
session logs under `logs/` are immutable history and were not modified.
