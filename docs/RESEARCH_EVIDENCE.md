# Using research evidence

A valid run bundle establishes record integrity, not task success. Criterion coverage does
not establish working software, a memory benefit or superior group performance. Model-written
rationales are not verified hidden reasoning.

For a meaningful study, retain the question, exact conditions and inputs, declared controls,
procedure, evaluation rules, raw evidence locations, results and limitations. Record deviations
and retrospective judgments explicitly. Keep missing information unknown. These belong in
one existing study owner and its supporting artifacts, not separate documents per checkpoint.

Tasks, model rosters and memory policies may vary between studies. When attributing an effect
to memory, use matched conditions or another explicit control design. Repetition describes
variation under the observed conditions. It does not remove confounding or create a held-out
test retrospectively. Distinguish delivered context from model claims about using it.

## Evidence availability

The [index](README.md) links to technical contracts and study findings. This release
includes the Phase 5C protocols, prompts, [findings and limitations](phases/phase5/fresh_reaudit/CONSOLIDATED_REPORT.md)
and sanitized regression fixtures. The [dated records](archive/records/daily/) retain
technical decisions, reported checks, and human and AI contributions. Codex edited
the release copies to omit administrative commentary and mark private evidence.

Commit IDs in historical reports identify revisions in the original private repository.
For example, `5e17f5a` on `pre-audit` identifies the original Phase 5C audit package,
including sealed assessments and criterion ledgers. These references document provenance.
A public clone cannot recover the private records or independently replay the full audit.

Preserve failed attempts and corrections alongside successes. Distinguish tracked artifacts,
local ignored evidence and unavailable files. Hashes detect changes but cannot reconstruct
missing source from a dirty worktree. Historical test counts describe their checkpoint, not
current verification. Do not rerun old analysis scripts blindly when they overwrite dated
outputs or depend on superseded inventories.

Record actual contributions, decisions and material AI assistance when reporting ownership.
Daily contribution records have that separate purpose and are not project instructions.
Temporary audit files are not durable research evidence. External reports can summarize the
existing owner without creating another parallel research narrative.

The private archive at `archive/2026-09-25/` preserves original `data/` and `logs/`
paths. Its `manifest.json` records file hashes and sizes. Absolute paths in sealed
records describe the original environment. Consumed plans remain closed.

## Sanitized historical regression fixtures

The 27 JSONL sessions under `logs/` are derived test fixtures. They preserve the order,
roles, model identifiers, timestamps, response classifications where recorded, and
original token counts for 439 turns. Token counts describe the original runs and
cannot be reconstructed from the visible text.

The fixtures clear `thinking` and `raw_response` wherever present. Explicit markers
replace 84 message bodies, including user input, one complete discussion, malformed
responses and messages with embedded reasoning sections. Remaining assistant text
is model-generated and may contain errors. Redaction limits what can be inferred
from the dialogue or tested against future detectors.

The three sequence manifests and nine run metadata files retain their original
measurements. Usage covers recorded provider operations beyond the visible
conversation. Memory snapshot and terminal transcript paths refer to private
artifacts. The original sessions, participant memories and shared decisions remain
in the private research collection.
