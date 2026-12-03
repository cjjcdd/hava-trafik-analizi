#!/usr/bin/env python3
"""Figures of the analyses adopted from the MobilityDB publications (sql/31_r2_publications.sql, noise grid)."""
from r2_common import *
from matplotlib.colors import LogNorm


def climb():
    p = q("""SELECT source, ident, kind, minute::float AS minute, count(*) n,
             percentile_cont(0.25) WITHIN GROUP (ORDER BY agl_m) q1, percentile_cont(0.5) WITHIN GROUP (ORDER BY agl_m) med,
             percentile_cont(0.75) WITHIN GROUP (ORDER BY agl_m) q3 FROM r2.profiles GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    csv(p, "climb_profiles.csv")
    c = q("SELECT source, ident, kind, mean_vrate_ms, mean_speed_ms, phase_s FROM r2.climb")
    s = c.groupby(["source", "ident", "kind"]).agg(flights=("mean_vrate_ms", "size"), vrate_median=("mean_vrate_ms", "median"),
                                                    speed_median=("mean_speed_ms", "median"), phase_s_median=("phase_s", "median"))
    csv(s.reset_index(), "climb_summary.csv")
    fig, axs = plt.subplots(2, 3, figsize=(11, 5.6), gridspec_kw={"width_ratios": [1.3, 1.3, 1]})
    for row, src in enumerate(("weekly", "live")):
        for col, (kind, ttl) in enumerate((("DEP", "Kalkıştan sonra"), ("ARR", "İnişten önce"))):
            ax = axs[row, col]
            for ident, color in (("LTFM", BLUE), ("LTFJ", ORANGE)):
                d = p[(p.source == src) & (p.ident == ident) & (p.kind == kind) & (p.n >= 30)]
                ax.fill_between(d.minute, d.q1 / 1000, d.q3 / 1000, color=color, alpha=0.2, lw=0)
                ax.plot(d.minute, d.med / 1000, color=color, label=ident)
            if kind == "ARR":
                ax.invert_xaxis()
            ax.set_title(f"{ttl} — {'27.06.2022' if src == 'weekly' else 'Kasım 2026'}", fontsize=8)
            ax.set_ylabel("Meydan üstü yükseklik (km)"); ax.set_xlabel("Dakika"); ax.legend(fontsize=7)
            ax.yaxis.set_major_formatter(comma)
        ax = axs[row, 2]
        for kind, color in (("DEP", "#1f77b4"), ("ARR", "#ff7f0e")):
            v = c[(c.source == src) & (c.kind == kind)].mean_vrate_ms
            ax.hist(v, bins=np.arange(-12, 20, 1), color=color, alpha=0.75,
                    label=("İlk tırmanış" if kind == "DEP" else "Son alçalma") + f" (ortanca {tr(v.median(), 1)} m/s)")
        ax.set_xlabel("Zaman ağırlıklı dikey hız, twAvg (m/s)"); ax.set_ylabel("Uçuş"); ax.legend(fontsize=6, loc="upper right")
        ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
    fig.tight_layout(); save(fig, "r2_climb_profiles.png")


def sampling():
    d = q("SELECT exact_min_m, sample_min_m, common_snapshots FROM r2.sample_vs_continuous")
    rows = []
    for t in (100, 500, 1000, 1852, 5556, 9260):
        e = d.exact_min_m <= t
        miss = e & ~(d.sample_min_m <= t)
        rows.append(dict(threshold_m=t, continuous_pairs=int(e.sum()), missed_by_snapshot_join=int(miss.sum()),
                         missed_pct=100 * miss.sum() / e.sum() if e.sum() else 0))
    t = pd.DataFrame(rows); csv(t, "sample_vs_continuous.csv")
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.6), gridspec_kw={"width_ratios": [1.1, 1]})
    m = d.dropna(subset=["sample_min_m"])
    axs[0].scatter(m.exact_min_m.clip(lower=1), m.sample_min_m.clip(lower=1), s=3, alpha=0.35, color=BLUE)
    lim = [1, 40000]; axs[0].plot(lim, lim, color="k", lw=0.8)
    axs[0].set_xscale("log"); axs[0].set_yscale("log"); axs[0].set_xlim(lim); axs[0].set_ylim(lim)
    axs[0].set_xlabel("Sürekli en yakın uzaklık (MobilityDB, m)"); axs[0].set_ylabel("Aynı anlık görüntü eşleştirmesi (m)")
    axs[1].bar(range(len(t)), t.missed_pct, color=ORANGE)
    for i, r in t.iterrows():
        axs[1].text(i, r.missed_pct + 1, f"{tr(r.missed_by_snapshot_join)}/{tr(r.continuous_pairs)}", ha="center", fontsize=7)
    axs[1].set_xticks(range(len(t))); axs[1].set_xticklabels([f"{tr(v)}" for v in t.threshold_m], fontsize=7)
    axs[1].set_xlabel("Yakınlık eşiği (m)"); axs[1].set_ylabel("Örnek eşleştirmenin kaçırdığı çift (%)")
    axs[1].set_ylim(0, t.missed_pct.max() * 1.18)
    fig.tight_layout(); save(fig, "r2_sample_vs_continuous.png")
    csv(q("SELECT * FROM r2.storage"), "storage.csv")


def noise_grid():
    g = geoq("SELECT source, period, flights, seconds, ST_AsBinary(geom) g FROM r2.noise_grid")
    obs = q("SELECT source, period, hours FROM r2.observed_hours").set_index(["source", "period"]).hours
    g["rate"] = [r.seconds / obs.loc[(r.source, r.period)] for r in g.itertuples()]
    csv(g.drop(columns="geometry").groupby(["source", "period"]).agg(cells=("rate", "size"), flight_seconds=("seconds", "sum"),
                                                                     max_rate=("rate", "max")).reset_index(), "noise_grid_summary.csv")
    base = geoq("SELECT ST_AsBinary(geom) g FROM r2.districts")
    periods = (("day", "Gündüz 07–19"), ("evening", "Akşam 19–23"), ("night", "Gece 23–07"))
    for src in ("weekly", "live"):
        norm = LogNorm(0.5, max(g[g.source == src].rate.quantile(0.995), 10))
        fig, axs = plt.subplots(1, 3, figsize=(12.6, 3.9))
        for ax, (per, ttl) in zip(axs, periods):
            base.boundary.plot(ax=ax, color="0.55", lw=0.3)
            d = g[(g.source == src) & (g.period == per)]
            d.plot(ax=ax, column="rate", cmap="magma_r", norm=norm, alpha=0.85)
            ax.set_xlim(610000, 725000); ax.set_ylim(4505000, 4600000)
            basemap(ax, attribution=per == "day"); mark_airports(ax)
            ax.set_title(f"{ttl} ({tr(obs.loc[(src, per)], 1)} gözlem saati)", fontsize=8)
        fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="magma_r"), ax=axs, shrink=0.8,
                     label="1 km² hücrede alçak uçuş süresi\n(uçak·saniye / gözlem saati, log)")
        fig.suptitle(f"Alçak irtifa (< 1.000 m) maruziyet ızgarası — ses düzeyi değil, uçuş süresi — {SRC_TR[src]}", fontsize=10)
        save(fig, f"r2_noise_grid_{src}.png")


if __name__ == "__main__":
    import sys
    for name in (sys.argv[1:] or ["climb", "sampling", "noise_grid"]):
        globals()[name]()
