#!/usr/bin/env python3
"""All run-time measurements of Report 2 in one re-runnable place (`make timing`).

  A) self-join funnel of Q6, with and without GiST indexes: 27 June 2022 flights of the metric pipeline
     (r2.flights; --selfjoin-source r1 repeats it on the Report 1 table public.FlightsIst)
  B) geography (tgeogpoint) vs projected geometry (tgeompoint, EPSG:32635): run time and accuracy

Row counts and distances are deterministic. Run times are NOT: they depend on what else the machine is doing.
Every CSV row therefore records the 1-minute load average at measurement time; rows measured with
load > 25 % of the cores are flagged provisional=1. Re-run on an idle machine and the tables and figures
(src/viz/r2_timing.py) are regenerated from the CSV files.

Usage: bench_timing.py [--runs 5] [--full-naive]
  --full-naive  additionally measures the unfiltered closest-approach self-join exactly (very long).
"""
import argparse, os, statistics, sys, time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import pandas as pd
from common import connect, ROOT

OUT = ROOT / "results/r2"
OUT.mkdir(parents=True, exist_ok=True)
NCORES = os.cpu_count()


def meta():
    load = os.getloadavg()[0]
    return dict(load1=round(load, 2), cores=NCORES, provisional=int(load > 0.25 * NCORES),
                measured_at=datetime.now().isoformat(timespec="seconds"))


def exec_ms(cur, sql, runs, warmup=True):
    """Server-side execution time (EXPLAIN ANALYZE), one warm-up run discarded; returns (median, min, max)."""
    times = []
    for i in range(runs + int(warmup)):
        cur.execute("EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) " + sql)
        t = cur.fetchone()[0][0]["Execution Time"]
        if i or not warmup:
            times.append(t)
    return round(statistics.median(times), 1), round(min(times), 1), round(max(times), 1)


def one(cur, sql):
    cur.execute(sql)
    return cur.fetchone()


def st_pairs(pair, air, select, where_routes=True):
    """Space-time prefilter as an explicit first stage (MATERIALIZED), then refinement on the survivors.
    Written as a flat WHERE clause the planner would drive the join with the 2-D route index instead."""
    q = f"""WITH c AS MATERIALIZED (SELECT a.FlightId AS fa, b.FlightId AS fb {pair} AND a.Flight && b.Flight WHERE {air})"""
    if not where_routes:
        return q + f" SELECT {select} FROM c"
    return q + f""", s AS MATERIALIZED (SELECT c.fa, c.fb FROM c JOIN TrajIst a ON a.FlightId = c.fa
        JOIN TrajIst b ON b.FlightId = c.fb WHERE ST_Intersects(a.traj, b.traj))
        SELECT {select} FROM s JOIN TrajIst a ON a.FlightId = s.fa JOIN TrajIst b ON b.FlightId = s.fb"""


SOURCES = {
    "r2": """SELECT flightid AS FlightId, icao24 AS ICAO24, callsign AS CallSign, t0 AS T0, t1 AS T1, trip AS Flight, traj
             FROM r2.flights WHERE source = 'weekly' AND in_box""",
    "r1": "SELECT FlightId, ICAO24, CallSign, T0, T1, Flight, trajectory(Flight) AS traj FROM public.FlightsIst",
}


