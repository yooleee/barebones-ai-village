# Barebones AI Village

A minimal multi-agent LLM system where three AI agents — backed by different providers — collaborate in a shared group chat toward a user-set goal, with per-session memory that persists across runs.

Built as a learning project to understand multi-agent orchestration from first principles, without a framework.

---

## Inspiration

The "AI Village" concept imagines multiple LLM-backed agents working together in a shared space, each with a distinct personality and memory, toward a common goal. Most implementations reach for orchestration frameworks immediately. This project asks: what does that system look like when you build it with nothing but raw API calls and a shared Python list?

The answer turns out to be surprisingly readable — and the constraints force every design decision to be explicit.

---

## What's Been Built (Phase 1)

Three agents participate in a round-robin conversation, each backed by a different provider:

| Agent | Model | Personality |
|---|---|---|
| **Haiku** | Claude Haiku 4.5 (Anthropic) | Pragmatic, concise, pushes back on vague ideas |
| **Mini** | GPT-4o-mini (OpenAI) | Creative, enthusiastic, connects ideas across domains |
| **Flash** | Gemini 2.5 Flash (Google) | Structured, systematic, summarizes and drives toward decisions |

Each session:
- Runs for up to 10 rounds (configurable)
- Lets the user inject messages or pass each round
- Supports mid-session goal updates (`goal: <new goal>`)
- Logs the full transcript as JSONL in `logs/`
- Generates a per-agent memory summary at shutdown, stored in `data/memory/`
- Picks up prior session memory on the next run

Cost controls are enforced per-agent via a configurable token cap. All parameters — model names, personas, token caps, pricing — live in `config.yaml`.

### Architecture

```
main.py → ChatRoom → [ClaudeAgent, OpenAIAgent, GeminiAgent]
                  ↘ CostController
                  ↘ MemoryManager
                  ↘ Display (rich)
```

**Pattern:** Sequential orchestration with message-passing. Agents don't call each other — all communication flows through a shared history list. No framework; no async; no database.

---

## Setup

**1. Clone and install dependencies**
```bash
pip install -r requirements.txt
```

**2. Create your `.env` file**
```bash
cp .env.example .env
# Fill in ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY
```

**3. Run**
```bash
python3 main.py
```

You'll be prompted for a goal. Type a message each round to join the conversation, or press Enter to pass. Type `goal: <new goal>` to redirect the agents mid-session.

---

## Configuration

All runtime parameters are in `config.yaml`:

```yaml
cost_controls:
  max_turns_per_session: 10
  per_agent_token_cap: 20000
  thinking_enabled: true        # set false to save ~30% tokens
```

Agent personas, model names, and per-million-token prices are also in `config.yaml` — no code changes needed to experiment with them.

---

## What's Coming (Phase 2)

Tool access: agents will be able to call real tools (web search, code execution). This requires a tool registry and a tool-use loop inside each provider's `generate()` method. The adapter pattern already isolates provider-specific logic, so the orchestration layer won't change.

---

## Project Structure

```
barebones-ai-village/
├── main.py                  # Entry point
├── config.yaml              # All runtime parameters
├── village/
│   ├── agent.py             # Provider adapters + AgentResponse
│   ├── chat_room.py         # Orchestration loop
│   ├── cost_controller.py   # Token tracking and budget enforcement
│   ├── memory.py            # Per-agent session summaries
│   ├── display.py           # All terminal output (rich)
│   └── config.py            # Config dataclasses
├── tests/                   # Unit tests (mocked API calls)
└── data/memory/             # Auto-created; stores agent memory JSONs
```
