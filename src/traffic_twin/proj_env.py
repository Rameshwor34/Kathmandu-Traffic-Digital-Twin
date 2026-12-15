"""Keep rasterio and pyproj on their own bundled PROJ and GDAL data.

The rasterio and pyproj wheels each ship a ``proj.db`` matching the PROJ
library they were built against. A machine-wide ``PROJ_LIB`` or ``PROJ_DATA``
set by another product (on the owner machine: PostgreSQL 18 / PostGIS) makes
both libraries load that foreign ``proj.db`` instead, and CRS operations fail
with ``proj_create_from_database`` errors (docs/ENVIRONMENT.md, S2).

The same installer also sets ``GDAL_DATA`` to its own GDAL data directory,
which does not match the GDAL bundled in the rasterio wheel; it is treated the
same way. Observed on the owner machine (S4, 2026-12-15):
``PROJ_LIB=C:\\Program Files\\PostgreSQL\\18\\share\\contrib\\postgis-3.6\\proj`` and
``GDAL_DATA=C:\\Program Files\\PostgreSQL\\18\\gdal-data``.

``isolate_proj_environment()`` removes those variables from *this process
only* when they point outside the active Python environment. It must run
before rasterio or pyproj is imported. Nothing on the system is changed.
Import cost: standard library only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import MutableMapping

PROJ_VARIABLES = ("PROJ_LIB", "PROJ_DATA", "GDAL_DATA")


def _is_inside(path_text: str, root: Path) -> bool:
    try:
        candidate = Path(path_text).resolve()
        base = root.resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    return candidate == base or base in candidate.parents


def isolate_proj_environment(
    environ: MutableMapping[str, str] | None = None,
    *,
    prefix: str | Path | None = None,
    verbose: bool = True,
) -> dict[str, str]:
    """Drop PROJ_LIB/PROJ_DATA/GDAL_DATA that point outside ``prefix`` (default ``sys.prefix``).

    Each of these variables may hold several paths (``os.pathsep``-separated);
    a variable is kept only if every listed path lies inside the environment.
    Returns the removed variables and their former values.
    """
    env = os.environ if environ is None else environ
    root = Path(sys.prefix if prefix is None else prefix)
    removed: dict[str, str] = {}
    for name in PROJ_VARIABLES:
        value = env.get(name)
        if value is None:
            continue
        parts = [part for part in value.split(os.pathsep) if part.strip()]
        if parts and all(_is_inside(part, root) for part in parts):
            continue
        removed[name] = value
        del env[name]
    if removed and verbose:
        listing = ", ".join(f"{key}={val}" for key, val in removed.items())
        print(
            f"[proj_env] ignoring foreign PROJ/GDAL data for this process: {listing}",
            file=sys.stderr,
        )
    return removed


__all__ = ["PROJ_VARIABLES", "isolate_proj_environment"]