def selfjoin(cur, runs, full_naive, skip_slow=False, source="r2"):
    cur.execute("CREATE TEMP TABLE TrajIst AS " + SOURCES[source])
    cur.execute("CREATE INDEX ON TrajIst USING gist(traj)")
    cur.execute("CREATE INDEX ON TrajIst USING gist(Flight)")
    cur.execute("ALTER TABLE TrajIst ADD PRIMARY KEY (FlightId)")   # needed to join candidate id pairs back
    cur.execute("ANALYZE TrajIst")
    pair = "FROM TrajIst a JOIN TrajIst b ON a.FlightId < b.FlightId"
    air = "a.ICAO24 <> b.ICAO24"
    tov = "a.T0 < b.T1 AND b.T0 < a.T1"
    stages = [
        # path, step, label, WHERE/ON tail
        ("2B", 0, "tüm çiftler (süzgeçsiz)", ""),
        ("2B", 1, "+ rota sınırlayıcı kutusu (&&, GiST)", f" AND a.traj && b.traj WHERE {air}"),
        ("2B", 2, "+ zaman örtüşmesi", f" AND a.traj && b.traj WHERE {air} AND {tov}"),
        ("2B", 3, "+ ST_Intersects (rotalar kesişiyor)",
         f" AND a.traj && b.traj WHERE {air} AND {tov} AND ST_Intersects(a.traj, b.traj)"),
        ("uzay-zaman", 1, "uzay-zaman kutusu (Flight && Flight, GiST)", f" AND a.Flight && b.Flight WHERE {air}"),
        ("uzay-zaman", 2, "+ ST_Intersects", None),
    ]
    rows = []
    for path, step, label, tail in stages:
        q = f"SELECT count(*) {pair}{tail}" if tail is not None else st_pairs(pair, air, "count(*)")
        n = one(cur, q)[0]
        for index in ("on", "off"):
            for k in ("enable_indexscan", "enable_bitmapscan", "enable_indexonlyscan"):
                cur.execute(f"SET {k} = {index}")
            if step == 0 and index == "on":
                continue
            # without an index every space-time box is rebuilt from the full trajectory for millions of pairs
            # (minutes per run): measured once, for the first step only
            slow = path == "uzay-zaman" and index == "off"
            if slow and (step != 1 or skip_slow):
                continue
            med, lo, hi = exec_ms(cur, q, 1 if slow else runs, warmup=not slow)
            rows.append(dict(path=path, step=step, label=label, pairs=n, gist=index, ms_median=med, ms_min=lo,
                             ms_max=hi, runs=1 if slow else runs, estimated=0, **meta()))
            print(rows[-1])
        for k in ("enable_indexscan", "enable_bitmapscan", "enable_indexonlyscan"):
            cur.execute(f"RESET {k}")
    # closest approach: on the surviving pairs (exact) and on all pairs (estimated from a random sample)
    nad = "count(nearestApproachDistance(a.Flight, b.Flight))"
    flat = f"{pair} AND a.traj && b.traj WHERE {air} AND {tov} AND ST_Intersects(a.traj, b.traj)"
    farsel = "count(*), count(*) FILTER (WHERE nearestApproachDistance(a.Flight, b.Flight) > 10000)"
    for path, count_q, time_q in (
            ("2B", f"SELECT {farsel} {flat}", f"SELECT {nad} {flat}"),
            ("uzay-zaman", st_pairs(pair, air, farsel), st_pairs(pair, air, nad))):
        n, far = one(cur, count_q)
        med, lo, hi = exec_ms(cur, time_q, runs)
        rows.append(dict(path=path, step=9, label="en yakın yaklaşma (süzgeçten geçen çiftler)", pairs=n, gist="on",
                         ms_median=med, ms_min=lo, ms_max=hi, runs=runs, estimated=0, far10km=far, **meta()))
        print(rows[-1])
    total = rows and one(cur, f"SELECT count(*) {pair}")[0]
    cur.execute("SELECT setseed(0.42)")
    cur.execute(f"""CREATE TEMP TABLE SamplePairs AS SELECT a.FlightId fa, b.FlightId fb {pair}
                    ORDER BY random() LIMIT 20000""")
    cur.execute("ANALYZE SamplePairs")
    med, lo, hi = exec_ms(cur, """SELECT count(nearestApproachDistance(a.Flight, b.Flight)) FROM SamplePairs s
        JOIN TrajIst a ON a.FlightId = s.fa JOIN TrajIst b ON b.FlightId = s.fb""", runs)
    f = total / 20000
    rows.append(dict(path="süzgeçsiz", step=9, label="en yakın yaklaşma (tüm çiftler; 20.000 örnekten tahmin)",
                     pairs=total, gist="-", ms_median=round(med * f), ms_min=round(lo * f), ms_max=round(hi * f),
                     runs=runs, estimated=1, **meta()))
    print(rows[-1])
    if full_naive:
        cur.execute("SET statement_timeout = 0")
        t = time.time()
        n = one(cur, f"SELECT {nad}, count(*) {pair}")[1]
        ms = round((time.time() - t) * 1000)
        rows.append(dict(path="süzgeçsiz", step=9, label="en yakın yaklaşma (tüm çiftler; tam koşu)", pairs=n,
                         gist="-", ms_median=ms, ms_min=ms, ms_max=ms, runs=1, estimated=0, **meta()))
        print(rows[-1])
    pd.DataFrame(rows).to_csv(OUT / "selfjoin_funnel.csv", index=False)
    print("written selfjoin_funnel.csv", flush=True)


