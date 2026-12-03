#!/usr/bin/env python3
"""Report 2 figures, part 2: heat maps, safety, noise, multi-day statistics, anomaly module.
Usage: r2_analysis.py [heat safety noise stats anomaly]
"""
from r2_common import *
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import matplotlib.dates as mdates

DAYS_TR = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
SEC = ["K", "KD", "D", "GD", "G", "GB", "B", "KB", "Kutu içi"]


def cells(df, size=3000):
    return gpd.GeoDataFrame(df, geometry=shapely.box(df.cx, df.cy, df.cx + size, df.cy + size), crs=CRS)


def heat():
    s = q("SELECT source, cx, cy, flights FROM r2.heat_spatial")
    days = q("SELECT source, sum(coverage) / 24.0 AS days FROM r2.coverage GROUP BY source").set_index("source").days
    # (1) spatial
    fig, axs = plt.subplots(1, 2, figsize=(10.8, 4.5))
    for ax, src in zip(axs, ("weekly", "live")):
        d = cells(s[s.source == src])
        d.plot(ax=ax, column="flights", cmap="inferno_r", norm=LogNorm(1, d.flights.max()), alpha=0.75, legend=True,
               legend_kwds={"label": "Hücreden geçen farklı uçuş (log)", "shrink": 0.75})
        frame(ax); basemap(ax); mark_airports(ax)
        ax.set_title(f"{SRC_TR[src]}\n{tr(len(d))} dolu hücre, en yoğun {tr(d.flights.max())} uçuş", fontsize=8)
    save(fig, "r2_heat_spatial.png")
    csv(s.groupby("source").flights.agg(["size", "max", "median"]).reset_index().assign(
        observed_days=lambda x: x.source.map(days)), "heat_spatial_summary.csv")
    # (2) temporal: local date x local hour; unobserved or < 80 % covered hours are hatched, never zero
    t = q("SELECT * FROM r2.heat_temporal ORDER BY source, local_date, local_hour")
    csv(t, "heat_temporal.csv")
    live = t[t.source == "live"]
    dates = sorted(live.local_date.unique())
    M = np.full((len(dates), 24), np.nan)
    partial = np.zeros_like(M, dtype=bool)
    for _, r in live.iterrows():
        i = dates.index(r.local_date)
        if r.coverage >= 0.8:
            M[i, r.local_hour] = r.flights
        else:
            partial[i, r.local_hour] = True
    wk = t[t.source == "weekly"].groupby("local_hour").flights.sum()
    prof = pd.DataFrame(M).mean(axis=0)
    nobs = (~np.isnan(M)).sum(axis=0)
    fig = plt.figure(figsize=(9.6, 7.0))
    gs = fig.add_gridspec(2, 2, height_ratios=[2.6, 1], width_ratios=[40, 1], hspace=0.28, wspace=0.04)
    ax = fig.add_subplot(gs[0, 0])
    ax.set_facecolor("white")
    ax.add_patch(plt.Rectangle((-0.5, -0.5), 24, len(dates), facecolor="none", hatch="////", edgecolor="0.8", lw=0))
    cmap = plt.cm.YlOrRd.copy(); cmap.set_bad(alpha=0)
    im = ax.imshow(np.ma.masked_invalid(M), aspect="auto", cmap=cmap)
    for i, j in zip(*np.where(partial)):
        ax.plot(j, i, marker=".", color="0.35", ms=3)
    for i, j in zip(*np.where(~np.isnan(M))):
        ax.text(j, i, f"{M[i, j]:.0f}", ha="center", va="center", fontsize=5,
                color="white" if M[i, j] > 0.65 * np.nanmax(M) else "black")
    ax.set_yticks(range(len(dates)))
    ax.set_yticklabels([f"{d:%d.%m} {DAYS_TR[d.weekday()]}" for d in dates], fontsize=7)
    ax.set_xticks(range(24)); ax.set_xticklabels(range(24), fontsize=7)
    ax.set_title("Zamansal yoğunluk: kutuda saat başına farklı uçuş (Kasım 2026, yerel saat)\n"
                 "taralı: gözlem yok  ·  nokta: kapsama < %80 (kullanılmadı)", fontsize=8)
    fig.colorbar(im, cax=fig.add_subplot(gs[0, 1]), label="Uçuş / saat")
    b = fig.add_subplot(gs[1, 0])
    b.bar(range(24), prof.values, color=BLUE, label="Kasım 2026: gözlenen günlerin ortalaması")
    b.plot(wk.index, wk.values, color=ORANGE, marker="o", ms=3, label="27 Haziran 2022 (tek gün)")
    for h in range(24):
        if nobs[h]:
            b.text(h, 2, f"n={nobs[h]}", ha="center", fontsize=5, color="white")
    b.set_xticks(range(24)); b.set_xlim(-0.5, 23.5); b.set_xlabel("Yerel saat (UTC+3)"); b.set_ylabel("Uçuş / saat")
    b.legend(fontsize=7, loc="upper left")
    save(fig, "r2_heat_temporal.png")
    # (3) spatio-temporal: small multiples of 3-hour means
    st = q("""SELECT source, local_hour / 3 AS block, cx, cy, sum(flight_hours)::float AS flight_hours
              FROM r2.heat_st GROUP BY 1, 2, 3, 4""")
    hrs = q("""SELECT source, extract(hour FROM hour_utc AT TIME ZONE 'Europe/Istanbul')::int / 3 AS block,
               count(*) AS hours FROM r2.coverage WHERE coverage >= 0.8 GROUP BY 1, 2""").set_index(["source", "block"]).hours
    for src in ("weekly", "live"):
        d = st[st.source == src].copy()
        d["mean"] = d.flight_hours / [hrs.loc[(src, b)] for b in d.block]
        vmax = d["mean"].max()
        norm = LogNorm(0.5 if src == "weekly" else 0.15, vmax)
        fig, axs = plt.subplots(2, 4, figsize=(12.5, 5.4))
        for blk, ax in enumerate(axs.ravel()):
            x = d[d.block == blk]
            if len(x):
                cells(x).plot(ax=ax, column="mean", cmap="inferno_r", norm=norm, alpha=0.8)
            frame(ax); basemap(ax, attribution=blk == 4); mark_airports(ax)
            n = hrs.get((src, blk), 0)
            ax.set_title(f"{3*blk:02d}:00–{3*blk+3:02d}:00" + (f"  ({n} gözlem saati)" if src == "live" else ""), fontsize=8)
            if not len(x):
                ax.text(0.5, 0.5, "gözlem yok", transform=ax.transAxes, ha="center", fontsize=9)
        fig.subplots_adjust(wspace=0.04, hspace=0.12)
        cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="inferno_r"), ax=axs, shrink=0.8,
                          label="Hücre başına ortalama uçuş / saat (log)")
        fig.suptitle(f"Zaman-uzamsal ısı haritası (3 km hücre × saat): {SRC_TR[src]}", fontsize=10)
        save(fig, f"r2_heat_spacetime_{src}.png")


