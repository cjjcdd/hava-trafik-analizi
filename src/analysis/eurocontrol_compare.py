"""Compare Q3 movement counts (r2.events, 27 June 2022) with EUROCONTROL's daily airport traffic.

Input CSV (not redistributed; EUROCONTROL must be named as source, non-commercial use):
  https://www.eurocontrol.int/performance/data/download/csv/airport_traffic_2022.csv
  -> data/external/eurocontrol/airport_traffic_2022.csv

FLT_DATE is assumed to be a UTC day (the source pages do not state it).

Run:  PYTHONPATH= .venv/bin/python src/analysis/eurocontrol_compare.py
"""
import csv
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SQL = """
SELECT ident, kind, count(*) FROM r2.events WHERE source = 'weekly' GROUP BY 1, 2 ORDER BY 1 DESC, 2 DESC
"""


def env():
    e = dict(os.environ)
    with open(os.path.join(ROOT, ".env")) as fh:
        for line in fh:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                e[k] = v.strip("'\"")
    return e


def main():
    path = os.path.join(ROOT, "data", "external", "eurocontrol", "airport_traffic_2022.csv")
    official = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if r["FLT_DATE"].startswith(("2022-06-27", "27-06-2022")) and r["APT_ICAO"] in ("LTFM", "LTFJ"):
                official[(r["APT_ICAO"], "DEP")] = int(r["FLT_DEP_1"])
                official[(r["APT_ICAO"], "ARR")] = int(r["FLT_ARR_1"])
    assert len(official) == 4, official
    out = subprocess.run(["psql", "-At", "-F", ",", "-c", SQL], env=env(), check=True,
                         capture_output=True, text=True).stdout.split()
    dest = os.path.join(ROOT, "results", "r2", "eurocontrol_compare.csv")
    with open(dest, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["airport", "kind", "eurocontrol_ifr", "q3", "q3_pct"])
        for line in out:
            apt, kind, n = line.split(",")
            o = official[(apt, kind)]
            w.writerow([apt, kind, o, n, round(100 * int(n) / o, 1)])
    print(open(dest).read())


if __name__ == "__main__":
    main()
