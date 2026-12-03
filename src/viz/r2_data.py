#!/usr/bin/env python3
"""Report 2 figures, part 1: study area and projections, cleaning, data gaps, Fig. 6 redraw, Q2 metrics."""
from r2_common import *
from matplotlib.colors import LogNorm, TwoSlopeNorm
from matplotlib.lines import Line2D
from pyproj import CRS as PCRS, Proj, Transformer


def study_area():
    old = shapely.box(27.0, 39.8, 31.0, 42.4)  # Report 1 load window: box + 0.5 deg
    old = gpd.GeoSeries([shapely.segmentize(old, 0.01)], crs=4326).to_crs(CRS)
    fig, ax = plt.subplots(figsize=(7.4, 6.2))
    gpd.GeoSeries([buffered()], crs=CRS).boundary.plot(ax=ax, color=ORANGE, lw=1.6)
    gpd.GeoSeries([box()], crs=CRS).boundary.plot(ax=ax, color=BLUE, lw=2)
    old.boundary.plot(ax=ax, color=GREY, lw=1.2, ls="--")
    frame(ax, old.iloc[0], 8000)
    mark_airports(ax)
    basemap(ax); scalebar(ax, 50)
    w = box().bounds
    ax.legend(handles=[
        Line2D([], [], color=BLUE, lw=2, label=f"Analiz kutusu (≈{(w[2]-w[0])/1000:.0f} × {(w[3]-w[1])/1000:.0f} km)"),
        Line2D([], [], color=ORANGE, lw=1.6, label="Yeni tampon: 10 km (EPSG:32635)"),
        Line2D([], [], color=GREY, lw=1.2, ls="--", label="1. rapordaki yükleme penceresi: 0,5°")],
        loc="upper left", fontsize=7, framealpha=0.95)
    save(fig, "r2_study_area.png")
    a = q("""SELECT ST_Area(box)/1e6 box_km2, ST_Area(buffered)/1e6 buffered_km2,
             ST_AsText(ST_SnapToGrid(ST_Envelope(box), 1)) env FROM r2.study_area""")
    csv(a, "study_area.csv")


def crs_scale():
    pts = {"Kutunun batı kenarı (27,5°D)": (27.5, 41.0), "LTFM": (28.742, 41.262), "Kutu merkezi": (29.0, 41.1),
           "LTFJ": (29.309, 40.898), "Kutunun doğu kenarı (30,5°D)": (30.5, 41.0)}
    rows = []
    lon, lat = np.meshgrid(np.linspace(27.5, 30.5, 181), np.linspace(40.3, 41.9, 97))
    fields = {}
    for code in (32635, 5254):
        c, p = PCRS.from_epsg(code), Proj(PCRS.from_epsg(code))
        for name, (lo, la) in pts.items():
            k = p.get_factors(lo, la).meridional_scale
            rows.append(dict(epsg=code, crs=c.name, point=name, lon=lo, lat=la, scale=k, error_pct=(k - 1) * 100))
        err = (p.get_factors(lon, lat).meridional_scale - 1) * 100
        fields[code] = err
        au = c.area_of_use
        rows.append(dict(epsg=code, crs=c.name, point="kutu üzerinde en büyük |hata|", error_pct=np.abs(err).max()))
        rows.append(dict(epsg=code, crs=c.name, point="kutu üzerinde ortalama |hata|", error_pct=np.abs(err).mean()))
        rows.append(dict(epsg=code, crs=c.name,
                         point=f"kullanım alanı {au.west}–{au.east}°D, {au.south}–{au.north}°K"))
    csv(pd.DataFrame(rows), "crs_scale.csv")
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.2), sharey=True)
    norm = TwoSlopeNorm(vmin=-0.07, vcenter=0, vmax=0.07)
    for ax, code, ttl in zip(axs, (32635, 5254), ("EPSG:32635 (UTM 35N)", "EPSG:5254 (TUREF / TM30)")):
        m = ax.pcolormesh(lon, lat, fields[code], cmap="RdBu_r", norm=norm, shading="auto")
        cs = ax.contour(lon, lat, fields[code], levels=[-0.02, 0.02, 0.04, 0.06], colors="k", linewidths=0.6)
        ax.clabel(cs, fmt=lambda v: ("−" if v < 0 else "+") + f"%{abs(v):.2f}".replace(".", ","), fontsize=6)
        au = PCRS.from_epsg(code).area_of_use
        if au.east < 30.5: ax.axvline(au.east, color="k", ls="--", lw=1)
        if au.west > 27.5: ax.axvline(au.west, color="k", ls="--", lw=1)
        if au.north < 41.9: ax.axhline(au.north, color="k", ls="--", lw=1)
        for (lo, la), n in (((28.742, 41.262), "LTFM"), ((29.309, 40.898), "LTFJ")):
            ax.plot(lo, la, "k^", ms=5); ax.annotate(n, (lo, la), xytext=(3, 3), textcoords="offset points", fontsize=7)
        ax.set_title(f"{ttl}: en büyük |hata| %{np.abs(fields[code]).max():.3f}".replace(".", ","), fontsize=8)
        ax.set_xlabel("Boylam (°D)"); ax.xaxis.set_major_formatter(comma); ax.yaxis.set_major_formatter(comma)
    axs[0].set_ylabel("Enlem (°K)")
    fig.text(0.42, -0.04, "Kesikli çizgi: koordinat sisteminin tanımlı kullanım alanı sınırı", ha="center", fontsize=7)
    cb = fig.colorbar(m, ax=axs, shrink=0.9, label="Ölçek hatası (%)"); cb.ax.yaxis.set_major_formatter(comma)
    save(fig, "r2_crs_scale.png")