def safety():
    s = q("""SELECT e.source, e.thr, t.label_tr, t.h_m, t.v_m, e.area, count(*) events, count(DISTINCT (fa, fb)) pairs,
             percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_s) median_s,
             percentile_cont(0.5) WITHIN GROUP (ORDER BY h_min_m) median_h_m, min(h_min_m) min_h_m
             FROM r2.safety_events e JOIN r2.safety_threshold t USING (thr) GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,6""")
    obs = q("SELECT source, sum(coverage) FILTER (WHERE quality_ok) AS hours FROM r2.coverage GROUP BY 1").set_index("source").hours
    s["events_per_observed_hour"] = s.events / s.source.map(obs)
    csv(s, "safety_sensitivity.csv")
    funnel = q("""SELECT f.source, count(*) AS flights_in_box, count(*) * (count(*) - 1) / 2 AS all_pairs,
        (SELECT count(*) FROM r2.safety_pairs p WHERE p.source = f.source) AS ever_within_5nm,
        (SELECT count(DISTINCT (fa, fb)) FROM r2.safety_events e WHERE e.source = f.source AND thr='H5_V245') AS h5_v245_pairs
        FROM r2.flights f WHERE in_box GROUP BY f.source ORDER BY 1""")
    csv(funnel, "safety_funnel.csv")
    # sensitivity chart
    order = ["H5_V300", "H5_V245", "H3_V300", "H3_V245"]
    lab = ["5 NM\n300 m", "5 NM\n245 m", "3 NM\n300 m", "3 NM\n245 m"]
    fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.2))
    for ax, src in zip(axs, ("weekly", "live")):
        x = np.arange(4)
        for k, (area, color, name) in enumerate((("terminal", BLUE, "Terminal (≤40 km, <3000 m)"),
                                                 ("airspace", ORANGE, "Diğer hava sahası"))):
            v = s[(s.source == src) & (s.area == area)].set_index("thr").events.reindex(order).fillna(0)
            ax.bar(x + (k - 0.5) * 0.4, v, 0.4, color=color, label=name)
            for xi, vi in zip(x, v):
                ax.text(xi + (k - 0.5) * 0.4, vi, tr(vi), ha="center", va="bottom", fontsize=6)
        ax.set_xticks(x); ax.set_xticklabels(lab, fontsize=7); ax.set_title(SRC_TR[src], fontsize=8)
        ax.set_ylabel("Aday yakınlaşma olayı (≥10 s)"); ax.legend(fontsize=6)
    fig.tight_layout(); save(fig, "r2_safety_sensitivity.png")
    # map
    fig, axs = plt.subplots(1, 2, figsize=(10.8, 4.5))
    for ax, src in zip(axs, ("weekly", "live")):
        e = geoq("""SELECT area, h_min_m, ST_AsBinary(ST_Centroid(link)) g FROM r2.safety_events
                    WHERE source=%s AND thr='H5_V245' AND area <> 'suspect'""", (src,))
        for area, color, ms in (("terminal", BLUE, 5), ("airspace", ORANGE, 9)):
            x = e[e["area"] == area]
            x.plot(ax=ax, color=color, markersize=ms if src == "weekly" else ms / 3, alpha=0.65, zorder=5)
        for _, a in airports().iterrows():
            ax.add_patch(plt.Circle((a.x, a.y), 40000, fill=False, ls="--", lw=0.7, color="0.4"))
        frame(ax); basemap(ax); mark_airports(ax)
        ax.set_title(f"{SRC_TR[src]}\n{tr((e['area']=='terminal').sum())} terminal, {tr((e['area']=='airspace').sum())} diğer", fontsize=8)
    fig.legend(handles=[Line2D([], [], marker="o", ls="none", color=BLUE, label="Terminal"),
                        Line2D([], [], marker="o", ls="none", color=ORANGE, label="Diğer hava sahası"),
                        Line2D([], [], ls="--", color="0.4", label="Havalimanından 40 km")],
               loc="lower center", ncol=3, fontsize=7, frameon=False)
    save(fig, "r2_safety_map.png")
    safety_example()
    top = q("""SELECT id, source, area, ida, idb, t_min AT TIME ZONE 'Europe/Istanbul' AS t_min_local, duration_s,
               h_min_m, dz_m, geoalt_a, geoalt_b FROM r2.safety_events
               WHERE thr='H3_V245' AND area='airspace' ORDER BY source, h_min_m LIMIT 30""")
    csv(top, "safety_closest_airspace.csv")


