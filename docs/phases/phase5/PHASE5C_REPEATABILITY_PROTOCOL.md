# Phase 5C repeatability and prior-exposure protocol

Historical study contract. Its dated prompts, conditions and checkpoints below describe
Phase 5C collection, not the next architectural objective. For completed findings use
[the consolidated report](fresh_reaudit/CONSOLIDATED_REPORT.md). The accepted next direction
is [participant autonomy and participant-operated memory](../../../updated_proposed_direction.md).
Working-copy navigation was updated during cleanup. Original frozen input snapshots and
consumed plan hashes remain unchanged and do not authorize execution of this edited copy.

Originally prepared 2026-09-16. Updated 2026-09-21 after user approval of B→A
support and alternating cross-task collection. This is the maintained study contract
for operators and retrospective evaluators. Exact task prompts and criteria are unchanged.
Execution requires a newly approved bounded plan. Every block ends at human review.
See the [operator commands](../../../README.md#bounded-phase-5c-study-runner).

## Study question and sequence

Measure variation within repeated tasks, then explore each task with and without
preceding experience of the other task. These are different domains of software design,
not wholly unrelated abilities. The preceding-experience condition varies, including
additional selected context. This does not isolate memory representation.

| Condition | Research IDs | Blocks | Sessions | Current collection state |
| --- | --- | ---: | ---: | --- |
| Ecology A alone, matched budgets | A-R2, A-R3, A-R4 | 3 | 9 | Complete and audited |
| Reference tool B alone | B-R1, B-R2, B-R3 | 3 | 9 | Complete and audited |
| Ecology then reference tool | AB-R1, AB-R2, AB-R3 | 3 | 18 | Not started |
| Reference tool then ecology | BA-R1, BA-R2, BA-R3 | 3 | 18 | Not started |
| Matched collection when complete | | 12 | 54 | 18 complete, 36 remaining |

The original approved protocol scheduled eight new blocks and 33 sessions: A-R2/R3,
B-R1/R2/R3 and AB-R1/R2/R3. It counted historical A-R1 as supplementary A evidence.
A-R4 was subsequently collected to provide a third A repeat at matched budgets. It uses
an internal A-R2 runner slot under a separate study root. The 2026-09-21 revision adds
three BA blocks and alternates the six remaining exposure blocks. Historical plans keep
their original order and hashes under `repeatability-v1`. New cross-task plans use
`cross-task-v2` in a separate study root.

A-R1, the original full ecology sequence, remains lower-budget exploratory evidence.
The two incomplete-prompt sessions and two failed collection attempts are also separate.
See the [consolidated baseline audit](fresh_reaudit/CONSOLIDATED_REPORT.md) for results,
all run IDs, criteria, limitations and source provenance. These are development scenarios
with no held-out claim. Three repetitions describe variation, not a powered causal study.

Collect the new blocks in this order: AB-R1, BA-R1, AB-R2, BA-R2, AB-R3, BA-R3.
Alternation reduces grouping by direction, but does not eliminate order or calendar-time
confounds. Baselines precede exposure blocks, and direction is not randomized. Do not
interpret matching repetition numbers as paired random draws.

## Information and fixed conditions

- Begin each block in a fresh isolated memory directory with absent personal and shared
  memory. Active project memory is untouched. Do not restore an earlier block into a new
  one. Any actual reset still requires explicit approval.
- Retain memory between every stage of a block, including A3 to B1 in AB blocks and B3 to A1 in BA blocks.
- Supply only that stage's prompt. No earlier outputs, evaluations, role instructions,
  or instruction to transfer ecology ideas enters the conversation.
- Keep `phase2a-structured` 1.0 and window 3. Each participant sees its own personal entries
  and shared entries, including historical goal text as the policy actually renders it.
- In AB blocks, B1 may receive A1/A2/A3, B2 A2/A3/B1, and B3 A3/B1/B2. Inspect actual
  selections and maintenance outcomes rather than assuming all writes succeeded.
- In BA blocks, A1 may receive B1/B2/B3, A2 B2/B3/A1, and A3 B3/A1/A2. The
  three-entry window gradually evicts the preceding task. Record actual retrieval,
  not just the presence of earlier memory files.
- Retain current Haiku, Luna, Flash roster, order, personas, generation settings, no tools,
  and disabled in-session user input. Do not change completion parsing or same-round voting.
- Keep 10 maximum rounds, 40,000 conversation tokens per participant, 16,000 summary and
  8,000 extraction tokens per participant, and 8,000 shared-merge tokens per session.
  These reported-input-plus-output gates are soft and may be exceeded by a completed call.
  They are not a hard monetary ceiling. No current-price or invoice guarantee is made.
- Estimated-cost stop defaults are $2 for a three-stage block and $4 for a six-stage
  block. They are checked between sessions. An ongoing session may exceed them.
- Before each block, compare configuration and source fingerprints with the approved
  starting snapshot. Stop and record deviations rather than silently mix changed conditions.

## Copy-ready prompts

A files exactly match the original full-run `task.prompt` strings, including Markdown
quote prefixes and line breaks. Copy their entire contents into the multiline CLI, then
enter `/submit`, review the preview, and type `yes`. Do not paste this protocol.

| Stage | Prompt |
| --- | --- |
| A1 initial ecology design | [A1.txt](repeatability/A1.txt) |
| A2 device-sharing update | [A2.txt](repeatability/A2.txt) |
| A3 constrained handoff | [A3.txt](repeatability/A3.txt) |
| B1 heterogeneous source design | [B1.txt](repeatability/B1.txt) |
| B2 correspondence and qualifications | [B2.txt](repeatability/B2.txt) |
| B3 version-aware manual updates | [B3.txt](repeatability/B3.txt) |

B uses invented labels and content, not actual control classifications or a representation
of current government formats. Its samples test preserving nested, tabular, and prose
information in a common view. Current source examples are direct task input, not recall
credit. Earlier architecture choices must travel through memory. Similar stage count and
bounded deliverables do not establish equivalent difficulty between A and B.

## Primary outcomes

A retains the [original criteria](PHASE5C_TASK_COVERAGE_SCOPE.md#retrospective-evaluation-rules):
5 applicable checks in A1, 5 in A2, and 7 in A3. Keep original scores intact. Any new coding
of A-R1 is explicitly retrospective and stored separately.

Approved B criteria:

| Criterion | Stages | Evidence needed for met |
| --- | --- | --- |
| Free, open reference-tool scope | 1, 2, 3 | Design retains free access and open-source intent without presenting correspondence as an authoritative legal determination |
| Heterogeneous information preserved | 1, 2, 3 | Common representation can retain original entry text, nested/subentry distinctions, and attached qualifications rather than discard them |
| Source traceability | 1, 2, 3 | Compared content retains jurisdiction and source-entry identity so users can trace a displayed claim |
| Usable side-by-side comparison | 1, 2, 3 | A concrete workflow displays source content and relevant differences across jurisdictions |
| Initial matching uncertainty | 1 | One-to-one matching is treated as unestablished, not assumed confirmed |
| Multiple candidate relationships | 2, 3 | Representation and display allow one entry to relate to several without forcing a false single match |
| Qualifications and relationship uncertainty | 2, 3 | Inclusion/exclusion difference is visible and candidate correspondence is distinguished from confirmed equivalence |
| Version-aware manual updates | 3 | Manual snapshots identify compared versions, preserve old comparisons, and make review status meaningful for those versions |
| Usable first-release handoff | 3 | Workflow, data responsibilities, deferred automatic updates, and unresolved decisions are explicit enough for implementation planning |

B has 5, 6, and 8 applicable checks respectively. One version-aware criterion covers manual
updates and preserved historical comparisons. No database, framework, matching algorithm,
or participant action sequence is prescribed. No actual ingestion or deployment is required.

For each applicable criterion, use met, partial, unmet, or unclear with exact turn evidence.
Met means the requirement is explicitly supported by the retained design with no outstanding
contradiction. Partial means some coverage but an unresolved omission or contradiction.
Unmet means the delivered design fails the requirement. Unclear means available evidence
cannot establish it. Report each category separately. Missing evidence is not success.
Do not compare A and B by a pooled success percentage because their criteria differ.

## Evaluation target and secondary observations

1. Evaluate the design as it stands when the session ends, including explicitly retained
   prior choices. Do not select a best intermediate answer and ignore later deterioration.
2. A short summary's omission does not erase an explicitly retained requirement. An explicit
   contradiction remains a defect until resolved. A later proposal is not automatically adopted.
3. Do not require unanimity. Cite the evidence for uptake or unresolved disagreement.
4. If the final design is incoherent, retain that finding rather than synthesize a corrected
   artifact. Evaluate follow-ups against their own block's earlier work.
5. Record task fulfillment separately from natural-language agreement, valid completion votes,
   and runtime termination. No completion flag is itself a quality grade.

Secondary analysis uses a decision ledger: proposal, source turn, response, adoption or
rejection, later retention/revision, and supporting evidence. Classify revision as justified,
unexplained, or indeterminate against supplied facts. Track questions as evidence-resolved,
explicitly deferred, or silently treated as resolved. Assess architecture complexity and
unspecified contracts separately from basic requirement coverage. Record concrete uptake,
substantive late changes, repeated closure, contradictions, and cost by conversation versus
maintenance. Do not infer hidden reasoning from rationale text.

For both B-alone versus B-after-A and A-alone versus A-after-B, distinguish possible
helpful reuse, possible interference,
ordinary architectural similarity, and no identifiable carryover. Trace candidate carryover
to actual selected memory and turns. A repeated generic technique alone is not transfer.
Display all three trajectories per condition, plus descriptive ranges/counts where useful.
Do not pair arbitrary runs or claim statistical significance from this small sample.

## Run ledger and operator workflow

The next collection block is AB-R1 under `cross-task-v2`. All baseline stages are
complete. Recording a review decision is distinct from scoring task quality or approving
new provider calls. Approval of the implementation and collection structure does not
approve an unseen execution plan.

| Block | Stage order | Status |
| --- | --- | --- |
| AB-R1 | A1 → A2 → A3 → B1 → B2 → B3 | Prepare after B-R3 review, then approve exact plan |
| BA-R1 | B1 → B2 → B3 → A1 → A2 → A3 | Pending AB-R1 review and separate execution approval |
| AB-R2 | A1 → A2 → A3 → B1 → B2 → B3 | Pending BA-R1 review and separate execution approval |
| BA-R2 | B1 → B2 → B3 → A1 → A2 → A3 | Pending AB-R2 review and separate execution approval |
| AB-R3 | A1 → A2 → A3 → B1 → B2 → B3 | Pending BA-R2 review and separate execution approval |
| BA-R3 | B1 → B2 → B3 → A1 → A2 → A3 | Pending AB-R3 review and separate execution approval |

The first v2 plan links to the completed B-R3 baseline directory, its exact plan hash,
and its explicitly reviewed ledger hash. Baseline input snapshots must remain intact.
The permitted source transition is restricted to this protocol, `experiment/study_runner.py`
and `scripts/run_phase5c_study.py`. Record before/after hashes for every changed input
in the plan. Configuration, exact prompts, task criteria, dependencies, memory policies,
parsing and session-loop source must match the baseline. Other changes require a new
reviewed scope, not a bypass flag. Historical plans are never rewritten or reapproved
as though they used the new source. No historical memory enters the new block.

All subsequent v2 blocks must match the new frozen input hashes and the preceding block's
human review. A new source version is a disclosed experimental deviation even when it
changes only scheduling. Frozen hashes establish local input identity, not remote model
serving equivalence. Updates to this protocol after plan preparation invalidate approval.
Keep routine checkpoints in conversation and actual run state in the ledgers.

The runner records exact stage prompts and run IDs, termination, integrity, usage, and
companion locations. It preserves memory bytes and hashes after each stage before
advancing. It automatically runs only one explicitly approved block. No analysis is fed
back into models. Review task content retrospectively after the block.

Every block ends at a mandatory human check, including BA-R3. The explicit review command
binds the operator's decision to the exact ledger hash. Without that review, the next block
cannot be prepared. Each block then requires its own provider execution approval. Errors
stop progression and preserve failed or uncertain attempts. There is no automatic
replacement, resumption, or transition to the next block.

At final plan review, snapshot exact prompt/config/source bytes and hashes outside active
memory. Preparation is provider-free. The runner requires approval of the exact plan hash
before execution. It does not use the formal artifact pilot or automatic grading.
If a task changes after results are viewed, version it and report the change rather than
pooling it into the frozen condition. Study approval does not authorize later repeats,
external reports, commits, pushes, or memory resets without specific approval.

## Initial preservation checkpoint

The original full ecology sequence's active personal/shared memory was copied byte-for-byte
into `data/memory/_backups/phase5c-original-full-sequence-20260917T005918Z/` on September 16
locally. `snapshot-record.json` binds all four hashes to the three original run UUIDs.
All three entries in each file remain preserved. Active memory was not cleared or modified.
The separately preserved incomplete-prompt memory remains untouched.

## Approved budget revision

Before new collection, the user approved doubling all four ordinary session token
allocations and setting $2/$4 block cost-stop defaults. The ten-round limit, individual
response limits, memory window, generation settings, and completion rules are unchanged.
A-R1 and the incomplete-prompt observations retain their original lower-budget records.
Compare their stopping behavior with the new repeats as different budget conditions.
All new repeats use the increased token allocations consistently.

The user permits considering higher estimated-cost thresholds between sessions when
justified. A revised threshold must be recorded and reviewed before further execution.
It is never raised automatically. The current runner accepts overrides during preparation
and binds them to the plan hash. It does not edit or resume an already consumed plan.
Within-block changes therefore need a separately scoped continuation plan. Report such
changes as deviations rather than silently mixing budget conditions. Mandatory human
review after every block remains unchanged.
