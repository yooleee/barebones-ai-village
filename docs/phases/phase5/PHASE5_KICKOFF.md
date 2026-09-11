# Phase 5 kickoff and Phase 4 closure handoff

Status: handoff for a fresh session. Phase 5 implementation is not authorized by this document.
Read current repository files and tests as authoritative. This document is intentionally uncommitted
until the pending repository commit plan is reviewed.

## Immediate boundary

Phase 4 passed its offline acceptance gate. The user accepted the final historical live rerun and
approved the bounded cleanup, which is implemented and verified. The remaining work is commit
preparation and explicit repository closure. Do not treat an accepted experiment or a handoff as
permission to stage indiscriminately, commit, push, or begin Phase 5 implementation.

Branch at handoff: `main`. HEAD: `6383111b602063ccbc34f4a2cdcdcce63792aa2b`, the Phase 3 documentation
commit. Phase 4 changes and the approved documentation reorganization remain dirty and unstaged.
Recheck branch/upstream and status before acting. No Phase 4 commits exist yet.

First inspect the [stabilization audit](../phase4/PHASE4_STABILIZATION_AUDIT.md), including its complete
84-path initial inventory and approved completion checkpoint. Then present a focused commit plan
with exact files and any exclusions. Documentation moves are not missing files to restore. All 22
removed root documents have counterparts under `docs/`. Preserve prior work and all local evidence.

Recommended boundaries to evaluate, not preapproved commits:

1. Approved documentation organization and path references, including necessary status updates.
2. Phase 4 memory contract, versioned evidence and tightly coupled regression/integration tests.
3. Historical validation stop repair with its regression cases and durable replication evidence.
4. Acceptance, stabilization and this handoff documentation, where not coupled to earlier commits.

Prefer fewer coherent commits if these groups cannot be separated into valid checkpoints. Inspect
each staged diff, ensure secrets and generated data are excluded, and verify its actual boundary.
Do not amend or rewrite existing history. Push and further external messages need separate approval.

## Read next

- [Roadmap](../../ROADMAP.md), especially Phase 5A, 5B and 5C.
- [Phase 4 scope](../phase4/PHASE4_MEMORY_POLICY_SCOPE.md), ownership and accepted decisions.
- [Phase 4 acceptance audit](../phase4/PHASE4_ACCEPTANCE_AUDIT.md).
- [Phase 4 live report](../phase4/PHASE4_LIVE_REPLICATION_REPORT.md), including every retry.
- [Phase 3 certification](../phase3/PHASE3_CERTIFICATION_REPORT.md) and
  [task protocol](../phase3/PHASE3_TASK_EVALUATION_SCOPE.md).
- Root README and CLAUDE.md for operator usage and project conventions.

## Verified handoff evidence

Post-cleanup verification: 237 focused tests passed in 1.38 seconds, 684 full-suite tests passed in
11.56 seconds, and 57 Python files compiled. Runtime/reader imports and both harness/pilot module
CLI help passed. Read-only inspection preserved all 87 bundles: 85 valid and two known interrupted
bundles invalid with `open_model_operation`. The audit records their IDs. Normal memory is unchanged.
Local Markdown file links and `git diff --check` passed. These are checkpoint results, not a guarantee
for subsequent changes. No SDK call is needed to repeat the offline checks.