def safety_example(event_id=None):
    """One event as MobilityDB sees it: tDwithin periods over horizontal distance and vertical separation."""
    if event_id is None:
        r = q("""SELECT id FROM r2.safety_events WHERE source='weekly' AND thr='H5_V245'
                 AND duration_s BETWEEN 45 AND 400 ORDER BY (area = 'airspace') DESC, h_min_m LIMIT 1""")
        event_id = int(r.id[0])
    e = q("SELECT * FROM r2.safety_events WHERE id=%s", (event_id,)).iloc[0]
    fa, fb = int(e.fa), int(e.fb)
    t0, t1 = e.t_start - pd.Timedelta("5min"), e.t_end + pd.Timedelta("5min")
    d = q("""WITH ab AS (SELECT atTime(a.trip, span(%(t0)s, %(t1)s)) a, atTime(b.trip, span(%(t0)s, %(t1)s)) b,
                  a.baroalt za, b.baroalt zb FROM r2.flights a, r2.flights b
                  WHERE a.flightid=%(fa)s AND b.flightid=%(fb)s),
             g AS (SELECT generate_series(%(t0)s::timestamptz, %(t1)s::timestamptz, interval '2 seconds') t)
             SELECT t, ST_Distance(valueAtTimestamp(a, t), valueAtTimestamp(b, t)) h,
                    valueAtTimestamp(za, t) za, valueAtTimestamp(zb, t) zb FROM ab, g ORDER BY t""",
          dict(t0=t0, t1=t1, fa=fa, fb=fb)).dropna()
    per = q("""SELECT lower(p) a, upper(p) b FROM (SELECT unnest(spans(whenTrue(tDwithin(x.trip, y.trip, 9260)))) p
               FROM r2.flights x, r2.flights y WHERE x.flightid=%s AND y.flightid=%s) s""", (fa, fb))
    tracks = geoq("""SELECT flightid, anon_id, ST_AsBinary(trajectory(atTime(trip, span(%s, %s)))) g
                     FROM r2.flights WHERE flightid IN (%s, %s) ORDER BY flightid""", (t0, t1, fa, fb))
    pts = geoq("SELECT ST_AsBinary(pa) g FROM r2.safety_events WHERE id=%s UNION ALL SELECT ST_AsBinary(pb) FROM r2.safety_events WHERE id=%s", (event_id, event_id))
    fig = plt.figure(figsize=(10.5, 4.4))
    gs = fig.add_gridspec(3, 2, width_ratios=[1, 1.35], hspace=0.12, wspace=0.18)
    m = fig.add_subplot(gs[:, 0])
    for (_, r), color in zip(tracks.iterrows(), (RED, BLUE)):
        gpd.GeoSeries([r.geometry], crs=CRS).plot(ax=m, color=color, lw=1.6)
        c = r.geometry.coords
        m.annotate("", xy=c[-1], xytext=c[-3], arrowprops=dict(arrowstyle="-|>", color=color))
        m.plot([], [], color=color, label=r.anon_id)
    pts.plot(ax=m, color="k", markersize=22, zorder=6)
    minx, miny, maxx, maxy = tracks.total_bounds
    half = max(maxx - minx, maxy - miny) / 2 + 6000
    m.set_xlim((minx + maxx) / 2 - half, (minx + maxx) / 2 + half); m.set_ylim((miny + maxy) / 2 - half, (miny + maxy) / 2 + half)
    basemap(m); scalebar(m, 10); m.legend(fontsize=7, loc="best")
    m.set_title("Yörüngeler (siyah: en yakın yatay an)", fontsize=8)
    tt = pd.to_datetime(d.t, utc=True).dt.tz_convert(TZ)
    axes = [fig.add_subplot(gs[i, 1]) for i in range(3)]
    axes[0].plot(tt, d.h / 1852, color="k"); axes[0].axhline(5, color=RED, ls="--", lw=0.8); axes[0].set_ylabel("Yatay (NM)")
    dz = (d.za - d.zb).abs()
    axes[1].plot(tt, dz, color="k"); axes[1].axhline(245, color=RED, ls="--", lw=0.8); axes[1].axhline(300, color=RED, ls=":", lw=0.8)
    axes[1].set_ylabel("Düşey (m)")
    axes[2].plot(tt, d.za, color=RED); axes[2].plot(tt, d.zb, color=BLUE); axes[2].set_ylabel("Baro irtifa (m)")
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=TZ)); axes[2].set_xlabel("Yerel saat")
    for ax in axes:
        for _, p in per.iterrows():
            ax.axvspan(max(p.a, t0), min(p.b, t1), color="#f9e79f", alpha=0.45, lw=0) if min(p.b, t1) > max(p.a, t0) else None
        ax.axvspan(e.t_start, e.t_end, color=RED, alpha=0.18, lw=0)
        ax.set_xlim(t0, t1); ax.tick_params(labelsize=7)
    for ax in axes[:2]:
        ax.set_xticklabels([])
    axes[0].set_title("Sarı: tDwithin(5 NM) doğru  ·  kırmızı: yatay VE düşey eşik birlikte sağlanıyor", fontsize=8)
    save(fig, "r2_safety_example.png")
    csv(pd.DataFrame([dict(id=event_id, ida=e.ida, idb=e.idb, h_min_m=e.h_min_m, dz_m=e.dz_m, duration_s=e.duration_s,
                           t_min_local=pd.Timestamp(e.t_min).tz_convert(TZ))]), "safety_example.csv")


