# AI Village project instructions

These instructions supplement the active coding agent's global preferences.
Keep project rules here and personal working preferences in the global instructions.

## Purpose and living documentation

AI Village studies model collaboration: different models working together on tasks
and goals, and how memory affects their results and collaboration over time. The
research includes related subtasks, transfer or interference between goals, and
access to personal, shared, or other participants' memories. These are directions
to investigate, not capabilities already validated. The ordinary interactive village
remains available. Monitoring supports the research and stays observational.

Use "model collaboration" for the research focus. The participant classes may still
be called agents in code. The project does not prescribe an orchestrator/subagent
hierarchy as its collaboration model.

- Read [README.md](README.md) for implemented behavior, setup, and operator commands.
- Use [the documentation index](docs/README.md) to locate current contracts,
  acceptance evidence, and the active handoff when relevant to the task.
- Use [the roadmap](docs/ROADMAP.md) for project direction, phase boundaries, and
  next steps. Follow its links to the scope documents relevant to the proposed work.

Apply the documentation-scope criteria below when deciding whether these documents need an update.
Check source and Git before relying on a checkpoint's implementation or commit claims.
Phase documents and archived reports preserve dated evidence. A roadmap or handoff
does not itself authorize implementation or a paid experiment.

## Implementation explanations

Keep routine status updates concise. For each non-trivial implementation unit,
explain what changed, why the design works, and how it connects to the surrounding
architecture. Include a concrete example when useful. Keep enough explanation in
the response for the user to understand the result without opening the linked
documentation.

## Documentation scope

- Default to no documentation change for routine fixes, minor changes, refactoring and
  maintenance. Explain results and verification in the conversation. Correct existing
  instructions only when leaving them unchanged would materially mislead a reader.
- README owns setup, operator commands and architecture. The roadmap owns direction and
  next decisions. Update the relevant owner only for a durable change it needs to explain.
  Significant work may warrant documentation, but size alone does not require it.
- A new document needs a substantial, lasting purpose that no existing owner can serve,
  or an explicit user request. Explain that need in the implementation plan. A new phase,
  audit, implementation unit or session is not itself a reason for a file.
- A research report is optional. When meaningful findings warrant one, maintain one report
  for the study rather than separate narratives for each run, check or retrospective.
  Preserve authoritative prompts, manifests and necessary raw evidence with provenance.
  Keep scratch analysis, transcript extracts, verification dumps and reporting drafts in
  ignored local storage or temporary files, not tracked source.
- Use a conversational opening prompt for handoffs by default. Reuse the roadmap or another
  existing owner for durable context. A separate kickoff requires necessary context that
  the prompt and existing documents cannot carry. Retire it after transferring open decisions.
- Preserve unique findings, dates, disagreements and limitations when consolidating. Update
  incoming links and retire superseded copies. Git history can retain completed tracked
  process records. Preserve sealed or sole-copy evidence before removal and never rewrite
  historical results to agree with a newer interpretation.
- Before editing frozen study inputs, check plan and continuation hashes. Use a newly
  reviewed baseline where required, never bypass drift detection. Retain an analysis script
  only when it supports a current use or is needed to reproduce a retained finding.

## Experimental guarantees

- Preserve raw session logs and historical findings. Extend evidence formats
  additively and store derived detections separately, keyed by `session_id`.
  Record corrections separately rather than rewriting historical testing results.
- Keep environment, recording, monitoring, analysis, and routing separate.
  Routing feedback must not change the monitor's result for the same recorded input.
- Declare which experimental factors vary and which are controlled. Tasks, model
  rosters, and memory configurations may differ between studies or declared conditions.
  Use matched conditions or other explicit controls when attributing effects to memory.
  Preserve each run's authoritative task, access permissions, and budget contract.
- Memory policies should support the tasks and participants allowed by their interface.
  Record policy identity, configuration, and consequential adaptive behavior. Access
  to another participant's memory must be explicitly permitted and attributable, never
  introduced by weakening ownership checks.
- Preserve strict artifact capture, candidate-hash approvals, and invalidation of
  approvals when a candidate changes. Keep termination, artifact disposition, and
  evaluated outcome distinct.
- Treat model-generated explanations as rationales, not faithful hidden reasoning.
  Base process claims on recorded operations, inputs, outputs, and state transitions.
- Paid validation requires a newly approved bounded plan. Historical plans and
  earlier report approvals do not authorize reruns or repeat deliveries.

## Architecture and verification

- `main.py` starts sessions. `village/` owns provider adapters, the cooperative
  loop, memory policies, and cost controls. `experiment/` owns task contracts,
  artifacts, recording, inspection, and evaluation. `monitor/` owns offline
  observation. `scripts/` contains planning and validation CLIs.
- Keep the explicit raw-API orchestration design. Review a framework proposal
  before introducing one. The coding assistant's model is independent of the
  village runtime roster and historical experiment baselines.
- For `tdd-design`, use the ML branch for experiments, monitoring, and analysis.
  Use the general branch for village runtime and CLI behavior.
- Follow the README's environment and test commands. Run focused offline checks
  first, and the full offline suite for changes spanning shared runtime or evidence
  contracts. Exercise relevant CLI or artifact-inspection paths when they change.
- For documentation-only changes, check local links and `git diff --check`.
  Report historical test counts as checkpoint evidence, not current verification.