Use the existing `.aivillage-venv` environment. From repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 .aivillage-venv/bin/python -m pytest -p no:cacheprovider -q
PYTHONDONTWRITEBYTECODE=1 .aivillage-venv/bin/python -m scripts.run_phase2_live_validation --help
PYTHONDONTWRITEBYTECODE=1 .aivillage-venv/bin/python -m scripts.run_phase3_pilot --help
git diff --check
```

The final accepted live batch used
`data/runs/phase4-end-phase-plans/20260911T001608Z-62ea9758/replication-plan.json`, SHA-256
`f4eba41e009eeda68e0096be86b350e79cef54e8841a2073c2234d813e2c1a5d`.
Its adjacent `replication-result.json` records 15 valid sessions, 307 completed provider operations,
no failed/open operations, 619,274 input tokens, 60,679 output tokens and $0.5003223 estimated cost.
Terminations were 10 consensus and five budget-exhausted. This is compatibility evidence, not formal
task success or policy performance. One isolated Gemini empty-text response in the final session was
surrounded by nonempty responses. Its cause is unknown. The user chose to retain this limitation
and proceed, not commission more diagnostic runs. Earlier empty responses and timeouts remain
separate observations with no established policy-violation explanation.

Plans are historical, already executed and now source-stale. Never resume or execute them again.
Any future paid work requires a new bounded plan and approval. The historical $1.25 stop is checked
between sessions and is not a hard billing ceiling. Preserve all ignored plans, bundles, logs,
transcripts and the three local memory files. Do not read secrets or tune against held-out results.

## Phase 5 objective and settled constraints

The primary research subject is multiple models cooperating on a task under different memory
structures. Single-model runs are controls, not the primary experiment. Continual learning and
fine-tuning are later possibilities, not prerequisites to memory comparisons.

Phase 5A first scopes how discussion, submission, review, revision and approval coexist. Phase 5B
then introduces simple baselines through the existing contract: no persistence, recent transcript,
free-form summary and structured memory. Reuse the existing policies where applicable. Phase 5C
adds longer cooperative tasks with distributed information, delayed dependencies, retained decisions,
rejected options and unresolved disagreements. Do not implement all three as one unit.

Keep task identity, semantics, allowed artifacts, deterministic grading and budgets immutable across
matched memory conditions. Preserve strict whole-message artifact capture, source-bound reuse,
candidate-hash approvals and invalidation on candidate replacement. Runtime termination, artifact
disposition and evaluated outcome stay separate. Ordinary real-time village participation remains
available. Formal pilots remain autonomous unless participation is a controlled condition.

## Code map to inspect before scoping

- `village/chat_room.py`: `_run_loop`, `_capture_artifact_submission`, `_apply_candidate_control`
  and candidate feedback. Current turns are committed before artifact capture is attempted.
- `village/agent.py`: `_build_system_prompt`, candidate-control parsing and provider adapters.
  Preserve the final response-instruction section and prompt/evidence byte agreement.
- `experiment/artifacts.py`, `experiment/schema.py`, `experiment/recorder.py` and
  `experiment/inspection.py`: strict capture and independently validated durable evidence.
- `main.py:run_session` and `village/memory.py`: selected-policy startup, recipient-bound
  contributions, policy-owned writes and explicit supported/unsupported controls.
- `tests/test_memory_policy_integration.py`, `tests/test_chat_room.py`, `tests/test_agent.py`
  and artifact tests: existing cooperative and attribution contracts to extend.
- `scripts/run_phase3_pilot.py`: separate provider-free planning and approved execution boundary.

These responsibilities were inspected in this session. Exact Phase 5 insertion points and the
communication design are still unreviewed. Read the current implementations before choosing them.

## First Phase 5A scoping decisions

After Phase 4 closure, propose one small design unit and wait for acknowledgment before implementing.
Compare explicit discussion/submission turns with a constrained message-type control. Recommend the
smallest unambiguous protocol after inspecting the existing loop. No choice is settled by this handoff.
Resolve how agents choose to submit, how reviews reference a candidate and what happens when a review
contains a replacement. Discussion must never become an artifact through permissive parsing.

Define offline acceptance around discussion followed by submission, attributed review, revision and
approval, including stale approvals and malformed controls. Use multiple agents and preserve matched
memory conditions. A separately approved bounded live integration is required by the roadmap before
claiming the cooperative path is validated live. The poem runs do not satisfy that formal integration
requirement. Keep Phase 3's live approval limitation visible when choosing the probe.

No new memory policy, model judge, vector search, learned controller, silent fallback, held-out
comparison, or budget increase belongs in the initial communication scope. Longer tasks and fair
representation-versus-placement comparisons require their own reviewed units.
