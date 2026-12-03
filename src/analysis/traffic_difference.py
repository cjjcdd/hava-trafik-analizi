"""Why do the SQL rule and traffic disagree? De-duplicate traffic detections and characterise the unmatched ones.
Run after traffic_validate.py:  env -u PYTHONPATH .venv-traffic/bin/python src/analysis/traffic_difference.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "ingest")]
import numpy as np, pandas as pd, traffic_validate as tv
from common import connect, ROOT
with connect() as c, c.cursor() as cur:
    cur.execute("SELECT ident, lat, lon, elev_ft*0.3048 FROM public.ref_airports WHERE ident IN ('LTFM','LTFJ')")
    ap = {i:(la,lo,e) for i,la,lo,e in cur.fetchall()}
rows=[]
for src in ("weekly","live"):
    d, ev = tv.load(src)
    tr = pd.read_csv(ROOT / "results/r2" / f"traffic_events_{src}.csv")
    for col in ("t0","t1"): tr[col] = pd.to_datetime(tr[col], format="ISO8601", utc=True)
    ev["t_event"] = pd.to_datetime(ev.t_event, utc=True)
    tr["icao24"] = d.groupby("segment").icao24.first().reindex(tr.segment).values
    tr = tr.sort_values(["icao24","ident","kind","t0"]).reset_index(drop=True)
    tr["dup"] = (tr.t0 - tr.groupby(["icao24","ident","kind"]).t1.shift()) < pd.Timedelta("10min")
    for ident in ("LTFM","LTFJ"):
        for kind in ("DEP","ARR"):
            a = ev[(ev.ident==ident)&(ev.kind==kind)]
            t = tr[(tr.ident==ident)&(tr.kind==kind)&(~tr.dup)]
            la,lo,el = ap[ident]; used=set()
            idx = {k:g for k,g in t.groupby("icao24")}
            for r in a.itertuples():
                g = idx.get(r.icao24)
                if g is None: continue
                for i,x in g.iterrows():
                    if i not in used and x.t0 - pd.Timedelta("10min") <= r.t_event <= x.t1 + pd.Timedelta("10min"): used.add(i); break
            un = t[~t.index.isin(used)]
            h=[]
            for x in un.itertuples():
                g = d[d.segment==x.segment]
                g = g[np.hypot((g.latitude-la)*111.2,(g.longitude-lo)*83.9)<10]
                alt = g.geoaltitude.dropna()/3.28084 - el
                h.append((alt.iloc[0] if kind=="DEP" else alt.iloc[-1]) if len(alt) else np.nan)
            h=pd.Series(h,dtype=float)
            rows.append(dict(source=src, ident=ident, kind=kind, traffic_detections=int(((tr.ident==ident)&(tr.kind==kind)).sum()),
                traffic_duplicates=int(((tr.ident==ident)&(tr.kind==kind)&tr.dup).sum()), traffic_dedup=len(t), n_sql=len(a), matched=len(used),
                unmatched_traffic=len(un), um_no_sample_10km=int(h.isna().sum()), um_agl_ge800=int((h>=800).sum()), um_agl_lt800=int((h<800).sum()),
                um_median_agl=float(h.median()) if h.notna().any() else None,
                jaccard_dedup=len(used)/(len(a)+len(t)-len(used)), sql_confirmed=len(used)/len(a), traffic_covered=len(used)/len(t) if len(t) else None))
    print(src,"done",flush=True)
out=pd.DataFrame(rows); out.to_csv(ROOT / "results/r2" / "traffic_difference.csv",index=False); print(out.to_string(index=False))
