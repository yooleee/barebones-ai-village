"""Command-line entry point for read-only run-bundle inspection."""

import sys
from pathlib import Path


# Direct script execution places scripts/ rather than the project root on
# sys.path. Add the known parent so the local experiment package is importable
# without requiring an editable installation.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiment.inspection import cli_main


if __name__ == "__main__":
    raise SystemExit(cli_main())