def cleaning():
    st = q("SELECT * FROM r2.clean_stats ORDER BY source, step"); csv(st, "clean_stats.csv")
    age = q("""SELECT source, count(*) n, avg((pos_age_s <= 1)::int) le1, avg((pos_age_s <= 5)::int) le5,
        avg((pos_age_s <= 15)::int) le15, avg((pos_age_s <= 60)::int) le60,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY pos_age_s) p50,
        percentile_cont(0.9) WITHIN GROUP (ORDER BY pos_age_s) p90,
        percentile_cont(0.99) WITHIN GROUP (ORDER BY pos_age_s) p99 FROM r2.points GROUP BY source""")
    csv(age, "position_age.csv")
    # removed points on the map (weekly day)
    rm = geoq("""SELECT reason, ST_AsBinary(geom) g FROM r2.removed p, r2.study_area a
                 WHERE source = 'weekly' AND reason BETWEEN 3 AND 7 AND ST_Intersects(p.geom, a.box)""")
    uniq = q("""SELECT source, reason, count(*) rows, count(DISTINCT (icao24, lat, lon)) distinct_positions
                FROM r2.points WHERE reason IN (3, 6) GROUP BY 1, 2 ORDER BY 1, 2""")
    csv(uniq, "removed_distinct_positions.csv")
    u = uniq[uniq.source == "weekly"].set_index("reason").distinct_positions
    n = st[st.source == "weekly"].set_index("step").rows_removed
    fig, axs = plt.subplots(1, 2, figsize=(10.2, 4.6))
    for ax, reason, color, ttl in ((axs[0], 3, RED, "Kural 3: eski konum (> 60 s)"),
                                   (axs[1], 6, "#6c3483", "Kural 6: yinelenen konum bildirimi")):
        d = rm[rm.reason == reason]
        d.plot(ax=ax, markersize=0.5, color=color, alpha=0.35)
        frame(ax); basemap(ax); mark_airports(ax)
        ax.set_title(f"{ttl}\n{tr(n[reason])} satır silindi; bunlar {tr(u[reason])} farklı konuma ait", fontsize=8)
    rare = rm[rm.reason.isin([4, 5, 7])]
    if len(rare):
        rare.plot(ax=axs[0], markersize=18, color="k", marker="x", zorder=7)
        axs[0].legend(handles=[Line2D([], [], color="k", marker="x", ls="none", label="Kural 4–5: hız / irtifa aykırı")],
                      fontsize=7, loc="lower left")
    for ax in axs:
        ax.set_xlabel(""); ax.set_ylabel("")
    save(fig, "r2_clean_removed_map.png")


