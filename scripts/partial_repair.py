"""Post hoc comparison of timing with partial and full repair on matched splits."""
import argparse
import csv
import io
import itertools
import numpy as np

from analyse_information import ROOT, OUT, ERRORS, RATES, read, register


def require(ok, message):
    if not ok:
        raise ValueError(message)


def corridor(tier):
    db, ref, fraction = {}, {}, {}
    sources = [(ROOT / "r2" / f"runs_{tier}.csv", 0),
               *((ROOT / "r2_missed" / f"runs_{q}_{tier}.csv", q) for q in (10, 20)),
               (OUT / f"runs_{tier}_32.csv", None)]
    for path, imposed in sources:
        for r in read(path):
            if r["arm"] not in ("webster_nominal", "webster_informed", "webster_forecast", "actuated"):
                continue
            q = int(r["miss_pct"]) if imposed is None else imposed
            e = int(r.get("volume_error_pct", 0))
            d, rep = int(r["draw"]), int(r["replicate"])
            arm = {"webster_nominal": "N", "webster_informed": "W0",
                   "actuated": f"A{q}", "webster_forecast": f"W{abs(e)}"}[r["arm"]]
            if r["arm"] == "webster_forecast":
                require(abs(e) in ERRORS[1:] and (e > 0) == bool((d+rep) % 2), "forecast sign")
            else:
                require(e == 0, "unexpected error")
            n, done, moving, outside = (int(r[k]) for k in
                                       ("cohort", "finished", "unfinished", "never_inserted"))
            require(n > 0 and min(done, moving, outside) >= 0 and done+moving+outside == n,
                    "invalid scheduled counts")
            require(r["tier"] == tier and q in RATES and (not q or arm.startswith("A")), "arm")
            register(db, r, arm, ref)
            key = r["pattern"], int(r["level_veh_h"]), d, rep
            fraction[key, arm] = (moving+outside)/n
    keys = list(itertools.product(("balanced", "north_south", "to_centre"),
                                  (1500, 2000, 2500), range(32), range(2)))
    require(set(ref) == set(keys) and len(db) == 576*11, "coverage")
    arms = ["N", *(f"A{x}" for x in RATES), *(f"W{x}" for x in ERRORS)]
    return ({a: np.array([[db[k, a], fraction[k, a]] for k in keys]) for a in arms},
            np.array([k[2] // 16 for k in keys]))


def external(city):
    rows = [r for r in read(OUT / "resco.csv") if r["city"] == city]
    require(len(rows) == 66 and len({(r["routes_sha256"], r["cohort"]) for r in rows}) == 1,
            "external pairing")
    panel = {}
    expected = {("nominal", 0), *(("forecast", e) for e in ERRORS),
                *(("actuated", q) for q in RATES)}
    for seed in range(601, 607):
        part = {(r["arm"], int(r["pct"])): r for r in rows if int(r["seed"]) == seed}
        require(set(part) == expected, "external seed coverage")
        hidden = [int(part["actuated", q]["hidden"]) for q in RATES]
        require(hidden[0] == 0 and hidden == sorted(hidden) and
                hidden[-1] <= int(part["nominal", 0]["cohort"]), "external mask counts")
        n = part["nominal", 0]
        for (name, pct), r in part.items():
            a = "N" if name == "nominal" else ("W" if name == "forecast" else "A") + str(pct)
            if name == "forecast" and r["green_s"] == n["green_s"]:
                r = n
            panel.setdefault(a, []).append([float(r["mean_delay_s"]), np.nan])
    require(len(panel) == 11 and all(len(x) == 6 for x in panel.values()), "external coverage")
    return {a: np.array(x) for a, x in panel.items()}, np.arange(6)//3


def choose(cost, miss, error, *, full=False):
    # Ties retain the original action. Both menus can decline their upgrade.
    base = min(("N", f"A{miss}"), key=cost.get)
    timing = min((base, f"W{error}"), key=cost.get)
    repair = min((base, "A0" if full else f"A{miss-10}"), key=cost.get)
    return base, timing, repair


def compare(data, block, miss, error, split, *, full=False):
    gain, down, up, trace = [], [], [], []
    if split:
        require(np.array_equal(np.unique(block), [0, 1]), "expected two nonempty blocks")
    for b in ([0, 1] if split else [None]):
        train = block != b if split else np.ones_like(block, dtype=bool)
        test = ~train if split else train
        cost = {a: x[train, 0].mean() for a, x in data.items()}
        base, t, r = choose(cost, miss, error, full=full)
        trace.append("/".join((base, t, r)))
        gain.append(data[base][test, 0, None] - np.stack([data[t][test, 0], data[r][test, 0]], axis=1))
        # Positive contrast favours timing. The same selected arm must cancel.
        down.append(data[t][test, 1] if t != r else np.zeros(test.sum()))
        up.append(data[r][test, 1] if t != r else np.zeros(test.sum()))
    timing, repair = np.vstack(gain).mean(axis=0)
    diff = timing-repair
    row = dict(actions="|".join(trace), timing_s=timing, repair_s=repair, difference_s=diff)
    for j in range(2):
        row[f"block{j+1}_s"] = float((gain[j][:, 0] - gain[j][:, 1]).mean()) if split else ""
    for h in (300, 1200):
        row[f"lo_{h}"] = diff - h*np.concatenate(down).mean()
        row[f"hi_{h}"] = diff + h*np.concatenate(up).mean()
    return row


def external_splits(data, q, e):
    # Seed 601 anchors one half to avoid counting complements twice.
    checks = []
    for pair in itertools.combinations(range(1, 6), 2):
        block = np.ones(6, dtype=int)
        block[[0, *pair]] = 0
        checks.append(compare(data, block, q, e, True))
    delta = [x["difference_s"] for x in checks]
    return dict(split_min=round(min(delta), 6), split_max=round(max(delta), 6),
                splits_using_timing=sum("/W" in x["actions"] for x in checks))


def generate():
    surface = {(r["study"], int(r["miss_pct"]), int(r["forecast_error_pct"])): r
               for r in read(OUT / "surface_32.csv")}
    rows = []
    for site in ("low", "medium", "high", "cologne1", "ingolstadt1"):
        local = site in ("low", "medium", "high")
        data, block = corridor(site) if local else external(site)
        for q, e in itertools.product(RATES[1:], ERRORS):
            gap = data[f"W{e}"][:, 0].mean()-data[f"A{q}"][:, 0].mean()
            require(abs(gap-float(surface[site, q, e]["timed_minus_actuated_s"])) < 0.000051,
                    "original surface mismatch")
            for split in (False, True):
                result = compare(data, block, q, e, split)
                # Apply the original A0 menu on exactly the same training and test schedules.
                full = compare(data, block, q, e, split, full=True)
                require(result["timing_s"] == full["timing_s"], "timing menu changed")
                if q == 10:
                    require(result["actions"] == full["actions"], "identical repairs disagreed")
                if not split:
                    for k, old in (("repair_s", "repair_option_s"), ("timing_s", "timing_option_s")):
                        require(abs(full[k]-float(surface[site, q, e][old])) < 0.000051,
                                "original upgrade mismatch")
                stress = (external_splits(data, q, e) if split and not local
                          else dict(split_min="", split_max="", splits_using_timing=""))
                fields = {}
                for prefix, scores in (("", result), ("full_", full)):
                    for k, v in scores.items():
                        if prefix and k == "timing_s":
                            continue
                        if not local and k.startswith(("lo_", "hi_")):
                            v = ""
                        fields[prefix+k] = v if isinstance(v, str) else round(float(v), 6)
                rows.append(dict(study=site, miss_pct=q, error_pct=e, mode="held" if split else "fit",
                                 **fields, **stress))
    out = io.StringIO()
    writer = csv.DictWriter(out, rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def verify(write=False):
    path = OUT / "partial.csv"
    data = generate()
    if write:
        path.write_text(data, encoding="utf8", newline="\n")
    require(path.read_text(encoding="utf8") == data, "partial.csv")
    print("Verified 100 matched partial and full repair comparisons, fitted and held out.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    verify(parser.parse_args().write)
