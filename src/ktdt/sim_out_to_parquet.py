"""SUMO outputs -> zstd Parquet (directive §9, M12+; tripinfo core in M10).

Minimal, honest core: convert a SUMO tripinfo XML file to a Parquet table
(one row per completed vehicle). Full FCD/emissions/detector conversion
lands with M12 scenario runs. Output compression is zstd (registered in
the Parquet metadata via pyarrow).
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

NUMERIC_FIELDS = (
    "depart", "arrival", "duration", "routeLength", "waitingTime",
    "waitingCount", "stopTime", "timeLoss",
)
STRING_FIELDS = ("id", "vType", "departLane", "arrivalLane")


def tripinfo_rows(tripinfo_path: Path) -> list[dict]:
    rows: list[dict] = []
    for trip in ET.parse(tripinfo_path).getroot().findall(".//tripinfo"):
        row: dict = {}
        for key in STRING_FIELDS:
            row[key] = str(trip.get(key, ""))
        for key in NUMERIC_FIELDS:
            row[key] = float(trip.get(key, 0.0) or 0.0)
        rows.append(row)
    return rows


def convert(tripinfo_path: Path, out_path: Path) -> int:
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = tripinfo_rows(tripinfo_path)
    table = pa.table(
        {**{k: [r[k] for r in rows] for k in STRING_FIELDS},
         **{k: [r[k] for r in rows] for k in NUMERIC_FIELDS}}
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        table, out_path, compression="zstd",
        metadata={b"source": str(tripinfo_path).encode("utf-8"), b"tool": b"ktdt.sim_out_to_parquet"},
    )
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tripinfo")
    parser.add_argument("out")
    args = parser.parse_args(argv)
    count = convert(Path(args.tripinfo), Path(args.out))
    print(f"wrote {count} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
