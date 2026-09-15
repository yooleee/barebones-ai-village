# Phase 5B protected memory-budget proposal

Status: implementation authorized and applied on 2026-09-11. The user increased personal
summaries to 8,000 tokens per participant. Conversation remains 20,000 per participant,
decision extraction 4,000 per participant, and shared merge 4,000 per session. No provider
run is included. Allocations remain adjustable between sessions.

## Outcome

Conversation must not consume the allowance intended for later memory maintenance.
Personal summaries must not consume the allowance intended for shared-decision work.
The user can adjust allocations between runs, and the record identifies the limits that
actually applied. A protected opportunity to generate memory does not guarantee that the
memory is useful, accurate, complete, or successfully produced.

The [book-club analysis](PHASE5B_BOOK_CLUB_ANALYSIS.md) motivates this boundary. Initial
conversation exhausted the ordinary per-participant budget before any personal summary.
The follow-up produced personal summaries but exhausted the remaining allowance before
shared decision extraction. These are distinct observed cases, not hypothetical needs.

## Recommended smallest allocation structure

Keep conversation separate from three existing provider-backed maintenance purposes:

| Allocation | Ownership | Reason for separation |
|---|---|---|
| Conversation | Per participant in ordinary mode | Bound main-task work without spending maintenance reserves. |
| Personal summary | Per participant | A long summary request from one participant should not deprive another of its opportunity. |
| Decision extraction | Per participant | Personal summaries must not starve the later shared-memory inputs. |
| Shared merge | Per session | Extraction must not consume the allowance for the one selected merger. |

These map to existing ModelOperationPurpose values and the current three-pass shutdown.
Writes themselves are not provider calls. Storage and context-byte limits remain separate.
No new memory pipeline, learned allocator, policy representation, or task-role machinery
is needed to express this structure. The existing shared-memory merge selects overlapping
decisions. Budget separation does not validate that policy's definition of useful memory
or make group agreement a research acceptance criterion.

Use a common configurable starting allocation for participants, without selecting limits
based on hardcoded model names. Per-model overrides can be a later addition if observations
justify them. Do not implement arbitrary nested budget trees for hypothetical future stages.
Further distinct operations can acquire explicit allocations when those operations exist.

## Adjustment and cost tradeoffs

Record concrete limits before each run and keep them fixed during that run. Adjust them
between runs or task pairs based on observed input length, output length, skipped stages,
cost, and memory quality. Changes to allocations are experimental configuration changes.
For a planned matched comparison, keep relevant allowances comparable or report differences.
An automatic within-run allocator would itself be a research factor and is deferred.

The second session's personal summaries consumed input/output tokens as follows:
Haiku 4,803/332, Mini 4,267/150, Flash 4,546/438. Most expense was reading the request,
not writing the summary. These are observations for this task and context, not recommended
universal limits. Extraction and merger needs remain unmeasured in this pair.

## Selected starting allocations

The user chose to retain conversation capacity and add maintenance reserves, rather
than take tokens away from conversation. Decision extraction and shared merge start at 20% of the ordinary per-participant
conversation allowance. The user subsequently raised personal summaries to 40% (8,000). For shared merge, the denominator
is that same per-participant allowance, not the sum across the roster.

| Allocation | Initial tokens | Scope |
|---|---:|---|
| Conversation | 20,000 | Each participant |
| Personal summary | 8,000 | Each participant |
| Decision extraction | 4,000 | Each participant |
| Shared merge | 4,000 | Entire session |

For the current three participants, nominal conversation capacity is 60,000 tokens and
additional maintenance capacity is 40,000, for 100,000 total. This is an allocation total,
not guaranteed consumption or a hard billing ceiling. It counts reported input plus
output tokens, including billed reasoning where supplied. The user can increase or
decrease the stage settings after analyzing a session or task pair. Resolve and record
the concrete values for each run. No automatic within-run resizing or reserve borrowing
is included. The 20% choice is the starting allocation, not a permanently fixed ratio.

The previously observed summary totals were 5,135 (Haiku), 4,417 (Mini), and 4,984 (Flash).
All exceeded the original proposed 4,000-token summary allowance and fit within the
subsequently selected 8,000-token allowance. This is historical request size, not a
guarantee for later tasks. Under the retained reported-usage
pre-call semantics, an eligible first call can exceed its reserve, and later calls in
that allocation must then stop. The 8,000 setting does not guarantee that a later full summary fits within the allowance. Preserve actual usage and overshoot for analysis.
Do not silently truncate session context or increase limits to make the numbers fit.

