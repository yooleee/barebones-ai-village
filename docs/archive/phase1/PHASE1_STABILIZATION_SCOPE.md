# Phase 1 Scope: Runtime Stabilization

**Status:** Complete

**Roadmap phase:** Phase 1, Trustworthy Foundation

This document scopes the repair work needed to turn the existing Phase 2a prototype into a
trustworthy control condition for later memory experiments. It is narrower than the complete
research roadmap. No new memory architecture, experiment runner, or judgment detector belongs in
this phase.

## 1. Phase objective

Make existing behavior configurable, correctly accounted, and reliable across normal and failure
paths without changing the project's research subject yet.

The phase is complete when:

- Enabled agents and their turn order come from validated configuration.
- Gemini can be enabled or disabled intentionally without editing Python source.
- Every successful model call that returns usage is included in token and cost accounting.
- Budget handling follows one documented policy during both conversation and shutdown.
- Final goals, session numbers, completed rounds, and termination states remain correct.
- Known response-format variants do not leak formatting markers into structured fields.
- Focused regression tests and the full suite pass.

## 2. Constraints and non-goals

### Constraints

- Preserve all historical logs and memory records.
- Keep the raw provider API architecture and sequential orchestration loop.
- Preserve the current three-agent roster and order as the default.
- Make each repair unit independently testable.
- Keep documentation aligned with implemented behavior.

### Non-goals

- A common memory-policy interface
- New memory policies
- The Phase 2 trajectory schema
- New task or evaluation protocols
- Multi-step tool use
- Parallel agent execution
- Judgment-model detectors
- Fine-tuning or other training infrastructure

## 3. Repair units

### Unit 1: Configuration contract

**Status:** Complete on 2026-09-03

Add explicit provider and enabled metadata to each file-configured agent. Validate configuration
structure, scalar types, ranges, required strings, supported providers, and the presence of at
least one enabled agent. YAML declaration order remains the future turn order.

This unit defines the contract but does not change runtime agent construction. Direct Python
construction of `AgentConfig` remains backward-compatible until Unit 2 updates runtime consumers.

**Files:**

- `village/config.py`
- `config.yaml`
- `tests/test_config.py`

**Acceptance checks:**

- The repository configuration loads with all three agents enabled in its existing order.
- Booleans must be YAML booleans rather than truthy strings or numbers.
- Rounds and token caps must be positive integers.
- Delays and memory windows cannot be negative.
- Pricing values cannot be negative.
- Agent identifiers and required agent fields cannot be empty.
- Provider values are limited to adapters the project supports.
- At least one agent is enabled.
- Invalid YAML and missing sections produce field-specific configuration errors.
- Existing tests remain green.

**Verification checkpoint:**

- Focused configuration suite: 22 passed.
- Full regression suite: 128 passed.
- `git diff --check`: passed.
- No provider clients or paid APIs were called.

### Unit 2: Configuration-driven runtime

**Status:** Complete on 2026-09-03

Use a small provider-to-adapter registry to construct enabled agents in YAML order. Load memory and
create cost records only for active agents. Propagate the configured memory-history window and
replace terminal text that assumes exactly three participants.

**Files:**

- `village/agent.py`
- `main.py`
- `tests/test_agent.py`
- `tests/test_main.py`

**Acceptance checks:**

- Disabled providers are skipped before client initialization.
- Enabled agents are built in YAML declaration order.
- Thinking, user-input, web-search, and memory-window controls reach every adapter.
- Memory and cost state are initialized only for active agents.
- Participant text handles one or multiple active agents.
- File-validation errors exit before agent construction.

**Verification checkpoint:**

- Focused configuration, agent, and main suites: 64 passed.
- Full regression suite: 134 passed.
- `git diff --check`: passed.
- Provider construction was mocked, so no paid APIs were called.

### Unit 3: Cost and shutdown accounting

**Status:** Complete on 2026-09-03

Make the cost controller the single source for per-agent and total prices. Reject unregistered
agents. Record summary, decision-extraction, and consensus-merger calls, and apply the documented
budget policy throughout shutdown.

**Budget policy:**

- The configured per-agent token cap is a soft pre-call gate shared by conversation and shutdown.
- A call may cross the cap because provider usage is known only after a successful response.
- Once usage reaches or crosses the cap, no later call for that agent is allowed.
- Agents silenced after repeated provider errors also make no shutdown calls.
- Failed calls without a provider usage response are not estimated or added to token totals.
- The final report is created after shutdown so it includes every successfully accounted call.