def gaps():
    summ = q("""SELECT source, count(*) gaps, count(*) FILTER (WHERE same_callsign) same_callsign,
      count(*) FILTER (WHERE gap_min > 30) gt30, count(*) FILTER (WHERE same_callsign AND crosses_box) same_cs_box,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY gap_min) median_min,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY gap_min) FILTER (WHERE same_callsign) median_min_same,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY straight_km) FILTER (WHERE same_callsign) median_km_same
      FROM r2.gaps GROUP BY source ORDER BY source""")
    csv(summ, "gap_summary.csv")
    g = geoq("SELECT gap_min, same_callsign, straight_km, ST_AsBinary(geom) g FROM r2.gaps WHERE source='weekly'")
    s = summ.set_index("source").loc["weekly"]
    fig, axs = plt.subplots(1, 2, figsize=(10.6, 4.9))
    norm = LogNorm(vmin=10, vmax=1440)
    for ax, d, lw, alpha, ttl in (
            (axs[0], g, 0.25, 0.35, f"10 dk'yı aşan tüm boşluklar ({tr(s.gaps)})"),
            (axs[1], g[g.same_callsign], 1.3, 0.9,
             f"Aynı çağrı işaretiyle geri dönenler ({tr(s.same_callsign)})\nyalnızca boşluk kuralının böldüğü")):
        d.sort_values("gap_min", ascending=False).plot(ax=ax, column="gap_min", cmap="viridis", norm=norm,
                                                       linewidth=lw, alpha=alpha, linestyle="--" if lw > 1 else "-")
        gpd.GeoSeries([box()], crs=CRS).boundary.plot(ax=ax, color="k", lw=0.8)
        frame(ax, buffered(), 3000); basemap(ax); mark_airports(ax); ax.set_title(ttl, fontsize=8)
    sm = plt.cm.ScalarMappable(norm=norm, cmap="viridis")
    cb = fig.colorbar(sm, ax=axs, shrink=0.75, label="Boşluk süresi (dk, log ölçek)", ticks=[10, 30, 60, 180, 600, 1440])
    cb.ax.set_yticklabels(["10", "30", "60", "180", "600", "1440"])
    save(fig, "r2_gaps_map.png")
    # examples: what the trajectory would look like without the split
    ex = q("""SELECT id, source, anon_aircraft, icao24, callsign_after cs, t0, t1, gap_min, straight_km FROM r2.gaps
              WHERE source='weekly' AND same_callsign AND crosses_box AND straight_km BETWEEN 25 AND 200
              AND gap_min < 240 ORDER BY straight_km DESC""")
    keep = []
    for _, r in ex.drop_duplicates("icao24").iterrows():
        side = q("""SELECT COALESCE(sum(length_m) FILTER (WHERE t1 <= %(t0)s), 0) / 1000 AS before,
                  COALESCE(sum(length_m) FILTER (WHERE t0 >= %(t1)s), 0) / 1000 AS after
                  FROM r2.flights WHERE source='weekly' AND icao24=%(i)s AND callsign=%(c)s
                  AND t1 >= %(t0)s - interval '40 min' AND t0 <= %(t1)s + interval '40 min'""",
                 dict(t0=r.t0, t1=r.t1, i=r.icao24, c=r.cs)).iloc[0]
        if side.before >= 40 and side.after >= 40:
            keep.append(r)
        if len(keep) == 3:
            break
    ex = pd.DataFrame(keep)
    fig, axs = plt.subplots(1, len(ex), figsize=(3.7 * len(ex), 3.9))
    for ax, (_, r) in zip(np.atleast_1d(axs), ex.iterrows()):
        parts = geoq("""SELECT CASE WHEN t1 <= %(t0)s THEN 'önce' ELSE 'sonra' END part,
              ST_AsBinary(trajectory(trip)) g FROM r2.flights
              WHERE source='weekly' AND icao24=%(i)s AND callsign=%(c)s
                AND t1 >= %(t0)s - interval '40 min' AND t0 <= %(t1)s + interval '40 min'""",
                     dict(t0=r.t0, t1=r.t1, i=r.icao24, c=r.cs))
        line = geoq("SELECT ST_AsBinary(geom) g FROM r2.gaps WHERE id=%s", (int(r.id),))
        parts[parts.part == "önce"].plot(ax=ax, color=BLUE, lw=1.8)
        parts[parts.part == "sonra"].plot(ax=ax, color=ORANGE, lw=1.8)
        line.plot(ax=ax, color=RED, lw=1.4, ls=":")
        allg = pd.concat([parts.geometry, line.geometry])
        minx, miny, maxx, maxy = allg.total_bounds
        half = max(maxx - minx, maxy - miny) / 2 + 8000
        ax.set_xlim((minx + maxx) / 2 - half, (minx + maxx) / 2 + half)
        ax.set_ylim((miny + maxy) / 2 - half, (miny + maxy) / 2 + half)
        basemap(ax, attribution=ax is np.atleast_1d(axs)[0]); mark_airports(ax)
        ax.set_title(f"{r.anon_aircraft}: boşluk {r.gap_min:.0f} dk, uçlar arası {r.straight_km:.0f} km", fontsize=8)
    fig.legend(handles=[Line2D([], [], color=BLUE, lw=1.8, label="Boşluktan önceki yörünge"),
                        Line2D([], [], color=ORANGE, lw=1.8, label="Boşluktan sonraki yörünge"),
                        Line2D([], [], color=RED, lw=1.4, ls=":", label="Bölünmeseydi enterpole edilecek doğru parçası")],
               loc="lower center", ncol=3, fontsize=7, frameon=False)
    save(fig, "r2_gaps_examples.png")


