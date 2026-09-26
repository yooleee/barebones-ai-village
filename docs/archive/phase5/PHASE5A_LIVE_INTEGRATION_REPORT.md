# Phase 5A live findings

September 11, 2026 experiments tested the optional formal artifact workflow with multiple
providers. The runtime captured valid artifacts and action failures, but the required
complete cooperative cycle did not pass. The later [scope decision](PHASE5A_ACCEPTANCE_REALIGNMENT.md)
allowed ordinary collaboration research to proceed without relabeling that result.

## Findings that still matter

**Artifact correctness and protocol completion differed.** Garden-task and seeded
schedule-repair attempts could produce correct final artifacts while failing exact draft
capture, review requirements or full-roster approval. Some reviews also made false claims
about the supplied schedule. A corrected output does not make its preceding explanation
accurate. The supplemental exercise deliberately seeded a defect, so it was not evidence
of spontaneous error discovery.

**Request repairs did not establish reliable control use.** Participants copied display
labels, targeted unsupported candidates, withdrew nonexistent approvals or emitted prose
instead of controls. Owner-specific feedback, a clarified draft and an addressed OpenAI
turn improved request clarity without making the final live gate pass. Strict parsing
was retained. Rejected text was not turned into an approval retrospectively.

**Provider compatibility needed actual requests.** Changing a Gemini model identifier
alone retained an incompatible model-prefill shape. An opt-in text profile and a six-request
probe separated request compatibility from local SDK support. Paired Gemini attempts still
had workflow failures. Empty-text causes were not conclusively established, and the
tools-disabled checks did not resolve tool-call ID or thought-signature gaps.

**A declared budget was not enforced.** The addressed-turn plan promised a 20,000-token
per-participant cap as well as formal purpose budgets. The formal path bypassed that
legacy cap. This is a plan-enforcement defect, not a model-quality finding. Resolve and
test the intended budget contract before another formal run. Historical plans are consumed
records and do not authorize execution.

**Operator network access is not a model sandbox.** The initial launch failed hostname
resolution in the restricted operator environment. A separately approved replacement
changed that access. This did not create isolation for model-directed tools. Before
file-editing tasks, define permitted files and commands, network access, resource limits,
secret isolation and inspectable tool effects. No particular sandbox technology was
selected by these experiments.

## Evidence and limits

Plans, claims, logs, memory, artifacts and results remain under these `data/runs/` roots:

- `phase5a-live-20260911/` and `phase5a-live-20260911-retry1/`
- `phase5a-gemini-compat-20260911/` and `phase5a-paired-20260911/`
- `phase5a-supplement-20260911/`, `phase5a-clarified-live-20260911/` and
  `phase5a-addressed-turn-live-20260911/`

Historical inspectors and independent reviewers accepted evidence integrity, which does
not imply task success or satisfaction of every promised execution bound. Offline tests
reached 779 passes at the final patch checkpoint. Those scripted checks verify action
state, provenance and request delivery, not live collaboration reliability.

These exploratory conditions changed models or request details between attempts. They do
not isolate memory effects, establish stable provider rankings or justify optimizing all
research tasks around formal approval. Full attempt tables, exact hashes, usage and
attributed diagnosis remain in private checkpoint `5e17f5a` at this path. Raw evidence is unchanged.

Historical data paths above now resolve beneath local `archive/2026-09-25/` at the
repository root, except regression log collections retained in place.
