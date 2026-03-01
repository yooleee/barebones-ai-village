# Testing Log

A running record of test sessions, discoveries, and the changes they prompted.
Each entry covers what was tested, what was observed, and what changed as a result.

---

## Test 1 — First Live Session
**Date:** 2026-02-28
**Goal:** *"Write a poem about ravens"*
**Session:** `session_20260228_165323.jsonl`

### Observations
- First fully successful multi-provider session.
- All three agents participated across 3 rounds and converged on a final poem draft.
- The different provider SDKs (Anthropic, OpenAI, Google) all responded correctly once initial bugs were resolved.
- Agents agreed on the poem's direction and collaboratively refined it — good baseline for creative tasks.

### Bugs Found & Fixed
| Bug | Cause | Fix |
|---|---|---|
| Haiku silenced immediately | Anthropic API rejects `messages=[]` (empty list); Haiku goes first in round 1 | Seeded history with `"Let's get started. Our goal: {goal}"` before the loop |
| Gemini 404 errors | `gemini-1.5-flash` model retired | Updated to `gemini-2.0-flash`, then again to `gemini-2.5-flash` when 2.0 was also unavailable |

### Notes
- Provider API contracts differ more than expected: Anthropic treats system prompt as a separate parameter; OpenAI embeds it as the first message; Gemini uses a `GenerateContentConfig`. The adapter pattern absorbed all of this cleanly.
- The `google-generativeai` SDK was deprecated entirely during setup. Migrated to `google-genai` (new official SDK).

---

## Test 2 — Persona Differentiation

**Session:** `session_20260228_171123.jsonl`

The three participants differed in tone, structure and initial concerns but
converged on the same recommendation over five rounds. The public fixture
withholds the discussion and observer input.

---

## Test 3 — Collaborative Design Task
**Date:** 2026-02-28
**Goal:** *"Design a minimal Python CLI habit tracker with streak tracking"*
**Session:** `session_20260228_171829.jsonl`

### Observations
- **Flash silenced after round 1** (only 1,202 tokens used — well below the 20,000 cap).
  - Cause: NoneType error from Gemini SDK when `response.text` returned `None` (likely a safety filter on the second call). Three consecutive failures triggered silencing.
- **Haiku/Mini standoff in rounds 5–7:**
  - Once Flash was silenced (removing the group's organizer/summarizer), Haiku and Mini entered a loop.
  - Haiku escalated demands for a GitHub repo link. Mini repeatedly promised to create one "right now."
  - Neither can actually take external actions; the promised artifact never appeared. Haiku kept pressuring; Mini kept promising.
  - User ended the session manually in round 8: "Let's finish here."
- **"list index out of range" error** when pressing Enter to pass a round.
  - Cause: No user message was added to history on a pass, leaving the last message as `role: assistant`. Anthropic requires history to end on a user turn before generating.

### Bugs Found & Fixed
| Bug | Cause | Fix |
|---|---|---|
| `NoneType` crash in GeminiAgent | `response.text` can be `None` (safety filter / empty response); passed directly to regex | Added null-check in `GeminiAgent.generate()` — raises descriptive `ValueError` caught by retry loop |
| `list index out of range` on user pass | History ended on `assistant` turn; Anthropic rejects this | Injected `[User is observing this round]` placeholder message on empty input |
| Session continues after all agents silenced | No check existed after agent turns | Added early-exit check — session ends gracefully before prompting user |

### Persona Changes
The standoff revealed an **action hallucination** pattern: agents promise external actions (file creation, GitHub repos) that are impossible inside a text conversation. Root cause is that the personas didn't constrain what "actionable" means.

Updated all three personas in `config.yaml`:
- **Haiku:** Added — *"Actionable means a concrete decision the group can agree on in this conversation, not external work. After 3+ rounds on the same point, push for a final call."*
- **Mini:** Added — *"Never promise external actions. Propose decisions the group can agree on here and now."*
- **Flash:** Added — *"When the group circles the same point for multiple rounds, call it out and force a choice. Drive toward closure."*

### Notes
- Flash being silenced early (due to errors, not cost) removed the only agent with an explicit "organize and close" role, which likely made the standoff worse. A more resilient system would not rely on a single agent for loop-breaking behavior.
- Token caps reset correctly between sessions — confirmed by log analysis. Flash's early silencing was purely error-driven.
- The token cap was raised from 5,000 → 20,000 per agent after observing Haiku exhaust its budget in ~3 turns (input tokens grow each round as history accumulates).

---

*Add new entries below as testing continues.*

---

## Test 4 — Goal Update Mid-Session
**Date:** 2026-02-28
**Goal:** *"Discuss approaches to chunking text for a RAG pipeline"* → updated mid-session to *"Focus only on chunking strategies for code, not prose"*
**Session:** `session_20260228_175440.jsonl`

### Observations
- **Goal change worked correctly.** All three agents pivoted immediately in the turn after the update, narrowing from general RAG chunking to AST-based code chunking within a single round. No agent referenced the old goal after the update.
- **Standoff recurred** in rounds 8–9, same pattern as Test 3. Agents reached a productive conclusion (function-level AST chunking with docstrings and type hints) before stalling — an improvement over Test 3 where the loop produced no concrete output.
- **No agents silenced.** All three participated through round 9. No API errors logged.
- **Agents treated the user as an active domain expert.** Multiple instances of agents asking the user direct questions (*"What's your situation?", "Who's actually building this?"*) and one agent pausing the session entirely to wait for *"technical stakeholders"* to join. The user sent only one message in the entire session (the goal update).

### What This Reveals
The system prompt contained no instruction about the user's role. Without that context, all three LLMs defaulted to their training default: "helpful assistant awaiting user clarification." This caused agents to stall and address the user rather than make reasonable assumptions and proceed among themselves.

This is a prompt engineering issue, not a code bug. The intended design is that the user is a light-touch observer who may occasionally redirect — not a collaborator with domain knowledge to provide.

### Changes Made
Added a `USER ROLE` section to `_build_system_prompt()` in `village/agent.py`, inserted between MEMORY and FORMAT so it is the last instruction before generation:

> *"A human may occasionally send a short message to redirect the conversation or add a constraint. They are an observer, not a domain expert or active collaborator. Do not ask them questions, address them directly, or wait for their input. If the group needs to make a decision or assumption, make it among yourselves — state the assumption explicitly and move forward."*

### Notes
- Placement of USER ROLE immediately before FORMAT (the final section) is intentional — recency in the prompt has an outsized influence on model behavior.
- The standoff limitation remains a Phase 1 ceiling. However, the agents now reach concrete conclusions before stalling (Test 4 produced a usable design decision; Test 3 did not).
- Token usage: Gemini Flash approached the 20,000 cap by session end (~22,500 estimated total). May need cap adjustment for longer sessions or more verbose models.