**Files:**

- `village/cost_controller.py`
- `village/chat_room.py`
- `village/display.py`
- `config.yaml`
- `tests/test_cost_controller.py`
- `tests/test_chat_room.py`
- `tests/test_display.py`

**Acceptance checks:**

- Per-agent display values and the total are produced from the same configured prices.
- Unregistered or unpriced agent identities fail before they can create unreported usage.
- Invalid token counts are rejected rather than corrupting cumulative totals.
- Conversation, personal-summary, decision-extraction, and merger calls use one accounting path.
- An exhausted or error-silenced agent makes no later shutdown calls.
- The final report includes successful shutdown usage and is rendered once.

**Verification checkpoint:**

- Focused cost-controller, display, and chat-room suites: 31 passed.
- Full regression suite: 142 passed.
- `git diff --check`: passed.
- No provider clients or paid APIs were called.

### Unit 4: Lifecycle and memory correctness

**Status:** Complete on 2026-09-03

Persist the final goal after updates, compute session numbers across all active agents, use actual
completed rounds in fallback summaries, and represent normal and abnormal termination distinctly
inside the runtime.

**Files:**

- `village/chat_room.py`
- `village/cost_controller.py`
- `tests/test_chat_room.py`
- `tests/test_cost_controller.py`
- [ROADMAP.md](../../ROADMAP.md)

**Acceptance checks:**

- The runtime retains the most recent valid goal and saves it to personal and shared memory.
- The next session number follows the highest active personal or shared memory count.
- Fallback memory reports completed rounds rather than the configured maximum.
- Turn limits, consensus, budget exhaustion, agent failures, interruptions, and unexpected errors
  remain distinct runtime termination reasons.
- Interruptions and unexpected errors are re-raised after lifecycle state and cleanup are handled.

**Verification checkpoint:**

- Focused cost-controller and chat-room suites: 36 passed.
- Full regression suite: 148 passed.
- `git diff --check`: passed.
- No provider clients or paid APIs were called.

### Unit 5: Response parsing and final stabilization

**Status:** Complete on 2026-09-03

Support the response-format variants observed in historical logs, retain malformed responses
honestly, refresh operational documentation, and run the complete Phase 1 regression check.

**Files:**

- `village/agent.py`
- `village/chat_room.py`
- `monitor/loader.py`
- `config.yaml`
- `.env.example`
- [PRICING.md](../../reference/PRICING.md)
- [README.md](../../../README.md)
- `requirements.txt`
- `tests/test_agent.py`
- `tests/test_chat_room.py`
- `tests/test_detectors_structural.py`
- [ROADMAP.md](../../ROADMAP.md)

**Acceptance checks:**

- Historical case, colon, closing-tag, and mistaken-separator variants parse without leaking
  envelope markers into the normalized fields.
- Ambiguous malformed responses remain intact and carry their original text in the JSONL log.
- New response-provenance fields load without breaking historical logs.
- Structured summaries and decisions discard presentation markers and completion votes.
- Gemini accounting includes native thinking and tool-use prompt tokens.
- Pricing has a dated record tied to official provider sources and a repeatable refresh process.
- Environment setup, provider-key requirements, verification, and current limitations are
  documented.

**Verification checkpoint:**

- Focused agent, chat-room, and monitor suite: 87 passed.
- Full regression suite: 160 passed.
- `git diff --check`: passed.
- Safe CLI failure-path smoke check: exited 1 with the expected missing-config error before agent
  construction.
- No provider clients or paid APIs were called.

## 4. Phase gate result

Phase 1 satisfies its acceptance gate. The current runtime is suitable as an engineering baseline
for Phase 2 schema work. This does not yet establish experimental validity, cost parity with
provider invoices, or the quality of any memory policy. Those remain explicit later-phase work.

## 5. Implementation workflow

Each unit follows the same sequence:

1. Re-inspect the exact implementation and tests it will change.
2. Add a focused check that exposes the current defect when practical.
3. Implement the smallest correction that satisfies the contract.
4. Run the narrow test file first.
5. Run the full suite.
6. Review the diff for unrelated changes.
7. Record the checkpoint here before beginning the next unit.

Approval of one unit does not silently authorize later units. Each completed unit receives a short
verification checkpoint before the next begins.
