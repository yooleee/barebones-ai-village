"""Read-only CLI for exporting a run bundle as a standalone HTML transcript."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiment.readable import cli_main

if __name__ == '__main__':
    raise SystemExit(cli_main())
