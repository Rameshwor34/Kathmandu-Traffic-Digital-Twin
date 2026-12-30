"""Verify the frozen fresh-demand test and reproduce the reporting tables offline."""
import argparse
import hashlib

import numpy as np

import analyse_challenge as ac
from review_selection import check, risk, worst_gap

OUT = ac.DATA / "prospective"
ARMS = ac.ARMS


def panel(rows):
    z = np.empty((9, 8, 2, 5, 6), dtype=np.int64)
    pairs, phases = {}, {}
    for r in rows:
        k, d, rep, seed = (int(r[f]) for f in ("case", "draw", "replicate", "seed"))
        check(k in range(9) and d in range(8) and rep in range(2)
              and seed == 180001 + 16*k + 2*d + rep, "schedule")
        check((r["pattern"], int(r["level"])) == ac.CASES[k], "case")
        key = k, d, rep, ARMS.index(r["arm"])
        check(key not in phases, "duplicate")
        phases[key] = r["phase"]
        signature = (r["routes_sha256"], r["cohort"], r["volume"])
        check(len(bytes.fromhex(signature[0])) == 32 and pairs.setdefault(seed, signature) == signature,
              "pairing")
        ac.audit_run(dict(r, timeout="300"))
        n = int(r["cohort"])
        opened = n - int(r["finished"])
        if not opened:
            check(all(r[f[4:]] == r[f] for f in r if f.startswith("end_")), "complete changed")
        def ms(prefix):
            value = 1000*float(r[prefix+"mean_delay_s"])
            check(abs(round(value)-value) < 1e-6, "precision")
            return round(value)
        z[key] = ms(""), opened, ms("end_"), n-int(r["end_finished"]), n, int(r["end_stop_s"]) if opened else 0
    check(len(phases) == 720 and len({v[0] for v in pairs.values()}) == 144, "coverage")
    old = list(ac.read(ac.DATA / "r2/runs_high.csv"))
    check(set(pairs).isdisjoint(int(r["seed"]) for r in old), "reused R2 seed")
    check({v[0] for v in pairs.values()}.isdisjoint(r["routes_sha256"] for r in old),
          "reused R2 route file")
    return z, phases


def replay(z, phases, trace):
    # Reconstruct each available panel. Use the finite-box solver, independently
    # of the runner's integer uncapped formula. Eight draws make means dyadic.
    q = z[..., 0].sum(axis=2)
    opened = z[..., 1] > 0
    pending = opened.any(axis=2)
    revealed = set()
    for t, recorded in enumerate(trace):
        m = risk(q).max(axis=0)
        a = int(m.argmin())
        gap = np.inf
        if not pending[..., a].any():
            ceiling = np.where(pending, np.inf, q).min(axis=2)
            upper = np.where(pending, np.maximum(q, ceiling[..., None]), q)
            gap = max(worst_gap(q, upper, a, b).max() for b in range(5) if a != b)
        check(ac.choose(q, pending) == (a, gap*q.shape[1]), "formula disagreement")
        left = set(np.flatnonzero(opened.any(axis=(0, 1, 2)))) - revealed
        action = "certify" if gap < 0 else "abstain"
        if left and gap >= 0:
            i = min(left, key=lambda j: (m[j], j))
            action = ARMS[i]
        expected = dict(revealed=str(sum(int(opened[..., j].sum()) for j in revealed)),
                        candidate=ARMS[a], gap_s=str(ac.rounded(gap/2000)), action=action)
        check(recorded == expected, "prospective trace")
        if action not in ARMS:
            check(t == len(trace)-1, "continued after stopping")
            break
        revealed.add(i)
        q[..., i] = z[..., i, 2].sum(axis=2)
        pending[..., i] = (z[..., i, 3] > 0).any(axis=2)
    else:
        raise ValueError("missing stop")
    for key, phase in phases.items():
        check(phase == ("complete" if not opened[key] else "decision" if key[-1] in revealed else "audit"),
              "incorrect disclosure batch")


