"""English figures for the course video and poster (BLM3010 asks for an English poster and video).
Writes to figures/r2/en/ only; the Turkish report figures are not touched.
    FIG_LANG=en env -u PYTHONPATH .venv/bin/python src/viz/en_video_figs.py
Data: r2.cpa_events, r2.cpa_series (CPA figures).  Funnel numbers are the ones reported in the final report (Section 4.2.6, Table 'self-join funnel').
"""
import sys, os
os.environ["FIG_LANG"] = "en"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r2_cpa_figs as F
from r2_cpa_figs import *
from pathlib import Path
from PIL import Image

OUT = Path(__file__).resolve().parents[2] / "figures" / "r2" / "en"; OUT.mkdir(parents=True, exist_ok=True)
SRC = OUT.parent
def sv(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", dpi=200); plt.close(fig); print("fig", name, flush=True)

def overview(ev, s):
    cmap, norm = NEAR_DARK, Normalize(1500, 5600)
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    draw(ax, ev, s, norm, cmap); mark_airports(ax)
    x = pd.concat([s.aX, s.bX]).dropna(); y = pd.concat([s.aY, s.bY]).dropna()
    ax.set_xlim(x.min() - 8e3, x.max() + 8e3); ax.set_ylim(y.min() - 8e3, y.max() + 8e3)
    basemap(ax); scalebar(ax, 10)
    ltfm = airports().set_index("ident").loc["LTFM"]
    hit = ev[(ev.pax - ltfm.x).abs().lt(12e3) & (ev.pay < ltfm.y - 5e3) & (ev.pay > ltfm.y - 30e3)]
    ia = ax.inset_axes([0.60, 0.50, 0.38, 0.48]); draw(ia, ev, s, norm, cmap, lw=0.9); ia.plot(ltfm.x, ltfm.y, "k^", ms=6)
    ia.set_xlim(hit.pax.min() - 4e3, hit.pax.max() + 4e3); ia.set_ylim(hit.pay.min() - 4e3, hit.pay.max() + 4e3)
    basemap(ia, attribution=False)
    for sp in ia.spines.values(): sp.set_edgecolor("k"); sp.set_linewidth(1)
    ax.indicate_inset_zoom(ia, edgecolor="k")
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, fraction=0.035, pad=0.01); cb.set_label("CPA distance (m)")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], color=BLUE, lw=1.2, label="Aircraft A (event ±2 min)"), Line2D([], [], color=ORANGE, lw=1.2, label="Aircraft B (event ±2 min)"),
                       Line2D([], [], color="#b2182b", lw=2.5, label="CPA link (dark: closer)")], loc="lower right", fontsize=7, framealpha=0.9)
    sv(fig, "cpa_overview.png")

def detail(ev, s, eid=F.EXAMPLE):
    r = ev[ev.id == eid].iloc[0]; d = s[s.id == r.id].copy(); d["rel"] = d.sec - r.kc
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.6, 3.5), gridspec_kw={"width_ratios": [1, 1.15]})
    ax.plot(d.aX, d.aY, color=BLUE, lw=1.6, label=f"{r.ida} (A)"); ax.plot(d.bX, d.bY, color=ORANGE, lw=1.6, label=f"{r.idb} (B)")
    for p, c in (("a", BLUE), ("b", ORANGE)):
        k = d[(d.rel % 60 == 0) & d[p + "X"].notna()]; ax.plot(k[p + "X"], k[p + "Y"], "o", ms=3, color=c)
    ax.plot([r.pax, r.pbx], [r.pay, r.pby], color="#c0392b", lw=2.2, label=f"CPA link ({r.h:,.0f} m)")
    ax.plot([r.pax], [r.pay], "o", color=BLUE, mfc="white", ms=6, zorder=6); ax.plot([r.pbx], [r.pby], "o", color=ORANGE, mfc="white", ms=6, zorder=6)
    cx, cy = (r.pax + r.pbx) / 2, (r.pay + r.pby) / 2
    ax.set_xlim(cx - 9e3, cx + 9e3); ax.set_ylim(cy - 9e3, cy + 9e3); basemap(ax); scalebar(ax, 5, right=True)
    ax.legend(loc="upper left", fontsize=6.5, framealpha=0.9)
    bx.plot(d.rel, d.h_m, color="#c0392b", lw=1.6, label="Horizontal distance")
    bx.axhline(5560, color="#c0392b", ls=":", lw=1); bx.text(d.rel.min(), 5560, " 3 NM", va="bottom", fontsize=7, color="#c0392b")
    bx.axvline(0, color="k", ls="--", lw=0.8); bx.set_xlabel("Time relative to CPA (s)"); bx.set_ylabel("Horizontal distance (m)")
    bx.set_ylim(0, max(6500, d.h_m.max() * 1.05))
    b2 = bx.twinx(); b2.plot(d.rel, d.dz_m, color=GREY, lw=1.4, label="Vertical difference"); b2.axhline(245, color=GREY, ls=":", lw=1)
    b2.set_ylabel("Vertical difference (m)"); b2.set_ylim(0, max(400, d.dz_m.max() * 1.05)); b2.grid(False)
    h1, l1 = bx.get_legend_handles_labels(); h2, l2 = b2.get_legend_handles_labels(); bx.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper right")
    fig.subplots_adjust(wspace=0.55); sv(fig, "cpa_detail.png")
    print("detail", int(r.id), r.ida, r.idb, round(r.h), round(r.dz), r.t)

def funnel():
    st = ["all pairs (no filter)", "+ route bounding box (&&, GiST)", "+ time overlap", "+ ST_Intersects (routes cross)", "closest approach computed"]
    n = [3960705, 2417777, 64376, 37825, 37825]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.2, 3.6), gridspec_kw={"width_ratios": [2.3, 1]})
    cols = ["#1f4e79"] * 4 + ["#e67e22"]
    a.barh(range(5)[::-1], n, color=cols); a.set_xscale("log"); a.set_yticks(range(5)[::-1]); a.set_yticklabels(st, fontsize=8)
    for i, v in zip(range(5)[::-1], n): a.text(v * 1.08, i, f"{v:,}  ({100 * v / n[0]:.2f}%)", va="center", fontsize=8)
    a.set_xlim(1e4, 6e7); a.set_xlabel("Flight pairs remaining (log)"); a.set_title("Q6 self-join funnel: 3,960,705 pairs to 37,825", fontsize=9)
    b.bar([0, 1], [33.8, 2.8], color=["#7f8c8d", "#e67e22"]); b.set_yscale("log"); b.set_xticks([0, 1]); b.set_xticklabels(["no filter\n(full run)", "filters + closest\napproach (one query)"], fontsize=8)
    for x, v in ((0, 33.8), (1, 2.8)): b.text(x, v * 1.1, f"{v} s", ha="center", fontsize=8)
    b.set_ylabel("Query time (s, log)"); b.set_title("Query time", fontsize=9); b.set_ylim(1, 80)
    fig.tight_layout(); sv(fig, "selfjoin_funnel.png")

def crops():
    for src, dst, top, bot in (("qgis_12", "qgis_cpa", .075, .05), ("qgis_07", "qgis_noise", .075, .05), ("qgis_09", "qgis_heat", .075, .05), ("qgis_11", "qgis_corridors", .06, .05)):
        im = Image.open(SRC / f"{src}.png").convert("RGB"); w, h = im.size
        im.crop((0, int(h * top), w, int(h * (1 - bot)))).save(OUT / f"{dst}.png"); print("crop", dst)

if __name__ == "__main__":
    ev, s = events(), series()
    overview(ev, s); detail(ev, s); funnel(); crops()
