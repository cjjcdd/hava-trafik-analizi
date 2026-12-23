#!/usr/bin/env python3
"""Cards for the manual check of the take-off / landing classification (Q3).

Samples flights near LTFM and LTFJ, stratified by what the SQL rule decided, and writes
results/r2/manual/cards.json for the review interface (src/analysis/label_ui.py).

Strata per airport and source (weekly 2022 / live 2026):
  DEP   SQL says take-off          (precision)
  ARR   SQL says landing           (precision)
  NONE  SQL found no movement, but the flight stays below 1.000 m above field elevation inside the 10 km zone
        (misses: go-arounds, helicopters, circuits, gaps)
  HIGH  SQL found no movement, flight stays above that (overflights; sanity check)

Only pseudonymous identifiers (U#####, A#####) are written; ICAO24 / call signs never leave the database.
Sampling is seeded, so the card set is reproducible.
Usage: env -u PYTHONPATH .venv/bin/python src/analysis/label_cards.py
"""
import json, os, sys, random
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
from common import connect, ROOT

OUT = ROOT / "results/r2/manual"
SEED = 20261223
N = {"DEP": {"weekly": 22, "live": 12}, "ARR": {"weekly": 22, "live": 12},
     "NONE": {"weekly": 14, "live": 10}, "HIGH": {"weekly": 3, "live": 3}}
BLIND_SHARE = 0.25          # share of cards shown without the SQL suggestion (anchoring check)
RADIUS_M = 25000

STRATA_SQL = """
WITH z AS (
  SELECT f.flightid, f.source, f.anon_id, f.icao24, f.t0, f.t1, a.ident, a.elev_m,
         minValue(atTime(f.geoalt, timeSpan(atGeometry(f.trip, a.zone10k)))) - a.elev_m AS min_agl
  FROM r2.flights f JOIN public.airportzone a ON eIntersects(f.trip, a.zone10k)
  WHERE atGeometry(f.trip, a.zone10k) IS NOT NULL),
e AS (SELECT flightid, ident, string_agg(kind, '+' ORDER BY kind) AS kinds FROM r2.events GROUP BY 1, 2)
SELECT z.*, e.kinds,
       CASE WHEN e.kinds IS NOT NULL THEN replace(e.kinds, 'ARR+DEP', 'ARR+DEP')
            WHEN z.min_agl < 1000 THEN 'NONE' ELSE 'HIGH' END AS stratum
FROM z LEFT JOIN e USING (flightid, ident)
"""


def main():
    rnd = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    with connect() as c, c.cursor() as cur:
        cur.execute(STRATA_SQL)
        cols = [x.name for x in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.execute("SELECT ident, ST_X(ST_Centroid(zone10k)), ST_Y(ST_Centroid(zone10k)), elev_m FROM public.airportzone")
        apt = {i: (x, y, el) for i, x, y, el in cur.fetchall()}

        pool = {}
        for r in rows:
            pool.setdefault((r["ident"], r["source"], r["stratum"]), []).append(r)
        chosen = []
        for (ident, source, st), lst in sorted(pool.items()):
            key = st if st in N else "DEP" if st == "DEP" else "ARR" if st == "ARR" else None
            if key is None:                         # flights with both a take-off and a landing at one airport
                key = "DEP"
            n = min(len(lst), N[key][source])
            for r in rnd.sample(lst, n):
                r["n_stratum"], r["n_sampled"] = len(lst), n
                chosen.append(r)
        rnd.shuffle(chosen)

        cards = []
        for i, r in enumerate(chosen, 1):
            x0, y0, elev = apt[r["ident"]]
            cur.execute("""SELECT extract(epoch FROM tpos), ST_X(geom) - %s, ST_Y(geom) - %s,
                                  coalesce(geoaltitude, baroaltitude) - %s, vertrate, onground,
                                  to_char(tpos AT TIME ZONE 'Europe/Istanbul', 'HH24:MI:SS')
                           FROM r2.points
                           WHERE source = %s AND icao24 = %s AND reason IS NULL AND tpos BETWEEN %s AND %s
                             AND ST_DWithin(geom, ST_SetSRID(ST_MakePoint(%s, %s), 32635), %s)
                           ORDER BY tpos""",
                        (x0, y0, elev, r["source"], r["icao24"], r["t0"], r["t1"], x0, y0, RADIUS_M))
            pts = cur.fetchall()
            if len(pts) < 3:
                continue
            t_first = pts[0][0]
            cards.append(dict(
                id=len(cards) + 1, ident=r["ident"], source=r["source"], anon=r["anon_id"],
                sql=r["kinds"] or "NONE", stratum=r["stratum"] if r["kinds"] is None else r["kinds"],
                n_stratum=r["n_stratum"], n_sampled=r["n_sampled"], flightid=r["flightid"],
                blind=rnd.random() < BLIND_SHARE,
                clock0=pts[0][6], clock1=pts[-1][6], duration_s=round(pts[-1][0] - t_first),
                t=[round(p[0] - t_first) for p in pts],
                x=[round(p[1] / 1000, 3) for p in pts], y=[round(p[2] / 1000, 3) for p in pts],
                agl=[None if p[3] is None else round(p[3]) for p in pts],
                vr=[None if p[4] is None else round(p[4], 1) for p in pts],
                gnd=[1 if p[5] else 0 for p in pts]))
    (OUT / "cards.json").write_text(json.dumps(cards, ensure_ascii=False))
    # private mapping card -> flight (never shown in the interface)
    with open(OUT / "card_index.csv", "w") as f:
        f.write("card_id,source,flightid,ident,sql,stratum,n_stratum,n_sampled,blind\n")
        for k in cards:
            f.write(f"{k['id']},{k['source']},{k['flightid']},{k['ident']},{k['sql']},{k['stratum']},"
                    f"{k['n_stratum']},{k['n_sampled']},{int(k['blind'])}\n")
    from collections import Counter
    print(len(cards), "cards;", dict(Counter((k["ident"], k["stratum"]) for k in cards)))
    print("blind:", sum(k["blind"] for k in cards))


if __name__ == "__main__":
    main()
