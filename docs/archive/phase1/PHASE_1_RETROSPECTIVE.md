# Phase 1 Retrospective

Phase 1 built a working multi-agent system from scratch — three LLM agents (Claude Haiku, GPT-4o-mini, Gemini Flash) collaborating via shared history in round-robin conversation. No framework, no async, no database. Raw API calls and a Python list.

12 test sessions were run. The full details are in [TESTING_LOG.md](TESTING_LOG.md). This document summarizes the arc.

---

## What Worked

**The adapter pattern held up.** Three different SDKs with incompatible API contracts (Anthropic's separate system param, OpenAI's system-as-first-message, Gemini's GenerateContentConfig) were cleanly isolated behind a single `Agent.generate()` interface. ChatRoom never imported a provider SDK.

**Sequential orchestration was sufficient.** A simple for-loop over agents, appending to a shared list, produced genuine multi-agent collaboration. Agents developed emergent roles (Haiku as critic, Mini as executor, Flash as organizer) without explicit assignment. Every test produced a concrete deliverable — a poem, a design spec, a decision framework, a product positioning strategy.

**Memory persistence worked once the framing was right.** Per-agent JSON summaries loaded into the system prompt gave agents cross-session continuity. In the final retest, naming that took 7 rounds in Session 1 was confirmed in 2 rounds in Session 2, and agents spent the remaining time on new ground (user segmentation, pain point analysis, value proposition).

**Cost controls were reliable.** Per-agent token caps, budget gates, and silencing all functioned correctly. No runaway costs across 12 sessions.

---

## What Broke (and What Fixed It)

| Problem | Root Cause | Fix | Tests |
|---|---|---|---|
| Gemini 404 errors | Model deprecated (`1.5-flash` → `2.0-flash` → `2.5-flash`) + SDK deprecated (`google-generativeai` → `google-genai`) | Updated model and migrated SDK | 1 |
| Haiku fails on first turn | Anthropic rejects empty `messages=[]` | Seeded history with goal message | 1 |
| Crash on user pass | History ends on `assistant` turn; Anthropic requires `user` last | Injected `[User is observing]` placeholder | 3 |
| `NoneType` crash from Gemini | `response.text` can be `None` (safety filters) | Added null-check with descriptive error | 3 |
| Agents promise external actions | Personas didn't constrain what "actionable" means | Grounded personas: "actionable = decisions in this conversation" | 3 |
| Agents treat user as domain expert | No USER ROLE instruction in system prompt | Added conditional USER ROLE section (autonomous vs. interactive) | 4–5 |
| Memory re-debated instead of built upon | Passive framing: "Your memory from prior sessions" | Active framing: "Treat decisions below as settled — build forward" | 6–7 |
| Gemini degenerates to 1-token responses | Self-attribution: collapsed `model` turns looked like a monologue | Labeled messages with agent names: `[Haiku]: ...` | 8–10 |
| `TypeError` on `None` token count | `usage_metadata.candidates_token_count` can be `None` | Defaulted to `0` at extraction point | 8 |
| Memory not saved for silenced agents | `_shutdown()` retried the same failing API call | Fallback summary built from transcript context | 8 |

---

## Phase 1 Ceilings

These are structural limitations that cannot be fixed with prompt engineering or bug fixes. They define the scope of Phase 2.

### 1. Convergence Without Disagreement
All three LLMs are trained to be helpful and agreeable. Without asymmetric information or adversarial roles, they converge on the same position within 1–2 rounds and spend the remaining session elaborating a shared conclusion. The personas create different *styles* but not different *stances*. (Most visible in Test 5: a debate-framed goal produced zero debate.)

### 2. Post-Decision Looping
Agents lack a shared stopping signal. Once a decision is locked, they cycle through closure attempts: one declares "done," another asks "are we really done?", a third drifts into adjacent topics. 30–54% of session turns were spent in this loop across Tests 3–7. Haiku's persona mitigates it (pushes for closure), but can't eliminate it alone.

### 3. No External Action
Agents can discuss and decide, but cannot act. The "action hallucination" pattern (Test 3: Mini promised to create a GitHub repo three times) is a symptom of this — the conversation naturally reaches a point where the next step requires doing something, and the only thing agents can do is talk about doing it.

### 4. Flat Memory
Memory is a single summary string per agent. There's no structured recall ("what did we decide about the target user?"), no shared memory across agents, and no way to query past sessions selectively. The current approach works for 2-session continuity but won't scale to longer-running projects.

---

## Phase 2 Directions

Based on the ceilings above, Phase 2 should address:

**Tool access** — Give agents the ability to take real actions (web search, code execution, file creation). This requires a tool registry and a tool-use loop inside each provider's `generate()` method. The adapter pattern already isolates provider-specific logic, so the orchestration layer shouldn't need major changes.

**Structured stopping** — Introduce an explicit consensus mechanism so agents can formally signal "goal complete" rather than looping. Options range from simple (a special token or vote) to structured (a facilitator agent that monitors for convergence and calls the session).

**Adversarial or asymmetric roles** — To break the convergence problem, agents need reasons to disagree. This could mean assigning explicit positions ("argue for fine-tuning"), seeding agents with different context documents, or adding a devil's advocate persona that must challenge the majority.

**Richer memory** — Move from flat summary strings to structured memory (key decisions, open questions, action items) that can be queried and shared selectively. This is the prerequisite for multi-session projects where agents need to recall specific past decisions, not just a general summary.

---

*Phase 1 ran from 2026-02-28 to 2026-03-02 across 12 test sessions. All code, session logs, and detailed test analysis are in this repository.*
