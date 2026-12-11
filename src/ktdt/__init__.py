"""KTDT v2 pipeline package (directive v2, M10+).

Thin, honest entry points over the existing `traffic_twin` code and the
`scripts/` tools. Modules added per milestone:
  - build_all          resumable/idempotent corpus build (M10 skeleton)
  - audit              §13 acceptance audit (M10 skeleton, mostly FAIL)
  - bake_replay        .ktdt replay baker (M16; format doc first)
  - sim_out_to_parquet SUMO outputs -> zstd Parquet (M12+)
"""

__all__ = ["build_all", "audit", "bake_replay", "sim_out_to_parquet"]
__version__ = "0.10.0"
