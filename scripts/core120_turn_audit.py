"""Compare identical turn fixtures and check complete frame logs."""
from itertools import product
from pathlib import Path
from statistics import median

from core120_ride_audit import read, summarize

DATA = Path(__file__).resolve().parents[1]/"research/results/explorer/turning"


def compare(rows):
    keys = "sign kind offset step reverse approach heading".split()
    cases = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        policy = row["preview"]
        if (key, policy) in cases or any(row[k] not in ("True", "False") for k in ("hit", "cleared", "preview")):
            raise ValueError("Invalid or duplicate fixture")
        cases[key, policy] = row["hit"] == "True", row["cleared"] == "True", float(row["time"])
    matrix = set(product(("-1", "1"), ("car", "motorcycle", "bus"), ("-3", "0", "3"),
                         ("0.016667", "0.033333", "0.080000"), ("False", "True"),
                         ("6", "10"), ("0", "45", "90")))
    if set(cases) != set(product(matrix, ("False", "True"))):
        raise ValueError("Incomplete fixture set")
    for key in matrix:
        opposite = (*key[:4], str(key[4] == "False"), *key[5:])
        if cases[key, "True"] != cases[opposite, "True"]:
            raise ValueError("Actor order affects outcome")
    change = [round(cases[key, "True"][2]-cases[key, "False"][2], 4) for key in matrix
              if all(cases[key, p][:2] == (False, True) for p in ("True", "False"))]
    return {p: (sum(cases[k, p][0] for k in matrix), sum(not cases[k, p][1] for k in matrix))
            for p in ("False", "True")}, len(change), median(change), max(change)


if __name__ == "__main__":
    print("Overlap and non-clearance by preview policy, paired count, median and maximum delay",
          compare(read(DATA/"turns.csv")))
    walkers = read(DATA/"walking-turns.csv")
    if len(walkers) != 54 or any(r["hit"] != "False" or r["cleared"] != "True" for r in walkers):
        raise ValueError("Check pedestrian encounters")
    print("Moving pedestrian encounters", len(walkers))
    for name in ("streaming", "street", "staggered"):
        rows = read(DATA/(name+".csv"))
        print(name, summarize(rows, 5400))
        print("Fixed camera positions 396 and 821", rows[396]["ms"], rows[821]["ms"])
        slow = [r for r in rows if float(r["ms"]) > 50]
        if slow:
            print("Over 50 ms with prep under 3 ms", sum(float(r["prep"]) < 3 for r in slow),
                  "median readback ms", median(float(r["readback"]) for r in slow))
