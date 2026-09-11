# Testing Log

A running record of test sessions, discoveries, and the changes they prompted.
Each entry covers what was tested, what was observed, and what changed as a result.

---

## Test 1 — First Live Session
**Date:** 2026-02-28
**Goal:** *"Write a poem about ravens"*
**Session:** `session_20260228_165323.jsonl`

### Observations
- **5 rounds completed, 12 total turns.** All three agents participated, though turn counts varied: Haiku spoke 3 times, Mini 5, Flash 4. Agents naturally dropped out in later rounds as the poem converged — not due to silencing.
- **No agents silenced.** All stayed within token budget throughout.
- **Distinct collaboration roles emerged without explicit assignment.** Haiku acted as critic/quality gate (pushed back on process in round 2: *"You drafted a whole poem before we aligned on direction… it feels like three different poems."*). Mini acted as executor (drafted and revised the poem). Flash acted as orchestrator (proposed stanza-by-stanza review structure). This is the **emergent role differentiation** pattern — a useful signal that personas create stylistic differences even when agents converge on substance.
- **Mini and Flash addressed the user directly** (*"What do you think?", "Shall we…?"*) in most of their turns. Haiku never addressed the user — the only agent that correctly treated the session as agent-to-agent collaboration. This foreshadows the USER ROLE problem identified clearly in Tests 4–5.
- **No looping or stalling.** Each round made forward progress: round 1 generated a draft, round 2 unified the theme, round 3 refined language, rounds 4–5 polished and confirmed.
- **A complete poem was produced:**

> *With wings of shadow, soft, expansive,*
> *The raven glides, a keeper of secrets, profound and deep.*
> *In eyes of ember, lost tales take flight,*
> *Whispers of fate carve the edges of night.*
>
> *Crafting mischief with each cunning swoop,*
> *They snatch bright insights from the ground's own loop.*
> *Dance on the brink of dreams and despair,*
> *O, raven of midnight, draw wisdom from the air.*

### Token Usage

| Agent | Input | Output | Total | Turns |
|---|---|---|---|---|
| Haiku | 1,901 | 772 | 2,673 | 3 |
| GPT-4o-mini | 5,658 | 993 | 6,651 | 5 |
| Gemini Flash | 4,552 | 1,951 | 6,503 | 4 |
| **Total** | — | — | **15,827** | 12 |

### Bugs Found & Fixed
| Bug | Cause | Fix |
|---|---|---|
| Haiku silenced immediately | Anthropic API rejects `messages=[]` (empty list); Haiku goes first in round 1 | Seeded history with `"Let's get started. Our goal: {goal}"` before the loop |
| Gemini 404 errors | `gemini-1.5-flash` model retired | Updated to `gemini-2.0-flash`, then again to `gemini-2.5-flash` when 2.0 was also unavailable |

### Notes
- Provider API contracts differ more than expected: Anthropic treats system prompt as a separate parameter; OpenAI embeds it as the first message; Gemini uses a `GenerateContentConfig`. The adapter pattern absorbed all of this cleanly.
- The `google-generativeai` SDK was deprecated entirely during setup. Migrated to `google-genai` (new official SDK).
- Input tokens grew steeply across turns (172 → 2,007 per agent) as conversation history accumulated. This is expected but worth noting: for longer sessions, history windowing may become necessary.
- The most productive moment was Haiku's round 2 pushback — it forced the group to align on a single theme before continuing. Without it, the poem would have been three disconnected contributions glued together.

---

## Test 2 — Persona Differentiation

**Session:** `session_20260228_171123.jsonl`

The three participants differed in tone, structure and initial concerns but
converged on the same recommendation over five rounds. The public fixture
withholds the discussion and observer input.

### Token Usage

| Agent | Input | Output | Total | Turns |
|---|---|---|---|---|
| Haiku | 9,439 | 1,630 | 11,069 | 5 |
| GPT-4o-mini | 9,615 | 1,201 | 10,816 | 5 |
| Gemini Flash | 11,025 | 2,380 | 13,405 | 5 |
| **Total** | — | — | **35,290** | 15 |