def multibox(cur, runs):
    """Idea of the Multi-Entry GiST paper (Schoemans et al., SIGSPATIAL 2024) with standard functions only:
    index k small space-time boxes per trajectory (splitNStboxes) instead of one, de-duplicate the pairs, then
    verify them with eDwithin. Valid for PROXIMITY joins (pairs that are close at the same time). It is not
    applicable to Q6, whose pairs cross the same place at possibly different times."""
    rows = []
    cur.execute("""CREATE TEMP TABLE sf AS SELECT flightid, icao24, trip FROM r2.flights
                   WHERE source = 'weekly' AND in_box""")
    cur.execute("ALTER TABLE sf ADD PRIMARY KEY (flightid)")
    cur.execute("ANALYZE sf")
    exact = one(cur, "SELECT count(*) FROM r2.safety_pairs WHERE source = 'weekly'")[0]
    for k in (1, 4, 16):
        cur.execute(f"""CREATE TEMP TABLE sx{k} AS SELECT flightid, icao24,
                        unnest(splitNStboxes(trip, {k})) AS box FROM sf""")
        cur.execute(f"CREATE INDEX ON sx{k} USING gist(box)")
        cur.execute(f"ANALYZE sx{k}")
        cand = f"""SELECT DISTINCT a.flightid AS fa, b.flightid AS fb FROM sx{k} a JOIN sx{k} b
                   ON a.box && expandSpace(b.box, 9260) AND a.flightid < b.flightid AND a.icao24 <> b.icao24"""
        full = f"""WITH c AS MATERIALIZED ({cand}) SELECT count(*) FROM c JOIN sf a ON a.flightid = c.fa
                   JOIN sf b ON b.flightid = c.fb WHERE eDwithin(a.trip, b.trip, 9260)"""
        n = one(cur, f"SELECT count(*) FROM ({cand}) c")[0]
        found = one(cur, full)[0]
        if found != exact:          # the split boxes must never lose a true pair
            raise RuntimeError(f"k={k}: {found} pairs after refinement, expected {exact}")
        gen = exec_ms(cur, f"SELECT count(*) FROM ({cand}) c", runs)
        tot = exec_ms(cur, full, runs)
        rows.append(dict(task="güvenlik: 5 NM yaklaşan", boxes_per_trip=k, candidates=n, true_pairs=exact,
                         false_share=1 - exact / n, ms_median=gen[0], ms_min=gen[1], ms_max=gen[2],
                         total_ms_median=tot[0], runs=runs, **meta()))
        print(rows[-1])
    pd.DataFrame(rows).to_csv(OUT / "multibox.csv", index=False)


