#!/usr/bin/env python3
"""Run time of each analysis step (table "tab:adim" of Report 2), median of three runs.

Whole scripts run inside a transaction that is rolled back, so no table changes; single queries use
EXPLAIN (ANALYZE, TIMING OFF). Run:  PYTHONPATH= .venv/bin/python src/analysis/step_timing.py
"""
import csv, re, statistics, subprocess, time

from eurocontrol_compare import ROOT, env

SCRIPTS = ["23_r2_events", "24_r2_heat", "25_r2_safety", "26_r2_noise", "27_r2_cluster", "28_r2_anomaly",
           "31_r2_publications"]
QUERIES = {
    "cleaning rules 3-5 (listing)":
        "SELECT *, CASE WHEN et - lastposupdate > 60 THEN 3 WHEN velocity > 350 THEN 4 "
        "WHEN geoaltitude < -300 OR geoaltitude > 15000 THEN 5 END FROM r2.raw",
    "gap segmentation, position sequence":
        "SELECT source, icao24, tgeompointSeqSetGaps(array_agg(tgeompoint(geom, tpos) ORDER BY tpos), "
        "interval '10 minutes') FROM r2.airborne GROUP BY source, icao24",
    "Q1 raw positions 2022":
        "SELECT icao24, geom, geoaltitude FROM r2.points WHERE source = 'weekly' AND reason IS NULL AND NOT onground "
        "AND tpos >= '2022-06-27 11:00+00' AND tpos < '2022-06-27 13:00+00'",
    "Q2 trip measures 2022":
        "SELECT flightid, trajectory(trip), length(trip), duration(trip) FROM r2.flights "
        "WHERE source = 'weekly' AND in_box",
    "Q5 airline counts 2022":
        "SELECT airline, count(DISTINCT (icao24, callsign)) n, count(DISTINCT icao24) FROM r2.flights f "
        "JOIN public.ref_airlines r ON r.icao = f.airline WHERE source = 'weekly' AND in_box GROUP BY 1 ORDER BY n DESC",
}


def psql(*args):
    return subprocess.run(["psql", "-v", "ON_ERROR_STOP=1", "-At", *args], env=env(), cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout


def main():
    rows = []
    for name in SCRIPTS:
        t = []
        for _ in range(3):
            s = time.perf_counter()
            psql("-q", "-c", "BEGIN", "-f", f"sql/{name}.sql", "-c", "ROLLBACK")
            t.append(time.perf_counter() - s)
        rows.append((name, "whole script, rolled-back transaction", round(statistics.median(t), 2), 3))
    for name, sql in QUERIES.items():
        t = [float(re.search(r"Execution Time: ([0-9.]+) ms", psql("-c", f"EXPLAIN (ANALYZE, TIMING OFF) {sql}"))[1])
             for _ in range(3)]
        rows.append((name, "EXPLAIN ANALYZE", float(f"{statistics.median(t) / 1000:.2g}"), 3))
    with open(f"{ROOT}/results/r2/step_runtime.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["step", "method", "median_s", "runs"])
        w.writerows(rows)
    print(open(f"{ROOT}/results/r2/step_runtime.csv").read())


if __name__ == "__main__":
    main()
