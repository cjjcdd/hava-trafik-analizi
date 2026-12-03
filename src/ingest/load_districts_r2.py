#!/usr/bin/env python3
"""Load every GADM 4.1 level-2 district that intersects the study area into r2.districts (EPSG:32635).

Report 1 held the 39 Istanbul districts only, but approach and departure paths of LTFJ and LTFM also cross
Kocaeli, Tekirdağ etc. GADM writes several Istanbul names without Turkish characters; they are corrected for
display. GADM geometries must not be redistributed (they stay in the local database).
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, ROOT

NAME_FIX = {"Arnavutkoy": "Arnavutköy", "Atasehir": "Ataşehir", "Basaksehir": "Başakşehir",
            "Beylikduzu": "Beylikdüzü", "Çekmekoy": "Çekmeköy", "Eyüp": "Eyüpsultan"}
PROVINCE_FIX = {"Istanbul": "İstanbul", "Tekirdag": "Tekirdağ", "Kirklareli": "Kırklareli", "Balikesir": "Balıkesir"}


def main():
    gj = json.load(open(next((ROOT / "data/reference/gadm").glob("*.json")), encoding="utf-8"))
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS r2.districts CASCADE")
        cur.execute("""CREATE TABLE r2.districts(id serial PRIMARY KEY, name text, province text,
                       geom geometry(MultiPolygon, 32635), area_km2 float)""")
        for ft in gj["features"]:
            p = ft["properties"]
            name = NAME_FIX.get(p["NAME_2"], p["NAME_2"])
            if p["NAME_1"] == "Kocaeli" and name == "Merkez":
                name = "İzmit (GADM: Merkez)"
            cur.execute("""
                WITH g AS (SELECT ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 32635)) AS geom)
                INSERT INTO r2.districts(name, province, geom, area_km2)
                SELECT %s, %s, g.geom, ST_Area(g.geom) / 1e6 FROM g, r2.study_area a
                WHERE ST_Intersects(g.geom, a.box)""",
                        (json.dumps(ft["geometry"]), name, PROVINCE_FIX.get(p["NAME_1"], p["NAME_1"])))
        cur.execute("CREATE INDEX ON r2.districts USING gist(geom)")
        cur.execute("SELECT province, count(*) FROM r2.districts GROUP BY 1 ORDER BY 2 DESC")
        print(cur.fetchall())


if __name__ == "__main__":
    main()
