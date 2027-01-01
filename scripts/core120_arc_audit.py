"""Audit the desktop arc and braking fixtures separately from traffic observations."""
from itertools import product
from pathlib import Path
from math import sqrt
from core120_ride_audit import read, summarize

ROOT = Path(__file__).resolve().parents[1]/"research/results/explorer/arcs"


def arcs(rows):
    expected = set(product(("6", "10", "14"), ("-1", "1"), ("car", "bus", "motorcycle"),
                           ("-3", "0", "3"), ("0.016667", "0.033333", "0.080000"), ("False", "True")))
    found = {}
    for row in rows:
        key = tuple(row[k] for k in ("radius", "sign", "other", "offset", "dt", "reverse"))
        if key not in expected or key in found:
            raise ValueError("Duplicate or invalid case")
        if row["contact"] != "False" or row["clear"] != "True" or not 0 < float(row["time"]) <= 17:
            raise ValueError("Unresolved turn")
        found[key] = float(row["time"])
    if found.keys() != expected:
        raise ValueError("Incomplete matrix")
    for key, duration in found.items():
        if found[key[:-1]+(str(key[-1] == "False"),)] != duration:
            raise ValueError("Order sensitivity")
    return len(found), max(found.values())


def brakes(rows):
    pairs = set(product((6, 12, 16), (-.08, 0, .08)))
    for row in rows:
        v, grade, distance = (float(row[key]) for key in ("speed", "grade", "distance"))
        expected = v*v*sqrt(1+grade*grade)/(2*9.81*(.82+grade))
        if (v, grade) not in pairs or not abs(expected-distance) < .005:
            raise ValueError("Inconsistent stop")
        pairs.remove((v, grade))
    if pairs:
        raise ValueError("Incomplete stops")


if __name__ == "__main__":
    print("Turn count and slowest clearance", arcs(read(ROOT/"arcs.csv")))
    brakes(read(ROOT/"braking.csv"))
    print("All nine braking checks passed")
    for preset in ("terrain", "ride"):
        print(preset, summarize(read(ROOT/(preset+".csv")), 5400))