def sensitivity(z):
    """Post hoc only. Find the first integer cap that admits a tie or reversal."""
    low = z[..., 2].mean(axis=2) / 1000
    fraction = (z[..., 3] / z[..., 4]).mean(axis=2)
    a = int(risk(low).max(axis=0).argmin())

    def evaluate(cap):
        high = low + cap * fraction
        gap, b, k = max((float(g), j, i) for j in range(len(ARMS)) if j != a
                        for i, g in enumerate(worst_gap(low, high, a, j)))
        # Attain the gap with a single common assignment of all costs.
        witness = high.copy()
        witness[..., b] = low[..., b]
        witness[k] = low[k]
        witness[k, :, a] = high[k, :, a]
        m = risk(witness).max(axis=0)
        check(abs(m[a] - m[b] - gap) < 1e-9, "inconsistent cap witness")
        pattern, level = ac.CASES[k]
        return dict(cap_s=cap, candidate=ARMS[a], rival=ARMS[b], pattern=pattern,
                    level=level, candidate_s=ac.rounded(m[a]), rival_s=ac.rounded(m[b]),
                    gap_s=gap)

    left, right = 0, 1
    if evaluate(0)["gap_s"] < 0 and fraction[..., a].any():
        while evaluate(right)["gap_s"] < 0:
            right *= 2
        while right - left > 1:
            mid = (left + right) // 2
            if evaluate(mid)["gap_s"] < 0:
                left = mid
            else:
                right = mid
    for cap in sorted({0, 300, 1200, 3600, max(0, left - 10), left, right, right + 10}):
        row = evaluate(cap)
        yield dict(row, gap_s=ac.rounded(row["gap_s"]))




def reports():
    rows = list(ac.read(OUT / "runs.csv"))
    z, phases = panel(rows)
    replay(z, phases, list(ac.read(OUT / "trace.csv")))
    allocation, scores, quality = [], [], []
    for block, part in enumerate([z, *np.split(z, 2, axis=1)]):
        scale = 2000 * part.shape[1]
        for h in (0, 2):
            q = part[..., h].sum(axis=2)
            votes, total, regret, picks = ac.score(q, ARMS)
            a, gap = ac.choose(q, (part[..., h+1] > 0).any(axis=2))
            for i, arm in enumerate(ARMS):
                scores.append(dict(block=block, horizon="prefix" if not h else "followup", arm=arm,
                                   wins=ac.rounded(votes[i]), mean_s=ac.rounded(total[i]/(9*scale)),
                                   regret_s=ac.rounded(regret[i]/scale), open_trips=int(part[..., i, h+1].sum()),
                                   candidate=ARMS[a], gap_s=ac.rounded(gap/scale)))
        for order in ("regret", "fewest"):
            out = ac.allocation(part, ARMS, order)
            check(out["result"] == "unresolved" or (out["result"] == picks[2] and gap < 0),
                  "certificate failed verification")
            allocation.append(dict(block=block, **out, after_audit=picks[2], final_gap_s=ac.rounded(gap/scale)))
    for prefix in ("", "end_"):
        for arm in ARMS:
            group = [r for r in rows if r["arm"] == arm]
            fields = ("cohort finished unfinished never_inserted teleports collisions all_teleports "
                      "all_collisions signal_violations short_all_red detector_warnings unsafe_warnings "
                      "stages unvisited missing_coverage").split()
            quality.append(dict(horizon=prefix or "prefix", arm=arm, runs=len(group),
                                open_runs=sum(r[prefix+"finished"] != r["cohort"] for r in group),
                                **{f: sum(int(r[prefix+f]) for r in group) for f in fields}))
    files = {"allocation.csv": allocation, "scores.csv": scores, "quality.csv": quality}
    files["sensitivity.csv"] = list(sensitivity(z))
    files["inputs.csv"] = [dict(file=f, sha256=hashlib.sha256((OUT/f).read_bytes().replace(b"\r\n", b"\n")).hexdigest())
                           for f in ("plan.md", "trace.csv", "runs.csv")]
    return {name: ac.render(table) for name, table in files.items()}


def verify(write=False):
    for name, data in reports().items():
        if write:
            (OUT/name).write_text(data, newline="\n")
        check((OUT/name).read_text() == data, name)
    print("Verified 720 runs, paired schedules, decision trace, audit and block replays.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    verify(parser.parse_args().write)