def fig6():
    """Report 1 Fig. 6 redrawn on the same data (public.FlightsClean) with real duration labels."""
    d = q("""SELECT gap FROM (SELECT Et - lag(Et) OVER (PARTITION BY ICAO24 ORDER BY Et) AS gap
             FROM public.FlightsClean) s WHERE gap > 0""").gap.astype(float)
    fig, ax = plt.subplots(1, 2, figsize=(8.8, 3.1))
    ax[0].hist(d[d <= 60], bins=np.arange(8.75, 65, 2.5), color="#3b6ea5"); ax[0].set_yscale("log")
    ax[0].set_xticks(range(10, 70, 10)); ax[0].set_xlabel("Ardışık örnekler arası süre (s), ≤ 60 s")
    ax[0].set_ylabel("Örnek çifti sayısı (log ölçek)")
    bins = np.logspace(np.log10(8), np.log10(1e5), 45)
    ax[1].hist(d, bins=bins, color="#3b6ea5"); ax[1].set_xscale("log"); ax[1].set_yscale("log")
    ax[1].set_xticks([10, 100, 1000, 10000, 100000])
    ax[1].set_xticklabels(["10 s", "100 s", "1.000 s", "10.000 s", "100.000 s"])
    ax[1].axvline(600, color="crimson", ls="--", lw=1)
    ax[1].annotate("bölme eşiği:\n600 s (10 dk)", (600, 0.97), xycoords=("data", "axes fraction"), xytext=(4, 0),
                   textcoords="offset points", color="crimson", fontsize=7, va="top")
    ax[1].set_xlabel("Ardışık örnekler arası süre (logaritmik eksen)")
    fig.tight_layout(); save(fig, "r2_fig6_bosluk_dagilimi.png")
    csv(pd.DataFrame([dict(pairs=len(d), median_s=d.median(), over_10min=int((d > 600).sum()),
                           over_30min=int((d > 1800).sum()))]), "fig6_numbers.csv")


def q2_metrics():
    f = q("""SELECT flightid, length_m / 1000 AS km, extract(epoch FROM t1 - t0) / 60 AS minutes,
             degrees(ST_Azimuth(startValue(trip), endValue(trip))) AS bearing
             FROM r2.flights WHERE source='weekly' AND in_box""")
    csv(f.drop(columns="flightid").describe().reset_index(), "q2_metrics_summary.csv")
    fig = plt.figure(figsize=(9.6, 3.0))
    a = fig.add_subplot(1, 3, 1); a.hist(f.km, bins=np.arange(0, f.km.max() + 10, 10), color=BLUE)
    a.axvline(f.km.median(), color=RED, ls="--", lw=1); a.set_xlabel("Yörünge uzunluğu (km)"); a.set_ylabel("Uçuş sayısı")
    a.set_title(f"Ortanca {tr(f.km.median())} km", fontsize=8)
    b = fig.add_subplot(1, 3, 2); b.hist(f.minutes.clip(upper=60), bins=np.arange(0, 62, 2), color=BLUE)
    b.axvline(f.minutes.median(), color=RED, ls="--", lw=1); b.set_xlabel("Bölgede izlenme süresi (dk; ≥60 birleşik)")
    b.set_title(f"Ortanca {tr(f.minutes.median(), 1)} dk", fontsize=8)
    c = fig.add_subplot(1, 3, 3, projection="polar")
    br = f.bearing.dropna(); h, e = np.histogram(br, bins=np.arange(0, 361, 15))
    c.bar(np.radians(e[:-1] + 7.5), h, width=np.radians(14), color=BLUE)
    c.set_theta_zero_location("N"); c.set_theta_direction(-1); c.tick_params(labelsize=6)
    c.set_xticks(np.radians(range(0, 360, 45))); c.set_xticklabels(["K", "KD", "D", "GD", "G", "GB", "B", "KB"])
    c.set_title("Net yön (ilk → son konum)", fontsize=8)
    fig.tight_layout(); save(fig, "r2_q2_ucus_olculeri.png")


if __name__ == "__main__":
    import sys
    for name in (sys.argv[1:] or ["study_area", "crs_scale", "cleaning", "gaps", "fig6", "q2_metrics"]):
        globals()[name]()
