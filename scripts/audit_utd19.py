"""Academic UTD19 check. Only city-level aggregates leave the local data directory.

Install duckdb==2.0.1 for this optional analysis. Use original ETH files.
Cite Loder et al., https://doi.org/10.1038/s41598-019-51539-5.
"""

import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

FILES = {
    "utd19_u.csv": (6978610359, "04d6bd3766239bbb4a8faab66a376ccd"),
    "detectors_public.csv": (2583332, "2091539e8249dd10f1424a6edb19ba3d"),
    "links.csv": (7530485, "3e1f0ffbb6db03e97a22f80e9b83f198"),
    "Manual.pdf": (119020, "d42fce6a560beeef71621735fbb9af26"),
}


def verify(folder):
    for name, (size, digest) in FILES.items():
        path = folder / name
        if path.stat().st_size != size:
            raise ValueError(f"unexpected file size for {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "md5").hexdigest() != digest:
                raise ValueError(f"ETH checksum mismatch for {name}")


def load(con, folder):
    con.execute(
        """CREATE TEMP TABLE stations AS SELECT
        CASE WHEN citycode='losanageles' THEN 'losangeles' ELSE citycode END AS city,
        detid,count(*) AS copies
        FROM read_csv(?,all_varchar=true,header=true,quote='"',escape='"') GROUP BY ALL""",
        [str(folder / "detectors_public.csv")],
    )
    con.execute(
        """CREATE TABLE obs AS
        SELECT city,detid,try_cast(day as date) AS dt,try_cast("interval" AS int) AS sec,
               nullif(trim(error),'') as raw_flag,
               try_cast(flow AS double) AS rate
        FROM read_csv(?,header=true,all_varchar=true,strict_mode=true,quote='"',escape='"')""",
        [str(folder / "utd19_u.csv")],
    )


def analyse(con, *, allow_zero=False):
    con.execute(
        """CREATE TEMP VIEW checked AS SELECT *,
        (raw_flag is not null AND (NOT {} OR raw_flag!='0')) AS flagged,
        coalesce(isfinite(rate) AND rate>=0,false) AS measured,
        coalesce(dt is not null AND sec between 0 and 86399,false) AS timed
        FROM obs LEFT JOIN stations USING(city,detid)""".format(
            "TRUE" if allow_zero else "FALSE"
        )
    )
    con.execute("""CREATE TEMP TABLE audit AS
        SELECT city,count(*) AS records,count(distinct detid) AS devices,
        count(*) filter(flagged) AS flagged_records,
        count(*) filter(not measured) AS invalid_or_absent_flow,
        count(*) filter(not timed) AS invalid_clock,
        count(*) filter(copies is null) AS unmatched_metadata,
        count(*) filter(copies>1) AS ambiguous_metadata,
        count(*) filter(timed and measured and not flagged and copies=1) AS eligible
        FROM checked GROUP BY city""")
    # Use an earlier training period in each city, never random row splits.
    con.execute("""CREATE TEMP TABLE days AS
        WITH dates AS (SELECT DISTINCT city,dt FROM obs WHERE dt IS NOT NULL),
        seq AS (SELECT *,row_number() OVER (PARTITION BY city ORDER BY dt) AS pos,
        count(*) OVER (PARTITION BY city) AS n FROM dates)
        SELECT city,dt,pos<=floor(.8*n) AS train FROM seq WHERE n>=5""")
    # Enforce exact cadence including the last day. No imputation or carry across gaps.
    query = """
        SELECT city,detid,dt,train,sec//900 AS slot,avg(rate) AS flow_rate
        FROM checked JOIN days USING(city,dt)
        WHERE timed AND copies=1 AND city=? AND hash(detid)%?=?
        GROUP BY city,detid,dt,train,slot
        HAVING count(*)=3 AND count(*) FILTER(sec%900=0)=1
        AND count(*) FILTER(sec%900=300)=1 AND count(*) FILTER(sec%900=600)=1
        AND bool_and(measured AND NOT flagged)"""
    cities = con.execute("SELECT city,records FROM audit ORDER BY city").fetchall()
    if any(not city for city, _ in cities):
        raise ValueError("missing city name")
    con.execute("CREATE TABLE buckets AS " + query + " LIMIT 0", [cities[0][0], 1, 0])
    for city, total in cities:
        parts = 1 + total // 4000000
        print(city, total, flush=True)
        for part in range(parts):
            con.execute("INSERT INTO buckets " + query, [city, parts, part])
    con.execute("CHECKPOINT")
    score_query = """
        WITH subset AS MATERIALIZED (
            SELECT * FROM buckets WHERE city=? AND hash(detid)%?=?),
        profile AS MATERIALIZED (SELECT city,detid,slot,avg(flow_rate) AS expected
            FROM subset WHERE train GROUP BY ALL HAVING count(*)>=3),
        pairs AS (
            SELECT b.city,b.dt,b.detid,b.slot,b.flow_rate AS actual,
            prev.flow_rate AS persistence,p.expected AS historical,
            greatest(0,p.expected+prev.flow_rate-pp.expected) AS adjusted
            FROM subset b JOIN subset prev ON b.city=prev.city AND b.dt=prev.dt
            AND b.detid=prev.detid AND b.slot=prev.slot+1
            JOIN profile p ON b.city=p.city AND b.detid=p.detid AND b.slot=p.slot
            JOIN profile pp ON prev.city=pp.city AND prev.detid=pp.detid AND prev.slot=pp.slot
            WHERE NOT b.train)
        SELECT * FROM pairs"""
    con.execute(
        "CREATE TABLE scored AS " + score_query + " LIMIT 0", [cities[0][0], 1, 0]
    )
    for city, total in cities:
        parts = 1 + total // 3000000
        for part in range(parts):
            con.execute("INSERT INTO scored " + score_query, [city, parts, part])
    con.execute("""CREATE TEMP TABLE scores AS
        SELECT city,count(*) AS windows,count(distinct detid) AS test_devices,
        count(distinct dt) AS test_days,min(dt) AS first_scored,max(dt) AS last_scored,
        round(avg(abs(actual-persistence)),4) AS persistence_mae,
        round(avg(abs(actual-historical)),4) AS historical_mae,
        round(avg(abs(actual-adjusted)),4) AS adjusted_mae
        FROM scored GROUP BY city""")
    report = con.execute(
        """SELECT * FROM audit LEFT JOIN scores USING(city) ORDER BY city"""
    )
    rows = [
        dict(zip([c[0] for c in report.description], row, strict=True))
        for row in report.fetchall()
    ]
    for table in ("scores", "scored", "buckets", "days", "audit"):
        con.execute("DROP TABLE " + table)
    con.execute("DROP VIEW checked")
    return rows


def main():
    import duckdb

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder.resolve()
    verify(folder)
    out = folder / "audit"
    out.mkdir(exist_ok=True)
    print("All four publisher digests verified", flush=True)
    with (
        tempfile.TemporaryDirectory(dir=out) as work,
        duckdb.connect(
            str(Path(work) / "audit.db"),
            config={
                "threads": 2,
                "memory_limit": "3GB",
                "max_temp_directory_size": "5GB",
                "temp_directory": str(Path(work) / "spill"),
                "preserve_insertion_order": False,
            },
        ) as con,
    ):
        load(con, folder)
        print("Loaded observations", flush=True)
        rows = analyse(con)
        la = next(r for r in rows if r["city"] == "losangeles")
        print(
            "Los Angeles unmatched and ambiguous rows",
            la["unmatched_metadata"],
            la["ambiguous_metadata"],
            flush=True,
        )
        print("Strict pass complete. Checking the zero flag convention.", flush=True)
        alternative = analyse(con, allow_zero=True)
        meta = {
            "source": "ETH UTD19",
            "cities": len(rows),
            "records": sum(r["records"] for r in rows),
            "scored_cities": sum(r["windows"] is not None for r in rows),
            "flags": con.execute(
                "SELECT raw_flag,count(*) FROM obs GROUP BY raw_flag ORDER BY raw_flag"
            ).fetchall(),
        }
    for filename, data in (("cities.csv", rows), ("allow_zero.csv", alternative)):
        with (out / filename).open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    (out / "report.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(str(meta)[:500])


if __name__ == "__main__":
    main()
