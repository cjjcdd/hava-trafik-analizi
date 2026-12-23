#!/usr/bin/env python3
"""Exports the anonymised, aggregated data used by the public demo (Gradio app and static page).

    env -u PYTHONPATH .venv/bin/python demo/export_demo_data.py

Only aggregated results and, per CPA event, short relative position segments (10 s samples, metres relative to the CPA
midpoint; no absolute position) are written. Never exported: call signs, ICAO24 addresses, raw OpenSky rows, absolute or
full trajectories, GADM geometry.
Aircraft appear only as the pseudonyms U##### used in the report. Output: demo/data/demo_data.json
"""
import json, math, os, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "ingest"))
from common import connect  # noqa: E402

R2 = ROOT / "results" / "r2"
OUT = ROOT / "demo" / "data" / "demo_data.json"
TABLES = {  # name -> (file, columns kept or None, row limit)
    "events_totals": ("events_totals.csv", None, None),
    "peak_hours": ("peak_hours.csv", None, None),
    "safety_sensitivity": ("safety_sensitivity.csv", ["source", "thr", "label_tr", "h_m", "v_m", "area", "events", "pairs", "median_s", "median_h_m", "min_h_m"], None),
    "safety_funnel": ("safety_funnel.csv", None, None),
    "noise_districts": ("noise_districts.csv", ["source", "h_m", "name", "province", "flights", "dep", "arr", "day", "evening", "night", "minutes", "flights_per_hour"], None),
    "validation_summary": ("validation_summary.csv", ["analysis", "source", "metric", "sql", "python", "value"], None),
    "eurocontrol_compare": ("eurocontrol_compare.csv", None, None),
    "selfjoin_funnel": ("selfjoin_funnel.csv", ["path", "step", "label", "pairs", "gist", "ms_median"], None),
    "clean_stats": ("clean_stats.csv", None, None),
    "sectors": ("sectors.csv", None, None),
    "manual_scores": ("manual/scores.csv", None, None),
    "manual_confusion": ("manual/confusion_sql.csv", None, None),
    "manual_anchoring": ("manual/anchoring.csv", None, None),
    "rule_sensitivity": ("manual/rule_sensitivity.csv", None, None),
    "rule_counts": ("manual/rule_counts.csv", None, None),
}


def clean(v):
    if isinstance(v, float) and (v != v or math.isinf(v)):
        return None
    if isinstance(v, float):
        return round(v, 4)
    return v


def table(name):
    f, cols, lim = TABLES[name]
    d = pd.read_csv(R2 / f)
    if cols:
        d = d[cols]
    return {"columns": list(d.columns), "rows": [[clean(x) for x in r] for r in d.itertuples(index=False)]}


def cpa_events():
    with connect() as c, c.cursor() as cur:
        cur.execute("""SELECT e.id, e.thr, e.area, e.ida, e.idb, to_char(e.t_min AT TIME ZONE 'Europe/Istanbul','HH24:MI:SS') t,
            round(c.cpa_op_m)::int, round(e.dz_m)::int, round(e.duration_s)::int, round(e.geoalt_a)::int, round(e.geoalt_b)::int,
            extract(epoch FROM e.t_min - (e.t_start - interval '120 seconds'))::int
            FROM r2.safety_events e JOIN r2.cpa_events c USING (id)
            WHERE e.source='weekly' AND e.thr IN ('H3_V245','H5_V245') ORDER BY e.thr DESC, c.cpa_op_m""")
        ev = cur.fetchall()
        ids = [r[0] for r in ev]
        cur.execute("""SELECT s.id, extract(epoch FROM s.t - (e.t_start - interval '120 seconds'))::int, s.ax, s.ay, s.bx, s."by", s.h_m, s.dz_m
            FROM r2.cpa_series s JOIN r2.safety_events e USING (id) WHERE s.id = ANY(%s) ORDER BY s.id, s.t""", (ids,))
        ser = {}
        for i, sec, ax, ay, bx, by, h, dz in cur.fetchall():
            ser.setdefault(i, []).append((sec, ax, ay, bx, by, h, dz))
    out = []
    for i, thr, area, ida, idb, t, cpa, dz, dur, za, zb, kc in ev:
        s = ser.get(i, [])
        pts = [p for p in s if p[2] is not None and p[4] is not None]
        if not pts:
            continue
        # local metric frame centred on the midpoint of the two aircraft at the sample closest to the CPA
        k = min(pts, key=lambda p: abs(p[0] - kc))
        lon0, lat0 = (k[1] + k[3]) / 2, (k[2] + k[4]) / 2
        mx, my = 111320 * math.cos(math.radians(lat0)), 110540
        series = []
        for sec, ax, ay, bx, by, h, dzs in s:
            if ax is None or bx is None or h is None:
                continue
            series.append([sec - kc, round(h), round(dzs), round((ax - lon0) * mx / 10) * 10, round((ay - lat0) * my / 10) * 10,
                           round((bx - lon0) * mx / 10) * 10, round((by - lat0) * my / 10) * 10])
        w0 = 120 - kc  # event window start, seconds relative to the CPA instant (series starts 120 s before the window)
        out.append(dict(id=i, thr=thr, area=area, a=ida, b=idb, t=t, cpa_m=cpa, dz_m=dz, dur_s=dur, w0=w0, w1=w0 + dur, za=za, zb=zb, s=series))
    return out


def main():
    data = {"meta": {"source": "OpenSky Network, 27 Haziran 2022 (haftalık örnek) ve Kasım 2026 (canlı toplama); yalnız toplu sonuçlar",
                     "note": "Uçaklar yalnız U##### takma kimlikleriyle görünür. Çağrı işareti, ICAO24, ham satır, mutlak konum, tam yörünge ve GADM geometrisi yoktur; olay başına yalnızca CPA orta noktasına göre göreli konum parçaları vardır."}}
    data["tables"] = {k: table(k) for k in TABLES}
    air = pd.read_csv(R2 / "airlines.csv")
    air = air.sort_values(["source", "share"], ascending=[True, False]).groupby("source").head(15)
    data["tables"]["airlines"] = {"columns": ["source", "airline", "name", "aircraft", "share"],
                                  "rows": [[r.source, r.airline, r.name, int(r.aircraft), round(float(r.share), 2)] for r in air.itertuples()]}
    data["cpa"] = cpa_events()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n = {t: len(data["cpa"]) for t in ("cpa",)}
    print("yazıldı", OUT, f"{OUT.stat().st_size/1e3:.0f} kB;", len(data["cpa"]), "CPA olayı;", len(data["tables"]), "tablo")


if __name__ == "__main__":
    main()
