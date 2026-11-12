#!/usr/bin/env python3
"""Run queries Q1-Q6 and the heat map against the database; write results/*.csv and figures/*.png (and build/generated/numbers.tex).
All times shown in Europe/Istanbul (UTC+3, no DST in 2022)."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import numpy as np, pandas as pd, geopandas as gpd, shapely
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.patches as mpatches
from matplotlib.colors import LogNorm
from shapely import wkb
from common import connect, ROOT
try:
    import contextily as ctx
except Exception:
    ctx = None
RES, FIG, GEN = ROOT / "results", ROOT / "figures", ROOT / "build/generated"
for d in (RES, FIG, GEN): d.mkdir(parents=True, exist_ok=True)
CRS = 32635
TZ = "Europe/Istanbul"
plt.rcParams.update({"figure.dpi": 100, "savefig.dpi": 300, "font.size": 9, "axes.grid": False})
T0 = __import__('time').time()
conn = connect()
NUM = {}   # macro name -> value

def q(sql, params=None):
    return pd.read_sql(sql, conn, params=params) if False else _q(sql, params)
import time
def _q(sql, params=None):
    t = time.time()
    with conn.cursor() as c:
        c.execute(sql, params); cols = [d.name for d in c.description]; rows = c.fetchall()
    df = pd.DataFrame(rows, columns=cols)
    for col in df.columns:   # numeric -> float (psycopg returns Decimal for numeric)
        if len(df) and df[col].dtype == object and type(df[col].iloc[0]).__name__ == "Decimal": df[col] = df[col].astype(float)
    print(f"  query {time.time()-t:.1f}s rows={len(df)}", flush=True); return df
def geo(df, col="g"):
    df = df.copy(); df["geometry"] = [wkb.loads(bytes(x)) for x in df[col]]
    return gpd.GeoDataFrame(df.drop(columns=[col]), geometry="geometry", crs=CRS)
def base(ax, pad=0.0):
    ax.set_aspect("equal")
    if ctx is not None:
        try: ctx.add_basemap(ax, crs=CRS, source=ctx.providers.Esri.WorldGrayCanvas, attribution_size=6)
        except Exception as e: print("basemap failed:", e)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
def save(name): print("  t=%.0fs" % (time.time()-T0), flush=True); plt.tight_layout(); plt.savefig(FIG / name, bbox_inches="tight"); plt.close(); print("fig", name)
def csv(df, name): df.to_csv(RES / name, index=False); print("csv", name, len(df))
def setnum(k, v): NUM[k.translate(str.maketrans("0123456789", "ABCDEFGHIJ"))] = v
box = _q("SELECT ST_AsBinary(env32635) g FROM IstBox"); BOX = wkb.loads(bytes(box.g[0]))
airports = _q("SELECT ident, ST_X(pt) x, ST_Y(pt) y FROM AirportZone")
def mark_airports(ax):
    for _, r in airports.iterrows():
        ax.plot(r.x, r.y, marker="^", color="k", ms=6, zorder=6); ax.annotate(r.ident, (r.x, r.y), xytext=(5, 5), textcoords="offset points", fontsize=7, weight="bold", zorder=6)
def frame(ax, geom=BOX):
    minx, miny, maxx, maxy = geom.bounds; ax.set_xlim(minx, maxx); ax.set_ylim(miny, maxy)

# ---------------------------------------------------------------- dataset summary
s = _q("""SELECT (SELECT count(*) FROM FlightsInput) raw_rows,
 (SELECT count(*) FROM FlightsClean) clean_rows, (SELECT count(DISTINCT ICAO24) FROM FlightsClean) icao24,
 (SELECT count(*) FROM Flights) trips, (SELECT count(*) FROM FlightsIst) trips_ist,
 (SELECT min(EtTs) FROM FlightsClean) t0, (SELECT max(EtTs) FROM FlightsClean) t1,
 (SELECT round(100.0*count(*) FILTER (WHERE OnGround)/count(*),2) FROM FlightsClean) pct_ground,
 (SELECT sum(NPts) FROM Flights) instants""")
med = _q("""WITH g AS (SELECT Et - lag(Et) OVER (PARTITION BY ICAO24 ORDER BY Et) gap FROM FlightsClean)
 SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY gap) med_gap FROM g WHERE gap IS NOT NULL""")
live = 0
import glob, gzip
for f in glob.glob(str(ROOT / "data/raw/live/*.csv.gz")):
    try:
        with gzip.open(f, "rt") as fh: live += max(sum(1 for _ in fh) - 1, 0)
    except Exception: pass
summ = s.iloc[0].to_dict(); summ["median_gap_s"] = int(med.med_gap[0]); summ["live_rows"] = live
csv(pd.DataFrame([summ]), "dataset_summary.csv")
for k in ("raw_rows", "clean_rows", "icao24", "trips", "trips_ist", "instants"): setnum("N" + k.replace("_", "").title().replace(" ", ""), int(summ[k]))
setnum("Nmedgap", int(summ["median_gap_s"])); setnum("Nliverows", int(live)); setnum("Npctground", str(summ["pct_ground"]).replace(".", ","))
cs = _q("SELECT * FROM clean_stats ORDER BY step"); csv(cs, "cleaning_stats.csv")

# gap histogram (justifies 10-min split)
gaps = _q("""WITH g AS (SELECT Et - lag(Et) OVER (PARTITION BY ICAO24 ORDER BY Et) gap FROM FlightsClean)
 SELECT gap FROM g WHERE gap IS NOT NULL""").gap.astype(float)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8))
ax[0].hist(gaps[gaps <= 60], bins=np.arange(0, 62, 2), color="#3b6ea5"); ax[0].set_yscale("log")
ax[0].set_xlabel("Ardışık örnekler arası süre (s), ≤ 60 s"); ax[0].set_ylabel("Örnek çifti sayısı (log)")
ax[1].hist(np.log10(gaps[gaps > 0]), bins=40, color="#3b6ea5"); ax[1].axvline(np.log10(600), color="crimson", ls="--")
ax[1].text(np.log10(600) + 0.05, ax[1].get_ylim()[1] * 0.7, "eşik = 10 dk", color="crimson", fontsize=8)
ax[1].set_xlabel("log10(süre / s)"); ax[1].set_yscale("log")
save("fig_gap_hist.png")
setnum("Ngapover10", int((gaps > 600).sum())); setnum("Ngapover30", int((gaps > 1800).sum()))

# ---------------------------------------------------------------- coverage (internal): points per hour
cov = _q("SELECT date_trunc('hour', EtTs AT TIME ZONE 'Europe/Istanbul') h, count(*) n, count(DISTINCT ICAO24) ac FROM FlightsClean WHERE Lon BETWEEN 27.5 AND 30.5 AND Lat BETWEEN 40.3 AND 41.9 AND NOT OnGround GROUP BY 1 ORDER BY 1")
csv(cov, "coverage_points_per_hour.csv")
cov["hour"] = pd.to_datetime(cov.h).dt.hour
busy = cov.assign(n2=cov.n + cov.n.shift(-1)).dropna().sort_values("n2", ascending=False).iloc[0]
H = int(busy.hour)  # Istanbul local hour start of the busiest 2-hour window
W0 = pd.Timestamp(busy.h).tz_localize(TZ).tz_convert("UTC"); W1 = W0 + pd.Timedelta(hours=2)
setnum("Wstart", f"{H:02d}:00"); setnum("Wend", f"{(H+2)%24:02d}:00")

# ---------------------------------------------------------------- Q1 point-based
q1 = _q("""SELECT icao24, Lon, Lat, GeoAltitude, ST_AsBinary(ST_Transform(Geo, 32635)) g FROM FlightsClean
 WHERE NOT OnGround AND Lon BETWEEN 27.5 AND 30.5 AND Lat BETWEEN 40.3 AND 41.9 AND EtTs >= %s AND EtTs < %s""", (W0.to_pydatetime(), W1.to_pydatetime()))
g1 = geo(q1); csv(q1.drop(columns=["g"]), "q1_points.csv")
fig, ax = plt.subplots(figsize=(6.2, 5.2))
g1.plot(ax=ax, markersize=0.8, column="geoaltitude", cmap="viridis", legend=True, alpha=0.6, legend_kwds={"label": "Jeodezik yükseklik (m)", "shrink": 0.7})
frame(ax); base(ax); mark_airports(ax)
save("fig_q1_points.png"); setnum("Qonepoints", len(q1)); setnum("Qoneac", int(q1.icao24.nunique()))

# ---------------------------------------------------------------- Q2 trajectory-based
q2 = _q("SELECT FlightId, CallSign, ST_AsBinary(trajectory(Flight)) g FROM FlightsIst"); g2 = geo(q2)
q2h = _q("""SELECT FlightId, ST_AsBinary(trajectory(atTime(Flight, span(%s, %s)))) g FROM FlightsIst
 WHERE atTime(Flight, span(%s, %s)) IS NOT NULL""", (W0.to_pydatetime(), W0.to_pydatetime() + pd.Timedelta(hours=1)) * 2); g2h = geo(q2h)
fig, ax = plt.subplots(1, 2, figsize=(10, 4.8))
g2.plot(ax=ax[0], linewidth=0.35, color="#c0392b", alpha=0.45); ax[0].set_title(f"Tüm gün ({len(g2)} yörünge)", fontsize=9)
g2h.plot(ax=ax[1], linewidth=0.6, color="#1f4e79", alpha=0.7); ax[1].set_title(f"Tek saat {H:02d}:00–{H+1:02d}:00 ({len(g2h)} yörünge)", fontsize=9)
for a in ax: frame(a); base(a); mark_airports(a)
save("fig_q2_trajectories.png"); setnum("Qtwoday", len(g2)); setnum("Qtwohour", len(g2h))
csv(q2.drop(columns=["g"]).assign(length_km=(g2.length / 1000).round(2).values), "q2_trajectories.csv")

# ---------------------------------------------------------------- Q3 departures/arrivals per airport per hour
ev = _q("SELECT FlightId, ident, kind, t_in, t_out, alt_in, alt_out FROM AirportEvents")
ev["t"] = np.where(ev.kind == "DEP", ev.t_in, ev.t_out); ev["t"] = pd.to_datetime(ev.t, utc=True).dt.tz_convert(TZ); ev["hour"] = ev.t.dt.hour
hh = ev.groupby(["ident", "kind", "hour"]).size().unstack("kind").reindex(pd.MultiIndex.from_product([["LTFM", "LTFJ"], range(24)], names=["ident", "hour"])).fillna(0).astype(int).reset_index()
csv(hh, "q3_hourly_movements.csv")
tot = ev.groupby(["ident", "kind"]).size().unstack().fillna(0).astype(int); csv(tot.reset_index(), "q3_totals.csv")
for a in ("LTFM", "LTFJ"):
    for k in ("DEP", "ARR"): setnum(f"Q{a}{k}", int(tot.loc[a, k]))
fig, axs = plt.subplots(2, 1, figsize=(7.2, 5.4), sharex=True)
for ax_, a, nm in zip(axs, ("LTFM", "LTFJ"), ("İstanbul Havalimanı (LTFM)", "Sabiha Gökçen (LTFJ)")):
    d = hh[hh.ident == a]; ax_.bar(d.hour - 0.2, d.DEP, 0.4, label="Kalkış", color="#1f77b4"); ax_.bar(d.hour + 0.2, d.ARR, 0.4, label="İniş", color="#ff7f0e")
    ax_.set_ylabel("Hareket sayısı"); ax_.set_title(nm, fontsize=9); ax_.legend(fontsize=7)
axs[1].set_xlabel("Saat (Europe/Istanbul, UTC+3)"); axs[1].set_xticks(range(0, 24, 2))
save("fig_q3_hourly.png")
peak = hh.assign(tot=hh.DEP + hh.ARR).sort_values("tot", ascending=False).groupby("ident").head(1).set_index("ident")
for a in ("LTFM", "LTFJ"): setnum(f"Qpeak{a}", f"{int(peak.loc[a,'hour']):02d}:00"); setnum(f"Qpeakn{a}", int(peak.loc[a, "tot"]))
routes = _q("""SELECT ident, kind, ST_AsBinary(trajectory(CASE WHEN kind='DEP' THEN atTime(Flight, span(t_in - interval '1 minute', t_in + interval '25 minutes'))
  ELSE atTime(Flight, span(t_out - interval '25 minutes', t_out + interval '1 minute')) END)) g FROM AirportEvents""")
routes = routes.dropna(subset=["g"]); gr = geo(routes)
fig, ax = plt.subplots(1, 2, figsize=(10, 4.8))
for a_, (k, col, ttl) in zip(ax, (("DEP", "#1f77b4", "Kalkış rotaları (ilk 25 dk)"), ("ARR", "#ff7f0e", "İniş rotaları (son 25 dk)"))):
    gr[gr.kind == k].plot(ax=a_, linewidth=0.5, color=col, alpha=0.5); a_.set_title(ttl, fontsize=9); frame(a_); base(a_); mark_airports(a_)
save("fig_q3_routes.png")

# ---------------------------------------------------------------- Q4 entry/exit sector
SEC = ["K", "KD", "D", "GD", "G", "GB", "B", "KB"]
q4 = _q("""WITH c AS (SELECT ST_Centroid(env32635) c, env32635 e FROM IstBox),
 x AS (SELECT ae.FlightId, ae.ident, ae.kind,
   CASE WHEN ae.kind='DEP' THEN endValue(atGeometry(ae.Flight, c.e)) ELSE startValue(atGeometry(ae.Flight, c.e)) END AS p, c.c, c.e
   FROM AirportEvents ae, c)
 SELECT FlightId, ident, kind, ST_Distance(p, ST_Boundary(e)) d_edge,
   floor(mod((degrees(atan2(ST_X(p) - ST_X(c), ST_Y(p) - ST_Y(c))) + 360 + 22.5)::numeric, 360) / 45)::int sec FROM x""")
q4["sector"] = np.where(q4.d_edge < 25000, q4.sec.map(lambda i: SEC[int(i)] if pd.notna(i) else None), "Kutu içi")
mat = q4.groupby(["ident", "kind", "sector"]).size().unstack(fill_value=0)
csv(mat.reset_index(), "q4_sector_matrix.csv")
cols = SEC + ["Kutu içi"]; mat = mat.reindex(columns=[c for c in cols if c in mat.columns])
fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
for ax_, k, ttl in zip(axs, ("DEP", "ARR"), ("Kalkış: çıkış sektörü", "İniş: giriş sektörü")):
    d = mat.xs(k, level="kind").reindex(["LTFM", "LTFJ"]).fillna(0); w = 0.4; xs = np.arange(len(d.columns))
    ax_.bar(xs - w / 2, d.loc["LTFM"], w, label="LTFM", color="#1f4e79"); ax_.bar(xs + w / 2, d.loc["LTFJ"], w, label="LTFJ", color="#e67e22")
    ax_.set_xticks(xs); ax_.set_xticklabels(d.columns, rotation=0); ax_.set_title(ttl, fontsize=9); ax_.set_ylabel("Uçuş sayısı"); ax_.legend(fontsize=7)
save("fig_q4_sectors.png")
top = (q4[q4.sector != "Kutu içi"].groupby(["ident", "kind", "sector"]).size().sort_values(ascending=False))
setnum("Qfoursectorshare", int(round(100 * (q4.sector != "Kutu içi").mean())))
for a in ("LTFM", "LTFJ"):
    for k in ("DEP", "ARR"):
        t = top.xs((a, k)) if (a, k) in top.index.droplevel(2) else None
        setnum(f"Qfour{a}{k}top", t.index[0] if t is not None and len(t) else "-"); setnum(f"Qfour{a}{k}topn", int(t.iloc[0]) if t is not None and len(t) else 0)

# ---------------------------------------------------------------- Q5 airline statistics
q5 = _q("""WITH v AS (SELECT DISTINCT ICAO24, CallSign, substr(CallSign,1,3) AS pre FROM FlightsIst WHERE CallSign IS NOT NULL),
 m AS (SELECT v.*, a.name, (CallSign ~ '^[A-Z]{3}[0-9]{1,4}[A-Z]{0,2}$') AS pattern_ok FROM v LEFT JOIN ref_airlines a ON a.icao = v.pre)
 SELECT pre, name, count(*) flights, count(DISTINCT ICAO24) aircraft FROM m WHERE pattern_ok AND name IS NOT NULL GROUP BY 1,2 ORDER BY 3 DESC""")
allcs = _q("""SELECT count(DISTINCT (ICAO24, CallSign)) n, count(DISTINCT (ICAO24, CallSign)) FILTER (WHERE CallSign ~ '^[A-Z]{3}[0-9]{1,4}[A-Z]{0,2}$') pat FROM FlightsIst WHERE CallSign IS NOT NULL""")
csv(q5, "q5_airlines_all.csv"); t10 = q5.head(10); csv(t10, "q5_airlines_top10.csv")
setnum("Qfiveall", int(allcs.n[0])); setnum("Qfivevalid", int(q5.flights.sum())); setnum("Qfivepct", int(round(100 * q5.flights.sum() / allcs.n[0])))
fig, ax = plt.subplots(figsize=(6.2, 3.4))
lab = [f"{p} – {str(n)[:26]}" for p, n in zip(t10.pre, t10.name)][::-1]
ax.barh(lab, t10.flights[::-1], color="#1f4e79"); ax.set_xlabel("Uçuş (ICAO24+çağrı işareti) sayısı"); 
for i, v in enumerate(t10.flights[::-1]): ax.text(v + 1, i, str(v), va="center", fontsize=7)
save("fig_q5_airlines.png")
setnum("Qfiveone", str(t10.name[0])); setnum("Qfiveonepre", t10.pre[0]); setnum("Qfiveonen", int(t10.flights[0]))

# ---------------------------------------------------------------- Q6 crossing routes, never close in time
cp = _q("SELECT * FROM CrossPairs")
pat = r"^[A-Z]{3}[0-9]{1,4}[A-Z]{0,2}$"
ok = cp[cp.csa.fillna("").str.match(pat) & cp.csb.fillna("").str.match(pat) & cp.dt_cross_s.notna()]
far = ok[(ok.mind_m > 10000) & (ok.overlap_s > 900)].sort_values("dt_cross_s", ascending=False)
# diversify: distinct flights
chosen, used = [], set()
for _, r in far.iterrows():
    if r.fa in used or r.fb in used: continue
    chosen.append(r); used |= {r.fa, r.fb}
    if len(chosen) == 2: break
near = ok[(ok.dt_cross_s < 180) & (ok.mind_m < 8000)].sort_values("mind_m")
near = near[~near.fa.isin(used) & ~near.fb.isin(used)]
contrast = near.iloc[0] if len(near) else None
sel = chosen + ([contrast] if contrast is not None else [])
csv(cp.drop(columns=[]).describe().reset_index(), "q6_candidate_stats.csv")
NAMES = {2000: "Two", 3000: "Three", 5000: "Five"}
setnum("Qsixpairs", len(cp)); setnum("Qsixfar", int((cp.mind_m > 10000).sum())); setnum("Qsixsingle", int(cp.dt_cross_s.notna().sum()))
fig, axs = plt.subplots(len(sel), 2, figsize=(9.5, 3.3 * len(sel)), gridspec_kw={"width_ratios": [1, 1.25]})
axs = np.atleast_2d(axs)
for i, r in enumerate(sel):
    ids = (int(r.fa), int(r.fb))
    tr = _q("SELECT FlightId, CallSign, ST_AsBinary(trajectory(Flight)) g FROM FlightsIst WHERE FlightId = ANY(%s)", (list(ids),)); gt = geo(tr)
    a = axs[i, 0]; cols_ = {ids[0]: "#c0392b", ids[1]: "#1f4e79"}
    for _, rr in gt.iterrows(): gpd.GeoSeries([rr.geometry], crs=CRS).plot(ax=a, color=cols_[rr.flightid], linewidth=1.6, label=rr.callsign)
    a.plot(r.x_x, r.x_y, "k*", ms=11, zorder=7, label="kesişim noktası")
    minx, miny, maxx, maxy = gt.total_bounds; pad = 0.08 * max(maxx - minx, maxy - miny); a.set_xlim(minx - pad, maxx + pad); a.set_ylim(miny - pad, maxy + pad)
    base(a); a.legend(fontsize=7, loc="best")
    a.set_title(f"Harita: {gt.callsign.iloc[0]} ve {gt.callsign.iloc[1]}", fontsize=8)
    d = _q("""SELECT t, v FROM (SELECT startTimestamp(i) t, startValue(i) v FROM (SELECT unnest(instants(a.Flight <-> b.Flight)) i
      FROM FlightsIst a, FlightsIst b WHERE a.FlightId=%s AND b.FlightId=%s) z) y ORDER BY t""", ids)
    b_ = axs[i, 1]; tt = pd.to_datetime(d.t, utc=True).dt.tz_convert(TZ)
    b_.plot(tt, d.v / 1000, color="k"); b_.axhline(r.mind_m / 1000, color="crimson", ls="--", lw=0.8)
    b_.set_ylabel("2B uzaklık (km)"); b_.set_xlabel("Zaman (UTC+3)")
    dz = _q("""SELECT abs(valueAtTimestamp(a.GeoAltitude, %s) - valueAtTimestamp(b.GeoAltitude, %s)) dz FROM FlightsIst a, FlightsIst b
      WHERE a.FlightId=%s AND b.FlightId=%s""", (r.t_mind, r.t_mind) + ids).dz[0]
    r["dz_m"] = None if pd.isna(dz) else float(dz); sel[i] = r
    b_.set_title(f"2B min. uzaklık {r.mind_m/1000:.1f} km; kesişimden geçiş farkı {r.dt_cross_s/60:.0f} dk" + (f"; düşey fark {dz/1000:.1f} km" if pd.notna(dz) else ""), fontsize=8)
    b_.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M", tz=TZ))
save("fig_q6_pairs.png")
csv(pd.DataFrame(sel).assign(kind=["uzak"] * len(chosen) + (["yakın"] if contrast is not None else [])), "q6_selected_pairs.csv")
for j, r in enumerate(sel):
    nm = ["A", "B", "C"][j]
    setnum(f"Qsix{nm}dz", "-" if r.get("dz_m") is None else f"{r['dz_m']/1000:.1f}".replace(".", ","))
    setnum(f"Qsix{nm}cs", f"{r.csa.strip()}–{r.csb.strip()}"); setnum(f"Qsix{nm}min", f"{r.mind_m/1000:.1f}".replace(".", ",")); setnum(f"Qsix{nm}m", f"{r.mind_m:.2f}".replace(".", ",")); setnum(f"Qsix{nm}dt", int(round(r.dt_cross_s / 60))); setnum(f"Qsix{nm}ov", int(round(r.overlap_s / 60)))

# ---------------------------------------------------------------- spatial heat map (spaceTimeSplit)
res = {}
for size in (2000, 3000, 5000):
    h = _q("""SELECT ST_X((st).point) x, ST_Y((st).point) y, count(DISTINCT FlightId) n
      FROM (SELECT FlightId, spaceTimeSplit(Flight, %s::float, interval '1 hour') st FROM FlightsIst) s GROUP BY 1,2""", (float(size),))
    res[size] = h; csv(h, f"heatmap_{size}m.csv")
    setnum(f"Heatcells{NAMES[size]}", len(h)); setnum(f"Heatmax{NAMES[size]}", int(h.n.max()))
def heat(size, ax):
    h = res[size]; sq = [shapely.box(x, y, x + size, y + size) for x, y in zip(h.x, h.y)]
    gdf = gpd.GeoDataFrame(h, geometry=sq, crs=CRS)
    gdf.plot(ax=ax, column="n", cmap="inferno_r", alpha=0.7, norm=LogNorm(vmin=1, vmax=h.n.max()), legend=True, legend_kwds={"label": "Uçuş sayısı (log)", "shrink": 0.7})
    frame(ax); base(ax); mark_airports(ax); ax.set_title(f"Hücre {size/1000:.0f} km", fontsize=9)
fig, ax = plt.subplots(figsize=(6.4, 5.4)); heat(3000, ax); save("fig_heat_3km.png")
fig, axs = plt.subplots(1, 2, figsize=(10, 4.6)); heat(2000, axs[0]); heat(5000, axs[1]); save("fig_heat_other.png")

# ---------------------------------------------------------------- numbers.tex
def tex(v):
    if isinstance(v, (int, np.integer)): return f"{int(v):,}".replace(",", ".")
    return str(v).replace("\\", "").replace("&", "\\&").replace("_", "\\_").replace("%", "\\%").replace("#", "\\#")
with open(GEN / "numbers.tex", "w") as f:
    f.write("% generated by src/viz/analyze.py - do not edit\n")
    for k, v in NUM.items(): f.write("\\newcommand{\\" + k + "}{" + tex(v) + "}\n")
json.dump({k: (int(v) if isinstance(v, (np.integer,)) else v) for k, v in NUM.items()}, open(RES / "numbers.json", "w"), ensure_ascii=False, indent=1, default=str)
print("done", len(NUM), "numbers")
