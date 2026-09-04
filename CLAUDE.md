# AI Village — Project Instructions

This file builds on the global `~/.claude/CLAUDE.md` and records only what is
specific to this project. Everything in global still applies and is not repeated here.

## What this project is
AI Village is an AI-safety research environment, with AI security as a parallel concern:
autonomous multi-agent sessions run under observation, plus a **monitoring** layer that measures
behavior and a **benchmark** that uses those measurements to answer research questions. The
current focus is (1) independent vs. tandem operation, benchmarked against a best-of-N baseline,
and (2) detecting collaboration-health pathologies (looping, false convergence, action
hallucination, token collapse, and others).

## Direction docs — read these first
- `AIVillage_ClaudeCode_Handoff.md` — current direction, the five-layer architecture, the locked
  design decisions, and the sequenced next steps. This is the source of truth for *where the
  project is going*.
- `AIVillage_Monitoring_Schema.md` — the data-structure spec the monitor reads and writes. Several
  VERIFY markers are now resolved in `RECONCILIATION.md`; check there before re-deriving them.
- `RECONCILIATION.md` — how the direction maps onto the code as it actually exists: reconciliation
  findings, resolved VERIFY markers, the no-Google/Gemini decision, and known stale facts. This is
  the source of truth for *where the project is now*.

Treat the handoff and schema as the living design docs. If their direction is revised — for
example, after reconciling the schema against the actual orchestrator — **revisit the guardrails
below**, in case one of them changed.

These direction docs are transitional scaffolding. They exist to carry the planning-conversation
direction into the codebase, and they go stale once that direction is fully integrated into the
project (the monitor, the schema, and the run modes built in code). `STEP2_SCOPE.md` begins that
integration in earnest — as it and the steps after it land, retire these pointers rather than
maintaining them indefinitely.

## Project working style
These extend or override global for this project specifically.

- **Prefer "structured collection" (or "data") for the session logs** — they are
  transcript collections, not an ML training dataset.
- **No emojis** unless I use them first. *(This project specifically; differs from my other repos.)*
- **Flag confidence on load-bearing claims** — distinguish confident from best-guess from
  do-not-know. Don't present a guess as settled.
- **Verify from source before claiming.** For implementation questions, read the actual code
  rather than pattern-matching from memory or from these docs — the docs may be stale.
- **Distinguish decided from provisional** when summarizing project state.
- **Be decisive on strategic calls** — prefer a clear recommendation over hedging when I ask for a
  direction. Engage substantively under pushback rather than defending; "you're right" is often the
  correct response.
- **Don't write code unless asked.** When asked, first ask what has already been tried.

## Permanent guardrails
Hold these regardless of implementation details. (Stage-bound design decisions — the dedicated
monitor model, the Yes/Maybe/No detection scale, detection granularity, model choices — live in
the handoff, not here, because reconciling against the code may revise them.)

- **The testing log is immutable history.** Preserve `TESTING_LOG.md` as-is; never silently
  rewrite its findings. Capture new direction in new docs or sections instead.
- **The raw session log stays immutable.** Extend the log format additively, and store detections
  in a separate per-session file keyed by `session_id`, so detections can be regenerated as
  detectors improve without mutating collected sessions.
- **Keep the monitor observational, and keep the five layers separate** (environment, session log,
  monitor, analysis, routing). The monitor must produce the same output whether or not feedback is
  routed back. These separations are what keep the measurements valid.

## Instruction profile
Router hints per `~/.claude/claude-md-toolkit/rubric.md` §7 — never guaranteed loading.
- `tdd-design` branch: `ml` for the monitor/benchmark/analysis code, `general` for
  the village runtime (the repo spans both domains)
- `docs/technology-preferences.md` — the no-framework, raw-API pipeline is this
  project's founding choice; consult before any orchestration-framework move
