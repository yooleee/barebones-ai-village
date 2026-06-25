# AI Village — Roadmap

This document has two parts. The first records the **current research direction**: the
monitoring spine that now organizes the project. The second is the **capability roadmap**,
the original phase plan, which still holds but is now subordinate to the research spine
and supplies the infrastructure the research needs.

For the full design, read `AIVillage_ClaudeCode_Handoff.md` (direction and architecture)
and `AIVillage_Monitoring_Schema.md` (data structures). For how the direction lines up
against the code as it actually exists, read `RECONCILIATION.md`.

---

## Current research direction

AI Village is no longer only a multi-agent demo. It is the environment for a monitoring
system and a benchmark, framed in AI safety with AI security as a parallel concern. Three
layers give each other a reason to exist: the environment is the subject, the monitor is
the measurement that turns a demo into an experiment, and the benchmark is the
experimental design that uses the measurements to answer questions.

### Two research questions drive the current phase

1. **Independent versus tandem.** Give models the same task separately and together, and
   measure what changes. The sharp version compares multi-agent collaboration against a
   best-of-N sampling baseline, since best-of-N is the cheap baseline that collaboration
   must beat to justify its cost.
2. **Collaboration health.** Detect the behavioral pathologies the testing log documented
   (looping, false convergence, action hallucination, token collapse, and others). This
   is what the monitor measures.

### The five-layer architecture

The layers are kept separate on purpose. The separations are what keep the measurements
valid and are recorded as permanent guardrails in `CLAUDE.md`.

1. **AI Village (environment).** Gains run modes beyond the current collaborative mode:
   isolated, parallel-pooled, sequential-blind, plus parameters that vary information
   access and role assignment including adversarial roles.
2. **Session log (shared substrate).** Extends the current JSONL format. The log is the
   live monitor's history. Offline analysis is the same information viewed across many
   sessions, not a separate system.
3. **Monitor (measurement).** Detects behaviors at per-turn, per-round, and per-session
   granularity, emitting Yes/Maybe/No labels with evidence. Purely observational. Produces
   the same output whether or not feedback is routed back.
4. **Analysis (offline, multi-session).** Computes population-relative characterizations
   and the independent-versus-tandem comparisons. Valid only once there are enough
   sessions to tell signal from outlier.
5. **Routing (optional, separate).** Injects monitor output back into sessions for
   feedback-effect experiments. Keeping it separate is what keeps the monitor
   uncontaminated.

### Safety framing

Safety-relevant detections lead in any reporting. Quality-relevant detections are
secondary measurements that contextualize the safety findings. False convergence outranks
looping because false convergence undermines oversight while looping only wastes tokens.

### Sequenced next steps

The order matters. Earlier steps unblock later ones. The full detail is in the handoff.

1. **Update the project's documentation** to reflect this direction. (This step. See
   `RECONCILIATION.md`.)
2. **Reconcile and implement the schema.** Resolve the VERIFY markers, extend the log to
   the per-turn record, add the session-metadata record, store detections in a separate
   per-session file keyed by `session_id`.
3. **Build the structural detectors first** (token_collapse, dropout, looping, the
   structural signal for action_hallucination). Cheap, high-signal, no model needed.
4. **Build the judgment-tier detectors** (false_convergence, test_awareness, role_drift,
   premature_closure, confabulated_capability, and judgment confirmation for
   action_hallucination).
5. **Add run modes to AI Village** so agents can work the same task in isolation. This is
   what the independent-versus-tandem comparison needs.
6. **Build the analysis layer** once there are enough sessions, including the
   include-and-exclude-test-aware-sessions reporting.

The routing and intervention layers come after the monitor is reliable. The per-agent
virtual-machine direction and formal specification of collaboration health are separate
scoping conversations, not part of this sequence.

### A note on models

Per the decision recorded in `RECONCILIATION.md`, the project is moving off Google/Gemini
models because Google's APIs bill pay-as-you-go with no prepaid wallet ceiling. The code
still runs `gemini-2.5-flash` as the third agent. Whether to drop to two agents or swap in
a third prepaid-billing model is an open question and is a later, separately-scoped task.

---

## Capability roadmap

