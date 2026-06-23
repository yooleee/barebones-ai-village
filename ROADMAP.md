# AI Village — Roadmap

This document scopes future phases beyond Phase 2a. Each phase builds on the
previous one — later phases assume earlier infrastructure is in place.

---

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
