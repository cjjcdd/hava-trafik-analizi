#!/usr/bin/env python3
"""Python arm (H5): recompute the Report 2 results without MobilityDB and compare with the ST-SQL results.

Shared input: the cleaned state vectors (r2.points, reason IS NULL, airborne). Everything else - segmentation,
interpolation, spatial predicates, aggregation - is re-implemented with pandas / NumPy / SciPy / Shapely /
scikit-learn. Metrics follow Report 1 Sect. 2.1.3: relative difference delta, Jaccard similarity, ARI.

Usage: validate.py [events airlines heat safety noise cluster anomaly]
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "viz"))
sys.path.insert(0, os.path.join(HERE, "..", "ingest"))
from r2_common import *
from scipy.spatial import cKDTree
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import adjusted_rand_score
from sklearn.neighbors import NearestNeighbors

SOURCES = ("weekly", "live")
CELL = 3000
rows = []   # validation summary


def record(analysis, source, metric, sql, py, value, note=""):
    rows.append(dict(analysis=analysis, source=source, metric=metric, sql=sql, python=py, value=value, note=note))
    print(rows[-1], flush=True)


def delta(a, b):
    return 100 * abs(a - b) / a if a else float("nan")


def jaccard(a, b):
    return len(a & b) / len(a | b) if (a or b) else 1.0


# ------------------------------------------------------------------ shared independent segmentation
_P = {}


def points(source):
    """Cleaned airborne points with an independently built segment id (gap > 10 min or call-sign change)."""
    if source not in _P:
        d = q("""SELECT icao24, callsign, extract(epoch FROM tpos)::float8 AS t, ST_X(geom) x, ST_Y(geom) y,
                 geoaltitude AS gz, baroaltitude AS bz, vertrate AS vr, velocity AS v
                 FROM r2.points WHERE source=%s AND reason IS NULL AND NOT onground ORDER BY icao24, tpos""", (source,))
        for c in ("t", "x", "y", "gz", "bz", "vr", "v"):
            d[c] = pd.to_numeric(d[c], errors="coerce").astype(float)
        gap = (d.icao24 != d.icao24.shift()) | (d.t.diff() > 600)
        # the call sign holds until the next one, but only inside a continuously tracked stretch; positions before
        # the first call sign of the stretch take that first one
        stretch = gap.cumsum()
        d["callsign"] = d.groupby(stretch).callsign.ffill()
        d["callsign"] = d.groupby(stretch).callsign.bfill()
        d["seg"] = (gap | (d.callsign != d.callsign.shift())).cumsum()
        # reliable interval ending at this point: <= 60 s long and kinematically consistent
        same = d.icao24 == d.icao24.shift()
        dt = d.t.diff()
        err = np.hypot(d.x.diff(), d.y.diff()) - 0.5 * (d.v + d.v.shift()) * dt
        d["ok_prev"] = same & (dt > 0) & (dt <= 60) & ~(err.abs() > 500)
        # A call sign is a step function of time: a segment lasts until the instant the NEXT call sign appears,
        # so the position at that instant also closes the previous segment (what atTime() on a ttext returns).
        change = (~gap) & (d.callsign != d.callsign.shift()) & d.callsign.shift().notna()
        tail = d[change].copy()
        tail["seg"] = d.seg.shift()[change].astype(int)
        tail["callsign"] = d.callsign.shift()[change]
        d = pd.concat([d, tail]).sort_values(["seg", "t"])
        _P[source] = d[d.callsign.notna()].reset_index(drop=True)
    return _P[source]


def quality_hours(source):
    r = q("SELECT extract(epoch FROM hour_utc)::bigint h, coverage, quality_ok FROM r2.coverage WHERE source=%s", (source,))
    return r


def resample(source, step):
    """Linear interpolation of every segment on a global time grid, inside reliable intervals only."""
    d = points(source)
    prev_t = d.t.shift().to_numpy()
    use = d.ok_prev.to_numpy() & (d.seg.to_numpy() == d.seg.shift().to_numpy())
    i1 = np.flatnonzero(use); i0 = i1 - 1
    t0, t1 = d.t.to_numpy()[i0], d.t.to_numpy()[i1]
    first = np.ceil(t0 / step).astype(np.int64)
    last = np.floor(t1 / step).astype(np.int64)
    n = np.maximum(last - first + 1, 0)
    idx = np.repeat(np.arange(len(i1)), n)
    k = first[idx] + (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n))
    w = (k * step - t0[idx]) / (t1[idx] - t0[idx])
    out = dict(k=k, seg=d.seg.to_numpy()[i1][idx])
    for c in ("x", "y", "gz", "bz"):
        a = d[c].to_numpy()
        out[c] = a[i0][idx] + w * (a[i1][idx] - a[i0][idx])
    return pd.DataFrame(out).drop_duplicates(["k", "seg"])


# ------------------------------------------------------------------ Q3 take-off / landing
def zone_samples(d, a, interpolate):
    """Samples inside the 10 km zone; with interpolate=True the positions where a segment crosses the zone
    boundary are added by linear interpolation (what restricting a continuous trajectory to the zone means)."""
    R = 10000.0
    inside = (np.hypot(d.x - a.x, d.y - a.y) <= R).to_numpy()
    z = d[inside]
    if not interpolate:
        return z
    cross = (d.seg == d.seg.shift()).to_numpy() & (inside != np.r_[False, inside[:-1]])
    i1 = np.flatnonzero(cross); i0 = i1 - 1
    px, py = d.x.to_numpy()[i0] - a.x, d.y.to_numpy()[i0] - a.y
    dx, dy = d.x.to_numpy()[i1] - d.x.to_numpy()[i0], d.y.to_numpy()[i1] - d.y.to_numpy()[i0]
    A, B, C = dx * dx + dy * dy, 2 * (px * dx + py * dy), px * px + py * py - R * R
    disc = np.sqrt(np.maximum(B * B - 4 * A * C, 0))
    f = np.where(C > 0, (-B - disc) / (2 * A), (-B + disc) / (2 * A))      # entering : leaving
    f = np.clip(f, 0, 1)
    add = d.iloc[i1].copy()
    for col in ("t", "gz", "vr"):
        v0, v1 = d[col].to_numpy()[i0], d[col].to_numpy()[i1]
        add[col] = v0 + f * (v1 - v0)
    return pd.concat([z, add]).sort_values(["seg", "t"])


def py_events(source, interpolate=True):
    d = points(source)
    out = []
    for _, a in airports().iterrows():
        z = zone_samples(d, a, interpolate)
        for seg, g in z.groupby("seg", sort=False):
            gz = g.dropna(subset=["gz"])
            if len(gz) < 2:
                continue
            h0, h1 = gz.gz.iloc[0] - a.elev_m, gz.gz.iloc[-1] - a.elev_m
            vr = g.vr.dropna()
            if len(vr) == 0:
                continue
            lo, hi = vr.min(), vr.max()                   # a linearly interpolated series takes every value between
            if h0 < 800 and h1 - h0 > 100 and hi >= 1 and lo <= 50:
                out.append((g.icao24.iloc[0], a.ident, "DEP", g.t.iloc[0], seg))
            elif h1 < 800 and h0 - h1 > 100 and lo <= -1 and hi >= -50:
                out.append((g.icao24.iloc[0], a.ident, "ARR", g.t.iloc[-1], seg))
    return pd.DataFrame(out, columns=["icao24", "ident", "kind", "t", "seg"])


def events():
    for src in SOURCES:
        sql = q("""SELECT f.icao24, e.ident, e.kind, extract(epoch FROM e.t_event)::float8 t FROM r2.events e
                   JOIN r2.flights f USING (flightid) WHERE e.source=%s""", (src,))
        for interpolate, tag in ((False, "yalnız örnekler"), (True, "sınır enterpolasyonlu")):
            py = py_events(src, interpolate)
            used, matched = set(), 0
            idx = {k: g for k, g in py.groupby(["icao24", "ident", "kind"])}
            for _, r in sql.iterrows():
                g = idx.get((r.icao24, r.ident, r.kind))
                if g is None:
                    continue
                for i, dt in (g.t - r.t).abs().sort_values().items():
                    if dt > 300:
                        break
                    if i not in used:
                        used.add(i); matched += 1
                        break
            for ident in ("LTFM", "LTFJ"):
                for kind in ("DEP", "ARR"):
                    a = ((sql.ident == ident) & (sql.kind == kind)).sum(); b = ((py.ident == ident) & (py.kind == kind)).sum()
                    record("Q3 kalkış/iniş", src, f"sayım {ident} {kind} (δ %), Python {tag}", int(a), int(b), delta(a, b))
            record("Q3 kalkış/iniş", src, f"olay kümesi Jaccard (±5 dk), Python {tag}", len(sql), len(py),
                   matched / (len(sql) + len(py) - matched))


# ------------------------------------------------------------------ Q5 airlines
def airlines():
    import re
    pat = re.compile(r"^[A-Z]{3}[0-9]{1,4}[A-Z]{0,2}$")
    b = box(); shapely.prepare(b)
    known = set(q("SELECT icao FROM public.ref_airlines").icao)
    for src in SOURCES:
        d = points(src)
        d = d[shapely.contains_xy(b, d.x.to_numpy(), d.y.to_numpy())]
        v = d[["icao24", "callsign"]].drop_duplicates()
        v = v[v.callsign.str.match(pat)]
        v = v.assign(al=v.callsign.str[:3]); v = v[v.al.isin(known)]
        py = v.groupby("al").size()
        sql = q("""SELECT airline al, count(DISTINCT (icao24, callsign)) n FROM r2.flights f
                   JOIN public.ref_airlines r ON r.icao = f.airline WHERE source=%s AND in_box GROUP BY 1""", (src,)).set_index("al").n
        both = pd.concat([sql.rename("sql"), py.rename("py")], axis=1).fillna(0)
        record("Q5 havayolu", src, "toplam (uçak, çağrı işareti) δ %", int(sql.sum()), int(py.sum()), delta(sql.sum(), py.sum()))
        top = both.sort_values("sql", ascending=False).head(10)
        record("Q5 havayolu", src, "ilk 10 havayolunda en büyük δ %", None, None, max(delta(a, b) for a, b in zip(top.sql, top.py)))
        record("Q5 havayolu", src, "ilk 10 küme Jaccard", None, None,
               jaccard(set(top.index), set(both.sort_values("py", ascending=False).head(10).index)))


# ------------------------------------------------------------------ heat map
def heat():
    b = box(); shapely.prepare(b)
    for src in SOURCES:
        d = points(src)
        same = (d.seg == d.seg.shift()).to_numpy()
        i1 = np.flatnonzero(same); i0 = i1 - 1
        x, y, seg = d.x.to_numpy(), d.y.to_numpy(), d.seg.to_numpy()
        n = np.maximum(np.ceil(np.hypot(x[i1] - x[i0], y[i1] - y[i0]) / 50).astype(int), 1)   # one sample per 50 m
        idx = np.repeat(np.arange(len(i1)), n + 1)
        w = (np.arange((n + 1).sum()) - np.repeat(np.cumsum(n + 1) - (n + 1), n + 1)) / n[idx]
        sx = x[i0][idx] + w * (x[i1][idx] - x[i0][idx]); sy = y[i0][idx] + w * (y[i1][idx] - y[i0][idx])
        inside = shapely.contains_xy(b, sx, sy)
        c = pd.DataFrame(dict(cx=(np.floor(sx[inside] / CELL) * CELL).astype(int),
                              cy=(np.floor(sy[inside] / CELL) * CELL).astype(int),
                              seg=seg[i1][idx][inside])).drop_duplicates()
        py = c.groupby(["cx", "cy"]).size()
        sql = q("SELECT cx, cy, flights FROM r2.heat_spatial WHERE source=%s", (src,)).set_index(["cx", "cy"]).flights
        m = pd.concat([sql.rename("sql"), py.rename("py")], axis=1)
        record("Isı haritası", src, "dolu hücre kümesi Jaccard", len(sql), len(py), jaccard(set(sql.index), set(py.index)))
        mm = m.fillna(0)
        record("Isı haritası", src, "hücre sayımlarında Pearson r", None, None, float(np.corrcoef(mm.sql, mm.py)[0, 1]))
        record("Isı haritası", src, "ortalama mutlak fark (uçuş/hücre)", float(mm.sql.mean()), float(mm.py.mean()),
               float((mm.sql - mm.py).abs().mean()))
        record("Isı haritası", src, "en yoğun hücre δ %", int(mm.sql.max()), int(mm.py.max()), delta(mm.sql.max(), mm.py.max()))


# ------------------------------------------------------------------ safety
def safety():
    b = box(); shapely.prepare(b)
    for src in SOURCES:
        s = resample(src, 1)
        d = points(src)
        inbox = set(d.seg[shapely.contains_xy(b, d.x.to_numpy(), d.y.to_numpy())])
        s = s[s.seg.isin(inbox) & s.bz.notna()]
        q_h = quality_hours(src); bad = set(q_h[~q_h.quality_ok].h)
        icao = d.drop_duplicates("seg").set_index("seg").icao24
        thr = {"H5_V245": (9260, 245), "H3_V245": (5560, 245)}
        hits = {k: [] for k in thr}
        s = s.sort_values("k")
        k = s.k.to_numpy(); xy = s[["x", "y"]].to_numpy(); z = s.bz.to_numpy(); sg = s.seg.to_numpy()
        starts = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(k)]
        for a, e in zip(starts[:-1], starts[1:]):
            if e - a < 2:
                continue
            pairs = cKDTree(xy[a:e]).query_pairs(9260, output_type="ndarray")
            if not len(pairs):
                continue
            i, j = pairs[:, 0] + a, pairs[:, 1] + a
            h = np.hypot(*(xy[i] - xy[j]).T); v = np.abs(z[i] - z[j])
            for name, (hm, vm) in thr.items():
                m = (h < hm) & (v < vm)
                if m.any():
                    hits[name].append(np.column_stack([np.minimum(sg[i[m]], sg[j[m]]), np.maximum(sg[i[m]], sg[j[m]]),
                                                       np.full(m.sum(), k[a])]))
        for name in thr:
            h = pd.DataFrame(np.vstack(hits[name]), columns=["a", "b", "t"]).sort_values(["a", "b", "t"])
            h = h[icao.reindex(h.a).to_numpy() != icao.reindex(h.b).to_numpy()]
            new = (h.a != h.a.shift()) | (h.b != h.b.shift()) | (h.t.diff() > 1)
            ev = h.groupby(new.cumsum()).agg(a=("a", "first"), b=("b", "first"), t0=("t", "min"), t1=("t", "max"))
            ev = ev[(ev.t1 - ev.t0 >= 10) & ~(ev.t0 // 3600 * 3600).isin(bad)]
            ev["ia"] = icao.reindex(ev.a).to_numpy(); ev["ib"] = icao.reindex(ev.b).to_numpy()
            sql = q("""SELECT x.icao24 ia, y.icao24 ib, extract(epoch FROM e.t_start)::float8 t0,
                       extract(epoch FROM e.t_end)::float8 t1 FROM r2.safety_events e
                       JOIN r2.flights x ON x.flightid = e.fa JOIN r2.flights y ON y.flightid = e.fb
                       WHERE e.source=%s AND e.thr=%s""", (src, name))
            index = {}
            for r in ev.itertuples():
                index.setdefault(frozenset((r.ia, r.ib)), []).append((r.t0, r.t1))
            m_sql = sum(any(t0 <= r.t1 + 5 and r.t0 <= t1 + 5 for t0, t1 in index.get(frozenset((r.ia, r.ib)), []))
                        for r in sql.itertuples())
            sidx = {}
            for r in sql.itertuples():
                sidx.setdefault(frozenset((r.ia, r.ib)), []).append((r.t0, r.t1))
            m_py = sum(any(t0 <= r.t1 + 5 and r.t0 <= t1 + 5 for t0, t1 in sidx.get(frozenset((r.ia, r.ib)), []))
                       for r in ev.itertuples())
            label = "5 NM / 245 m" if name == "H5_V245" else "3 NM / 245 m"
            record("Güvenlik", src, f"olay sayısı {label} (δ %)", len(sql), len(ev), delta(len(sql), len(ev)))
            pa = {frozenset((r.ia, r.ib)) for r in sql.itertuples()}; pb = {frozenset((r.ia, r.ib)) for r in ev.itertuples()}
            record("Güvenlik", src, f"uçak çifti Jaccard {label}", len(pa), len(pb), jaccard(pa, pb))
            record("Güvenlik", src, f"zamanca eşleşen olay payı {label} (SQL→Py)", len(sql), len(ev), m_sql / len(sql) if len(sql) else None,
                   note=f"Py→SQL {m_py / len(ev):.3f}" if len(ev) else "")


# ------------------------------------------------------------------ noise
def noise():
    dist = geoq("SELECT id, name, ST_AsBinary(geom) g FROM r2.districts")
    tree = shapely.STRtree(dist.geometry.values)
    elev = airports().set_index("ident").elev_m
    for src in SOURCES:
        s = resample(src, 1)
        ev = py_events(src)
        q_h = quality_hours(src); bad = set(q_h[~q_h.quality_ok].h)
        s = s[~(s.k // 3600 * 3600).isin(bad)]
        by_seg = {k: g for k, g in s[s.seg.isin(set(ev.seg))].groupby("seg")}
        out = []
        for r in ev.itertuples():
            g = by_seg.get(r.seg)
            if g is None:
                continue
            lo, hi = (r.t - 60, r.t + 1500) if r.kind == "DEP" else (r.t - 1500, r.t + 60)
            g = g[(g.k >= lo) & (g.k <= hi)]
            for h in (1000.0, 2000.0):
                m = g.gz < elev[r.ident] + h
                if not m.any():
                    continue
                pts = shapely.points(g.x[m].to_numpy(), g.y[m].to_numpy())
                _, di = tree.query(pts, predicate="within")
                for j in np.unique(di):
                    out.append((h, int(dist.id.iloc[j]), r.seg, r.ident, r.kind))
        py = pd.DataFrame(out, columns=["h", "district", "seg", "ident", "kind"]).drop_duplicates()
        py = py.merge(ev[["seg", "ident", "kind", "icao24"]], on=["seg", "ident", "kind"])
        sql = q("""SELECT p.h_m h, p.district_id district, f.icao24, p.ident, p.kind FROM r2.noise_passes p
                   JOIN r2.flights f USING (flightid) WHERE p.source=%s""", (src,))
        for h in (1000.0, 2000.0):
            a = sql[sql.h == h]; b = py[py.h == h]
            ca = a.groupby("district").size(); cb = b.groupby("district").size()
            m = pd.concat([ca.rename("sql"), cb.rename("py")], axis=1).fillna(0)
            record("Gürültü", src, f"ilçe-geçiş toplamı < {h:.0f} m (δ %)", int(a.shape[0]), int(b.shape[0]), delta(len(a), len(b)))
            big = m[m.sql >= 20]
            record("Gürültü", src, f"ilçe başına ortanca δ % (SQL ≥ 20) < {h:.0f} m", None, None,
                   float(np.median(100 * (big.sql - big.py).abs() / big.sql)) if len(big) else None)
            ka = set(zip(a.district, a.icao24, a.ident, a.kind)); kb = set(zip(b.district, b.icao24, b.ident, b.kind))
            record("Gürültü", src, f"(ilçe, uçak, olay) Jaccard < {h:.0f} m", len(ka), len(kb), jaccard(ka, kb))
            ta = set(ca.sort_values(ascending=False).head(10).index); tb = set(cb.sort_values(ascending=False).head(10).index)
            record("Gürültü", src, f"en çok etkilenen 10 ilçe Jaccard < {h:.0f} m", None, None, jaccard(ta, tb))


# ------------------------------------------------------------------ clustering
def cluster():
    c = geoq("SELECT id, source, ident, kind, dbscan, kmeans, k, ST_AsBinary(geom) g FROM r2.clusters ORDER BY id")
    out, kd = [], {}
    c["py_dbscan"] = -1; c["py_kmeans"] = -1
    for key, g in c.groupby(["source", "ident", "kind"]):
        X = np.c_[g.geometry.x, g.geometry.y]
        sql_db = g.dbscan.fillna(-1).astype(int).to_numpy()          # PostGIS NULL (noise) -> -1
        py_db = DBSCAN(eps=2500, min_samples=5).fit_predict(X)
        k = int(g.k.iloc[0])
        km = KMeans(n_clusters=k, n_init=20, random_state=0).fit(X)
        c.loc[g.index, "py_dbscan"] = py_db; c.loc[g.index, "py_kmeans"] = km.labels_
        core = (sql_db >= 0) & (py_db >= 0)
        inertia = lambda lab: sum(((X[lab == l] - X[lab == l].mean(0)) ** 2).sum() for l in np.unique(lab))
        out.append(dict(source=key[0], ident=key[1], kind=key[2], points=len(g),
                        clusters_sql=len(set(sql_db) - {-1}), clusters_py=len(set(py_db) - {-1}),
                        noise_sql=int((sql_db == -1).sum()), noise_py=int((py_db == -1).sum()),
                        ari_dbscan=adjusted_rand_score(sql_db, py_db),
                        ari_dbscan_without_noise=adjusted_rand_score(sql_db[core], py_db[core]),
                        k=k, ari_kmeans=adjusted_rand_score(g.kmeans, km.labels_),
                        inertia_sql=inertia(g.kmeans.to_numpy()), inertia_py=inertia(km.labels_),
                        ari_dbscan_vs_kmeans=adjusted_rand_score(sql_db, g.kmeans)))
        kd[key] = np.sort(NearestNeighbors(n_neighbors=5).fit(X).kneighbors(X)[0][:, -1])
    out = pd.DataFrame(out); csv(out, "cluster_validation.csv")
    for r in out.itertuples():
        record("Kümeleme", r.source, f"DBSCAN ARI {r.ident} {r.kind}", r.clusters_sql, r.clusters_py, r.ari_dbscan)
        record("Kümeleme", r.source, f"k-ortalamalar ARI {r.ident} {r.kind} (k={r.k})", r.k, r.k, r.ari_kmeans)
    # k-distance plot (eps justification)
    fig, axs = plt.subplots(2, 4, figsize=(11, 4.6), sharey=True)
    for ax, (key, v) in zip(axs.ravel(), sorted(kd.items())):
        ax.plot(v / 1000, np.linspace(0, 100, len(v)), color=BLUE)
        ax.axvline(2.5, color=RED, ls="--", lw=0.8); ax.set_xscale("log")
        ax.set_title(f"{'2022' if key[0]=='weekly' else '2026'} {key[1]} {key[2]}", fontsize=8)
        ax.set_xlim(0.003, 50)
        ax.set_xticks([0.01, 0.1, 0.5, 2.5, 10]); ax.set_xticklabels(["0,01", "0,1", "0,5", "2,5", "10"], fontsize=6)
        ax.minorticks_off()
    for ax in axs[1]: ax.set_xlabel("5. komşuya uzaklık (km, log)", fontsize=7)
    for ax in axs[:, 0]: ax.set_ylabel("Noktaların payı (%)", fontsize=7)
    fig.suptitle("k-uzaklık eğrileri (k = minpoints = 5); kesikli çizgi eps = 2,5 km", fontsize=9)
    fig.tight_layout(); save(fig, "r2_cluster_kdistance.png")
    cluster_maps(c)


def cluster_maps(c):
    routes = geoq("""SELECT c.id, ST_AsBinary(trajectory(atTime(f.trip, CASE e.kind
          WHEN 'DEP' THEN span(e.t_in - interval '1 minute', e.t_in + interval '20 minutes')
          ELSE span(e.t_out - interval '20 minutes', e.t_out + interval '1 minute') END))) g
        FROM r2.clusters c JOIN r2.flights f USING (flightid)
        JOIN r2.events e USING (flightid, ident, kind)""").set_index("id")
    pal = plt.cm.tab10.colors
    for src in SOURCES:
        fig, axs = plt.subplots(4, 2, figsize=(9.6, 13.5))
        for row, (ident, kind) in enumerate((("LTFM", "DEP"), ("LTFM", "ARR"), ("LTFJ", "DEP"), ("LTFJ", "ARR"))):
            g = c[(c.source == src) & (c.ident == ident) & (c.kind == kind)]
            a = airports().set_index("ident").loc[ident]
            sql = g.dbscan.fillna(-1).astype(int)
            # relabel the Python clusters to the colour of the SQL cluster they overlap most with
            mapping = {l: sql[g.py_dbscan == l].mode().iloc[0] for l in set(g.py_dbscan) if l >= 0}
            for col, (lab, ttl) in enumerate(((sql, "ST_ClusterDBSCAN (PostGIS)"),
                                              (g.py_dbscan.map(lambda v: mapping.get(v, -1)), "DBSCAN (scikit-learn)"))):
                ax = axs[row, col]
                for l in sorted(set(lab)):
                    sel = g[lab == l]
                    color = "0.55" if l < 0 else pal[int(l) % 10]
                    r = routes.reindex(sel.id).dropna()
                    gpd.GeoSeries(r.geometry, crs=CRS).plot(ax=ax, color=color, lw=0.35, alpha=0.30)
                    sel.plot(ax=ax, color=color, markersize=10, zorder=6, marker="x" if l < 0 else "o")
                ax.add_patch(plt.Circle((a.x, a.y), 30000, fill=False, ls="--", lw=0.8, color="k"))
                ax.plot(a.x, a.y, "k^", ms=6, zorder=8)
                ax.set_xlim(a.x - 55000, a.x + 55000); ax.set_ylim(a.y - 45000, a.y + 45000)
                basemap(ax, attribution=row == 3 and col == 0)
                n_cl = len(set(lab) - {-1})
                ax.set_title(f"{ident} {'kalkış' if kind == 'DEP' else 'iniş'} — {ttl}: {n_cl} küme, {int((lab < 0).sum())} gürültü", fontsize=8)
        fig.suptitle(f"Havalimanı çevresi koridor kümeleri (30 km halkası), {SRC_TR[src]}", fontsize=10, y=0.995)
        fig.tight_layout(); save(fig, f"r2_clusters_{src}.png")
    # spatio-temporal variant: clusters per 6-hour block (SQL)
    s = q("""SELECT source, ident, kind, block_6h, count(*) points, count(DISTINCT dbscan_6h) clusters,
             count(*) FILTER (WHERE dbscan_6h IS NULL) noise FROM r2.clusters GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    csv(s, "cluster_spacetime.csv")
    pts = geoq("""SELECT source, block_6h, dbscan_6h, ident, kind, ST_AsBinary(geom) g FROM r2.clusters
                  WHERE ident='LTFM' AND kind='DEP'""")
    fig, axs = plt.subplots(2, 4, figsize=(12.5, 5.6))
    a = airports().set_index("ident").loc["LTFM"]
    for i, src in enumerate(SOURCES):
        for b in range(4):
            ax = axs[i, b]; g = pts[(pts.source == src) & (pts.block_6h == b)]
            for l in sorted(set(g.dbscan_6h.fillna(-1))):
                sel = g[g.dbscan_6h.fillna(-1) == l]
                sel.plot(ax=ax, color="0.55" if l < 0 else pal[int(l) % 10], markersize=9, marker="x" if l < 0 else "o", zorder=6)
            ax.add_patch(plt.Circle((a.x, a.y), 30000, fill=False, ls="--", lw=0.7, color="k"))
            ax.plot(a.x, a.y, "k^", ms=5)
            ax.set_xlim(a.x - 40000, a.x + 40000); ax.set_ylim(a.y - 38000, a.y + 38000)
            basemap(ax, attribution=i == 1 and b == 0)
            n_cl = g.dbscan_6h.nunique()
            ax.set_title(f"{'27.06.2022' if src == 'weekly' else 'Kasım 2026'}  {6*b:02d}–{6*b+6:02d}: {n_cl} küme / {len(g)} kalkış", fontsize=8)
    fig.suptitle("Zaman-uzamsal kümeler: LTFM kalkış koridorları, 6 saatlik dilimler (ST_ClusterDBSCAN, saat diliminde bölümlü)", fontsize=10)
    fig.tight_layout(); save(fig, "r2_clusters_spacetime.png")


