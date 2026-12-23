#!/usr/bin/env python3
"""How the take-off / landing rule (Q3) changes with its two thresholds, scored against the manual labels.

    env -u PYTHONPATH .venv/bin/python src/analysis/label_rule_sensitivity.py
Rule (sql/23_r2_events.sql): inside the 10 km zone, DEP = start < A m above field elevation, height gain > G m and a
climb phase (vertical rate in [1, 50] m/s); ARR mirrored. The reported rule uses A = 800 m, G = 100 m.
IN-SAMPLE: the same 196 labelled cards that exposed the misses are used for scoring, so these numbers show what the
thresholds can do, not how a retuned rule would perform on new flights. The reported results keep A = 800, G = 100.
Output: results/r2/manual/rule_sensitivity.csv, rule_counts.csv (event counts of all flights: A=800/G=100 vs A=1000/G=0)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import numpy as np, pandas as pd
from common import connect, ROOT
import label_score as S

M = ROOT / "results/r2/manual"
Q = """
WITH c AS (SELECT * FROM unnest(%s::int[], %s::text[]) AS t(flightid, ident)),
inz AS (SELECT c.flightid, c.ident, z.elev_m, atGeometry(f.trip, z.zone10k) AS ztrip, f.vrate, f.geoalt
        FROM c JOIN r2.flights f USING (flightid) JOIN public.airportzone z ON z.ident = c.ident),
a AS (SELECT *, atTime(geoalt, timeSpan(ztrip)) AS za, atTime(vrate, timeSpan(ztrip)) AS zv FROM inz WHERE ztrip IS NOT NULL)
SELECT flightid, ident, startValue(za) - elev_m AS in_agl, endValue(za) - elev_m AS out_agl,
       atValues(zv, floatspan '[1,50]') IS NOT NULL AS climb, atValues(zv, floatspan '[-50,-1]') IS NOT NULL AS descent
FROM a"""


COUNTS = """
WITH inz AS (
  SELECT f.flightid, f.source, z.ident, z.elev_m, atGeometry(f.trip, z.zone10k) ztrip, f.vrate, f.geoalt
  FROM r2.flights f JOIN public.airportzone z ON eIntersects(f.trip, z.zone10k)),
a AS (SELECT *, atTime(geoalt, timeSpan(ztrip)) za, atTime(vrate, timeSpan(ztrip)) zv FROM inz WHERE ztrip IS NOT NULL),
k AS (SELECT source, ident, startValue(za)-elev_m i, endValue(za)-elev_m o,
        atValues(zv, floatspan '[1,50]') IS NOT NULL cl, atValues(zv, floatspan '[-50,-1]') IS NOT NULL ds FROM a)
SELECT source, ident,
  count(*) FILTER (WHERE i<800 AND o-i>100 AND cl) AS dep_800_100, count(*) FILTER (WHERE i<1000 AND o-i>0 AND cl) AS dep_1000_0,
  count(*) FILTER (WHERE o<800 AND i-o>100 AND ds) AS arr_800_100, count(*) FILTER (WHERE o<1000 AND i-o>0 AND ds) AS arr_1000_0
FROM k GROUP BY 1, 2 ORDER BY 1, 2"""


def main():
    d = S.load(M / "labels.jsonl")
    idx = pd.read_csv(M / "card_index.csv")
    with connect() as c, c.cursor() as cur:
        cur.execute(Q, (idx.flightid.tolist(), idx.ident.tolist()))
        g = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    d = d.merge(g, on=["flightid", "ident"], how="left")
    rows = []
    for A in (800, 1000, 1500):
        for G in (100, 50, 20, 0):
            dep = (d.in_agl < A) & (d.out_agl - d.in_agl > G) & d.climb
            arr = (d.out_agl < A) & (d.in_agl - d.out_agl > G) & d.descent
            d["var"] = np.where(dep & arr, "DA", np.where(dep, "D", np.where(arr, "A", "N")))
            r = dict(A_m=A, G_m=G)
            for kind in ("D", "A"):
                p, rc = S.pr(d, "var", kind)
                r[f"precision_{kind}"], r[f"recall_{kind}"] = round(p, 3), round(rc, 3)
            r["false_positive_cards"] = int(((d["var"].str.contains("D|A")) & (d.truth.isin(["N", "G"]))).sum())
            rows.append(r)
    out = pd.DataFrame(rows)
    out.to_csv(M / "rule_sensitivity.csv", index=False)
    print(out.to_string(index=False))
    with connect() as c, c.cursor() as cur:       # event counts on ALL flights: reported rule vs the most relaxed variant
        cur.execute(COUNTS)
        cnt = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cnt.to_csv(M / "rule_counts.csv", index=False)
    print(cnt.to_string(index=False))


if __name__ == "__main__":
    main()
