"""How wrong is a timing volume? Hourly count ratios from UTD19 detectors.

Only Monday to Friday is used. A plan timed from a weekday count would not be judged on a
Sunday. Public holidays stay in. Two ways to obtain a timing volume for one detector and clock
hour are scored on the last 20% of each city's remaining dates:
  count    the same hour on one earlier date (the latest training date with a full record)
  profile  the mean of that hour over the training dates, at least three of them
Each ratio is actual divided by timing volume. Its log is split into the part shared by all
scored detectors of that city and hour and the remainder of each detector. Only city
aggregates leave the data folder. Needs duckdb. Data: Loder et al.,
https://doi.org/10.3929/ethz-b-000437802 (CC BY-NC-SA 4.0).
"""
import argparse
import csv
import statistics
import tempfile
from pathlib import Path

LOAD = 100.0  # veh/h/lane: smaller timing volumes do not set a critical green
HOURS = (7, 20)  # clock hours scored, first and one past the last
MIN_DETECTORS = 10  # per city hour, to separate shared from separate error
QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


def hourly(con, folder):
    con.execute("""CREATE TABLE hours AS
        WITH raw AS (SELECT city,detid,try_cast(day AS date) AS dt,
            try_cast("interval" AS int) AS sec,nullif(trim(error),'') AS flag,
            try_cast(flow AS double) AS rate
            FROM read_csv(?,header=true,all_varchar=true,strict_mode=true,quote='"',escape='"')
            WHERE try_cast("interval" AS int) BETWEEN ? AND ?)
        SELECT city,detid,dt,sec//3600 AS hr,avg(rate) AS volume FROM raw
        WHERE dt IS NOT NULL AND isodow(dt)<=5
        GROUP BY ALL
        HAVING count(*)=12 AND count(DISTINCT sec)=12 AND bool_and(sec%300=0)
        AND bool_and(flag IS NULL AND rate IS NOT NULL AND isfinite(rate) AND rate>=0)""",
                [str(folder / "utd19_u.csv"), HOURS[0] * 3600, HOURS[1] * 3600 - 1])


def ratios(con):
    """One row per scored detector hour and source, with the split log ratio."""
    con.execute("""CREATE OR REPLACE TABLE days AS
        WITH d AS (SELECT DISTINCT city,dt FROM hours),
        s AS (SELECT *,row_number() OVER (PARTITION BY city ORDER BY dt) AS pos,
              count(*) OVER (PARTITION BY city) AS n FROM d)
        SELECT city,dt,pos<=floor(.8*n) AS train FROM s WHERE n>=5""")
    con.execute("""CREATE OR REPLACE TABLE timing AS
        SELECT city,detid,hr,'profile' AS source,avg(volume) AS planned
        FROM hours JOIN days USING(city,dt) WHERE train GROUP BY ALL HAVING count(*)>=3
        UNION ALL
        SELECT city,detid,hr,'count',arg_max(volume,dt)
        FROM hours JOIN days USING(city,dt) WHERE train GROUP BY ALL HAVING count(*)>=3""")
    con.execute("""CREATE OR REPLACE TABLE scored AS
        WITH r AS (SELECT city,dt,hr,detid,source,volume,planned,ln(volume/planned) AS e
            FROM hours JOIN days USING(city,dt) JOIN timing USING(city,detid,hr)
            WHERE NOT train AND planned>=? AND volume>0),
        c AS (SELECT city,dt,hr,source,ln(sum(volume)/sum(planned)) AS common,count(*) AS n
              FROM r GROUP BY ALL HAVING count(*)>=?)
        SELECT r.*,common,e-common AS own FROM r JOIN c USING(city,dt,hr,source)""",
                [LOAD, MIN_DETECTORS])


def summary(con):
    out = []
    for source in ("count", "profile"):
        for (city,) in con.execute("SELECT DISTINCT city FROM scored WHERE source=? ORDER BY 1",
                                   [source]).fetchall():
            row = {"source": source, "city": city}
            n, dets, days, hours = con.execute(
                """SELECT count(*),count(DISTINCT detid),count(DISTINCT dt),
                   count(DISTINCT (dt,hr)) FROM scored WHERE source=? AND city=?""",
                [source, city]).fetchone()
            row.update(windows=n, detectors=dets, test_days=days, city_hours=hours)
            for name, sql in (("e", "SELECT e AS v FROM scored WHERE source=? AND city=?"),
                              ("common", "SELECT DISTINCT dt,hr,common AS v FROM scored "
                                         "WHERE source=? AND city=?"),
                              ("own", "SELECT own AS v FROM scored WHERE source=? AND city=?")):
                q = con.execute(f"SELECT quantile_cont(v,{list(QUANTILES)}),avg(v),"
                                f"stddev_pop(v) FROM ({sql})", [source, city]).fetchone()
                row.update({f"{name}_q{int(100 * p):02d}": round(x, 4)
                            for p, x in zip(QUANTILES, q[0], strict=True)})
                row[f"{name}_mean"], row[f"{name}_sd"] = round(q[1], 4), round(q[2], 4)
            out.append(row)
    return out


def pooled(rows, source):
    """Equal weight per city, as in the published forecast table."""
    mine = [r for r in rows if r["source"] == source]
    skip = ("source", "city", "windows", "detectors", "test_days", "city_hours")
    return {"cities": len(mine), **{k: round(statistics.fmean(r[k] for r in mine), 4)
                                    for k in mine[0] if k not in skip}}


def main():
    import duckdb

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work, duckdb.connect(
            str(Path(work) / "hours.db"), config={"temp_directory": work}) as con:
        hourly(con, args.folder)
        ratios(con)
        rows = summary(con)
    with args.output.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for source in ("count", "profile"):
        print(source, pooled(rows, source))


if __name__ == "__main__":
    main()