### What This Reveals
- **Persona differentiation works at the style level** (tone, structure, which concerns get raised first) but **not at the stance level**. All three LLMs are trained to be helpful and agreeable — they naturally converge toward the same reasonable position. The personas create different *voices* but not different *conclusions*.
- Without asymmetric information (each agent knowing something others don't) or adversarial role assignment ("you must argue pro"), convergence is the default. This is a fundamental Phase 1 limitation, not a bug.
- The user's clarifying inputs (rounds 2–3) triggered synchronized pivots — all three agents adjusted simultaneously. This suggests user messages have an outsized influence on agent behavior, reinforcing why the USER ROLE problem matters.
- Gemini Flash consumed ~20% more tokens than the other two agents, consistently producing the longest responses. This has cost implications for longer sessions.

### Changes Made
None — this was informational. Noted as a Phase 1 limitation.

---

## Test 3 — Collaborative Design Task
**Date:** 2026-02-28
**Goal:** *"Design a minimal Python CLI habit tracker with streak tracking"*
**Session:** `session_20260228_171829.jsonl`

### Observations
- **8 rounds completed, 19 total turns.** Haiku: 6 turns, Mini: 6 turns, Flash: 1 turn. The session was effectively a two-agent conversation after round 1.
- **Flash silenced after round 1** (only 1,202 tokens used — well below the 20,000 cap). Cause: `response.text` returned `None` from Gemini SDK (likely a safety filter). Three consecutive `NoneType` failures triggered error-based silencing. This removed the group's only agent with an explicit "organize and summarize" role, which made the subsequent standoff worse.
- **All agents addressed the user directly.** Haiku asked *"What's your use case here?"*, Mini solicited *"Thoughts?"* and *"Any additional thoughts before we finalize?"*, Flash asked *"Are we all aligned?"*. Later, Mini even tried to delegate work to the user: *"Who's up for writing `load_habits()`?"*
- **The "action hallucination" pattern was fully on display.** Mini promised to create a GitHub repo three separate times across rounds 6–8 (*"I'm going to take the plunge and create that GitHub repo right now"*, *"I'll create the repo immediately and share it"*). No repo was ever created — LLM agents cannot perform external actions. Haiku correctly identified the loop: *"Stop. Nobody's writing code yet."* But Mini kept doubling down on promises rather than acknowledging the structural impossibility.
- **The Haiku/Mini standoff ran from rounds 5–8.** Dynamic: Haiku pushed for execution (*"Are we committing to code today?"*) → Mini promised action (*"I'll handle `load_habits()`"*) → action never materialized → Haiku escalated (*"We've stalled"*) → Mini promised again → repeat. Neither agent could break the impasse. The user ended the session manually in round 8.
- **Despite the standoff, 5 concrete design decisions were made:** JSON storage at `~/.habits/`, data model (habits + logs), four CLI commands (`add`, `log`, `status`, `delete`), streak tracking + weekly completion metric, offline-first (zero setup). A junior developer could implement this spec in 3–4 hours — the design was ~80% complete.
- **What was missing:** weekly completion calculation method, error handling, date/timezone handling, and any actual code. These are decisions that only emerge through implementation, which is exactly what Haiku was pushing for.

### Token Usage

| Agent | Input | Output | Total | Turns |
|---|---|---|---|---|
| Haiku | 9,792 | 1,503 | 11,295 | 6 |
| GPT-4o-mini | 10,293 | 949 | 11,242 | 6 |
| Gemini Flash | 701 | 501 | 1,202 | 1 |
| **Total** | — | — | **23,739** | 13 |

### Bugs Found & Fixed
| Bug | Cause | Fix |
|---|---|---|
| `NoneType` crash in GeminiAgent | `response.text` can be `None` (safety filter / empty response); passed directly to regex | Added null-check in `GeminiAgent.generate()` — raises descriptive `ValueError` caught by retry loop |
| `list index out of range` on user pass | History ended on `assistant` turn; Anthropic rejects this | Injected `[User is observing this round]` placeholder message on empty input |
| Session continues after all agents silenced | No check existed after agent turns | Added early-exit check — session ends gracefully before prompting user |

### Persona Changes
The standoff revealed an **action hallucination** pattern: agents promise external actions (file creation, GitHub repos) that are impossible inside a text conversation. Root cause is that the personas didn't constrain what "actionable" means.

Updated all three personas in `config.yaml`:
- **Haiku:** Added — *"'Actionable' means a concrete decision or design choice the group can agree on in this conversation — not external work like writing code or creating repositories. After 3+ rounds on the same point, push for a final call."*
- **Mini:** Added — *"Work only within this conversation — never promise to take external actions like creating files, writing code elsewhere, or building things outside the chat. Propose concrete decisions the group can agree on here and now."*
- **Flash:** Added — *"When you notice the group has been circling the same point for multiple rounds without deciding, call it out explicitly, state what has already been settled, and force a choice on what remains open. Drive toward closure."*

### What This Reveals
This is the first session where the **design-by-committee execution cliff** became visible. The agents excelled at collaborative architecture and requirements refinement, but once implementation became the next logical step, the conversation broke down:
1. Haiku correctly diagnosed the loop and demanded commitment.
2. Mini made repeated promises without the ability to execute (fundamental LLM constraint — agents can generate text, not perform actions).
3. Flash's absence (silenced by errors) removed the natural mediator/closer.
4. The user had to intervene to end the session.

The fix (persona grounding) addresses the *symptoms* — agents will stop promising repos. But the underlying limitation is structural: Phase 1 agents can only discuss and decide, not act. This is acceptable for the current design scope.

### Notes
- Token cap was raised from 5,000 → 20,000 per agent after observing Haiku exhaust its budget in ~3 turns in Test 1. Input tokens grow each round as conversation history accumulates.
- Flash being silenced early is a reliability concern. A single agent's NoneType errors shouldn't degrade the entire group dynamic. A future improvement could be graceful degradation: if one agent is silenced, redistribute its role traits (e.g., closure-driving) to remaining agents via prompt injection.

---

## Test 4 — Goal Update Mid-Session
**Date:** 2026-02-28
**Goal:** *"Discuss approaches to chunking text for a RAG pipeline"* → updated mid-session to *"Focus only on chunking strategies for code, not prose"*
**Session:** `session_20260228_175440.jsonl`

### Observations
- **9 rounds completed, 29 total turns.** No agents silenced. All three participated throughout — the longest uninterrupted session so far.
- **Goal change worked correctly.** The update happened between rounds 2 and 3. All three agents pivoted immediately in the same round, narrowing from general RAG chunking to code-specific strategies. No agent referenced the old goal after the update. Gemini Flash introduced AST (Abstract Syntax Tree) parsing as the primary approach — the other two adopted it within the same round.
- **Agents heavily treated the user as a domain expert.** This was the most severe instance of the USER ROLE problem. Agents asked **18+ clarifying questions** across the session (*"What's your document type?", "What have you already tried?", "Who's working on this pipeline?", "Does this chunking strategy meet your needs?"*). The user provided only one input (the goal update). Agents received zero answers to their questions but kept asking — the conversation stalled not because agents ran out of ideas, but because they were waiting for validation that never came.
- **A concrete chunking strategy was locked by round 5:**
  - **Primary unit:** function/method level, identified via AST parsing
  - **Included context:** docstrings, type hints, immediate imports
  - **Overlap:** none (code doesn't benefit from overlap like prose does)
  - **Fallback:** class-level chunks for trivially small functions
- **Rounds 5–9 were a stalled validation loop.** Agents had already converged on a decision but kept asking *"Does this work?"* and *"Does this align with your query types?"* — questions directed at a user who was only observing. By round 9, Haiku explicitly declared: *"We're done here until the team shows up."* The session ended in acknowledged deadlock, not consensus closure.
- **Despite the stall, this was the highest-quality technical output so far.** The chunking recommendation is implementable, well-scoped, and grounded in real tradeoffs. The retrieval strategy (embedding + metadata, hybrid search, re-ranking) was discussed but not finalized.

### Token Usage

| Agent | Input | Output | Total | Turns |
|---|---|---|---|---|
| Haiku | 20,234 | 2,167 | 22,401 | 9 |
| GPT-4o-mini | 19,457 | 1,136 | 20,593 | 9 |
| Gemini Flash | 21,234 | 1,954 | 23,188 | 9 |
| **Total** | — | — | **66,182** | 27 |

### What This Reveals
The system prompt contained no instruction about the user's role. Without that context, all three LLMs defaulted to their training behavior: "helpful assistant awaiting user clarification." This caused a specific failure mode — **stalled orchestration** — where agents have a good answer but won't commit to it because they're waiting for external validation from a user who isn't participating.

This is a prompt engineering issue, not a code bug. The intended design is that the user is a light-touch observer who may occasionally redirect — not a collaborator with domain knowledge to provide. The 18+ unanswered clarifying questions make this the clearest evidence that USER ROLE instructions are necessary.

### Changes Made
Added a `USER ROLE` instruction to `_build_system_prompt()` in `village/agent.py`, embedded inside the FORMAT section (the last section of the system prompt) for maximum recency effect:

> *"A human observer may occasionally send a brief message to redirect the conversation or add a constraint. They are NOT a collaborator or domain expert. Do not ask them questions or wait for their input. Make all decisions among the agents."*

A standalone section placed earlier in the prompt was tested and found insufficient — all three models ignored it. Merging it into the final section leverages the **prompt recency effect**: instructions closer to the end of the system prompt have a stronger influence on model behavior.

### Notes
- This session produced a Phase 1 pattern worth naming: **stalled orchestration**. Agents converge on an answer (rounds 1–5) then enter a validation loop waiting for external input (rounds 5–9). The fix is twofold: (1) tell agents the user isn't a collaborator (USER ROLE), and (2) tell agents to make assumptions and move forward rather than asking questions into the void.
- Token usage was the highest of any session so far (66K total). Gemini Flash approached the 20,000 cap (~23,188). For 9-round sessions, the current cap may need adjustment.
- Improvement over Test 3: agents reached a concrete, implementable conclusion *before* the stall began. Test 3's standoff produced promises but no decisions. Test 4's stall happened after the decision was already locked — frustrating but less harmful.

---

## Test 5 — Fine-Tuning vs. Prompting Debate
**Date:** 2026-02-28
**Goal:** *"Discuss whether fine-tuning a small model is always better than prompting a large model"*
**Session:** `session_20260228_211451.jsonl`

### Observations
- **7 full rounds completed.** All three agents participated throughout — no silencing, no API errors.
- **Unanimous consensus by round 1.** All three agents independently arrived at the same answer ("No, it depends on context") and never deviated. Rounds 2–7 were elaboration, not debate.
- **Agents addressed the user directly.** Haiku, Mini, and Flash all asked the user clarifying questions in rounds 1–4 (*"Should we scope this?", "Are we looking at certain model sizes?", "Are we focusing on a particular type of task?"*). None were answered. This confirms the USER ROLE problem identified in Test 4 was still present during this session.
- **Soft stall in rounds 3–4.** Agents built increasingly detailed decision frameworks without converging on a stopping point. Haiku broke the loop in round 5 with *"Stop. We're optimizing a framework nobody's actually going to use."*
- **Strong conclusion quality.** Final output was a defensible decision rule: *default to prompting a large model; override to fine-tuning if sub-100ms latency required, OR inference volume makes API costs exceed self-hosting, OR data cannot leave your infrastructure.* Supported by a concrete cost model (GPT-4o at $420/month vs. Mistral fine-tuning at $720/month for 10K tickets).

### What This Reveals — Phase 1 Limitation: No Genuine Disagreement
This is the clearest demonstration yet of the **convergence problem**. The goal was framed as a debate ("is fine-tuning *always* better?"), but all three agents took the same position immediately and never challenged each other. The session produced a high-quality answer, but not through debate — through collaborative elaboration of a shared conclusion.

**Why this happens:** All three LLMs are trained to be helpful and agreeable. Without asymmetric information (each agent knowing different facts), adversarial role assignment (one agent forced to argue "pro"), or explicit debate framing in the system prompt, convergence is the default behavior. The personas create stylistic differences (Haiku is terse, Mini is creative, Flash is structured) but not substantive disagreement.

**What would be needed to fix it (Phase 2+):**
- Assign agents explicit positions ("You must argue that fine-tuning is always better")
- Seed agents with different context documents (one sees cost data, another sees latency benchmarks)
- Add a "devil's advocate" persona that must find weaknesses in the majority position

### Token Usage

| Agent | Input | Output | Total |
|---|---|---|---|
| Haiku | 1,035 | 295 | 1,330 |
| GPT-4o-mini | 5,527 | 144 | 5,671 |
| Gemini Flash | ~9,939 | ~1,316 | ~11,255 |
| **Total** | — | — | **~18,256** |

### Changes Made
None — this was a diagnostic session. The USER ROLE issue was already identified in Test 4 and the fix was pending at this point. The convergence limitation is architectural (Phase 1 ceiling), not a bug.

---

## Test 6 — Memory Persistence (Session 1 of 2)
**Date:** 2026-03-01
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"*
**Session:** `session_20260301_214651.jsonl`

### Observations
- **10 rounds completed.** Haiku and Mini dominated; Gemini Flash participated minimally after round 1 (only 2 substantive turns).
- **Agents addressed the user directly in early rounds.** All three asked clarifying questions in rounds 1–2, treating the user as a collaborator. Same pattern as Tests 4 and 5. (This session ran before the USER ROLE fix was implemented.)
- **Decision locked by round 7.** Haiku forced closure: *"This is round 3 on naming. Time to ship. I'm calling it: Runbook."*
- **Post-decision loop in rounds 8–10.** After Haiku declared "Session closed" twice, Mini reopened the conversation by pivoting to feature roadmaps and marketing — topics outside the stated goal. Flash echoed with confirmation-seeking questions. ~30% of the session was spent after the decision was already made.

### Decisions Locked In

| Element | Decision |
|---|---|
| Product name | **Runbook** |
| Tagline | *"Your experiments. Your server. One record."* |
| Target user | Academic and research labs |
| Positioning | Self-hosted, open-source, reproducibility-first, no vendor lock-in |
| Tone | Minimal, operational — no marketing hype |

### What This Reveals
The session was productive — a concrete decision was reached — but the **post-decision looping** is a recurring pattern (also seen in Tests 3 and 4). The root cause is that agents lack a shared stopping signal. Haiku's persona drives toward closure, but Mini's persona opens new threads, and there's no mechanism for the group to formally agree "the goal is complete."

### Token Usage

| Agent | Total Tokens | Turns |
|---|---|---|
| Haiku | ~21,853 | 9 |
| GPT-4o-mini | ~22,714 | 10 |
| Gemini Flash | ~1,946 | 2 |
| **Total** | **~46,513** | 21 |

### Changes Made
None during this test. Memory was saved for the follow-up session (Test 7).

---

## Test 7 — Memory Persistence (Session 2 of 2)
**Date:** 2026-03-01
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"* (same as Test 6)
**Session:** `session_20260301_214956.jsonl`

### Observations
- **10 rounds completed — same as Test 6.** Memory did not accelerate the conversation. Agents took the same number of rounds to reach the same conclusion.
- **Agents did reference prior memory — but re-debated it anyway.** Mini opened with *"Based on our focus on self-hosting and reproducibility…"* (language from the Test 6 summary), but then the full positioning debate restarted from scratch. No agent said "we already decided this" or skipped steps.
- **Final decision was nearly identical to Test 6.** Name: Runbook. Tagline refined slightly (*"Your experiments. Your server. One record."*). Target, positioning, and tone unchanged. ~95% re-hash, ~5% refinement.
- **Loop started earlier and lasted longer.** Rounds 5–10 (6 rounds, ~54% of the session) were spent cycling through closure attempts. Pattern: one agent declares "done" → another asks "are we really done?" → re-confirmation → drift into new topics → repeat.
- **No agents addressed the user.** All utterances used collective pronouns ("we", "our group"). This is the correct behavior — but this session ran with `user_input_enabled: false`, so no user messages were injected at all.

### What This Reveals — Memory Framing Problem
Memory *loaded* correctly (agents had access to Test 6 summaries), but the system prompt framed it as passive context: `"YOUR MEMORY FROM PRIOR SESSIONS: …"`. Agents treated this as background information to re-evaluate rather than settled decisions to build on. The result: a full re-deliberation that converged on the same answer, wasting tokens and time.

This is a **prompt engineering problem**, not a code bug. The memory system works (load/save is correct), but the framing doesn't instruct agents to treat prior conclusions as decided.

### Comparison: Test 6 vs. Test 7

| Metric | Test 6 (no memory) | Test 7 (with memory) |
|---|---|---|
| Rounds to decision | 7 | 7 (no improvement) |
| Total rounds (including loop) | 10 | 10 |
| Total tokens | ~46,513 | ~68,568 (47% more) |
| Final name | Runbook | Runbook |
| Final tagline | *"Your experiments. Your server. One record."* | *"Your experiments. Your server. One record."* |
| New insights produced | — | Minor tagline wording change |
| Looping rounds | 3 (rounds 8–10) | 6 (rounds 5–10) |

The higher token count in Test 7 is explained by memory content being injected into every system prompt (adding ~200 tokens per turn × 28 turns ≈ 5,600 extra tokens), plus the longer looping tail.

### Changes Made After Tests 5–7

Two prompt engineering changes were implemented in `village/agent.py` → `_build_system_prompt()`:

**1. Memory framing (addresses Test 7 re-debating problem):**
- Before: `"YOUR MEMORY FROM PRIOR SESSIONS: {memory}"`
- After: `"PRIOR SESSION MEMORY (treat decisions below as settled — build forward, do not re-debate): {memory}"`
- Rationale: Passive framing let agents treat prior conclusions as open questions. Active framing explicitly tells them to build forward.

**2. USER ROLE instruction (addresses Tests 4, 5, 6 user-addressing problem):**
- Conditional on `user_input_enabled` flag (added as a new config option):
  - When `True`: *"A human observer may occasionally send a brief message to redirect the conversation or add a constraint. They are NOT a collaborator or domain expert. Do not ask them questions or wait for their input."*
  - When `False`: *"IMPORTANT: There is no active user in this conversation. Messages marked as 'user' are system placeholders. Do not ask questions to the user, do not wait for user input, and do not reference the user."*
- Embedded inside the FORMAT section (the last section of the system prompt) for maximum recency effect. A standalone section placed earlier was tested and found insufficient — all three models ignored it.

Both changes were validated in Tests 8–10 (see below).

---

## Tests 8–10 — Debugging Gemini Flash Silencing
**Date:** 2026-03-02
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"* (memory persistence retest, but Gemini kept failing)
**Sessions:** `session_20260302_012502.jsonl`, `session_20260302_143642.jsonl`, `session_20260302_160043.jsonl`, `session_20260302_160807.jsonl`

### Observations
These sessions were not full tests — they were iterative debugging runs targeting Gemini Flash's recurring silencing. Each run applied a different fix hypothesis and observed whether Flash survived past round 3.

**Test 8** (`session_20260302_012502`): Flash produced **0 turns in 10 rounds** — completely absent. The retry loop caught all failures and silenced it immediately. This was the worst Gemini failure to date.

**Test 9** (`session_20260302_143642`): Flash participated in 2 of 3 rounds before the session was cut short. Error message: `Gemini returned no text content (finish_reason: FinishReason.STOP)`.

**Test 10** (`session_20260302_160807`): The most diagnostic session. Flash participated in rounds 1–5 with a clear degeneration pattern:

| Round | Flash Output Tokens | Content |
|---|---|---|
| 1 | 357 | Full structured response with `[THINKING]`/`[MESSAGE]` format |
| 2 | 460 | Full response, drove toward closure |
| 3 | **1** | `---` (a markdown horizontal rule — effectively nothing) |
| 4 | **22** | *"If we don't decide now, we risk circling back, so let's move forward and choose."* |
| 5 | **16** | *"Let's confirm our path and close this discussion within the next two minutes."* |
| 6+ | silenced | Three consecutive `None` responses triggered error-based silencing |

### Root Cause: The Self-Attribution Problem

The degeneration pattern was caused by the interaction of two design decisions:

1. **Role collapsing for Gemini.** Gemini's API requires strict `user`/`model` alternation. Our shared history has 3 consecutive `assistant` messages per round (one per agent). To satisfy the API, `_collapse_consecutive_roles()` merged them into a single `model` turn. But the merged content was **unlabeled** — Gemini couldn't distinguish its own prior contributions from other agents'.

2. **No agent attribution in shared history.** Messages entered the history as bare `{"role": "assistant", "content": "..."}` with no indication of which agent wrote them. After collapsing, a single `model` turn contained ~2,000 characters of analysis that Gemini interpreted as its own prior output.

**The result:** By round 3, Gemini saw what looked like a monologue it had already delivered — 5,700+ characters of positioning analysis, name categorization, and evaluation criteria, all attributed to `model` (itself). The rational response was to wind down: it "already said everything." The responses degenerated from full analyses (357–460 tokens) to minimal closure attempts (1–22 tokens) to nothing.

**This also explains the looping problem for Haiku and Mini.** While those providers are lenient about consecutive same-role messages (no collapsing needed), they still couldn't distinguish their own prior messages from others'. This made it harder to track "did I already make this point, or did someone else?" — contributing to the repetitive looping observed in Tests 3–7.

### Fixes Applied (Iteratively During These Tests)

| Fix | File | Purpose |
|---|---|---|
| `_collapse_consecutive_roles()` | `agent.py` | Merge consecutive same-role messages for Gemini API compliance |
| `_build_gemini_diagnostic()` | `agent.py` | Dump full response structure (candidates, safety ratings, usage, conversation shape) on empty responses |
| `or 0` null-safety on token counts | `agent.py` | Prevent `TypeError` when `usage_metadata.candidates_token_count` is `None` |
| Prompt section reordering | `agent.py` | Move USER ROLE before FORMAT so format instruction has maximum recency (Gemini lost `[THINKING]/[MESSAGE]` structure when FORMAT wasn't last) |
| `_build_fallback_summary()` | `chat_room.py` | Save a transcript-based fallback memory for error-silenced agents instead of attempting another API call that will fail |
| **Agent labeling in shared history** | `chat_room.py` | Prefix each message with `[AgentName]:` so all agents (especially Gemini after collapsing) can distinguish who said what |

The agent labeling fix was the critical one. It resolved both the Gemini degeneration (by making collapsed `model` turns read as a multi-agent discussion, not a monologue) and contributed to reducing the looping problem for Haiku/Mini (by making attribution visible in the conversation).

### What This Reveals
The **shared-memory attribution problem** is fundamental to multi-agent systems with a single conversation history. When multiple agents write to the same history and all messages carry the same `role` tag, no agent can distinguish its own contributions from others'. The consequences are provider-specific:
- **Gemini Flash** (strict role alternation → collapsed messages) → self-attribution → degeneration → silencing
- **Haiku/Mini** (lenient about roles, no collapsing) → can't track own contributions → repetition → looping

The fix — labeling messages at the point of insertion into shared history — is the simplest form of what production multi-agent systems do. More sophisticated approaches include per-agent message filtering or structured message objects with metadata.

---

## Test 11 — Memory Persistence Retest (Session 1 of 2)
**Date:** 2026-03-02
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"*
**Session:** `session_20260302_203939.jsonl`

### Observations
- **9 rounds completed, 25 total turns.** All three agents participated throughout — **no silencing, no API errors, no degenerate responses.** This is the first session since Test 5 where Gemini Flash survived the full session.
- **Gemini Flash produced substantive responses in every round.** Output tokens per turn ranged from 90–290, consistent with Haiku and Mini. No degeneration pattern. The agent labeling and role collapsing fixes resolved the issue.
- **No agents addressed the user.** All communication was agent-to-agent. The autonomous mode USER ROLE instruction worked correctly.
- **Decision locked by round 7:** Name: **Experiment Replay**, Tagline: *"Your past experiments, just a click away."*, Core problem: reproducibility.
- **Mild looping in rounds 8–9** as agents discussed next steps (personas, positioning) before the session ended. Less severe than Tests 6–7 — agents were exploring new ground rather than re-confirming settled decisions.

### Token Usage

| Agent | Input | Output | Total | Turns |
|---|---|---|---|---|
| Haiku | 18,595 | 1,671 | 20,266 | 8 |
| GPT-4o-mini | 21,590 | 1,017 | 22,607 | 9 |
| Gemini Flash | 19,566 | 1,473 | 21,039 | 8 |
| **Total** | — | — | **63,912** | 25 |

### Changes Made
None during this test. Memory saved for Session 2.

---

## Test 12 — Memory Persistence Retest (Session 2 of 2)
**Date:** 2026-03-02
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"* (same as Test 11)
**Session:** `session_20260302_210617.jsonl`

### Observations
- **9 rounds completed, 25 total turns. No agents silenced.** Gemini Flash again participated fully — the fix is stable across sessions.
- **All three agents referenced prior session memory in round 1.** Haiku opened with: *"Hold on — we've already done this work. In our last session, we identified reproducibility as the core pain point and locked in: Name: Experiment Replay. Tagline: 'Your past experiments, just a click away.' Are we revisiting this decision because something changed, or should we confirm and move forward?"* Flash confirmed immediately: *"Haiku is correct. Our prior session concluded with the decision to use 'Experiment Replay'…"*
- **Mini briefly tried to reopen naming** (proposing "Experiment Nexus", "Insight Tracker") in round 1. Haiku shut it down in round 2 with a binary choice: *"Path A: 'Experiment Replay' stands. We move on. Path B: Something changed. State what."* Mini accepted by round 2: *"If 'Experiment Replay' and the tagline resonate, then I suggest we keep them and move forward!"*
- **Naming was settled in 2 rounds (vs. 7 in Session 1).** The remaining 7 rounds were spent on **new ground** that Session 1 never reached:
  - **Primary user segment:** Corporate data science teams (locked round 5)
  - **Core pain point:** Model Validation Bottleneck (locked round 7)
  - **Value proposition:** Full positioning statement drafted and refined (rounds 8–9)
- **No user-addressing.** All agents used collective pronouns throughout.

### Comparison: Test 11 vs. Test 12 (and vs. Original Tests 6–7)

| Metric | Test 6/7 (original) | Test 11 (retest S1) | Test 12 (retest S2) |
|---|---|---|---|
| Rounds to lock name | 7 | 7 | **2** (71% faster) |
| Gemini rounds participated | 2 of 10 | **8 of 9** | **8 of 9** |
| Agents silenced | Flash (Test 6) | None | None |
| Re-debated settled decisions? | Yes (95% re-hash) | N/A (first session) | **No** — confirmed in 2 rounds, moved forward |
| New ground covered in S2 | Minor tagline tweak | N/A | User segment + pain point + value prop |
| Total tokens (S2) | ~68,568 | N/A | **69,676** (similar budget, 3x the output) |
| Memory summaries quality | Generic placeholders | Detailed, decision-specific | Detailed, references prior session |

### Memory File Quality

All three agents produced detailed, decision-specific summaries at session end:

- **Haiku:** *"We confirmed 'Experiment Replay'… I pushed the group to stop rehashing… locked corporate data science teams as primary user… Model Validation Bottleneck as core pain point… My core contribution was enforcing decision velocity and refusing circular debate."*
- **Mini:** *"We confirmed the name and tagline, established corporate data science teams as primary user, identified the Model Validation Bottleneck… the session was productive and collaborative."*
- **Flash:** *"We began by confirming our prior decision… then methodically established Corporate Data Science Teams… My contribution focused on summarizing agreements, prompting decisions, and guiding toward closure."*

All files have `session_count: 2`.

### What This Validates
The memory persistence system now works as designed. The combination of three fixes — memory framing ("treat as settled"), agent labeling (attribution in shared history), and the Gemini role-collapsing fix — produced the intended behavior:
1. **Agents remember prior sessions** and reference them explicitly in round 1.
2. **Settled decisions are not re-debated.** When one agent (Mini) tried to reopen naming, the others shut it down within one round.
3. **Sessions build forward.** Session 2 covered user segmentation, pain point analysis, and value proposition — topics Session 1 never reached.
4. **Gemini Flash participates fully** across both sessions with no degeneration.

---

---

# Phase 2a Testing Plan

Phase 2a introduced three features: structured stopping (`[COMPLETE]` vote), structured memory (personal + shared JSON), and web search (Tavily + Jina Reader). This testing plan validates each feature individually and in combination, while providing a direct comparison to Phase 1 baselines.

**Setup notes:**
- Memory files cleared before Test 13 (Phase 1 data preserved in `logs/phase_1/`)
- Session logs now write to `logs/phase_2a/` (configurable via `config.yaml` → `log_phase`)
- Test pollution bug fixed: pytest no longer writes to real `data/memory/`
- 90 unit tests passing before live testing begins

## Key Metrics to Track (Every Test)

| Metric | What It Measures | Phase 1 Baseline |
|--------|-----------------|-----------------|
| Rounds to decision | Efficiency — how fast agents converge | 7 rounds (Tests 6, 11) |
| Looping rounds (post-decision) | Structured stopping effectiveness | 30-54% of turns wasted (Tests 3-7) |
| Early exit via `[COMPLETE]`? | Whether agents use the voting mechanism | N/A (new feature) |
| Rounds completed / max_turns | Session utilization | Usually hit max_turns |
| Agents silenced | Gemini stability | Flash silenced in 4/12 Phase 1 tests |
| User-addressing instances | USER ROLE instruction adherence | 0 after Test 7 fix |
| Token usage per agent | Cost and balance across providers | Gemini ~20% higher |
| Memory file quality | Structured summary parsing | N/A (new schema) |
| Web search invocations | Tool use frequency | N/A (new feature) |
| Genuine disagreement instances | Convergence ceiling progress | 0 in Phase 1 |

---

## Tier 1: Baseline Replication (Tests 13-15)

Repeat Phase 1 test scenarios with Phase 2a code. Web search OFF. Goal: establish a direct comparison — do structured stopping and structured memory alone improve session quality?

### Test 13 — Baseline: Creative Task
**Goal:** *"Write a poem about ravens"* (same as Test 1)
**Config:** `web_search_enabled: false`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Do agents use `[COMPLETE]` to end early once the poem is done?
- Compare rounds used vs. Test 1's 5 rounds
- Compare total tokens vs. Test 1's 15,827
- Does the poem quality differ with the new system prompt sections?

### Test 14 — Baseline: Debate Task
**Goal:** *"Discuss whether fine-tuning a small model is always better than prompting a large model"* (same as Test 5)
**Config:** `web_search_enabled: false`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Test 5 had unanimous consensus by round 1 and no debate. Does anything change?
- Does `[COMPLETE]` prevent the post-decision elaboration loop (Test 5 ran 7 full rounds)?
- This is the hardest test for convergence — if structured memory alone doesn't help here, that's expected (the hypothesis is that web search creates information asymmetry)

### Test 15 — Baseline: Design Task
**Goal:** *"Design a minimal Python CLI habit tracker with streak tracking"* (same as Test 3)
**Config:** `web_search_enabled: false`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Test 3 had Flash silenced after round 1 (NoneType bug, now fixed) and an action hallucination loop. Are both resolved?
- Does `[COMPLETE]` end the session once the design spec is locked?
- Compare design completeness: Test 3 produced 5 decisions but got stuck on execution promises

---

## Tier 2: Structured Memory (Tests 16-18)

Multi-session sequences that test whether structured memory (personal reflections + shared decisions) produces genuine session-over-session improvement. Web search OFF to isolate memory effects.

### Test 16 — Memory Session 1 of 2: Naming Task
**Goal:** *"Brainstorm names and taglines for a tool that helps ML researchers track experiments"* (same as Tests 6/7 and 11/12)
**Config:** `web_search_enabled: false`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Direct comparison to Test 11 (Phase 1 Session 1 with same goal)
- Does `[COMPLETE]` cut the post-decision loop that consumed 30% of Test 11?
- Quality of structured memory files after shutdown: do `my_contributions` fields differ meaningfully between agents?
- Are `shared.json` decisions captured correctly via 3-pass consensus extraction?

### Test 17 — Memory Session 2 of 2: Same Goal
**Goal:** Same as Test 16
**Config:** Same as Test 16
**What to watch:**
- **The key comparison:** Test 12 (Phase 1) confirmed name in 2 rounds with flat memory. Does structured memory match or beat this?
- Do agents reference both shared decisions AND personal reflections?
- Do `open_questions` from Test 16 get picked up as discussion seeds?
- Does the session cover new ground beyond what Test 16 decided?
- Compare `my_contributions` across agents — are they diverging? (addresses convergence ceiling)

### Test 18 — Memory Session 3: New Goal, Same Context
**Goal:** *"Design the onboarding experience for the experiment tracking tool we named in our previous sessions"*
**Config:** `web_search_enabled: false`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Can agents build on prior decisions WITHOUT re-debating the name/tagline?
- This tests whether `memory_history_window: 3` correctly renders past sessions
- First test of cross-goal memory continuity (all prior tests reused the same goal)
- Quality of design output — does having prior context produce a richer starting point?

---

## Tier 3: Web Search + Full Feature Stack (Tests 19-22)

All features enabled. Tests vary in complexity to measure how task difficulty affects web search usage.

### Test 19 — Simple Topic with Web Search
**Goal:** *"Discuss the best Python web framework for a small team building a REST API in 2026"*
**Config:** `web_search_enabled: true`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Do any agents call `web_search`? For a familiar topic, they may not feel the need
- If they do search: what queries do they use? Do the results influence their reasoning?
- Compare agent positions: do different search results create information asymmetry?
- Baseline for web search frequency on a "soft" topic

### Test 20 — Specific/Technical Topic with Web Search
**Goal:** *"Compare the performance and cost tradeoffs of serving Llama 3.3 70B vs Mixtral 8x22B for a production chatbot application"*
**Config:** `web_search_enabled: true`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- This topic requires current benchmarks and pricing data that models may not have from training. Agents should be more likely to search
- Do agents search for different things? (e.g., one looks up benchmarks, another looks up pricing)
- Does `read_url` get used as a follow-up to `web_search`?
- Quality of the comparison: is it grounded in specific numbers from search results, or generic?
- Compare search frequency to Test 19 — does topic specificity increase tool use?

### Test 21 — Cutting-Edge Topic with Web Search
**Goal:** *"Evaluate whether Google's latest Gemini model or Anthropic's latest Claude model is better suited for agentic coding tasks, based on recent benchmarks and developer feedback"*
**Config:** `web_search_enabled: true`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- This topic is maximally current — models' training data is unlikely to have the latest benchmarks
- **Potential bias test:** agents are running ON these models. Do they show bias toward their own provider?
- Highest expected search frequency — measure and compare to Tests 19-20
- Does information from searches create genuine disagreement between agents?
- This is the strongest test of the Phase 2a hypothesis: does web search break the convergence pattern?

### Test 22 — Multi-Session with Web Search (Session 2)
**Goal:** Same as Test 20 (or whichever Tier 3 test produced the most interesting results)
**Config:** `web_search_enabled: true`, `user_input_enabled: false`, `max_turns: 10`
**What to watch:**
- Do personal memory reflections from Session 1 reference search results?
- Do agents search for DIFFERENT things in Session 2 (building on what they already know)?
- Does the combination of structured memory + web search produce the most differentiated agent behavior across the full test suite?

---

## Analysis Framework

After all tests are complete, produce a comparison table:

| Test | Goal Type | Web Search | Rounds Used | Early Exit? | Looping Rounds | Tokens | Searches | Disagreements |
|------|-----------|-----------|-------------|-------------|----------------|--------|----------|---------------|
| 13   | Creative  | Off       |             |             |                |        | —        |               |
| 14   | Debate    | Off       |             |             |                |        | —        |               |
| ...  | ...       | ...       |             |             |                |        |          |               |

### Hypothesis Validation Criteria

1. **Structured stopping works** if: Tests 13-15 end earlier than their Phase 1 counterparts via `[COMPLETE]` consensus
2. **Structured memory works** if: Test 17 confirms prior decisions faster than Test 12 did, AND Test 18 builds forward without re-debating
3. **Web search creates information asymmetry** if: Tests 20-21 show agents citing different sources and/or reaching different initial positions
4. **Task complexity affects search frequency** if: search invocations increase monotonically from Test 19 → 20 → 21
5. **The convergence ceiling is partially addressed** if: any test with web search enabled shows genuine disagreement sustained for 2+ rounds

---

*Testing begins below. Each test entry follows the same format as Phase 1.*