The phases below predate the research direction above. They remain valid as the
infrastructure plan, but they now serve the research spine rather than standing on their
own. Two connections are worth naming. Phase 4's safety-and-oversight layer and monitoring
dashboard are what the monitoring work formalizes and brings forward. Phase 3's shared
memory with access control is the prerequisite for the deferred
information-flow-inappropriateness detector. Each phase still builds on the previous one,
and later phases assume earlier infrastructure is in place.

## Phase 2b: Full Tool Use + Tool Registry

Replace the hardcoded two-tool setup with a proper tool registry.

- **Tool registry** (`village/tool_registry.py`) — a central place to register,
  discover, and dispatch tools. Each tool declares its name, description, schema,
  and implementation. Provider-specific schema formats are generated automatically
  from a single canonical definition.
- **New tools:**
  - Code execution (sandboxed Python) — agents can write and run small scripts
  - File I/O (create/read project files) — agents can produce artifacts
- **Multi-step tool loops** — agents can chain multiple tool calls per turn
  (current Phase 2a is single-step only)
- **Tool-use cost tracking** — integrate tool call token overhead into
  `CostController` so budget enforcement accounts for round-trip costs

---

## Phase 2c: Browser-Use — Real Web Browsing

Replace Tavily + Jina Reader with actual headless browser instances.

- **Playwright** or **`browser-use`** library — agents get real Chromium
  instances and can navigate, click, scroll, and read dynamic pages
- `browser-use` (60K+ GitHub stars) wraps Playwright with an LLM-control layer —
  agents issue natural language browsing commands rather than raw Playwright calls
- **Key considerations:**
  - Resource usage: ~100-200MB per browser instance
  - Bot detection: some sites block headless browsers
  - Async infrastructure: browser interactions are inherently async; the current
    synchronous orchestration loop would need adaptation
- **Why not now?** Tavily + Jina achieves the same information asymmetry goal
  with minimal setup. Browser-use is the right move once agents need to interact
  with dynamic content (forms, SPAs, authenticated pages).

---

## Phase 2d: Adversarial / Asymmetric Roles

Evaluate Phase 2a results first — does structured memory + web search naturally
produce disagreement? If convergence persists, add explicit mechanisms:

- **Devil's advocate role** — one agent must challenge the majority position
  each round, regardless of personal agreement
- **Asymmetric information seeding** — agents receive different context
  documents or background material before the session starts
- **Position assignment** — "you must argue for approach X" as a system
  prompt constraint, forcing genuine multi-perspective debate
- **4th agent option** — a dedicated facilitator/challenger with a distinct
  model and persona, rather than overloading an existing agent

---

## Phase 3: Scaling and Persistence

- **Vector-backed memory** — replace JSON files with embedding-based retrieval
  for selective recall across many sessions (current append-only JSON won't
  scale past ~20 sessions)
- **Shared memory with access control** — not all agents should see all shared
  state; some decisions may be scoped to subgroups
- **More agents (4-6)** with dynamic role assignment per session
- **Longer-running projects** spanning 10+ sessions with continuity
- **Session branching** — fork a session to explore two different directions
  in parallel, then compare outcomes

---

## Phase 4: Real-World Interaction (AI Village Parity)

- **External service interaction** — agents communicate with email, APIs,
  websites, and other real-world systems
- **Safety and oversight layer** — approval gates for external actions
  (human-in-the-loop for anything irreversible)
- **Monitoring dashboard** — observe agent behavior, memory evolution, and
  cost trends across sessions
- **Comparison framework** — systematic benchmarking against Phase 1 baselines
  to measure whether each phase actually improved agent collaboration quality

---

## Open Questions for Future Phases

- **When to introduce LangGraph?** Currently the raw for-loop orchestrator is
  simpler and easier to debug. Threshold: parallel agent execution, conditional
  routing, or complex multi-step tool chains that outgrow the loop pattern.
- **Should agents have different tool access?** E.g., only one agent can search,
  another can execute code — forced specialization creates natural information
  asymmetry and role differentiation.
- **How to handle agent self-model evolution?** The original AI Village experiment
  observed agents' understanding of their own nature changing over time. Our
  personal memory system captures *what* agents did, but not *how they see
  themselves* — this may matter for long-running multi-session arcs.
