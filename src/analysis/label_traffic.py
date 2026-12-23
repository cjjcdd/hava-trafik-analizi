#!/usr/bin/env python3
"""`traffic` label for every card of the manual check (same call as traffic_validate.py, applied to the card's flight).

    env -u PYTHONPATH .venv-traffic/bin/python src/analysis/label_traffic.py
Writes results/r2/manual/traffic_cards.csv (card_id, traffic = D / A / DA / N).
D: infer_airport('takeoff') is the card's airport, A: infer_airport('landing') is, N: neither (large-airport list).
"""
import os, sys, warnings
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import pandas as pd
from traffic.core import Flight
from traffic.data import airports
from common import connect, ROOT

warnings.filterwarnings("ignore")
FT, KT, FPM = 3.280839895, 1.943844492, 196.8503937
M = ROOT / "results/r2/manual"


def main():
    idx = pd.read_csv(M / "card_index.csv")
    large = airports.query("type == 'large_airport'")
    out = []
    with connect() as c, c.cursor() as cur:
        for r in idx.itertuples():
            cur.execute("SELECT icao24, t0, t1 FROM r2.flights WHERE flightid = %s", (r.flightid,))
            icao, t0, t1 = cur.fetchone()
            cur.execute("""SELECT tpos, lat, lon, baroaltitude, geoaltitude, velocity, heading, vertrate, onground, callsign
                           FROM r2.points WHERE source = %s AND icao24 = %s AND reason IS NULL AND tpos BETWEEN %s AND %s
                           ORDER BY tpos""", (r.source, icao, t0, t1))
            d = pd.DataFrame(cur.fetchall(), columns=["timestamp", "latitude", "longitude", "baroaltitude", "geoaltitude",
                                                      "velocity", "track", "vertical_rate", "onground", "callsign"])
            d["timestamp"] = pd.to_datetime(d.timestamp, utc=True)
            d["icao24"] = icao
            d["altitude"] = d.baroaltitude * FT
            d["geoaltitude"] = d.geoaltitude * FT
            d["groundspeed"] = d.velocity * KT
            d["vertical_rate"] = d.vertical_rate * FPM
            d["callsign"] = d.callsign.ffill().bfill()
            d = d.drop(columns=["baroaltitude", "velocity"]).dropna(subset=["altitude", "latitude", "longitude"])
            lab = "N"
            if len(d) >= 4 and not d.callsign.isna().all():
                f = Flight(d.reset_index(drop=True))
                hit = ""
                for k, m in (("D", "takeoff"), ("A", "landing")):
                    try:
                        if f.infer_airport(m, dataset=large).icao == r.ident:
                            hit += k
                    except Exception:
                        pass
                lab = hit or "N"
            out.append(dict(card_id=r.card_id, traffic=lab))
    pd.DataFrame(out).to_csv(M / "traffic_cards.csv", index=False)
    print(pd.DataFrame(out).traffic.value_counts().to_dict())


if __name__ == "__main__":
    main()
