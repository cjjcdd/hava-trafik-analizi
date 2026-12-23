"""CPA (Closest Point of Approach) figures of the 27 June 2022 candidate events:
  r2_cpa_overview.png  all 158 events (3 NM, 245 m) with an LTFM approach-strip inset
  r2_cpa_detail.png    one event: tracks, CPA positions and the distance-time curves
Only pseudonymous ids appear. Data: r2.cpa_events, r2.cpa_series (sql/36_r2_cpa.sql)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r2_common import *
from pyproj import Transformer
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from matplotlib.colors import LinearSegmentedColormap

T = Transformer.from_crs(4326, CRS, always_xy=True)
THR = "H3_V245"
EXAMPLE = 7519   # event CPA = pair CPA, CPA instant well inside the event, clear minimum
NEAR_DARK = LinearSegmentedColormap.from_list("cpa", ["#4a0012", "#b2182b", "#ef6548", "#fdae6b"])


def series():
    s = q("""SELECT e.id, extract(epoch FROM c.t - (e.t_start - interval '120 seconds'))::int sec, c.ax, c.ay, c.bx, c.by, c.h_m, c.dz_m
             FROM r2.cpa_series c JOIN r2.safety_events e USING (id) WHERE e.thr = %s ORDER BY e.id, c.t""", (THR,))
    for p, (x, y) in (("a", ("ax", "ay")), ("b", ("bx", "by"))):
        m = s[x].notna()
        s.loc[m, p + "X"], s.loc[m, p + "Y"] = T.transform(s.loc[m, x].values, s.loc[m, y].values)
    return s


def events():
    return q("""SELECT e.id, e.ida, e.idb, c.cpa_op_m h, e.dz_m dz, e.duration_s dur,
                extract(epoch FROM e.t_min - e.t_start)::int + 120 kc, ST_X(e.pa) pax, ST_Y(e.pa) pay, ST_X(e.pb) pbx, ST_Y(e.pb) pby,
                to_char(e.t_min AT TIME ZONE 'Europe/Istanbul','HH24:MI:SS') t
                FROM r2.safety_events e JOIN r2.cpa_events c USING (id) WHERE e.source='weekly' AND e.thr=%s ORDER BY c.cpa_op_m""", (THR,))


def draw(ax, ev, s, norm, cmap, lw=0.7):
    for r in ev.sort_values('h', ascending=False).itertuples():   # far first, nearest drawn last (on top)
        d = s[s.id == r.id]
        ax.plot(d.aX, d.aY, color=BLUE, lw=lw, alpha=0.45, zorder=2)
        ax.plot(d.bX, d.bY, color=ORANGE, lw=lw, alpha=0.45, zorder=2)
        ax.plot([r.pax, r.pbx], [r.pay, r.pby], color=cmap(norm(r.h)), lw=lw * 2, zorder=4, solid_capstyle="round")


def overview(ev, s):
    cmap, norm = NEAR_DARK, Normalize(1500, 5600)
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    draw(ax, ev, s, norm, cmap)
    mark_airports(ax)
    x = pd.concat([s.aX, s.bX]).dropna(); y = pd.concat([s.aY, s.bY]).dropna()
    ax.set_xlim(x.min() - 8e3, x.max() + 8e3); ax.set_ylim(y.min() - 8e3, y.max() + 8e3)
    basemap(ax); scalebar(ax, 10)
    ltfm = airports().set_index("ident").loc["LTFM"]
    hit = ev[(ev.pax - ltfm.x).abs().lt(12e3) & (ev.pay < ltfm.y - 5e3) & (ev.pay > ltfm.y - 30e3)]
    ia = ax.inset_axes([0.60, 0.50, 0.38, 0.48])
    draw(ia, ev, s, norm, cmap, lw=0.9)
    ia.plot(ltfm.x, ltfm.y, "k^", ms=6)
    ia.set_xlim(hit.pax.min() - 4e3, hit.pax.max() + 4e3); ia.set_ylim(hit.pay.min() - 4e3, hit.pay.max() + 4e3)
    basemap(ia, attribution=False)
    for sp in ia.spines.values(): sp.set_edgecolor("k"); sp.set_linewidth(1)
    ax.indicate_inset_zoom(ia, edgecolor="k")
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, fraction=0.035, pad=0.01)
    cb.set_label("CPA uzaklığı (m)")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], color=BLUE, lw=1.2, label="A uçağı (olay ±2 dk)"), Line2D([], [], color=ORANGE, lw=1.2, label="B uçağı (olay ±2 dk)"),
                       Line2D([], [], color="#b2182b", lw=2.5, label="CPA bağlantısı (koyu: yakın)")], loc="lower right", fontsize=7, framealpha=0.9)
    save(fig, "r2_cpa_overview.png")


def detail(ev, s):
    r = ev[ev.id == EXAMPLE].iloc[0]; d = s[s.id == r.id].copy(); d["rel"] = d.sec - r.kc
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.6, 3.5), gridspec_kw={"width_ratios": [1, 1.15]})
    ax.plot(d.aX, d.aY, color=BLUE, lw=1.6, label=f"{r.ida} (A)"); ax.plot(d.bX, d.bY, color=ORANGE, lw=1.6, label=f"{r.idb} (B)")
    for p, c in (("a", BLUE), ("b", ORANGE)):
        k = d[(d.rel % 60 == 0) & d[p + "X"].notna()]
        ax.plot(k[p + "X"], k[p + "Y"], "o", ms=3, color=c)
    ax.plot([r.pax, r.pbx], [r.pay, r.pby], color="#c0392b", lw=2.2, label=f"CPA bağlantısı ({tr(r.h)} m)")
    ax.plot([r.pax], [r.pay], "o", color=BLUE, mfc="white", ms=6, zorder=6); ax.plot([r.pbx], [r.pby], "o", color=ORANGE, mfc="white", ms=6, zorder=6)
    cx, cy = (r.pax + r.pbx) / 2, (r.pay + r.pby) / 2
    ax.set_xlim(cx - 9e3, cx + 9e3); ax.set_ylim(cy - 9e3, cy + 9e3); basemap(ax); scalebar(ax, 5, right=True)
    ax.legend(loc="upper left", fontsize=6.5, framealpha=0.9)
    bx.plot(d.rel, d.h_m, color="#c0392b", lw=1.6, label="Yatay uzaklık")
    bx.axhline(5560, color="#c0392b", ls=":", lw=1); bx.text(d.rel.min(), 5560, " 3 NM", va="bottom", fontsize=7, color="#c0392b")
    bx.axvline(0, color="k", ls="--", lw=0.8); bx.set_xlabel("CPA anına göre süre (s)"); bx.set_ylabel("Yatay uzaklık (m)")
    bx.set_ylim(0, max(6500, d.h_m.max() * 1.05))
    b2 = bx.twinx(); b2.plot(d.rel, d.dz_m, color=GREY, ls="-", lw=1.4, label="Düşey fark"); b2.axhline(245, color=GREY, ls=":", lw=1)
    b2.set_ylabel("Düşey fark (m)"); b2.set_ylim(0, max(400, d.dz_m.max() * 1.05)); b2.grid(False)
    h1, l1 = bx.get_legend_handles_labels(); h2, l2 = b2.get_legend_handles_labels(); bx.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper right")
    fig.subplots_adjust(wspace=0.55)
    save(fig, "r2_cpa_detail.png")
    print("detail event", int(r.id), r.ida, r.idb, round(r.h), round(r.dz), r.t)


if __name__ == "__main__":
    ev, s = events(), series()
    print(len(ev), "events", ev.h.min(), ev.h.max())
    overview(ev, s); detail(ev, s)
