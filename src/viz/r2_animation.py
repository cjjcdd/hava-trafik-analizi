#!/usr/bin/env python3
"""Traffic animation of 27 June 2022 for the video: figures/r2/trafik_animasyonu_2022-06-27.mp4.
One frame = 30 s of simulated time at 30 fps (the day in about 96 s); tails show the last 4 minutes.
Positions are valueAtTimestamp() on the continuous trajectories. No identifiers are drawn.

Usage: r2_animation.py [start_hour end_hour]   (local hours counted from 27 June 00:00; default 3 27, i.e. the
whole sample: it covers 00-24 h UTC = 27 June 03:00 to 28 June 03:00 Istanbul time)
"""
import os, sys
from r2_common import *
from matplotlib.animation import FFMpegWriter
from matplotlib.collections import LineCollection
from matplotlib.colors import BoundaryNorm, ListedColormap

STEP, TAIL, FPS = 30, 8, 30


EN = os.environ.get("FIG_LANG") == "en"   # FIG_LANG=en: English labels, output in figures/r2/en/


def main():
    h0, h1 = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (3, 27)
    start = pd.Timestamp("2022-06-27", tz=TZ) + pd.Timedelta(hours=h0)
    end = pd.Timestamp("2022-06-27", tz=TZ) + pd.Timedelta(hours=h1)
    d = q("""WITH s AS (SELECT f.flightid, f.trip, f.geoalt, g.t FROM r2.flights f CROSS JOIN LATERAL generate_series(
                 greatest(to_timestamp(ceil(extract(epoch FROM f.t0)/30)*30), %(a)s::timestamptz),
                 least(f.t1, %(b)s::timestamptz), interval '30 seconds') g(t)
               WHERE f.source='weekly' AND f.in_box),
             v AS (SELECT flightid, extract(epoch FROM t - %(a)s::timestamptz)::int/30 k, valueAtTimestamp(trip, t) p,
                   valueAtTimestamp(geoalt, t) z FROM s)
             SELECT k, flightid, ST_X(p) x, ST_Y(p) y, z FROM v WHERE p IS NOT NULL ORDER BY flightid, k""",
          dict(a=start.to_pydatetime(), b=end.to_pydatetime()))
    nframes = int((end - start).total_seconds() // STEP)
    cmap = ListedColormap(["#d73027", "#fc8d59", "#e5b800", "#4aa3df", "#313695"])
    norm = BoundaryNorm([-1000, 600, 1500, 3000, 6000, 20000], cmap.N)
    frames = {k: g for k, g in d.groupby("k")}
    fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=100)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    minx, miny, maxx, maxy = box().bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    half_h = (maxy - miny) / 2 * 1.04
    ax.set_xlim(cx - half_h * 16 / 9, cx + half_h * 16 / 9); ax.set_ylim(cy - half_h, cy + half_h)
    basemap(ax)
    gpd.GeoSeries([box()], crs=CRS).boundary.plot(ax=ax, color="0.4", lw=0.8)
    ax.set_xlim(cx - half_h * 16 / 9, cx + half_h * 16 / 9); ax.set_ylim(cy - half_h, cy + half_h)
    mark_airports(ax); ax.set_xlabel(""); ax.set_ylabel("")
    tails = LineCollection([], cmap=cmap, norm=norm, lw=1.6, alpha=0.65, zorder=5)
    ax.add_collection(tails)
    dots = ax.scatter([], [], s=26, c=[], cmap=cmap, norm=norm, zorder=6, edgecolors="white", linewidths=0.5)
    clock = ax.text(0.012, 0.975, "", transform=ax.transAxes, va="top", fontsize=20, family="monospace", weight="bold",
                    bbox=dict(fc="white", ec="0.7", alpha=0.9), zorder=10)
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax=ax.inset_axes([0.955, 0.12, 0.012, 0.35]),
                      ticks=[600, 1500, 3000, 6000])
    cb.ax.yaxis.set_ticks_position("left"); cb.ax.tick_params(labelsize=8); cb.ax.set_title("Altitude (m)" if EN else "İrtifa (m)", fontsize=8)
    out = FIG / "en" / f"traffic_animation_{h0:02d}-{h1:02d}.mp4" if EN else FIG / ("trafik_animasyonu_2022-06-27.mp4" if (h0, h1) == (3, 27) else f"trafik_animasyonu_{h0:02d}-{h1:02d}.mp4")
    writer = FFMpegWriter(fps=FPS, codec="libx264", extra_args=["-pix_fmt", "yuv420p", "-crf", "23", "-preset", "veryfast",
                                                                "-threads", "4"])
    hist = d.set_index(["flightid", "k"])[["x", "y"]]
    lookup = {(i, k): (x, y) for (i, k), x, y in zip(hist.index, hist.x, hist.y)}
    with writer.saving(fig, str(out), dpi=100):
        for k in range(nframes):
            g = frames.get(k)
            if g is None:
                dots.set_offsets(np.empty((0, 2))); tails.set_segments([])
            else:
                dots.set_offsets(g[["x", "y"]].to_numpy()); dots.set_array(g.z.fillna(0).to_numpy(float))
                segs = []
                for i in g.flightid:
                    pts = [lookup[(i, j)] for j in range(k - TAIL, k + 1) if (i, j) in lookup]
                    segs.append(pts if len(pts) > 1 else pts * 2)
                tails.set_segments(segs); tails.set_array(g.z.fillna(0).to_numpy(float))
            t = start + pd.Timedelta(seconds=k * STEP)
            clock.set_text(f"{t:%Y-%m-%d  %H:%M}\n{0 if g is None else len(g):3d} aircraft" if EN else f"{t:%d.%m.%Y  %H:%M}\n{0 if g is None else len(g):3d} uçak")
            writer.grab_frame()
            if k % 480 == 0:
                print("frame", k, "/", nframes, flush=True)
    plt.close(fig)
    print("video", out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