def noise():
    n = q("""SELECT source, h_m, district_id, name, province, flights, dep, arr, day, evening, night, minutes,
             median_agl_m, flights_per_hour, day_per_hour, evening_per_hour, night_per_hour FROM r2.noise_district
             ORDER BY source, h_m, flights DESC""")
    csv(n.drop(columns="district_id"), "noise_districts.csv")
    base = geoq("SELECT id AS district_id, name, province, ST_AsBinary(geom) g FROM r2.districts")
    # label offsets (points) so that neighbouring district labels do not collide
    off = {"Arnavutköy": (-55, 20), "Başakşehir": (48, 18), "Avcılar": (30, -52), "Beylikdüzü": (-58, -26),
           "Esenyurt": (-70, 2), "Küçükçekmece": (62, -12), "Bakırköy": (55, -38), "Büyükçekmece": (-62, 14),
           "Pendik": (34, 58), "Tuzla": (38, -30), "Gebze": (40, 24), "Silivri": (-30, 20)}
    for src in ("weekly", "live"):
        fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
        vmax = n[(n.source == src)].flights_per_hour.max()
        norm = LogNorm(vmax / 1000, vmax)
        for ax, h in zip(axs, (1000, 2000)):
            d = base.merge(n[(n.source == src) & (n.h_m == h)], on=["district_id", "name", "province"], how="left")
            base.boundary.plot(ax=ax, color="0.6", lw=0.3)
            d.dropna(subset=["flights"]).plot(ax=ax, column="flights_per_hour", cmap="YlOrRd", norm=norm, alpha=0.8,
                                              edgecolor="0.3", linewidth=0.4)
            ax.set_xlim(590000, 735000); ax.set_ylim(4512000, 4600000)
            top = d.dropna(subset=["flights"]).nlargest(8, "flights")
            for _, r in top.iterrows():
                c = r.geometry.representative_point()
                if not (590000 < c.x < 735000 and 4512000 < c.y < 4600000):
                    continue
                ax.annotate(f"{r['name']} {tr(r.flights)}", (c.x, c.y), xytext=off.get(r["name"], (0, 14)),
                            textcoords="offset points", ha="center", va="center", fontsize=6, zorder=9,
                            bbox=dict(fc="white", ec="0.5", lw=0.4, alpha=0.9, pad=1),
                            arrowprops=dict(arrowstyle="-", lw=0.6, color="0.25"))
            basemap(ax)
            for _, a in airports().iterrows():
                ax.plot(a.x, a.y, "k^", ms=5, zorder=8)
            ax.set_title(f"Havalimanı kotunun {tr(h)} m üstünden alçakta geçiş", fontsize=8)
        fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="YlOrRd"), ax=axs, shrink=0.75,
                     label="Gözlem saati başına uçuş (log)")
        fig.suptitle(f"İlçe bazlı alçak irtifa geçişleri (etiket: toplam uçuş), {SRC_TR[src]}", fontsize=10)
        save(fig, f"r2_noise_map_{src}.png")
    # day / evening / night bars, top districts
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
    for ax, src in zip(axs, ("weekly", "live")):
        d = n[(n.source == src) & (n.h_m == 1000)].nlargest(10, "flights_per_hour").iloc[::-1]
        y = np.arange(len(d))
        for k, (col, color, lab) in enumerate((("day_per_hour", "#f5b041", "Gündüz 07–19"),
                                               ("evening_per_hour", "#ca6f1e", "Akşam 19–23"),
                                               ("night_per_hour", "#283747", "Gece 23–07"))):
            ax.barh(y + (1 - k) * 0.27, d[col].fillna(0), 0.27, color=color, label=lab)
        ax.set_yticks(y); ax.set_yticklabels([f"{a} ({b})" if b != "İstanbul" else a for a, b in zip(d["name"], d.province)], fontsize=7)
        ax.set_xlabel("Gözlem saati başına uçuş (< 1.000 m)"); ax.set_title(SRC_TR[src], fontsize=8)
        ax.legend(fontsize=7, loc="lower right"); ax.xaxis.set_major_formatter(comma)
    fig.tight_layout(); save(fig, "r2_noise_periods.png")


