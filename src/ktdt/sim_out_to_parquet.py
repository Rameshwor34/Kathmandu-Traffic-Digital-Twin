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

FCD_FIELDS = (
    "timestep", "vehicle_id", "vehicle_type", "lane", "pos",
    "speed", "angle", "x", "y",
)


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


def fcd_rows(fcd_path: Path) -> list[dict]:
    """Parse SUMO FCD XML into list of dicts (one per vehicle-timestep)."""
    rows: list[dict] = []
    tree = ET.parse(fcd_path)
    for timestep_elem in tree.getroot().findall("timestep"):
        t = float(timestep_elem.get("time", "0"))
        for vehicle in timestep_elem.findall("vehicle"):
            row = {
                "timestep": t,
                "vehicle_id": vehicle.get("id", ""),
                "vehicle_type": vehicle.get("type", ""),
                "lane": vehicle.get("lane", ""),
                "pos": float(vehicle.get("pos", "0") or 0),
                "speed": float(vehicle.get("speed", "0") or 0),
                "angle": float(vehicle.get("angle", "0") or 0),
                "x": float(vehicle.get("x", "0") or 0),
                "y": float(vehicle.get("y", "0") or 0),
            }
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
    table = table.replace_schema_metadata({
        b"source": str(tripinfo_path).encode("utf-8"),
        b"tool": b"ktdt.sim_out_to_parquet",
    })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out_path, compression="zstd")
    return len(rows)


def convert_fcd(fcd_path: Path, out_path: Path) -> int:
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = fcd_rows(fcd_path)
    if not rows:
        raise RuntimeError(f"no vehicle data in FCD output: {fcd_path}")
    table = pa.table({k: [r[k] for r in rows] for k in FCD_FIELDS})
    table = table.replace_schema_metadata({
        b"source": str(fcd_path).encode("utf-8"),
        b"tool": b"ktdt.sim_out_to_parquet.fcd",
    })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out_path, compression="zstd")
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    trip = sub.add_parser("tripinfo", help="convert tripinfo.xml -> parquet")
    trip.add_argument("tripinfo")
    trip.add_argument("out")

    fcd = sub.add_parser("fcd", help="convert fcd.xml -> parquet")
    fcd.add_argument("fcd")
    fcd.add_argument("out")

    args = parser.parse_args(argv)
    if args.command == "tripinfo":
        count = convert(Path(args.tripinfo), Path(args.out))
        print(f"wrote {count} rows -> {args.out}")
    elif args.command == "fcd":
        count = convert_fcd(Path(args.fcd), Path(args.out))
        print(f"wrote {count} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
