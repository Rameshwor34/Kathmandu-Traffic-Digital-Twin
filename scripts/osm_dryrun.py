"""Print the M2-U1 dry-run extraction plan (writes nothing by default)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from traffic_twin.extraction.dryrun import main


if __name__ == "__main__":
    raise SystemExit(main())