def stats():
    # peak hours per airport: mean movements per fully observed hour
    h = q("""SELECT m.source, m.ident, m.local_date, m.local_hour, m.dep, m.arr FROM r2.hourly_movements m
             JOIN r2.coverage c ON c.source = m.source AND c.hour_utc = m.hour_utc
             WHERE c.coverage >= 0.8 AND c.quality_ok""")
    g = h.groupby(["source", "ident", "local_hour"]).agg(dep=("dep", "mean"), arr=("arr", "mean"), n=("dep", "size")).reset_index()
    csv(g, "peak_hours.csv")
    fig, axs = plt.subplots(2, 2, figsize=(11, 5.4), sharex=True)
    for i, ident in enumerate(("LTFM", "LTFJ")):
        for j, src in enumerate(("weekly", "live")):
            ax = axs[i, j]; d = g[(g.source == src) & (g.ident == ident)]
            ax.bar(d.local_hour - 0.2, d.dep, 0.4, color="#1f77b4", label="Kalkış")
            ax.bar(d.local_hour + 0.2, d.arr, 0.4, color="#ff7f0e", label="İniş")
            missing = set(range(24)) - set(d.local_hour)
            for m in missing:
                ax.axvspan(m - 0.5, m + 0.5, facecolor="none", hatch="////", edgecolor="0.8", lw=0)
            if src == "live":
                for _, r in d.iterrows():
                    ax.text(r.local_hour, max(r.dep, r.arr) + 0.5, int(r.n), ha="center", fontsize=5, color="0.35")
            ax.set_title(f"{AP_TR[ident]} — {SRC_TR[src]}", fontsize=8); ax.set_xticks(range(0, 24, 2)); ax.set_xlim(-0.6, 23.6)
            if j == 0: ax.set_ylabel("Hareket / saat")
    axs[0, 0].legend(fontsize=7)
    for ax in axs[1]: ax.set_xlabel("Yerel saat (UTC+3)")
    fig.text(0.5, -0.01, "Taralı: tam gözlenen saat yok. Sayılar (canlı): ortalamaya giren gün sayısı.", ha="center", fontsize=7)
    fig.tight_layout(); save(fig, "r2_peak_hours.png")
    peak = g.assign(tot=g.dep + g.arr).sort_values("tot", ascending=False).groupby(["source", "ident"]).head(3)
    csv(peak, "peak_hours_top3.csv")
    tot = q("SELECT source, ident, kind, count(*) AS events FROM r2.events GROUP BY 1,2,3 ORDER BY 1,2,3")
    csv(tot, "events_totals.csv")
    sec = q("SELECT source, ident, kind, sector, count(*) AS n FROM r2.events GROUP BY 1,2,3,4")
    sec["share"] = 100 * sec.n / sec.groupby(["source", "ident", "kind"]).n.transform("sum")
    csv(sec, "sectors.csv")
    fig, axs = plt.subplots(2, 2, figsize=(10, 5), sharex=True)
    for i, ident in enumerate(("LTFM", "LTFJ")):
        for j, (kind, ttl) in enumerate((("DEP", "Kalkış: çıkış sektörü"), ("ARR", "İniş: giriş sektörü"))):
            ax = axs[i, j]; x = np.arange(len(SEC))
            for k, (src, color) in enumerate((("weekly", ORANGE), ("live", BLUE))):
                v = sec[(sec.source == src) & (sec.ident == ident) & (sec.kind == kind)].set_index("sector").share.reindex(SEC).fillna(0)
                ax.bar(x + (k - 0.5) * 0.4, v, 0.4, color=color, label="27.06.2022" if src == "weekly" else "Kasım 2026")
            ax.set_xticks(x); ax.set_xticklabels(SEC, fontsize=7); ax.set_title(f"{ident} — {ttl}", fontsize=8)
            if j == 0: ax.set_ylabel("Pay (%)")
    axs[0, 0].legend(fontsize=7); fig.tight_layout(); save(fig, "r2_sectors.png")
    al = q("""WITH v AS (SELECT DISTINCT source, icao24, callsign, airline, (t0 AT TIME ZONE 'Europe/Istanbul')::date d
                         FROM r2.flights WHERE in_box AND airline IS NOT NULL)
              SELECT v.source, v.airline, r.name, count(*) AS aircraft_callsign_days, count(DISTINCT icao24) AS aircraft
              FROM v JOIN public.ref_airlines r ON r.icao = v.airline GROUP BY 1,2,3""")
    al["share"] = 100 * al.aircraft_callsign_days / al.groupby("source").aircraft_callsign_days.transform("sum")
    al = al.sort_values(["source", "share"], ascending=[True, False])
    csv(al, "airlines.csv")
    top = al.groupby("airline").share.sum().sort_values(ascending=False).head(10).index
    names = al.drop_duplicates("airline").set_index("airline").name
    fig, ax = plt.subplots(figsize=(7.4, 3.6)); y = np.arange(len(top))[::-1]
    for k, (src, color) in enumerate((("weekly", ORANGE), ("live", BLUE))):
        v = al[al.source == src].set_index("airline").share.reindex(top).fillna(0)
        ax.barh(y + (0.5 - k) * 0.4, v, 0.4, color=color, label="27.06.2022" if src == "weekly" else "Kasım 2026")
    ax.set_yticks(y); ax.set_yticklabels([f"{a} – {names[a][:24]}" for a in top], fontsize=7)
    ax.set_xlabel("Eşlenen uçuşlar içindeki pay (%)"); ax.legend(fontsize=7); fig.tight_layout(); save(fig, "r2_airlines.png")
    cov = q("""SELECT source, (hour_utc AT TIME ZONE 'Europe/Istanbul')::date AS local_date, sum(polls) polls,
               sum(coverage) observed_hours, count(*) FILTER (WHERE NOT quality_ok) bad_hours,
               avg(med_abs_err_m) mean_hourly_median_err_m, avg(inconsistent_share) inconsistent_share
               FROM r2.coverage GROUP BY 1,2 ORDER BY 1,2""")
    csv(cov, "daily_quality.csv")
    d = cov[cov.source == "live"]
    fig, axs = plt.subplots(2, 1, figsize=(9, 4.4), sharex=True)
    x = np.arange(len(d))
    axs[0].bar(x, d.observed_hours, color=BLUE); axs[0].set_ylabel("Gözlem (saat)")
    axs[0].set_title("Canlı toplayıcı: günlük kapsama ve veri kalitesi", fontsize=9)
    axs[1].bar(x, 100 * d.inconsistent_share, color=[RED if v > 0.1 else GREY for v in d.inconsistent_share])
    axs[1].axhline(10, color=RED, ls="--", lw=0.8); axs[1].set_ylabel("Tutarsız aralık (%)\n(saatlik ortalama)")
    axs[1].set_xticks(x); axs[1].set_xticklabels([f"{v:%d.%m}" for v in d.local_date], rotation=0, fontsize=7)
    fig.tight_layout(); save(fig, "r2_live_quality.png")


