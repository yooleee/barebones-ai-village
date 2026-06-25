# Barebones AI Village

A minimal multi-agent LLM system where three AI agents — backed by different providers — collaborate in a shared group chat toward a user-set goal, with per-session memory that persists across runs.

Built as a learning project to understand multi-agent orchestration from first principles, without a framework.

> **Project direction.** Beyond its origin as a learning project, AI Village is now the
> environment for a monitoring system and a benchmark, framed in AI safety with AI
> security as a parallel concern. The sections below describe the Phase 1 system as built.
> For where the project is going (the monitoring spine, the five-layer architecture, and
> the two research questions), see `ROADMAP.md`, `AIVillage_ClaudeCode_Handoff.md`, and
> `AIVillage_Monitoring_Schema.md`. For how that direction reconciles against the current
> code, see `RECONCILIATION.md`.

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
- Supports interactive mode (user injects messages) or autonomous mode (`user_input_enabled: false`)
- Supports mid-session goal updates (`goal: <new goal>`)
- Labels all messages with agent names (`[Haiku]: ...`) for attribution in shared history
- Logs the full transcript as JSONL in `logs/`
- Generates a per-agent memory summary at shutdown, stored in `data/memory/`
- Picks up prior session memory on the next run — framed as settled decisions to build forward from

Cost controls are enforced per-agent via a configurable token cap. All parameters — model names, personas, token caps, pricing — live in `config.yaml`.

### Architecture

```
main.py → ChatRoom → [ClaudeAgent, OpenAIAgent, GeminiAgent]
                  ↘ CostController
                  ↘ MemoryManager
                  ↘ Display (rich)
```

**Pattern:** Sequential orchestration with message-passing. Agents don't call each other — all communication flows through a shared history list. No framework; no async; no database.

### Phase 1 Testing

12 test sessions were run across a range of goals (creative writing, technical debate, collaborative design, memory persistence). Key findings and the full session-by-session analysis are documented in:

- `TESTING_LOG.md` — Detailed per-session observations, bugs, and fixes
- `PHASE_1_RETROSPECTIVE.md` — Summary of what worked, what broke, and Phase 2 directions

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

You'll be prompted for a goal. In interactive mode, type a message each round to join the conversation, or press Enter to pass. Type `goal: <new goal>` to redirect the agents mid-session. Set `user_input_enabled: false` in `config.yaml` for fully autonomous sessions.

---

## Configuration

All runtime parameters are in `config.yaml`:

```yaml
cost_controls:
  max_turns_per_session: 10      # actually counts full rounds (each = 3 agent turns + 1 user turn)
  per_agent_token_cap: 20000
  thinking_enabled: true         # set false to save ~30% tokens
  user_input_enabled: false      # set true for interactive mode
  memory_history_window: 3       # max past sessions rendered into the system prompt
  web_search_enabled: false      # set true to give agents web_search + read_url (needs TAVILY_API_KEY)
  log_phase: "phase_2a"          # subdirectory under logs/ for this phase's session logs
```

Agent personas, model names, and per-million-token prices are also in `config.yaml` — no code changes needed to experiment with them.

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
├── tests/                   # 90 unit tests (mocked API calls)
├── logs/                    # Auto-created; JSONL session transcripts
└── data/memory/             # Auto-created; per-agent memory JSONs
```

## Strategic assessment

A point-in-time, external state-of-play and positioning review of this project lives in the idea incubator at `~/Developer/incubator/assessments/barebones-ai-village.md`. It is a dated snapshot for direction and differentiation context, not a living project doc. Consult it when reconsidering scope or positioning, not for routine work.
