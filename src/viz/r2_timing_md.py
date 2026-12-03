#!/usr/bin/env python3
"""Write results/r2/timing_tables.md (the three run-time tables of the report) from the benchmark CSV files."""
import pandas as pd
from r2_common import RES, tr


def ms(v):
    return f"{tr(v / 1000, 1)} s" if v >= 1000 else f"{tr(v)} ms"


def conditions(d):
    runs = sorted(int(v) for v in d.runs.dropna().unique())
    note = " **GEÇİCİ**" if d.provisional.any() else ""
    return (f"tekrar: {', '.join(map(str, runs))}; yük ortalaması {tr(d.load1.min(), 1)}–{tr(d.load1.max(), 1)}, "
            f"{int(d.cores.iloc[0])} çekirdek;{note}")


def selfjoin():
    f = pd.read_csv(RES / "selfjoin_funnel.csv")

    def row(path, step):
        return f[(f.path == path) & (f.step == step)]

    def cell(path, step, gist):
        x = row(path, step)
        x = x[x.gist == gist]
        return ms(x.ms_median.iloc[0]) if len(x) else "—"

    def pairs(path, step):
        return tr(row(path, step).pairs.iloc[0])

    t = [f"### Self-join (yeni veri hattı, 2022; {conditions(f)})", "",
         "| Adım | Çift | GiST açık | GiST kapalı |", "|---|---|---|---|"]
    for label, path, step in (("Tüm çiftler (yalnız sayım)", "2B", 0), ("+ rota kutusu", "2B", 1),
                              ("+ zaman örtüşmesi", "2B", 2), ("+ ST_Intersects", "2B", 3),
                              ("Uzay-zaman kutusu (`trip && trip`)", "uzay-zaman", 1),
                              ("+ ST_Intersects", "uzay-zaman", 2)):
        t.append(f"| {label} | {pairs(path, step)} | {cell(path, step, 'on')} | {cell(path, step, 'off')} |")
    exact = row("2B", 9).ms_median.iloc[0]
    naive = f[f.path == "süzgeçsiz"].sort_values("estimated").iloc[0]
    how = "20.000 çiftlik örneklemden *tahmin*" if naive.estimated else "tam koşu"
    t += ["", f"En yakın yaklaşma: süzgeçli tek sorgu **{ms(exact)}**; süzgeçsiz **{ms(naive.ms_median)}** ({how}) → "
              f"yaklaşık **{tr(naive.ms_median / exact)} kat**."]
    on, off = row("uzay-zaman", 1).query("gist == 'on'"), row("uzay-zaman", 1).query("gist == 'off'")
    if len(on) and len(off):
        t.append(f"Uzay-zaman kutusu adımında indeksle yaklaşık {tr(off.ms_median.iloc[0] / on.ms_median.iloc[0])} kat hızlı.")
    return t


def multibox():
    m = pd.read_csv(RES / "multibox.csv")
    t = ["", f"### Yörünge başına çok kutu (güvenlik self-join'i; {conditions(m)})", "",
         "| k | Aday çift | Gerçek çift | Aday üretme | Aday + `eDwithin` |", "|---|---|---|---|---|"]
    t += [f"| {r.boxes_per_trip} | {tr(r.candidates)} | {tr(r.true_pairs)} | {ms(r.ms_median)} | {ms(r.total_ms_median)} |"
          for r in m.itertuples()]
    return t


def geog():
    g = pd.read_csv(RES / "bench_geog_geom.csv")
    t = ["", f"### `tgeompoint` (32635) ↔ `tgeogpoint` (aynı anlar; {conditions(g)})", "",
         "| İşlem | tgeompoint | tgeogpoint | Oran | Sonuç (iki tip) |", "|---|---|---|---|---|"]
    for name in dict.fromkeys(g.test):
        a = g[(g.test == name) & g.type.str.startswith("tgeom")].iloc[0]
        b = g[(g.test == name) & g.type.str.startswith("tgeog")].iloc[0]
        t.append(f"| {name} | {ms(a.ms_median)} | {ms(b.ms_median)} | {tr(b.ms_median / a.ms_median, 1)}× | "
                 f"{tr(a.value)} / {tr(b.value)} |")
    return t


if __name__ == "__main__":
    out = RES / "timing_tables.md"
    out.write_text("\n".join(selfjoin() + multibox() + geog()) + "\n", encoding="utf-8")
    print("written", out)
