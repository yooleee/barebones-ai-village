# AI Village — Project Instructions

This file builds on the global `~/.claude/CLAUDE.md` and records only what is
specific to this project. Everything in global still applies and is not repeated here.

## What this project is

AI Village is a controlled experimental environment for studying memory behavior in multi-agent
sessions. Phase 3 task/evaluation infrastructure and the Phase 4 offline memory-policy contract
are complete. See the acceptance audit for verified behavior and remaining live-research limits.
The ordinary interactive village remains available. Monitoring is observational support and a later research track.

## Direction docs: read these first

- [Documentation index](docs/README.md): current guidance, protocol baseline and historical records.
- [Roadmap](docs/ROADMAP.md): canonical project direction and current phase.
- [Phase 4 scope](docs/phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md): accepted memory-policy boundary
  and implementation history. Review each implementation unit before coding.
- [Phase 4 audit](docs/phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md): read before claiming acceptance,
  planning live validation or scoping the next phase.
- [Phase 3 protocol](docs/phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md) and
  [certification](docs/phases/phase3/PHASE3_CERTIFICATION_REPORT.md): the existing experimental
  guarantees and their limitations.

The earlier handoff, monitoring schema, reconciliation and Step scopes are retained under
`docs/archive/monitoring/`. They describe historical decisions and unfinished proposals, not the
current source of truth. Current repository code and verification evidence take precedence over
stale descriptions. Preserve the working rules and permanent guardrails below when updating docs.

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

- **The testing log is immutable history.** Preserve [TESTING_LOG.md](docs/archive/phase1/TESTING_LOG.md) as-is; never silently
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
- The no-framework, raw-API pipeline is this project's founding choice. Explain and review
  any proposed orchestration framework before introducing it.