def geog_vs_geom(cur, runs):
    # identical instants, three representations
    # NEVER call MobilityDB's transform() on stored values (1.3.0 modifies its input in place): the other two
    # representations are rebuilt instant by instant with PostGIS ST_Transform.
    cur.execute("""CREATE TEMP TABLE bg AS
        SELECT f.flightid, f.icao24, f.trip AS m, v.g, v.t
        FROM r2.flights f CROSS JOIN LATERAL (
          SELECT tgeogpointSeq(array_agg(tgeogpoint(ST_Transform(getValue(x.i), 4326)::geography, getTimestamp(x.i))
                                         ORDER BY x.n), 'linear', lowerInc(timeSpan(f.trip)), upperInc(timeSpan(f.trip))) AS g,
                 tgeompointSeq(array_agg(tgeompoint(ST_Transform(getValue(x.i), 5254), getTimestamp(x.i))
                                         ORDER BY x.n), 'linear', lowerInc(timeSpan(f.trip)), upperInc(timeSpan(f.trip))) AS t
          FROM unnest(instants(f.trip)) WITH ORDINALITY x(i, n)) v
        WHERE f.source = 'weekly' AND f.in_box""")
    cur.execute("CREATE INDEX ON bg USING gist(m)")
    cur.execute("CREATE INDEX ON bg USING gist(g)")
    cur.execute("ANALYZE bg")
    cur.execute("""CREATE TEMP TABLE bz AS SELECT ident, pt AS m, ST_Transform(pt, 4326)::geography AS g
                   FROM public.airportzone""")
    cur.execute("SELECT setseed(0.7)")
    cur.execute("""CREATE TEMP TABLE bp AS SELECT a.flightid fa, b.flightid fb FROM bg a JOIN bg b
        ON a.flightid < b.flightid AND a.m && b.m WHERE a.icao24 <> b.icao24 ORDER BY random() LIMIT 2000""")
    cur.execute("ANALYZE bp")
    tests = [
        ("toplam yörünge uzunluğu", "SELECT sum(length(m)) FROM bg", "SELECT sum(length(g)) FROM bg"),
        ("havalimanına 10 km yaklaşan uçuşlar (eDwithin)",
         "SELECT count(*) FROM bg, bz WHERE eDwithin(bg.m, bz.m, 10000)",
         "SELECT count(*) FROM bg, bz WHERE eDwithin(bg.g, bz.g, 10000)"),
        ("en yakın yaklaşma, 2.000 uçuş çifti",
         "SELECT count(nearestApproachDistance(a.m, b.m)) FROM bp JOIN bg a ON a.flightid = fa JOIN bg b ON b.flightid = fb",
         "SELECT count(nearestApproachDistance(a.g, b.g)) FROM bp JOIN bg a ON a.flightid = fa JOIN bg b ON b.flightid = fb"),
        ("zamansal uzaklık (<->), 500 uçuş çifti",
         "SELECT count(a.m <-> b.m) FROM (SELECT * FROM bp ORDER BY fa, fb LIMIT 500) p JOIN bg a ON a.flightid = fa JOIN bg b ON b.flightid = fb",
         "SELECT count(a.g <-> b.g) FROM (SELECT * FROM bp ORDER BY fa, fb LIMIT 500) p JOIN bg a ON a.flightid = fa JOIN bg b ON b.flightid = fb"),
    ]
    rows = []
    for name, qm, qg in tests:
        for typ, q in (("tgeompoint (32635)", qm), ("tgeogpoint (WGS84)", qg)):
            try:
                value = one(cur, q)[0]
                med, lo, hi = exec_ms(cur, q, runs)
                rows.append(dict(test=name, type=typ, value=float(value), ms_median=med, ms_min=lo, ms_max=hi,
                                 runs=runs, **meta()))
            except Exception as exc:  # recorded, not hidden: some operations do not exist for geography
                rows.append(dict(test=name, type=typ, error=str(exc).split("\n")[0], runs=runs, **meta()))
            print(rows[-1])
    pd.DataFrame(rows).to_csv(OUT / "bench_geog_geom.csv", index=False)
    # accuracy (deterministic): projected vs geodesic on the same flights / pairs
    cur.execute("""SELECT 'uzunluk' AS quantity, crs, count(*) AS n,
          percentile_cont(0.5) WITHIN GROUP (ORDER BY rel) AS median_rel_pct, max(rel) AS max_rel_pct,
          percentile_cont(0.5) WITHIN GROUP (ORDER BY abs_m) AS median_abs_m, max(abs_m) AS max_abs_m
        FROM (SELECT v.crs, abs(v.len - length(g)) / length(g) * 100 AS rel, abs(v.len - length(g)) AS abs_m
              FROM bg, LATERAL (VALUES ('32635', length(m)), ('5254', length(t))) v(crs, len)
              WHERE length(g) > 10000) s GROUP BY crs
        UNION ALL
        SELECT 'en yakın yaklaşma', crs, count(*),
          percentile_cont(0.5) WITHIN GROUP (ORDER BY rel), max(rel),
          percentile_cont(0.5) WITHIN GROUP (ORDER BY abs_m), max(abs_m)
        FROM (SELECT v.crs, abs(v.d - dg) / dg * 100 AS rel, abs(v.d - dg) AS abs_m
              FROM (SELECT nearestApproachDistance(a.g, b.g) AS dg, a.m am, b.m bm, a.t at_, b.t bt
                    FROM bp JOIN bg a ON a.flightid = fa JOIN bg b ON b.flightid = fb) q,
              LATERAL (VALUES ('32635', nearestApproachDistance(am, bm)), ('5254', nearestApproachDistance(at_, bt))) v(crs, d)
              WHERE dg > 1000) s GROUP BY crs ORDER BY 1, 2""")
    acc = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
    acc.to_csv(OUT / "crs_accuracy.csv", index=False)
    print(acc.to_string(index=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--full-naive", action="store_true")
    ap.add_argument("--skip-slow", action="store_true", help="skip the unindexed space-time step (minutes)")
    ap.add_argument("--only", choices=["selfjoin", "multibox", "geog"], help="run one part only")
    ap.add_argument("--selfjoin-source", choices=["r2", "r1"], default="r2", help="flight table of part A")
    args = ap.parse_args()
    print("load:", os.getloadavg(), "cores:", NCORES)
    with connect() as conn, conn.cursor() as cur:
        if args.only in (None, "selfjoin"):
            selfjoin(cur, args.runs, args.full_naive, args.skip_slow, args.selfjoin_source)
        if args.only in (None, "multibox"):
            multibox(cur, args.runs)
        if args.only in (None, "geog"):
            geog_vs_geom(cur, args.runs)


if __name__ == "__main__":
    main()
