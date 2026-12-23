#!/usr/bin/env python3
"""Build the interactive dashboard web/out/hava_trafik_pano.html (single file: data embedded, Leaflet and
Plotly from CDN). Only pseudonymous flight ids are exported - no ICAO24 address and no call sign.
The file contains GADM district geometry, which must not be redistributed: keep it local.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "viz"))
from r2_common import q, RES, ROOT

OUT = ROOT / "web/out"
OUT.mkdir(parents=True, exist_ok=True)
SOURCES = ("weekly", "live")


def ll(sql_geom):
    return f"ST_AsGeoJSON(ST_Transform({sql_geom}, 4326), 5)::json"


def rows(sql, params=None):
    d = q(sql, params)
    return json.loads(d.to_json(orient="records", date_format="iso", force_ascii=False))


def data():
    D = {}
    D["area"] = rows(f"SELECT {ll('box')} box, {ll('buffered')} buf FROM r2.study_area")[0]
    D["airports"] = rows(f"SELECT ident, name, {ll('pt')} g FROM public.airportzone ORDER BY ident")
    D["flights"] = rows(f"""SELECT f.anon_id id, f.airline a, to_char(f.t0 AT TIME ZONE 'Europe/Istanbul','HH24:MI') t,
        round((f.length_m/1000)::numeric)::int km, round((extract(epoch FROM f.t1-f.t0)/60)::numeric)::int dk,
        e.ev, {ll('ST_Simplify(f.traj, 250)')} g
        FROM r2.flights f LEFT JOIN (SELECT flightid, string_agg(ident||' '||kind, ', ') ev FROM r2.events GROUP BY 1) e
        USING (flightid) WHERE f.source='weekly' AND f.in_box""")
    # animation frames every 30 s of the weekly day (UTC seconds since midnight)
    a = q("""WITH f AS (SELECT flightid, anon_id, trip, geoalt, t0, t1 FROM r2.flights WHERE source='weekly' AND in_box),
        s AS (SELECT f.*, g.t FROM f CROSS JOIN LATERAL generate_series(
                 to_timestamp(ceil(extract(epoch FROM f.t0)/30)*30), f.t1, interval '30 seconds') g(t)),
        v AS (SELECT flightid, anon_id, extract(epoch FROM t - timestamptz '2022-06-27 00:00+00')::int/30 AS k,
                 ST_Transform(valueAtTimestamp(trip, t), 4326) p, valueAtTimestamp(geoalt, t) z FROM s)
        SELECT k, anon_id, round(ST_X(p)::numeric,4) x, round(ST_Y(p)::numeric,4) y, round(z)::int z FROM v
        WHERE p IS NOT NULL ORDER BY k""")
    ids = {v: i for i, v in enumerate(a.anon_id.unique())}
    frames = {}
    for r in a.itertuples():
        frames.setdefault(int(r.k), []).append([ids[r.anon_id], float(r.x), float(r.y), None if r.z != r.z else int(r.z)])
    D["anim"] = frames
    D["animIds"] = list(ids)
    D["cells"], D["heat"], D["heatst"] = {}, {}, {}
    for src in SOURCES:
        c = q(f"""SELECT cx, cy, flights, ST_AsGeoJSON(ST_Transform(ST_Segmentize(geom, 5000), 4326), 4)::json g
                  FROM r2.heat_spatial WHERE source=%s""", (src,))
        index = {(r.cx, r.cy): i for i, r in enumerate(c.itertuples())}
        D["cells"][src] = [[[p[1], p[0]] for p in r.g["coordinates"][0][:-1]] for r in c.itertuples()]
        D["heat"][src] = [int(v) for v in c.flights]
        st = q("SELECT cx, cy, local_hour, mean_flights, hours_observed FROM r2.heat_st WHERE source=%s", (src,))
        hrs = {}
        for r in st.itertuples():
            hrs.setdefault(int(r.local_hour), {"n": int(r.hours_observed), "v": []})["v"].append(
                [index[(r.cx, r.cy)], round(float(r.mean_flights), 2)])
        D["heatst"][src] = hrs
    D["safety"] = rows(f"""SELECT source s, thr, area, ida, idb,
        to_char(t_min AT TIME ZONE 'Europe/Istanbul','DD.MM HH24:MI:SS') t, round(duration_s)::int dur,
        round((h_min_m/1852)::numeric,2)::float h, round(dz_m)::int dz, round(geoalt_a)::int za, round(geoalt_b)::int zb,
        {ll('pa')} a, {ll('pb')} b FROM r2.safety_events WHERE thr IN ('H5_V245','H3_V245')""")
    # CPA view (2022 day): one record per candidate event, with a 10 s series of both aircraft
    ev = q("""SELECT e.id, e.thr, e.area, e.ida, e.idb, to_char(e.t_min AT TIME ZONE 'Europe/Istanbul','HH24:MI:SS') t,
        extract(epoch FROM e.t_min - e.t_start)::int + 120 AS k_cpa, round(c.cpa_op_m)::int h, round(e.dz_m)::int dz,
        round(e.duration_s)::int dur, round(e.geoalt_a)::int za, round(e.geoalt_b)::int zb,
        ST_X(ST_Transform(e.pa,4326)) pax, ST_Y(ST_Transform(e.pa,4326)) pay, ST_X(ST_Transform(e.pb,4326)) pbx, ST_Y(ST_Transform(e.pb,4326)) pby
        FROM r2.safety_events e JOIN r2.cpa_events c USING (id) WHERE e.source='weekly' AND e.thr IN ('H5_V245','H3_V245')
        ORDER BY e.thr DESC, c.cpa_op_m""")
    sr = q("""SELECT e.id, extract(epoch FROM r2.cpa_series.t - (e.t_start - interval '120 seconds'))::int sec, round(r2.cpa_series.ax::numeric,5) ax, round(r2.cpa_series.ay::numeric,5) ay,
        round(bx::numeric,5) bx, round("by"::numeric,5) "by", round(r2.cpa_series.h_m::numeric) h, round(r2.cpa_series.dz_m::numeric) dz FROM r2.cpa_series JOIN r2.safety_events e USING (id) ORDER BY e.id, r2.cpa_series.t""")
    ser = {}
    nz = lambda v: None if v != v else float(v)
    for r in sr.itertuples():
        ser.setdefault(int(r.id), []).append([int(r.sec), nz(r.ax), nz(r.ay), nz(r.bx), nz(r.by), nz(r.h), nz(r.dz)])
    D["cpa"] = [dict(id=int(r.id), thr=r.thr, area=r.area, ida=r.ida, idb=r.idb, t=r.t, kc=int(r.k_cpa), h=int(r.h), dz=int(r.dz),
                     dur=int(r.dur), za=int(r.za), zb=int(r.zb), pa=[round(r.pax,5), round(r.pay,5)], pb=[round(r.pbx,5), round(r.pby,5)], s=ser.get(int(r.id), [])) for r in ev.itertuples()]
    D["districts"] = rows(f"""SELECT id, name, province, round(area_km2::numeric,1)::float km2,
        ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, 150), 4326), 4)::json g FROM r2.districts""")
    D["noise"] = rows("""SELECT source s, h_m::int h, district_id id, flights, dep, arr, day, evening, night,
        round(minutes::numeric)::int dk, round(flights_per_hour::numeric,3)::float r FROM r2.noise_district""")
    D["gaps"] = rows(f"""SELECT source s, anon_aircraft u, round(gap_min::numeric)::int dk,
        round(straight_km::numeric)::int km, {ll('geom')} g FROM r2.gaps WHERE same_callsign""")
    D["removed"] = rows(f"""SELECT source s, reason r, {ll('geom')} g FROM (
        SELECT source, reason, geom, row_number() OVER (PARTITION BY source, reason ORDER BY md5(etts::text || icao24)) rn
        FROM r2.points, r2.study_area a WHERE reason BETWEEN 3 AND 7 AND ST_Intersects(r2.points.geom, a.box)) t
        WHERE rn <= 2500""")
    D["rules"] = {r["reason"]: r["rule_tr"] for r in rows("SELECT * FROM r2.clean_rule")}
    D["clusters"] = rows(f"SELECT source s, ident, kind, COALESCE(dbscan,-1) c, {ll('geom')} g FROM r2.clusters")
    D["hourly"] = rows("""SELECT m.source s, m.ident, m.local_hour h, avg(m.dep)::float dep, avg(m.arr)::float arr, count(*)::int n
        FROM r2.hourly_movements m JOIN r2.coverage c ON c.source=m.source AND c.hour_utc=m.hour_utc
        WHERE c.coverage >= 0.8 AND c.quality_ok GROUP BY 1,2,3 ORDER BY 1,2,3""")
    D["clean"] = rows("SELECT source s, step, rule, rows_removed, rows_after, pct_of_raw::float pct FROM r2.clean_stats ORDER BY 1,2")
    D["sensitivity"] = rows("""SELECT source s, thr, area, count(*)::int n FROM r2.safety_events GROUP BY 1,2,3""")

    def table(name):
        p = RES / name
        import pandas as pd
        return json.loads(pd.read_csv(p).to_json(orient="records", force_ascii=False)) if p.exists() else []

    D["validation"] = table("validation_summary.csv")
    D["funnel"] = table("selfjoin_funnel.csv")
    D["snapshot"] = table("sample_vs_continuous.csv")
    D["traffic"] = table("traffic_difference.csv")        # large_airport candidates, repeated detections removed
    return D


def main():
    template = (ROOT / "web/template.html").read_text(encoding="utf-8")
    payload = json.dumps(data(), separators=(",", ":"), ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    html = template.replace("/*DATA*/null", payload)
    path = OUT / "hava_trafik_pano.html"
    path.write_text(html, encoding="utf-8")
    print("written", path, f"{path.stat().st_size/1e6:.1f} MB")


if __name__ == "__main__":
    main()