def anomaly():
    a = q("SELECT * FROM r2.anomaly ORDER BY ident, local_date, local_hour"); csv(a, "anomaly_sql.csv")
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.4))
    for ax, ident in zip(axs, ("LTFM", "LTFJ")):
        d = a[a.ident == ident]
        ref = d.groupby("local_hour")[["med", "q1", "q3"]].first()
        iqr = ref.q3 - ref.q1
        lo, hi = np.maximum(ref.q1 - 1.5 * iqr, 0), ref.q3 + 1.5 * iqr
        x = {h: i for i, h in enumerate(ref.index)}          # only hours with >= 4 observed days, no interpolation
        for i, h in enumerate(ref.index):
            ax.add_patch(plt.Rectangle((i - 0.3, lo[h]), 0.6, hi[h] - lo[h], color="0.88", lw=0,
                                       label="Tukey sınırları" if i == 0 else None))
            ax.plot([i - 0.3, i + 0.3], [ref.med[h]] * 2, color="k", lw=1.2, label="Ortanca (aynı saat)" if i == 0 else None)
        d = d.assign(xx=d.local_hour.map(x))
        ax.set_xticks(range(len(ref))); ax.set_xticklabels([f"{h:02d}" for h in ref.index]); ax.set_xlim(-0.6, len(ref) - 0.4)
        ax.scatter(d.xx, d.movements, s=10, color=GREY, label="Gözlem", zorder=4)
        for col, marker, color, lab in (("flag_iqr", "o", ORANGE, "IQR işareti"), ("flag_z", "x", RED, "Sağlam z işareti")):
            f = d[d[col]]
            ax.scatter(f.xx, f.movements, s=60 if marker == "o" else 40, marker=marker, zorder=5,
                       facecolors="none" if marker == "o" else color, edgecolors=color if marker == "o" else None, label=lab)
            if col == "flag_z" or ident == "LTFM":
                for _, r in f.iterrows():
                    ax.annotate(f"{r.local_date:%d.%m}", (r.xx, r.movements), xytext=(4, 2), textcoords="offset points", fontsize=6)
        ax.set_title(AP_TR[ident], fontsize=8); ax.set_xlabel("Yerel saat (en az 4 gün gözlenen saatler)"); ax.set_ylabel("Hareket / saat"); ax.autoscale_view(scalex=False)
    axs[0].legend(fontsize=6); fig.tight_layout(); save(fig, "r2_anomaly.png")


if __name__ == "__main__":
    import sys
    for name in (sys.argv[1:] or ["heat", "safety", "noise", "stats", "anomaly"]):
        globals()[name]()
