"""Prepare, execute, or record human review of one bounded Phase 5C block."""
import argparse
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiment.study_runner import BLOCKS, STUDY_ORDERS, execute, prepare, record_review


def main() -> int:
    """Parse explicit operator actions and return nonzero for stopped or rejected work."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--study-root', type=Path, required=True)
    prep.add_argument('--block', choices=BLOCKS, required=True)
    prep.add_argument('--study-version', choices=STUDY_ORDERS, default='repeatability-v1')
    prep.add_argument('--baseline-block', type=Path,
                      help='Reviewed B-R3 directory, required only for cross-task-v2 AB-R1.')
    prep.add_argument('--cost-stop-usd', type=float,
                      help='Override the plan threshold (defaults: $2 for three stages, $4 for six).')
    run = commands.add_parser('execute')
    run.add_argument('plan', type=Path)
    run.add_argument('--approve-sha256', required=True)
    review = commands.add_parser('review', help='Record a human check and permit next-block preparation')
    review.add_argument('block_directory', type=Path)
    review.add_argument('--approve-ledger-sha256', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            path = prepare(args.study_root, args.block, args.cost_stop_usd,
                           study_version=args.study_version, baseline_block=args.baseline_block)
            print(path)
            print('Plan SHA-256:', hashlib.sha256(path.read_bytes()).hexdigest())
        elif args.command == 'execute':
            # Credential loading happens only in this explicitly approved execution path.
            from dotenv import load_dotenv
            load_dotenv(Path(__file__).resolve().parents[1] / '.env', override=False)
            result = execute(args.plan, args.approve_sha256)
            print(result['status'])
            print('Review ledger SHA-256:', hashlib.sha256((args.plan.parent / 'ledger.json').read_bytes()).hexdigest())
            return 0 if result['status'] == 'awaiting_human_review' else 1
        else:
            record_review(args.block_directory, args.approve_ledger_sha256)
            print('Human review recorded. Next block still requires a separately approved plan.')
    except (ValueError, OSError, KeyError) as exc:
        print(f'Action rejected ({type(exc).__name__}). Inspect the plan and evidence.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
