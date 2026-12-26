"""One map image per CPA candidate event (27 June 2022, 3 NM / 245 m): all events faint in the background, the selected
event highlighted, with a zoom inset on the two tracks (A, B) and the CPA link.  Used by the demo page: selecting an event
in the list swaps the image.   Output: docs/demo/events/e<id>.jpg   (pseudonymous ids only, no basemap-independent data).

    [CPA_THR=H5_V245] env -u PYTHONPATH .venv/bin/python src/viz/r2_cpa_event_images.py [event_id ...]
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r2_cpa_figs import *          # events(), series(), T, BLUE, ORANGE, ... (the figure code itself is guarded by __main__)
from pathlib import Path
import r2_cpa_figs as _F
_F.THR = os.environ.get("CPA_THR", "H3_V245")   # H3_V245 (158 events) or H5_V245 (338 events)

EN = os.environ.get("FIG_LANG") == "en"      # FIG_LANG=en: English labels, output in figures/r2/en/events
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "figures" / "r2" / "en" / "events" if EN else ROOT / "docs" / "demo" / "events"


def one(r, ev, s, ext, bg):
    d = s[s.id == r.id].copy(); d["rel"] = d.sec - r.kc
    fig, ax = plt.subplots(figsize=(6.4, 5.4))
    for x in bg:                                   # all other events, faint
        ax.plot(x[0], x[1], color="#8a99ad", lw=0.5, alpha=0.35, zorder=2)
    ax.plot(d.aX, d.aY, color=BLUE, lw=1.6, zorder=5); ax.plot(d.bX, d.bY, color=ORANGE, lw=1.6, zorder=5)
    cx, cy = (r.pax + r.pbx) / 2, (r.pay + r.pby) / 2
    ax.plot([r.pax, r.pbx], [r.pay, r.pby], color="#d93025", lw=2.6, zorder=6, solid_capstyle="round")
    ax.plot([cx], [cy], "o", ms=15, mfc="none", mec="#d93025", mew=1.6, zorder=7)
    mark_airports(ax)
    ax.set_xlim(*ext[0]); ax.set_ylim(*ext[1]); basemap(ax); scalebar(ax, 10)
    ia = ax.inset_axes([0.50, 0.46, 0.48, 0.52])
    ia.plot(d.aX, d.aY, color=BLUE, lw=1.8, label=f"{r.ida} (A)"); ia.plot(d.bX, d.bY, color=ORANGE, lw=1.8, label=f"{r.idb} (B)")
    for p, c in (("a", BLUE), ("b", ORANGE)):
        k = d[(d.rel % 60 == 0) & d[p + "X"].notna()]
        ia.plot(k[p + "X"], k[p + "Y"], "o", ms=3.5, color=c)
    ia.plot([r.pax, r.pbx], [r.pay, r.pby], color="#d93025", lw=2.8, label=(f"CPA {r.h:,.0f} m, dz {r.dz:,.0f} m" if EN else f"CPA {tr(r.h)} m, dz {tr(r.dz)} m"))
    ia.plot([r.pax], [r.pay], "o", color=BLUE, mfc="white", ms=6, zorder=6); ia.plot([r.pbx], [r.pby], "o", color=ORANGE, mfc="white", ms=6, zorder=6)
    xs = pd.concat([d.aX, d.bX]).dropna(); ys = pd.concat([d.aY, d.bY]).dropna()
    half = max(5e3, (max(xs.max() - xs.min(), ys.max() - ys.min())) / 2 * 0.62)
    ia.set_xlim(cx - half, cx + half); ia.set_ylim(cy - half, cy + half); basemap(ia, attribution=False)
    for sp in ia.spines.values(): sp.set_edgecolor("k"); sp.set_linewidth(1)
    ia.legend(loc="lower left", fontsize=6.5, framealpha=0.92)
    ax.indicate_inset_zoom(ia, edgecolor="k")
    ax.text(0.02, 0.97, f"{'Event' if EN else 'Olay'} {int(r.id)} · {r.t}", transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#dadce0"))
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"e{int(r.id)}.jpg", format="jpg", dpi=int(os.environ.get("EV_DPI", 150 if EN else 100)), bbox_inches="tight", pil_kwargs={"quality": 78, "optimize": True})
    plt.close(fig)


if __name__ == "__main__":
    ev, s = events(), series()
    only = {int(a) for a in sys.argv[1:]}
    x = pd.concat([s.aX, s.bX]).dropna(); y = pd.concat([s.aY, s.bY]).dropna()
    ext = ((x.min() - 8e3, x.max() + 8e3), (y.min() - 8e3, y.max() + 8e3))
    bg = [(g.aX.values, g.aY.values) for _, g in s.groupby("id")] + [(g.bX.values, g.bY.values) for _, g in s.groupby("id")]
    for r in ev.itertuples():
        if only and int(r.id) not in only: continue
        one(r, ev, s, ext, bg); print("olay", int(r.id), flush=True)
