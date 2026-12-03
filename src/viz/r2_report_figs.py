#!/usr/bin/env python3
"""Print versions of the Report 2 figures: same data and plotting code, fonts enlarged so that they stay
readable at the report's text width (15.6 cm). Output: figures/r2_report/. results/r2/*.csv are NOT rewritten.

Usage: r2_report_figs.py [name ...]
"""
import sys

import matplotlib.text as mtext

import r2_common as common
import r2_analysis as ana
import r2_data as data
import r2_publications as pub
import r2_timing as timing
from r2_common import *

OUT = common.ROOT / "figures/r2_report"
OUT.mkdir(parents=True, exist_ok=True)
TEXT_IN = 15.6 / 2.54


# per figure: font factor (k), text replacements (line breaks / shorter labels), extra horizontal space, footnotes off
FIX = {
    "r2_crs_scale.png": dict(k=1.2, rep=[(": en büyük", "\nen büyük")], nofoot=True),
    "r2_gaps_examples.png": dict(k=1.3, rep=[(": boşluk", ":\nboşluk"), (", uçlar", "\nuçlar")]),
    "r2_peak_hours.png": dict(k=1.35, rep=[(" — ", "\n")], wspace=0.17, hspace=0.35, nofoot=True),
    "r2_noise_map_weekly.png": dict(k=1.25, rep=[(" üstünden", "\nüstünden")]),
    "r2_noise_map_live.png": dict(k=1.25, rep=[(" üstünden", "\nüstünden")]),
    "r2_safety_example.png": dict(k=1.25, rep=[(" (siyah", "\n(siyah"), ("  ·  ", "\n")]),
    "r2_climb_profiles.png": dict(k=1.3, rep=[(" — ", "\n"), ("Meydan üstü yükseklik (km)", "Yükseklik (km)"),
                                             ("Zaman ağırlıklı dikey hız, twAvg (m/s)", "twAvg dikey hız (m/s)")],
                                  wspace=0.38, hspace=0.6),
    "r2_sample_vs_continuous.png": dict(k=1.2, rep=[("Aynı anlık görüntü eşleştirmesi (m)", "Anlık eşleştirme (m)"),
                                                    ("Örnek eşleştirmenin kaçırdığı çift (%)", "Kaçırılan çift (%)")],
                                        wspace=0.3),
    "r2_noise_periods.png": dict(k=1.3, wspace=0.45),
    "r2_anomaly.png": dict(k=1.35, wspace=0.22),
    "r2_selfjoin_funnel.png": dict(k=1.5, rep=[("hunisi: ", "hunisi\n"), ("(%100,00)", "(%100)"), (" (×", "\n(×"), ("Süzgeçle yaklaşık", "Süzgeçle\nyaklaşık"),
                                              ("süzgeç + en yakın yaklaşma\n(tek sorgu)", "süzgeçli"),
                                              ("+ rota sınırlayıcı kutusu (&&, GiST)", "+ rota kutusu (&&)"),
                                              (" (rotalar kesişiyor)", ""), ("tüm çiftler (süzgeçsiz)", "tüm çiftler")],
                                   wspace=0.35),
}


def save_print(fig, name):
    fix = FIX.get(name, {})
    k = fix.get("k", min(1.65, max(1.0, 0.92 * fig.get_size_inches()[0] / TEXT_IN)))
    if fig._suptitle is not None:            # the report caption replaces the figure title
        fig._suptitle.set_visible(False)
    if fix.get("nofoot"):                    # footnotes are repeated in the report caption
        for t in list(fig.texts):
            if t is not fig._suptitle:
                t.set_visible(False)
    fig.canvas.draw()                        # create tick labels before scaling them
    for t in fig.findobj(mtext.Text):
        s = t.get_text()
        for old, new in fix.get("rep", []):
            s = s.replace(old, new)
        if s != t.get_text():
            t.set_text(s)
        t.set_fontsize(t.get_fontsize() * k)
    if "wspace" in fix or "hspace" in fix:
        fig.subplots_adjust(**{key: fix[key] for key in ("wspace", "hspace") if key in fix})
    fig.savefig(OUT / name, bbox_inches="tight", dpi=200)
    plt.close(fig)
    print("print fig", name, f"(font x{k:.2f})", flush=True)


for module in (ana, data, pub, timing):
    module.save = save_print
    module.csv = lambda df, name: None


def clusters_report():
    """Departure / arrival corridor clusters (ST_ClusterDBSCAN), one panel per airport and direction."""
    pts = geoq("""SELECT ident, kind, dbscan, ST_AsBinary(geom) g FROM r2.clusters WHERE source = 'weekly'
                  ORDER BY id""")
    air = airports().set_index("ident")
    fig, axs = plt.subplots(2, 2, figsize=(7.4, 7.0))
    cmap = plt.get_cmap("tab10")
    for ax, (ident, kind) in zip(axs.flat, (("LTFM", "DEP"), ("LTFM", "ARR"), ("LTFJ", "DEP"), ("LTFJ", "ARR"))):
        d = pts[(pts.ident == ident) & (pts.kind == kind)]
        cx, cy = air.loc[ident].x, air.loc[ident].y
        t = np.linspace(0, 2 * np.pi, 200)
        ax.plot(cx + 30000 * np.cos(t), cy + 30000 * np.sin(t), color="k", ls="--", lw=0.8)
        noise = d[d.dbscan.isna()]
        ax.plot(noise.geometry.x, noise.geometry.y, ls="none", marker="x", color=GREY, ms=4)
        for k, g in d.dropna(subset=["dbscan"]).groupby("dbscan"):
            ax.plot(g.geometry.x, g.geometry.y, ls="none", marker="o", ms=4, color=cmap(int(k) % 10))
        ax.plot(cx, cy, marker="^", color="k", ms=7)
        ax.set_xlim(cx - 36000, cx + 36000); ax.set_ylim(cy - 36000, cy + 36000)
        basemap(ax, attribution=(ident, kind) == ("LTFJ", "DEP"))
        n = d.dbscan.nunique()
        ax.set_title(f"{ident} {'kalkış' if kind == 'DEP' else 'iniş'}: {n} küme, {len(noise)} gürültü", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "r2_clusters_report.png", bbox_inches="tight", dpi=200)
    plt.close(fig)
    print("print fig r2_clusters_report.png", flush=True)


JOBS = {
    "study_area": data.study_area, "crs_scale": data.crs_scale, "cleaning": data.cleaning, "gaps": data.gaps,
    "fig6": data.fig6, "q2_metrics": data.q2_metrics, "heat": ana.heat, "safety": ana.safety,
    "noise": ana.noise, "stats": ana.stats, "anomaly": ana.anomaly, "climb": pub.climb,
    "sampling": pub.sampling, "noise_grid": pub.noise_grid, "clusters": clusters_report, "funnel": timing.funnel,
}

if __name__ == "__main__":
    for job in (sys.argv[1:] or JOBS):
        JOBS[job]()
