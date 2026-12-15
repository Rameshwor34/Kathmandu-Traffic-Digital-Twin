"""Session-wide test setup.

Runs before any test module is imported, so rasterio and pyproj load their own
bundled PROJ databases even when the machine sets PROJ_LIB/PROJ_DATA for
another product (see src/traffic_twin/proj_env.py, docs/ENVIRONMENT.md).
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from traffic_twin.proj_env import isolate_proj_environment  # noqa: E402

isolate_proj_environment()
