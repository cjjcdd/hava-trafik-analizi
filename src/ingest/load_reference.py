#!/usr/bin/env python3
"""Load reference data (OurAirports, OpenFlights airlines, GADM 4.1 level-2 Istanbul districts) into Postgres."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from common import connect, LOAD, ROOT
R = ROOT / "data/reference"
la0, la1, lo0, lo1 = LOAD
conn = connect()
ap = pd.read_csv(R / "airports.csv")
ap = ap[ap.latitude_deg.between(la0, la1) & ap.longitude_deg.between(lo0, lo1) &
        ap.type.isin(["large_airport", "medium_airport", "small_airport"])]
rw = pd.read_csv(R / "runways.csv"); rw = rw[rw.airport_ident.isin(ap.ident) & (rw.closed == 0)]
al = pd.read_csv(R / "airlines.dat", header=None, na_values=["\\N", ""], keep_default_na=True,
                 names=["id", "name", "alias", "iata", "icao", "callsign", "country", "active"])
al = al[al.icao.notna() & (al.icao != "N/A") & (al.icao.str.len() == 3)].drop_duplicates("icao")
with conn.cursor() as c:
    c.execute("DROP TABLE IF EXISTS ref_airports, ref_runways, ref_airlines, ref_districts CASCADE")
    c.execute("CREATE TABLE ref_airports(ident text primary key, type text, name text, lat float, lon float, elev_ft float, iata text, geom geometry(Point,4326))")
    c.executemany("INSERT INTO ref_airports VALUES (%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326))",
                  [(r.ident, r.type, r["name"], r.latitude_deg, r.longitude_deg, r.elevation_ft, None if pd.isna(r.iata_code) else r.iata_code, r.longitude_deg, r.latitude_deg) for _, r in ap.iterrows()])
    c.execute("CREATE TABLE ref_runways(airport_ident text, le_ident text, he_ident text, length_ft float, le_lat float, le_lon float, he_lat float, he_lon float)")
    f = lambda v: None if pd.isna(v) else float(v)
    c.executemany("INSERT INTO ref_runways VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                  [(r.airport_ident, r.le_ident, r.he_ident, f(r.length_ft), f(r.le_latitude_deg), f(r.le_longitude_deg), f(r.he_latitude_deg), f(r.he_longitude_deg)) for _, r in rw.iterrows()])
    c.execute("CREATE TABLE ref_airlines(icao text primary key, name text, iata text, country text, active text)")
    c.executemany("INSERT INTO ref_airlines VALUES (%s,%s,%s,%s,%s)",
                  [(r.icao, r["name"], None if pd.isna(r.iata) else r.iata, r.country, r.active) for _, r in al.iterrows()])
    gj = json.load(open(next((R / "gadm").glob("*.json"))))
    c.execute("CREATE TABLE ref_districts(name text, province text, geom geometry(MultiPolygon,4326))")
    n = 0
    for ft in gj["features"]:
        p = ft["properties"]
        if "stanbul" in (p.get("NAME_1") or "") or "İstanbul" in (p.get("NAME_1") or ""):
            c.execute("INSERT INTO ref_districts VALUES (%s,%s,ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326)))", (p["NAME_2"], p["NAME_1"], json.dumps(ft["geometry"]))); n += 1
print(len(ap), "airports,", len(rw), "runways,", len(al), "airlines,", n, "districts")
