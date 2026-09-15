# Phase 5 roster-flexibility architecture review

Status: dedicated review session requested by the user on 2026-09-11. This is an
agenda for a separately reviewed unit, not an implementation specification or a paid
experiment approval. Defer the Luna-specific opt-in patch to this broader assessment.

## Purpose and placement

Make it reasonable to add and remove models and declare different collaborating
rosters alongside different memory configurations. Treat roster composition as an
experimental factor rather than a permanently fixed three-model application design.
Preserve lightweight raw-API orchestration and avoid building a generic framework
before concrete needs justify it.

Reserve a full architecture-review session within Phase 5, before broad roster-by-memory
comparisons. Prioritize diagnosis and disposition of the Phase 5A gate first, as the user clarified
after the supplemental run. This architecture review is separate from 5A closure.
Do not renumber Phase 5B or 5C or assume 5A is complete. Any resulting implementation
should be scoped as its own unit with explicit prerequisites and acceptance checks.
The [Luna assessment](PHASE5A_LUNA_MIGRATION_PROPOSAL.md) is input to this review,
not the predetermined architecture or the sole model family it should support.

## Questions to resolve from source evidence

- Separate participant identity, persona, provider, exact model ID, and memory ownership.
  Assess multiple participants using one model and multiple models using one provider.
- Identify fixed roster assumptions in configuration, agent construction, cost controls,
  approval quorum, operators, inspectors, memory policies, and reporting.
- Define model-specific generation settings and capability validation at provider
  boundaries. Unsupported options should fail clearly before paid execution.
- Associate pricing and reported usage with the actual model and frozen condition,
  rather than a historical participant name or one price pair per provider.
- Declare roster additions/removals between runs. Review mid-session membership changes
  separately, including approval quorum and memory access. Do not assume they are needed.
- Preserve experiment provenance when comparing roster and memory combinations. Freeze
  identities, versions, parameters, budgets, and access permissions for each condition.
- Keep persona and approach flexible. Do not equate a model's capability with an exclusive
  proposer/reviewer role or silently change memory ownership during a model substitution.
- Coordinate with the deferred action-metadata/expressive-content review. Assess whether
  it belongs in the same discussion without silently bundling its implementation.

## Expected review deliverables

A source-backed map of current constraints, a smallest useful interface proposal,
alternatives and tradeoffs, a migration path preserving historical evidence, and a
short implementation sequence. Include cases for adding a provider model, swapping a
model in a participant slot, removing a participant between runs, and running two
same-provider models at different prices. Distinguish configuration-only changes from
cases requiring a new adapter or capability implementation.

Proposed acceptance outcomes for the later scoped implementation:

- A supported model can be added or removed without scattered hardcoded participant edits.
- Model-specific options and prices are validated and captured in the run contract.
- Quorum uses the declared roster, and memory access remains attributable and authorized.
- The same task can be planned with different rosters and memory policies without
  rewriting historical fixtures or weakening inspection and artifact invariants.
- Invalid combinations fail offline. Live provider compatibility remains separately
  approved and does not imply model superiority or a permanent roster decision.

This session should explain the design before implementation and resolve material
choices with the user. No new dependency, provider call, roster migration, commit,
push, or external report is authorized by the agenda.
