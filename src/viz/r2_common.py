"""Shared helpers of the Report 2 figures: database access, projected basemap, Turkish number format."""
import os, sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingest"))
import numpy as np, pandas as pd, geopandas as gpd, shapely
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from shapely import wkb
import contextily as ctx
from common import connect, ROOT

CRS, TZ = 32635, "Europe/Istanbul"
FIG, RES = ROOT / "figures/r2", ROOT / "results/r2"
FIG.mkdir(parents=True, exist_ok=True)
RES.mkdir(parents=True, exist_ok=True)
SRC_TR = {"weekly": "27 Haziran 2022 (haftalık örnek, 10 s)", "live": "Kasım 2026 (canlı toplayıcı, 30 s)"}
AP_TR = {"LTFM": "İstanbul Havalimanı (LTFM)", "LTFJ": "Sabiha Gökçen (LTFJ)"}
BLUE, ORANGE, RED, GREY = "#1f4e79", "#e67e22", "#c0392b", "#7f8c8d"
plt.rcParams.update({"figure.dpi": 100, "savefig.dpi": 250, "font.size": 9, "axes.grid": False})
comma = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))
_conn = None


def tr(v, nd=0):
    """1234567.8 -> '1.234.567,8' (Turkish thousands / decimal separators)."""
    return f"{v:,.{nd}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def q(sql, params=None):
    """Query -> DataFrame (numeric -> float). Geometry columns must be wrapped in ST_AsBinary() and named g*."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = connect()
    with _conn.cursor() as c:
        c.execute(sql, params)
        df = pd.DataFrame(c.fetchall(), columns=[d.name for d in c.description])
    for col in df.columns:
        if len(df) and df[col].dtype == object and type(df[col].dropna().iloc[0] if df[col].notna().any() else None).__name__ == "Decimal":
            df[col] = df[col].astype(float)
    return df


def geo(df, col="g"):
    geoms = [None if x is None else wkb.loads(bytes(x)) for x in df[col]]
    return gpd.GeoDataFrame(df.drop(columns=[col]), geometry=gpd.GeoSeries(geoms, index=df.index), crs=CRS)


def geoq(sql, params=None):
    return geo(q(sql, params))


_box = _air = None


def box():
    global _box
    if _box is None:
        r = q("SELECT ST_AsBinary(box) b, ST_AsBinary(buffered) f FROM r2.study_area")
        _box = (wkb.loads(bytes(r.b[0])), wkb.loads(bytes(r.f[0])))
    return _box[0]


def buffered():
    box()
    return _box[1]


def airports():
    global _air
    if _air is None:
        _air = q("SELECT ident, ST_X(pt) x, ST_Y(pt) y, elev_m FROM public.airportzone ORDER BY ident")
    return _air


def mark_airports(ax, **kw):
    for _, r in airports().iterrows():
        ax.plot(r.x, r.y, marker="^", color="k", ms=6, zorder=8, ls="none")
        ax.annotate(r.ident, (r.x, r.y), xytext=(4, 4), textcoords="offset points", fontsize=7, weight="bold", zorder=8)


def frame(ax, geom=None, pad=0.0):
    minx, miny, maxx, maxy = (geom if geom is not None else box()).bounds
    ax.set_xlim(minx - pad, maxx + pad)
    ax.set_ylim(miny - pad, maxy + pad)


def basemap(ax, attribution=True):
    ax.set_aspect("equal")
    try:
        ctx.add_basemap(ax, crs=CRS, source=ctx.providers.Esri.WorldGrayCanvas,
                        attribution=("Basemap: Esri World Gray Canvas" if os.environ.get("FIG_LANG") == "en" else "Altlık: Esri World Gray Canvas") if attribution else False, attribution_size=5)
    except Exception as exc:  # figures must not silently lose their basemap
        print("WARNING basemap failed:", exc)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")


def scalebar(ax, km=50, right=False):
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    x, y = x0 + 0.05 * (x1 - x0), y0 + 0.07 * (y1 - y0)
    if right:
        x = x1 - 0.05 * (x1 - x0) - km * 1000
    ax.plot([x, x + km * 1000], [y, y], color="k", lw=2.5, zorder=9)
    ax.annotate(f"{km} km", (x + km * 500, y), xytext=(0, 4), textcoords="offset points", ha="center", fontsize=7, zorder=9)


def save(fig, name):
    fig.savefig(FIG / name, bbox_inches="tight")
    plt.close(fig)
    print("fig", name, flush=True)


def csv(df, name):
    df.to_csv(RES / name, index=False)
    print("csv", name, len(df), flush=True)
