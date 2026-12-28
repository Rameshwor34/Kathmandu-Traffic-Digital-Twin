"""Audit versioned inputs in a private folder. Write derived tables there only."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import pandas as pd

TORONTO = "tmc_raw_data_2020_2029.csv"
PUNE = "traffic.zip"
DIGESTS = {
    TORONTO: "69810606d6811fd663487a76331b2594b14044e859c9d918f71260ccdc1d3a2c",
    PUNE: "648e9c33dfa8feeb48c8f3d25abff7625c8c69e117324cdf20254c566ccd03c4",
}


def toronto(df):
    """Match exact same-day count IDs. No imputation, no cross-site pooling of counts."""
    start = pd.to_datetime(df.start_time)
    end = pd.to_datetime(df.end_time)
    minute = start.dt.hour * 60 + start.dt.minute
    valid = (
        (start.dt.strftime("%Y-%m-%d") == df.count_date)
        & (start.dt.second == 0)
        & (end - start == pd.Timedelta(minutes=15))
    )
    am = list(range(510, 600, 15))
    pm = list(range(990, 1080, 15))
    df = df[minute.isin(am + pm)].copy()
    df["minute"] = minute.loc[df.index]
    df["valid"] = valid.loc[df.index]
    df["period"] = df.minute.isin(pm).map({False: "am", True: "pm"})
    group = df.groupby("count_id")
    ok = (
        (group.size() == 12)
        & (group.minute.nunique() == 12)
        & (group.count_date.nunique() == 1)
        & (group.valid.all())
    )
    totals = df[df.count_id.isin(ok[ok].index)]
    results = []
    for arm in "nsew":
        cols = [
            f"{arm}_appr_{kind}_{move}"
            for kind in ("cars", "truck", "bus")
            for move in "rtl"
        ]
        counts = totals[cols]
        if (
            counts.isna().any().any()
            or (counts < 0).any().any()
            or (counts % 1 != 0).any().any()
        ):
            raise ValueError("invalid traffic counts")
        sums = counts.groupby([totals.count_id, totals.period]).sum()
        movement = pd.DataFrame(
            {
                m: sums[[k for k in cols if k.endswith("_" + m)]].sum(axis=1)
                for m in "rtl"
            }
        )
        volumes = movement.sum(axis=1)
        shares = movement.div(volumes.where(volumes > 0), axis=0)
        tv = (shares.xs("am", level=1) - shares.xs("pm", level=1)).abs().sum(
            axis=1, min_count=3
        ) / 2
        results.append(
            pd.DataFrame(
                {
                    "arm": arm,
                    "am": volumes.xs("am", level=1),
                    "pm": volumes.xs("pm", level=1),
                    "tv": tv,
                }
            )
        )
    return pd.concat(results).reset_index()


def pune(z):
    """Only inspect time-key duplication. Sum no frame records or overlapping clips."""
    for name in z.namelist():
        if not name.lower().endswith(".csv"):
            continue
        seen = set()
        n = 0
        with z.open(name) as f:
            for chunk in pd.read_csv(
                f, usecols=["Time", "Direction"], dtype=str, chunksize=250000
            ):
                n += len(chunk)
                unique = chunk.drop_duplicates()
                seen.update(unique.itertuples(index=False, name=None))
        yield {
            "source": name,
            "rows": n,
            "distinct_time_direction": len(seen),
            "repeated_keys": n - len(seen),
        }


def main(root):
    for file, expected in DIGESTS.items():
        with (root / file).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(f"changed snapshot: {file}")
    data = pd.read_csv(root / TORONTO, low_memory=False)
    matched = toronto(data)
    matched.to_csv(root / "toronto_peak_pairs.csv", index=False)
    report = {
        "rows": len(data),
        "count_ids": data.count_id.nunique(),
        "start": data.count_date.min(),
        "end": data.count_date.max(),
        "complete_ids": matched.count_id.nunique(),
        "positive_pairs": int(matched.tv.count()),
    }
    for threshold in [1, 100]:
        tv = matched[(matched.am >= threshold) & (matched.pm >= threshold)].tv
        report[f"min_{threshold}_vehicles_per_peak"] = {
            "pairs": len(tv),
            "tv_quartiles": tv.quantile([0.25, 0.5, 0.75]).tolist(),
        }
    print(report, flush=True)
    with zipfile.ZipFile(root / PUNE) as z:
        audit = pd.DataFrame(pune(z))
    audit.to_csv(root / "pune_key_audit.csv", index=False)
    report["pune"] = {
        "csv_files": len(audit),
        "files_with_repeat_keys": int((audit.repeated_keys > 0).sum()),
        "rows": int(audit.rows.sum()),
    }
    (root / "external_audit.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    print(report["pune"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
