# Research evidence guide

Prepared with AI assistance on 2026-09-15. This guide maps existing research
records and useful checkpoint fields. It does not independently revalidate the
linked experiments or establish personal ownership of their components.

The [roadmap](ROADMAP.md) remains authoritative for research direction and phase
boundaries. The [project README](../README.md) describes implemented behavior and
operator commands. The [documentation index](README.md) provides the full inventory.

## Evidence across phases

Read historical records in their dated context. Archive placement preserves
evidence, not current instructions. It also does not establish the date of an
experiment: some reports in the Phase 1 archive describe September work.

| Records | What they help establish | Interpretation boundary |
| --- | --- | --- |
| [Phase 1 testing log](archive/phase1/TESTING_LOG.md) and [retrospective](archive/phase1/PHASE_1_RETROSPECTIVE.md) | Original runtime decisions, provider integration problems, observed memory behavior, and stopping problems. The retrospective dates the initial sessions to February 28–March 2, 2026. | Early interpretations and proposed directions are historical. Check later corrections and current contracts before reusing them as present-day claims. |
| [Independent poem replication](archive/phase1/POEM_REPLICATION_REPORT.md) and [cumulative-memory sequences](archive/phase1/POEM_MEMORY_SEQUENCE_REPORT.md) | Earlier repeated-task protocols, isolated memory sequences, observations, and resource accounting. | Shorter sessions sometimes reflected treating prior completion as the answer. They do not by themselves demonstrate better task performance or general memory benefits. |
| [Phase 2 trajectory scope](archive/phase2/PHASE2_SESSION_TRAJECTORY_SCOPE.md) and [live replication](archive/phase2/PHASE2_LIVE_REPLICATION_REPORT.md) | Recording design, evidence integrity, isolation, and the distinction between recorded task semantics and instructions delivered to models. | Valid records do not make a flawed task comparison valid. The replication report preserves that distinction. |
| [Phase 3 task/evaluation scope](phases/phase3/PHASE3_TASK_EVALUATION_SCOPE.md), [certification](phases/phase3/PHASE3_CERTIFICATION_REPORT.md), and [stabilization](phases/phase3/PHASE3_STABILIZATION_REPORT.md) | Task contracts, artifact provenance, evaluation rules, experimental safeguards, and dated verification. | Certification concerns the tested protocol, not memory-policy effectiveness. Existing fixture splits do not establish splits for a new task family. |
| [Phase 4 memory-policy scope](phases/phase4/PHASE4_MEMORY_POLICY_SCOPE.md) and [acceptance audit](phases/phase4/PHASE4_ACCEPTANCE_AUDIT.md) | Memory interfaces, ownership, selection, isolation, recording independence, and compatibility checks. | Interface correctness and historical compatibility do not establish superior model performance. Test results apply to the recorded checkpoint. |
| [Earlier monitoring records](README.md#earlier-monitoring-direction) | Prior architecture, detector contracts, and changes in research direction. | Distinguish implemented components from proposed work. The archived judgment-tier kickoff is an unfinished proposal. |
| [Phase 5A realignment](phases/phase5/PHASE5A_ACCEPTANCE_REALIGNMENT.md) | An explicit research-scope decision and its rationale. | The former live gate remains failed. A revised acceptance boundary is not a retroactive passing result. |
| [Phase 5B task-pair observations](phases/phase5/PHASE5B_TASK_PAIR_OBSERVATIONS.md) | Exploratory interaction patterns, memory errors, unresolved assumptions, and context dependencies. | These observations do not isolate causal memory effects. |
| [Phase 5C scope](phases/phase5/PHASE5C_TASK_COVERAGE_SCOPE.md), [full-task evaluation](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md#supplementary-conditions-and-failed-attempts), [incomplete-prompt analysis](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md#supplementary-conditions-and-failed-attempts), and [status audit](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md#later-all-repeat-interpretation-and-research-direction) | Task conditions, criterion-level observations, separate incomplete-input evidence, and checkpoint limitations. | An evaluated exploratory unit does not close the whole phase. Preserve assistant-authored retrospective evaluation as such. |

## Information to capture at research checkpoints

Use existing scope documents, reports, and decision records. These fields adapt
useful experiment and decision prompts from the project starter kit. They do not
require replacing existing formats or creating a second research history.

| Information | What to preserve |
| --- | --- |
| Question and status | The uncertainty being investigated. Distinguish a proposal, exploratory observation, repeatability study, and controlled comparison. Record a hypothesis or prediction where applicable. |
| Conditions | Task wording, models, personas, memory policy and initial state, prior exposure, information access, budgets, relevant configuration, and code version or working-tree qualification. |
| Procedure and repetitions | Intended steps, repetitions, randomness settings where available, isolation boundaries, and deviations from the plan. |
| Evaluation | Primary outcomes and relevant guardrails, the object being evaluated, and when rules were established. Record subsequent changes and retrospective judgments explicitly. |
| Evidence and results | Run identifiers, raw artifact locations, derived analysis, observations, failures, verification commands and results, and who performed the checks. |
| Interpretation | What the evidence supports, alternative explanations, threats to validity, missing information, and the next research question. |
| Decisions | Context, selected option, supporting evidence, alternatives considered, consequences, tradeoffs, decision owner, and conditions that would justify revisiting the choice. |
| Ownership and assistance | Yousuf's actual contributions and decisions, material AI assistance, how outputs were checked, and the identity or role of any reviewer. |

Mark missing information as unknown or not recorded. Do not reconstruct a
prediction as though it had been registered before observing results. Historical
authorship and individual contributions require supporting records or an
explicitly attributed owner account.

## Evidence boundaries

Keep observations, interpretations, hypotheses, and plans distinct. Preserve
unsuccessful runs and historical findings. Record corrections separately and link
them when summarizing an older result.

A valid run bundle establishes record integrity, not task success. Task-requirement
coverage does not establish working software, a memory benefit, or superior group
performance. Model-generated rationales are not verified hidden reasoning.

Repeated runs under the same conditions can describe variation. Comparisons
between memory policies require an explicit comparison design. Exploratory
examples do not become held-out evidence retrospectively. Changes in models,
prompts, memory access, or evaluation rules can prevent direct comparisons across
phases even when tasks look similar.

## Inspectability and availability

For each reused result, identify its supporting records and the configuration or
revision to which it applies. Distinguish a linked report from an independently
checked underlying run. Report historical test counts as dated checkpoint
evidence, not fresh verification.

State whether supporting artifacts are tracked in the repository, available only
locally, or unavailable. Ignored logs and run bundles may be absent from a fresh
clone. Temporary audit files are not durable evidence. A local path alone does not
make a result independently reproducible. Check artifact availability before
making a public reproducibility claim.

## Reporting and reuse

Link technical records from summaries rather than copying their contents. Existing
daily and weekly reporting can cite these records without requiring duplicate
project reports. Useful review prompts include the strongest alternative
explanation, the most useful failure, and the next inspectable output.

This guide does not change phase gates or authorize experiments, memory resets,
commits, or publication.
