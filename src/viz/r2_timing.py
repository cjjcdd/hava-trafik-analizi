#!/usr/bin/env python3
"""Tables -> figures for the run-time measurements (src/analysis/bench_timing.py). Needs only the CSV files.
Figures measured on a loaded machine carry a visible 'provisional' note."""
from r2_common import *


def note(fig, df):
    if "provisional" in df and df.provisional.any():
        fig.text(0.5, -0.02, f"GEÇİCİ süreler: ölçüm sırasında makine yüklüydü (yük ortalaması {tr(df.load1.min(), 1)}–"
                 f"{tr(df.load1.max(), 1)}, {int(df.cores.iloc[0])} çekirdek). 'make timing' ile yenilenir.",
                 ha="center", fontsize=7, color=RED)


def ms(v):
    return f"{tr(v / 1000, 1)} s" if v >= 1000 else f"{tr(v)} ms"


def funnel():
    d = pd.read_csv(RES / "selfjoin_funnel.csv")
    two = d[(d.path == "2B") & (d.step < 9) & ((d.gist == "on") | (d.step == 0))].sort_values("step")
    exact = d[(d.path == "2B") & (d.step == 9)].iloc[0]
    naive = d[d.path == "süzgeçsiz"].sort_values("estimated").iloc[0]
    labels = [l for l in two.label] + ["en yakın yaklaşma hesaplanan"]
    pairs = list(two.pairs) + [exact.pairs]
    fig, axs = plt.subplots(1, 2, figsize=(11.6, 3.9), gridspec_kw={"width_ratios": [1.5, 1]})
    ax = axs[0]; y = np.arange(len(labels))[::-1]
    ax.barh(y, pairs, color=[BLUE] * (len(labels) - 1) + [ORANGE]); ax.set_xscale("log"); ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=8)
    for yi, v in zip(y, pairs):
        ax.text(v * 1.1, yi, f"{tr(v)}  (%{tr(100 * v / pairs[0], 2)})", va="center", fontsize=8)
    ax.set_xlim(1e4, pairs[0] * 25); ax.set_xlabel("Kalan uçuş çifti (log)")
    ax.set_title(f"Q6 self-join hunisi: {tr(pairs[0])} çiftten {tr(pairs[-1])} çifte (×{tr(pairs[0] / pairs[-1], 0)} azalma)", fontsize=9)
    ax = axs[1]
    names = ["süzgeçsiz\n(" + ("örneklemden tahmin" if naive.estimated else "tam koşu") + ")",
             "süzgeç + en yakın yaklaşma\n(tek sorgu)"]
    vals = [naive.ms_median, exact.ms_median]     # the filtered query already includes the filtering
    ax.bar(range(2), vals, color=[GREY, ORANGE]); ax.set_yscale("log"); ax.set_xticks(range(2)); ax.set_xticklabels(names, fontsize=7)
    for i, v in enumerate(vals):
        ax.text(i, v * 1.1, ms(v), ha="center", fontsize=8)
    ax.set_ylim(top=max(vals) * 3); ax.set_ylabel("Sorgu süresi (ms, log)")
    ax.set_title(f"Süzgeçle yaklaşık ×{tr(vals[0] / vals[1], 0)} hızlanma", fontsize=9)
    fig.tight_layout(); note(fig, d); save(fig, "r2_selfjoin_funnel.png")
    # index effect per stage
    e = d[(d.step.isin([1, 2, 3])) & d.gist.isin(["on", "off"])]
    t = e.pivot_table(index=["path", "step", "label"], columns="gist", values="ms_median").reset_index()
    csv(t, "selfjoin_index_effect.csv")


def multibox():
    d = pd.read_csv(RES / "multibox.csv")
    x = np.arange(len(d))
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    ax = axs[0]
    ax.bar(x, d.candidates, color=BLUE, label="aday çift")
    ax.axhline(d.true_pairs.iloc[0], color=ORANGE, lw=1.5, ls="--", label=f"gerçek çift ({tr(d.true_pairs.iloc[0])})")
    for i, r in enumerate(d.itertuples()):
        ax.text(i, r.candidates, tr(r.candidates), ha="center", va="bottom", fontsize=8)
    ax.set_ylim(0, d.candidates.max() * 1.25); ax.set_ylabel("Uçuş çifti"); ax.legend(fontsize=7)
    ax.set_title("Aday sayısı (her k için aynı gerçek çiftler bulunuyor)", fontsize=9)
    ax = axs[1]
    ax.bar(x - 0.2, d.ms_median / 1000, 0.4, color=BLUE, label="aday üretme")
    ax.bar(x + 0.2, d.total_ms_median / 1000, 0.4, color=ORANGE, label="aday + eDwithin (toplam)")
    for i, r in enumerate(d.itertuples()):
        ax.text(i + 0.2, r.total_ms_median / 1000, ms(r.total_ms_median), ha="center", va="bottom", fontsize=7)
    ax.set_ylim(0, max(d.ms_median.max(), d.total_ms_median.max()) / 1000 * 1.25); ax.set_ylabel("Süre (s)"); ax.legend(fontsize=7)
    ax.set_title("Süre (düz SQL, tek girişli GiST)", fontsize=9)
    for ax in axs:
        ax.set_xticks(x); ax.set_xticklabels([f"k = {k}" for k in d.boxes_per_trip])
    fig.suptitle("Güvenlik self-join'i: yörünge başına k uzay-zaman kutusu (splitNStboxes)", fontsize=9)
    fig.tight_layout(); note(fig, d); save(fig, "r2_multibox.png")


def geog():
    d = pd.read_csv(RES / "bench_geog_geom.csv")
    ok = d.dropna(subset=["ms_median"])
    tests = list(dict.fromkeys(ok.test))
    fig, ax = plt.subplots(figsize=(9.2, 3.4)); x = np.arange(len(tests))
    for k, (typ, color) in enumerate((("tgeompoint (32635)", BLUE), ("tgeogpoint (WGS84)", ORANGE))):
        v = ok[ok.type == typ].set_index("test").ms_median.reindex(tests)
        ax.bar(x + (k - 0.5) * 0.4, v, 0.4, color=color, label=typ)
        for xi, vi in zip(x, v):
            if vi == vi:
                ax.text(xi + (k - 0.5) * 0.4, vi * 1.08, ms(vi), ha="center", fontsize=7)
    ax.set_yscale("log"); ax.set_xticks(x); ax.set_xticklabels([t.replace(", ", ",\n").replace(" (", "\n(") for t in tests], fontsize=7)
    ax.set_ylabel("Süre (ms, log)"); ax.legend(fontsize=7); ax.set_ylim(top=ok.ms_median.max() * 4)
    fig.tight_layout(); note(fig, d); save(fig, "r2_geog_vs_geom.png")


if __name__ == "__main__":
    import sys
    for name in (sys.argv[1:] or ["funnel", "multibox", "geog"]):
        try:
            globals()[name]()
        except FileNotFoundError as exc:
            print("skipped", name, exc)
