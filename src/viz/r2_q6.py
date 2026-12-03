#!/usr/bin/env python3
"""Q6 on the metric pipeline: figure of the three example pairs and their numbers (tables r2.q6_pairs and
r2.q6_examples, see sql/35_r2_q6.sql). Only pseudonymous ids appear in the outputs."""
from r2_common import *
import matplotlib.dates as mdates


def num(m):
    return f"{tr(m / 1000, 1)} km" if m >= 1000 else f"{tr(m, 1)} m"


def main():
    ex = q("""SELECT e.k, e.from_report1, e.fa, e.fb, a.anon_id AS a, b.anon_id AS b, p.mind_m, p.dt_cross_s,
                     p.overlap_s, p.x_x, p.x_y,
                     abs(valueAtTimestamp(a.baroalt, p.t_mind) - valueAtTimestamp(b.baroalt, p.t_mind)) AS baro_dz_m
              FROM r2.q6_examples e JOIN r2.q6_pairs p USING (fa, fb)
              JOIN r2.flights a ON a.flightid = e.fa JOIN r2.flights b ON b.flightid = e.fb ORDER BY e.k""")
    csv(ex.drop(columns=["fa", "fb", "x_x", "x_y"]), "q6_examples.csv")
    csv(q("""SELECT count(*) AS pairs, count(*) FILTER (WHERE mind_m > 10000) AS farther_than_10km,
                    count(dt_cross_s) AS single_crossing_point FROM r2.q6_pairs"""), "q6_summary.csv")
    plt.rcParams.update({"font.size": 10})
    fig, axs = plt.subplots(len(ex), 2, figsize=(8.4, 8.6), gridspec_kw={"width_ratios": [1, 1.25]})
    for i, r in enumerate(ex.itertuples()):
        tracks = geoq("""SELECT flightid, anon_id, ST_AsBinary(traj) g FROM r2.flights
                         WHERE flightid IN (%s, %s) ORDER BY flightid""", (int(r.fa), int(r.fb)))
        m = axs[i, 0]
        for (_, t), color in zip(tracks.iterrows(), (RED, BLUE)):
            gpd.GeoSeries([t.geometry], crs=CRS).plot(ax=m, color=color, lw=1.6, label=t.anon_id)
        if r.x_x == r.x_x:
            m.plot(r.x_x, r.x_y, "k*", ms=11, zorder=7, label="kesişim")
        minx, miny, maxx, maxy = tracks.total_bounds
        side = 1.15 * max(maxx - minx, maxy - miny)
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        m.set_xlim(cx - side / 2, cx + side / 2); m.set_ylim(cy - side / 2, cy + side / 2)
        basemap(m)
        m.legend(fontsize=7, loc="best")
        m.set_title(f"Çift {r.k}: {r.a} – {r.b}", fontsize=9)
        d = q("""SELECT getTimestamp(i) AS t, getValue(i) AS v FROM (
                   SELECT unnest(instants(a.trip <-> b.trip)) AS i FROM r2.flights a, r2.flights b
                   WHERE a.flightid = %s AND b.flightid = %s) s ORDER BY 1""", (int(r.fa), int(r.fb)))
        p = axs[i, 1]
        p.plot(pd.to_datetime(d.t, utc=True).dt.tz_convert(TZ), d.v.astype(float) / 1000, color="k")
        p.axhline(r.mind_m / 1000, color=RED, ls="--", lw=0.8)
        p.set_ylim(bottom=0)
        p.yaxis.set_major_formatter(comma)
        p.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=TZ))
        p.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
        p.set_ylabel("Yatay uzaklık (km)")
        if i == len(ex) - 1:
            p.set_xlabel("Yerel saat (UTC+3)")
        cross = f"{tr(r.dt_cross_s / 60)} dk" if r.dt_cross_s >= 60 else f"{tr(r.dt_cross_s)} s"
        dz = num(r.baro_dz_m) if r.baro_dz_m >= 1000 else f"{tr(r.baro_dz_m)} m"
        p.set_title(f"En az {num(r.mind_m)}; geçiş farkı {cross}; düşey fark {dz}", fontsize=9)
    fig.tight_layout()
    save(fig, "r2_q6_pairs.png")


if __name__ == "__main__":
    main()
