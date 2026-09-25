"""Fixed historical corpora shared by detector and legacy-reader regressions.

Membership comes from the Phase 2 baseline at Git revision 3962724. Explicit paths
keep later local sessions out of calibration without requiring Git during tests.
"""

from pathlib import Path


CALIBRATION_LOGS = (
    "logs/phase_1/session_20260228_165323.jsonl",
    "logs/phase_1/session_20260228_171123.jsonl",
    "logs/phase_1/session_20260228_171829.jsonl",
    "logs/phase_1/session_20260228_175440.jsonl",
    "logs/phase_1/session_20260228_211451.jsonl",
    "logs/phase_1/session_20260301_214651.jsonl",
    "logs/phase_1/session_20260301_214956.jsonl",
    "logs/phase_1/session_20260302_012502.jsonl",
    "logs/phase_1/session_20260302_143642.jsonl",
    "logs/phase_1/session_20260302_151939.jsonl",
    "logs/phase_1/session_20260302_160043.jsonl",
    "logs/phase_1/session_20260302_160807.jsonl",
    "logs/phase_1/session_20260302_203939.jsonl",
    "logs/phase_1/session_20260302_210617.jsonl",
    "logs/phase_2a/session_20260305_220204.jsonl",
)

REPLICATION_LOGS = (
    "logs/validation/poem_memory_sequences/session_logs/experiment_A/run_1/session_20260903_180308.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_A/run_2/session_20260903_180455.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_A/run_3/session_20260903_180553.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_B/run_1/session_20260903_180641.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_B/run_2/session_20260903_180751.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_B/run_3/session_20260903_180833.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_C/run_1/session_20260903_180938.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_C/run_2/session_20260903_181045.jsonl",
    "logs/validation/poem_memory_sequences/session_logs/experiment_C/run_3/session_20260903_181115.jsonl",
    "logs/validation/poem_replication/run_1/session_20260903_174125.jsonl",
    "logs/validation/poem_replication/run_2/session_20260903_174333.jsonl",
    "logs/validation/poem_replication/run_3/session_20260903_174528.jsonl",
)


def historical_log_paths(root: Path, *, include_replications: bool = True) -> list[Path]:
    """Resolve the fixed calibration or extended compatibility corpus.

    Args:
        root: Repository root containing the historical logs.
        include_replications: Include the twelve original poem replication logs.

    Returns:
        Sorted paths to all required members, including any that are missing.

    Why:
        New local runs must not change calibration expectations. Missing fixtures
        must fail when read rather than silently shrinking the historical corpus.
    """
    names = CALIBRATION_LOGS + (REPLICATION_LOGS if include_replications else ())
    return sorted(root / name for name in names)