# ------------------------------------------------------------------ anomaly
def anomaly():
    m = q("""SELECT m.ident, m.local_date, m.local_hour, (m.dep + m.arr)::float x FROM r2.hourly_movements m
             JOIN r2.coverage c ON c.source=m.source AND c.hour_utc=m.hour_utc
             WHERE m.source='live' AND c.coverage >= 0.8 AND c.quality_ok""")
    g = m.groupby(["ident", "local_hour"]).x
    m = m[g.transform("size") >= 4].copy()
    g = m.groupby(["ident", "local_hour"]).x
    med = g.transform("median"); q1 = g.transform(lambda s: s.quantile(0.25)); q3 = g.transform(lambda s: s.quantile(0.75))
    mad = (m.x - med).abs().groupby([m.ident, m.local_hour]).transform("median")
    m["flag_z"] = ((0.6745 * (m.x - med) / mad.replace(0, np.nan)).abs() > 3.5)
    m["flag_iqr"] = (m.x < q1 - 1.5 * (q3 - q1)) | (m.x > q3 + 1.5 * (q3 - q1))
    sql = q("SELECT ident, local_date, local_hour, flag_z, flag_iqr FROM r2.anomaly")
    for col, label in (("flag_z", "sağlam z"), ("flag_iqr", "IQR")):
        a = set(map(tuple, sql[sql[col]][["ident", "local_date", "local_hour"]].values))
        b = set(map(tuple, m[m[col]][["ident", "local_date", "local_hour"]].values))
        record("Anomali", "live", f"işaretlenen saatler Jaccard ({label})", len(a), len(b), jaccard(a, b))


def main():
    names = sys.argv[1:] or ["events", "airlines", "heat", "safety", "noise", "cluster", "anomaly"]
    for name in names:
        print("==", name, flush=True)
        globals()[name]()
    out = pd.DataFrame(rows)
    path = RES / "validation_summary.csv"
    if sys.argv[1:] and path.exists():                      # partial run: replace only the recomputed analyses
        old = pd.read_csv(path)
        old = old[~old.analysis.isin(out.analysis.unique())]
        out = pd.concat([old, out], ignore_index=True)
    out.to_csv(path, index=False)
    print("written", path, len(out))


if __name__ == "__main__":
    main()