Display or record the effective allocations and their aggregate implications. Token
counts do not imply equal provider costs. No provider run is authorized by allocation
selection. Existing configurations retain their meaning when the new optional configuration is absent.

Limits remain reported-usage pre-call gates unless separately redesigned. A call can cross
its threshold before usage is known. Call bounds and output caps complement token limits,
but no invoice-level guarantee follows. Exhaustion, missing usage, provider errors, and
fallback writes must remain distinguishable. Document existing provider retries accurately.

## Responsibilities and compatibility

- `village/config.py`: validate an explicit ordinary-run allocation configuration. Omitted
  configuration preserves legacy behavior, rather than reinterpreting existing settings.
- `village/cost_controller.py`: account by participant and operation purpose, distinguish
  conversation exhaustion from maintenance eligibility, and enforce the resolved limits.
  Other silence reasons must not be treated as budget exhaustion or unrestricted recovery.
- `village/chat_room.py`: retain stage order and current policy prerequisites, allowing
  eligible maintenance after conversation stops and recording why any stage is skipped.
- `main.py` and `experiment/schema.py`: preserve the effective configuration in run evidence.
  Inspection/serialization changes, if required, must remain additive for old bundles.
- Existing SDK adapters and memory policies keep their responsibilities. No-persistence
  continues to skip maintenance rather than spending reserves merely because they exist.

Formal runs already separate inference from a single shutdown bucket. Their known legacy
cap mismatch is a separate contract issue. The ordinary-run proposal must neither silently
alter frozen formal budgets nor route ordinary conversation through formal artifact mode.
Any unsupported combination should be rejected clearly before provider construction.

## Acceptance checks for the implementation proposal

Use the existing cost-controller and recorded session interfaces:

1. Exhausting conversation prevents another conversation call but leaves an explicitly
   funded personal summary eligible. This tests allocation, not summary quality.
2. Personal-summary exhaustion cannot spend extraction or merge reserves. One participant
   cannot consume another's protected share. Skipped stages have attributable reasons.
3. A provider-free session with mocked SDK responses completes eligible maintenance after
   a budget-ended conversation, with matching recorded limits, usage, and writes.
4. No-persistence makes no maintenance provider calls. Legacy configurations and historical
   evidence retain their meanings. Formal-budget behavior does not change silently.
5. Provider failure, unavailable usage, invalid allocation values, and recording failures
   preserve their existing safety boundaries and do not trigger unbounded work.

Run focused tests first, then the full offline suite because shared accounting and evidence
are involved. No live success criterion requires all summaries or shared decisions to be
useful. User-run analysis evaluates that separately. The implemented configuration and additive evidence field are described below.
Participation framing remains a separate proposed unit.

## Implemented configuration and verification

`cost_controls.memory_token_budgets` contains `personal_summary`, `decision_extraction`,
and `consensus_merge`, each a nonnegative integer token allowance. Zero disables that
stage's provider calls. All three keys are required when enabled. Omitting the mapping
preserves the legacy all-purpose participant cap. The repository configuration enables
8,000 / 4,000 / 4,000. The existing `per_agent_token_cap` then applies to conversation
and its tool follow-ups, while maintenance is counted separately.

Formal run plans take precedence and ignore these ordinary-run reserves. Their manifests
declare only the formal budget. This does not repair the previously documented formal
cap mismatch. No source, prompt, roster, or historical evidence is changed by selection.

`execution.memory_token_budgets` is an optional additive manifest field. Historical
records without it remain readable. Provider operation events already identify owner,
purpose, and token usage, so stage accounting can be reconstructed without new event types.
Conversation budget silence permits funded maintenance, while provider-error silence
continues to block calls and is now identified correctly in summary skip evidence.

The initial cost-controller regression failed on summary eligibility after conversation
exhaustion, then passed with protected allocations. Mocked SDK session tests exercise
all maintenance passes and manifest roundtrip, valid bundle inspection, and no-persistence
skips. Recording failure is tested with protected reserves as well as legacy configuration.
Final verification results are recorded below.

Final full-suite result: 786 passed, three failed in 18.79 seconds. The failures are
historical-log calibration/count assertions that include the two new gitignored book-club
logs: one detector calibration and two legacy-loader collection checks. Running those
three checks on their original collection with only in-process filtering passed. Neither
logs nor detector behavior were modified. `git diff --check` passed. No live provider
validation, commit, push, or external report occurred for this implementation.

Independent review accepted the five implementation outcomes, reran 188 focused tests
successfully, and reproduced the same full-suite result (786 passed, three local-log
collection failures). Its note about stale 20% summary wording was corrected to 40%.
