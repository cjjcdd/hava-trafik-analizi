#!/usr/bin/env python3
"""Independent check of the take-off / landing classification (Q3) with the `traffic` library (Olive, 2019).

Run with the separate environment (traffic needs pandas < 3):
    env -u PYTHONPATH .venv-traffic/bin/python src/analysis/traffic_validate.py [weekly] [live]

What is compared: `Flight.infer_airport("takeoff" | "landing")` (the method behind `takeoff_from` / `landing_at`
in traffic 2.13) returns the airport CLOSEST TO THE FIRST / LAST SAMPLE of a segment. It does not use runway
geometry or ILS alignment. The search is restricted to `type == 'large_airport'`, as the library's documentation
suggests when data are missing near the ground; with the full list, helipads next to LTFJ win that search
(run with TRAFFIC_AIRPORTS=all; copy the outputs to *_default*.csv before the large-airport run).
Only the cleaned state vectors are shared with the SQL arm. Units are converted from OpenSky SI units
to the aviation units traffic expects: m -> ft, m/s -> kt, m/s -> ft/min.
"""
import os, sys, warnings

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import numpy as np, pandas as pd
from traffic.core import Flight
from traffic.data import airports
from common import connect, ROOT

warnings.filterwarnings("ignore")
OUT = ROOT / "results/r2"
FT, KT, FPM = 3.280839895, 1.943844492, 196.8503937


def load(source):
    with connect() as c, c.cursor() as cur:
        cur.execute("""SELECT icao24, callsign, tpos, lat, lon, baroaltitude, geoaltitude, velocity, heading,
                       vertrate, onground FROM r2.points WHERE source = %s AND reason IS NULL
                       ORDER BY icao24, tpos""", (source,))
        d = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
        cur.execute("""SELECT e.flightid, f.icao24, e.ident, e.kind, f.t0, f.t1, e.t_event FROM r2.events e
                       JOIN r2.flights f USING (flightid) WHERE e.source = %s""", (source,))
        ev = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    d = d.rename(columns={"tpos": "timestamp", "lat": "latitude", "lon": "longitude", "heading": "track",
                          "vertrate": "vertical_rate"})
    d["timestamp"] = pd.to_datetime(d.timestamp, utc=True)
    d["altitude"] = d.baroaltitude * FT
    d["geoaltitude"] = d.geoaltitude * FT
    d["groundspeed"] = d.velocity * KT
    d["vertical_rate"] = d.vertical_rate * FPM
    stretch = ((d.icao24 != d.icao24.shift()) | (d.timestamp.diff() > pd.Timedelta("10min"))).cumsum()
    d["callsign"] = d.groupby(stretch).callsign.ffill()      # same rule as 22_r2_flights.sql
    d["callsign"] = d.groupby(stretch).callsign.bfill()
    # same segmentation rule as the SQL arm: new segment on a gap > 10 min or a change of call sign
    new = (d.icao24 != d.icao24.shift()) | (d.timestamp.diff() > pd.Timedelta("10min")) | (d.callsign != d.callsign.shift())
    d["segment"] = new.cumsum()
    ev["t_event"] = pd.to_datetime(ev.t_event, utc=True)
    return d.drop(columns=["baroaltitude", "velocity"]), ev


def detect(d):
    rows, errors = [], 0
    # TRAFFIC_AIRPORTS=all: the library's full airport list (for the comparison table in the report)
    large = airports if os.environ.get("TRAFFIC_AIRPORTS") == "all" else airports.query("type == 'large_airport'")
    for n, (seg, g) in enumerate(d.groupby("segment")):
        if len(g) < 4 or g.callsign.isna().all():
            continue
        g = g.dropna(subset=["altitude", "latitude", "longitude"])
        # cheap pre-filter: the segment must come close to one of the airports at low level
        for ident, (la, lo) in AIRPORTS.items():
            near = (np.hypot((g.latitude - la) * 111.2, (g.longitude - lo) * 83.9) < 15) & (g.altitude < 8000)
            if not near.any():
                continue
            f = Flight(g.drop(columns="segment").reset_index(drop=True))
            for kind, method in (("DEP", "takeoff"), ("ARR", "landing")):
                try:
                    if f.infer_airport(method, dataset=large).icao == ident:
                        t = g.timestamp[near]
                        rows.append(dict(segment=seg, icao24=g.icao24.iloc[0], ident=ident, kind=kind,
                                         t0=t.min(), t1=t.max()))
                except Exception as exc:
                    errors += 1
                    if errors <= 3:
                        print("  traffic error:", type(exc).__name__, str(exc)[:160])
        if n % 1000 == 0:
            print(f"  segment {n}", flush=True)
    print("  detections:", len(rows), "errors:", errors)
    return pd.DataFrame(rows, columns=["segment", "icao24", "ident", "kind", "t0", "t1"])


def match(sql_ev, tr_ev, tol=pd.Timedelta("10min")):
    """One-to-one matching on (aircraft, airport, kind) with the SQL event time inside the traffic window +/- tol."""
    used, pairs = set(), 0
    index = {k: g for k, g in tr_ev.groupby(["icao24", "ident", "kind"])}
    for _, r in sql_ev.iterrows():
        g = index.get((r.icao24, r.ident, r.kind))
        if g is None:
            continue
        for i, t in g.iterrows():
            if i not in used and t.t0 - tol <= r.t_event <= t.t1 + tol:
                used.add(i); pairs += 1
                break
    return pairs


AIRPORTS = {}


def main():
    with connect() as c, c.cursor() as cur:
        cur.execute("SELECT ident, lat, lon FROM public.ref_airports WHERE ident IN ('LTFM','LTFJ')")
        AIRPORTS.update({i: (la, lo) for i, la, lo in cur.fetchall()})
    summary = []
    for source in (sys.argv[1:] or ["weekly"]):
        d, ev = load(source)
        print(source, len(d), "points,", d.segment.nunique(), "segments")
        tr = detect(d)
        tr.drop(columns=["icao24"]).to_csv(OUT / f"traffic_events_{source}.csv", index=False)
        for ident in AIRPORTS:
            for kind in ("DEP", "ARR"):
                a = ev[(ev.ident == ident) & (ev.kind == kind)]
                b = tr[(tr.ident == ident) & (tr.kind == kind)]
                m = match(a, b)
                union = len(a) + len(b) - m
                summary.append(dict(source=source, ident=ident, kind=kind, n_sql=len(a), n_traffic=len(b), matched=m,
                                    delta_pct=100 * abs(len(a) - len(b)) / len(a) if len(a) else None,
                                    jaccard=m / union if union else None,
                                    sql_confirmed=m / len(a) if len(a) else None,
                                    traffic_covered=m / len(b) if len(b) else None))
        s = pd.DataFrame(summary)
        print(s.to_string(index=False))
        s.to_csv(OUT / f"traffic_validation_{'_'.join(sys.argv[1:] or ['weekly'])}.csv", index=False)


if __name__ == "__main__":
    main()
