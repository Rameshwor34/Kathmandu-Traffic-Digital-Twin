"""Run road-network analytics on an extracted GraphML graph.

Usage:
    python scripts/network_analytics.py <graph.graphml> [--section NAME ...]

All metrics describe network structure. None of them is a traffic measurement.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from traffic_twin.analysis.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
