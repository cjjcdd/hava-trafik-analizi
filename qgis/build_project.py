#!/usr/bin/env python3
"""Build qgis/hava_trafik.qgz (PostGIS layers, styles, map themes, temporal animation) and render one PNG per theme.

    env -u PYTHONPATH QT_QPA_PLATFORM=offscreen /usr/bin/python3 qgis/build_project.py

Needs: sql/32_r2_qgis_views.sql applied and scripts/setup_qgis_access.sh run once (pg service "hava_trafik",
read-only role, password in ~/.pgpass). The project file contains no password.
"""
import sys
from pathlib import Path

from qgis.core import (QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsDataSourceUri,
                       QgsCoordinateReferenceSystem, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol,
                       QgsSingleSymbolRenderer, QgsCategorizedSymbolRenderer, QgsRendererCategory,
                       QgsGraduatedSymbolRenderer, QgsFeatureRequest, QgsRendererRange, QgsLayerTreeModel, QgsMapThemeCollection,
                       QgsMapSettings, QgsMapRendererParallelJob, QgsRectangle, QgsReferencedRectangle,
                       QgsVectorLayerTemporalProperties, QgsDateTimeRange, QgsPalLayerSettings, QgsTextFormat,
                       QgsVectorLayerSimpleLabeling, QgsBookmark, QgsTextBufferSettings, QgsInterval, QgsUnitTypes)
from qgis.PyQt.QtCore import QSize, QDateTime, QDate, QTime, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "figures/r2"
OUT = ROOT / "qgis/hava_trafik.qgz"
CRS = "EPSG:32635"

app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
project.setCrs(QgsCoordinateReferenceSystem(CRS))
project.setTitle("Istanbul Hava Trafik Analizi")
tree = project.layerTreeRoot()
layers = {}
problems = []


def pg(table, name, subset="", geom_type=None):
    uri = QgsDataSourceUri()
    uri.setConnection("hava_trafik", "", "", "")
    uri.setDataSource("qgis", table, "geom", subset, "id")
    uri.setSrid("32635")
    layer = QgsVectorLayer(uri.uri(False), name, "postgres")
    if not layer.isValid() or layer.featureCount() == 0:
        problems.append(f"{name}: valid={layer.isValid()} features={layer.featureCount() if layer.isValid() else '-'}")
    return layer


def add(group, key, layer, visible=False):
    project.addMapLayer(layer, False)
    node = group.addLayer(layer)
    node.setItemVisibilityChecked(visible)
    node.setExpanded(False)
    layers[key] = layer
    return layer


def line(color, width=0.2, style="solid", alpha=1.0):
    s = QgsLineSymbol.createSimple({"color": color, "width": str(width), "line_style": style})
    s.setOpacity(alpha)
    return s


def fill(color="0,0,0,0", outline="60,60,60,255", width=0.25, alpha=1.0, style="solid"):
    s = QgsFillSymbol.createSimple({"color": color, "outline_color": outline, "outline_width": str(width),
                                    "outline_style": style})
    s.setOpacity(alpha)
    return s


def marker(color, size=1.6, shape="circle", alpha=1.0, outline="no"):
    p = {"color": color, "size": str(size), "name": shape}
    p.update({"outline_style": "no"} if outline == "no" else {"outline_color": outline, "outline_width": "0.2"})
    s = QgsMarkerSymbol.createSimple(p)
    s.setOpacity(alpha)
    return s


def single(layer, symbol):
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def categorized(layer, field, items):
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(v, s, label) for v, s, label in items]))


RAMP = ["#fcffa4", "#f9c932", "#f98e09", "#dd513a", "#ac2f5e", "#6a176e", "#2b0b57"]


def graduated(layer, field, breaks, make, labels=None, colors=RAMP):
    ranges = []
    for i, (lo, hi) in enumerate(zip(breaks[:-1], breaks[1:])):
        label = labels[i] if labels else f"{lo:g} – {hi:g}"
        ranges.append(QgsRendererRange(lo, hi, make(colors[i % len(colors)]), label))
    layer.setRenderer(QgsGraduatedSymbolRenderer(field, ranges))


def label(layer, expression, size=9, bold=True):
    s = QgsPalLayerSettings()
    s.fieldName = expression
    s.isExpression = True
    f = QgsTextFormat()
    f.setFont(QFont("DejaVu Sans", size, QFont.Bold if bold else QFont.Normal))
    f.setSize(size)
    buf = QgsTextBufferSettings(); buf.setEnabled(True); buf.setSize(0.8); buf.setColor(QColor("white"))
    f.setBuffer(buf)
    s.setFormat(f)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
    layer.setLabelsEnabled(True)


def temporal(layer, start, end):
    t = layer.temporalProperties()
    t.setMode(QgsVectorLayerTemporalProperties.ModeFeatureDateTimeStartAndEndFromFields)
    t.setStartField(start)
    t.setEndField(end)
    t.setIsActive(True)


# ------------------------------------------------------------------ layers (top of the tree is drawn on top)
g_ref = tree.addGroup("1 Referans")
airports = add(g_ref, "airports", pg("airports", "Havalimanları"), True)
single(airports, marker("0,0,0,255", 3.2, "triangle")); label(airports, '"ident"', 10)
rings = add(g_ref, "rings", pg("airport_rings", "Havalimanı halkaları (10 / 30 / 40 km)"))
single(rings, fill(outline="70,70,70,255", width=0.25, style="dash"))
area = add(g_ref, "area", pg("study_area", "Analiz kutusu ve 10 km tampon"), True)
categorized(area, "ad", [("Analiz kutusu", fill(outline="31,78,121,255", width=0.8), "Analiz kutusu"),
                         ("Kutu + 10 km tampon", fill(outline="230,126,34,255", width=0.6, style="dash"), "10 km tampon")])

g_anim = tree.addGroup("2 Zaman animasyonu (Temporal Controller)")
for src, name in (("weekly", "Hareketli uçaklar — 27.06.2022"), ("live", "Hareketli uçaklar — en iyi canlı gün")):
    l = add(g_anim, f"anim_{src}", pg("segments", name, f"kaynak = '{src}'"))
    graduated(l, "irtifa_m", [-500, 600, 1500, 3000, 6000, 9000, 16000], lambda c: line(c, 1.0),
              ["< 600 m", "600 – 1.500", "1.500 – 3.000", "3.000 – 6.000", "6.000 – 9.000", "> 9.000 m"],
              ["#d73027", "#fc8d59", "#fee090", "#91bfdb", "#4575b4", "#313695"])
    temporal(l, "start_t", "end_t")

g_saf = tree.addGroup("3 Güvenlik (tDwithin)")
for src, tag in (("weekly", "27.06.2022"), ("live", "Kasım 2026")):
    for thr, tl in (("H5_V245", "5 NM / 245 m"), ("H3_V245", "3 NM / 245 m")):
        sub = f"kaynak = '{src}' AND thr = '{thr}' AND bolge <> 'suspect'"
        ln = add(g_saf, f"safl_{src}_{thr}", pg("safety_links", f"Bağlantı çizgisi {tl} — {tag}", sub))
        single(ln, line("20,20,20,255", 0.4))
        pt = add(g_saf, f"saf_{src}_{thr}", pg("safety_events", f"Aday yakınlaşma {tl} — {tag}", sub))
        categorized(pt, "bolge", [("terminal", marker("31,78,121,255", 2.0, alpha=0.75), "Terminal"),
                                  ("airspace", marker("230,126,34,255", 3.0, alpha=0.9, outline="0,0,0,255"), "Diğer hava sahası")])

g_cpa = tree.addGroup("3b CPA (Closest Point of Approach)")
for src, tag in (("weekly", "27.06.2022"),):
    for thr, tl, vis in (("H3_V245", "3 NM / 245 m", True), ("H5_V245", "5 NM / 245 m", False)):
        sub = f"kaynak = '{src}' AND thr = '{thr}'"
        tk = add(g_cpa, f"cpat_{src}_{thr}", pg("cpa_tracks", f"Yörüngeler (olay ±2 dk) {tl} — {tag}", f"kaynak = '{src}' AND thr = '{thr}'"), vis)
        categorized(tk, "rol", [("A", line("31,78,121,255", 0.5), "A uçağı"), ("B", line("230,126,34,255", 0.5), "B uçağı")])
        lk = add(g_cpa, f"cpal_{src}_{thr}", pg("cpa_links", f"CPA bağlantısı {tl} — {tag}", sub), vis)
        graduated(lk, "cpa_m", [0, 2500, 3500, 4500, 5600, 9300], lambda c: line(c, 1.0),
                  ["< 2.500 m", "2.500 – 3.500", "3.500 – 4.500", "4.500 – 5.600", "> 5.600 m"],
                  ["#4a0012", "#b2182b", "#ef6548", "#fdae6b", "#fdd49e"])      # yakın = koyu
        # uzak bağlantılar önce, en yakınlar üstte çizilir
        lk.renderer().setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause('"cpa_m"', False)]))
        lk.renderer().setOrderByEnabled(True)

g_noise = tree.addGroup("4 Gürültü (alçak irtifa)")
for src, tag in (("weekly", "27.06.2022"), ("live", "Kasım 2026")):
    gl = add(g_noise, f"grid_{src}", pg("noise_grid", f"Maruziyet ızgarası 1 km, < 1000 m — {tag}", f"kaynak = '{src}'"))
    top = 3000 if src == "weekly" else 20000
    graduated(gl, "ucak_saniye", [0, top / 300, top / 100, top / 30, top / 10, top / 3, 1e7],
              lambda c: fill(c, c, 0.0, 0.8), colors=RAMP[:6])
    for h in (1000, 2000):
        l = add(g_noise, f"noise_{src}_{h}", pg("noise", f"İlçe: < {h} m geçen uçuş/saat — {tag}",
                                                  f"kaynak = '{src}' AND esik_m = {h}"))
        graduated(l, "ucus_saat", [0, 0.1, 0.5, 1, 5, 15, 1000], lambda c: fill(c, "90,90,90,255", 0.2, 0.75),
                  colors=["#ffffcc", "#fed976", "#feb24c", "#fd8d3c", "#e31a1c", "#800026"])
        label(l, 'CASE WHEN "ucus_saat" >= 1 THEN "ilce" || \' \' || "ucus" END', 8, False)

g_heat = tree.addGroup("5 Isı haritaları (3 km)")
for src, tag, breaks in (("weekly", "27.06.2022", [0, 5, 15, 30, 60, 120, 240, 100000]),
                         ("live", "Kasım 2026", [0, 20, 60, 120, 240, 480, 960, 100000])):
    l = add(g_heat, f"heat_{src}", pg("heat_spatial", f"Mekânsal: uçuş/hücre — {tag}", f"kaynak = '{src}'"))
    graduated(l, "ucus", breaks, lambda c: fill(c, c, 0.0, 0.7))
    st = add(g_heat, f"heatst_{src}", pg("heat_spacetime", f"Zaman-uzamsal: hücre × saat — {tag}", f"kaynak = '{src}'"))
    graduated(st, "ortalama_ucus", [0, 0.5, 1, 2, 4, 8, 16, 10000], lambda c: fill(c, c, 0.0, 0.75))
    temporal(st, "t_from", "t_to")

g_clu = tree.addGroup("6 Koridor kümeleri")
pal = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#bcbd22", "#17becf"]
for src, tag in (("weekly", "27.06.2022"), ("live", "Kasım 2026")):
    l = add(g_clu, f"clu_{src}", pg("clusters", f"DBSCAN kalkış kümeleri — {tag}", f"kaynak = '{src}' AND tur = 'kalkış'"))
    categorized(l, "dbscan", [(-1, marker("130,130,130,255", 1.6, "cross2", outline="130,130,130,255"), "gürültü")] +
                [(i, marker(QColor(c).name(), 2.4), f"küme {i}") for i, c in enumerate(pal)])

g_cln = tree.addGroup("7 Temizlik: neyi çıkardık?")
for src, tag in (("weekly", "27.06.2022"), ("live", "Kasım 2026")):
    gap = add(g_cln, f"gap_{src}", pg("gaps", f"10 dk üstü boşluklar — {tag}", f"kaynak = '{src}'"))
    categorized(gap, "ayni_cagri_isareti", [(True, line("192,57,43,255", 0.7, "dash"), "aynı çağrı işareti (yalnız boşluk kuralı)"),
                                            (False, line("100,100,100,255", 0.15, alpha=0.35), "çağrı işareti de değişmiş")])
    rm = add(g_cln, f"rem_{src}", pg("removed", f"Silinen konumlar — {tag}", f"kaynak = '{src}'"))
    categorized(rm, "kural_no", [(3, marker("192,57,43,255", 1.4, alpha=0.6), "3 eski konum > 60 s"),
                                 (4, marker("0,0,0,255", 3.0, "cross2", outline="0,0,0,255"), "4 hız > 350 m/s"),
                                 (5, marker("0,0,0,255", 3.0, "square"), "5 irtifa aykırı"),
                                 (6, marker("108,52,131,255", 1.0, alpha=0.4), "6 yinelenen konum"),
                                 (7, marker("39,174,96,255", 3.5, "star"), "7 konum sıçraması")])

g_fl = tree.addGroup("8 Yörüngeler (öznitelik sorgusu)")
fw = add(g_fl, "flights_weekly", pg("flights", "Uçuş yörüngeleri — 27.06.2022", "kaynak = 'weekly'"), True)
single(fw, line("192,57,43,255", 0.15, alpha=0.35))
fl = add(g_fl, "flights_live", pg("flights", "Uçuş yörüngeleri — Kasım 2026", "kaynak = 'live'"))
single(fl, line("31,78,121,255", 0.1, alpha=0.2))
for l in (fw, fl):
    l.setMapTipTemplate("<b>[% \"ucus\" %]</b> [% \"cagri_isareti\" %]<br>[% \"baslangic\" %]<br>"
                        "[% \"uzunluk_km\" %] km, [% \"sure_dk\" %] dk<br>[% \"olaylar\" %]")
    l.setDisplayExpression('"ucus"')
dist = add(g_ref, "districts", pg("districts", "İlçe sınırları"))
single(dist, fill(outline="130,130,130,255", width=0.15)); label(dist, '"ilce"', 7, False)

base = QgsRasterLayer("type=xyz&url=https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/"
                      "MapServer/tile/%7Bz%7D/%7By%7D/%7Bx%7D&zmax=16&zmin=0", "Altlık: Esri World Light Gray (© Esri)", "wms")
if not base.isValid():
    problems.append("basemap invalid")
add(tree.addGroup("9 Altlık"), "base", base, True)

# ------------------------------------------------------------------ extents, bookmarks, time range
ext = layers["area"].extent(); ext.scale(1.03)
city = QgsRectangle(600000, 4505000, 725000, 4600000)
project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, project.crs()))
for name, rect in (("Tüm analiz alanı", ext), ("İstanbul ve iki havalimanı", city),
                   ("LTFM yaklaşma", QgsRectangle(635000, 4535000, 690000, 4590000)),
                   ("LTFJ yaklaşma", QgsRectangle(670000, 4505000, 730000, 4550000))):
    b = QgsBookmark(); b.setName(name); b.setExtent(QgsReferencedRectangle(rect, project.crs()))
    project.bookmarkManager().addBookmark(b)


def dt(y, mo, d, h, mi=0):
    return QDateTime(QDate(y, mo, d), QTime(h, mi), Qt.UTC)


# local (Istanbul) time: the 00-24 h UTC sample runs from 27 June 03:00 to 28 June 03:00
project.timeSettings().setTemporalRange(QgsDateTimeRange(dt(2022, 6, 27, 3), dt(2022, 6, 28, 3)))
project.timeSettings().setTimeStep(1)
project.timeSettings().setTimeStepUnit(QgsUnitTypes.TemporalMinutes)

# ------------------------------------------------------------------ map themes (presets) + rendered images
BASE = ["base", "area", "airports"]
themes = [
    ("01 Çalışma alanı", BASE + ["rings"], ext, None),
    ("02 Yörüngeler", BASE + ["flights_weekly"], ext, None),
    ("03 Animasyon anı 14.00", BASE + ["anim_weekly"], city, (dt(2022, 6, 27, 14), dt(2022, 6, 27, 14, 8))),
    ("04 Temizlik - boşluklar", BASE + ["gap_weekly"], ext, None),
    ("05 Temizlik - silinen konumlar", BASE + ["rem_weekly"], city, None),
    ("06 Güvenlik 5NM", ["base", "rings", "airports", "safl_weekly_H5_V245", "saf_weekly_H5_V245"], city, None),
    ("07 Gürültü ilçeler", ["base", "noise_weekly_1000", "airports"], city, None),
    ("08 Gürültü ızgarası", ["base", "districts", "grid_weekly", "airports"], city, None),
    ("09 Isı haritası mekânsal", ["base", "heat_weekly", "airports"], ext, None),
    ("10 Isı haritası 08-09", ["base", "heatst_weekly", "airports"], ext, (dt(2026, 11, 1, 8, 1), dt(2026, 11, 1, 8, 59))),
    ("11 Kalkış koridorları", ["base", "rings", "airports", "flights_weekly", "clu_weekly"], city, None),
    ("12 CPA: 158 olay (3 NM, 245 m)", ["base", "airports", "cpat_weekly_H3_V245", "cpal_weekly_H3_V245"], city, None),
    ("13 CPA: LTFM yaklaşma hattı", ["base", "airports", "cpat_weekly_H3_V245", "cpal_weekly_H3_V245"], QgsRectangle(631000, 4535000, 672500, 4565000), None),
]
model = QgsLayerTreeModel(tree)
for name, keys, extent, trange in themes:
    for key, l in layers.items():
        tree.findLayer(l.id()).setItemVisibilityChecked(key in keys)
    project.mapThemeCollection().insert(name, QgsMapThemeCollection.createThemeFromCurrentState(tree, model))
for key, l in layers.items():
    tree.findLayer(l.id()).setItemVisibilityChecked(key in themes[1][1])

if not project.write(str(OUT)):
    problems.append("project write failed")

FIG.mkdir(parents=True, exist_ok=True)
for name, keys, extent, trange in themes:
    ms = QgsMapSettings()
    visible = [n.layer() for n in tree.findLayers() if n.layer() in [layers[k] for k in keys]]
    ms.setLayers(visible)
    ms.setDestinationCrs(project.crs())
    ms.setTransformContext(project.transformContext())
    ms.setOutputSize(QSize(1800, 1300))
    ms.setOutputDpi(150)
    ms.setExtent(extent)
    ms.setBackgroundColor(QColor("white"))
    if trange:
        ms.setIsTemporal(True)
        ms.setTemporalRange(QgsDateTimeRange(*trange))
    job = QgsMapRendererParallelJob(ms)
    job.start(); job.waitForFinished()
    img = job.renderedImage()
    painter = QPainter(img)
    painter.setPen(QColor("black")); painter.setFont(QFont("DejaVu Sans", 11, QFont.Bold))
    painter.drawText(14, 26, name[3:])
    painter.setFont(QFont("DejaVu Sans", 7))
    painter.drawText(14, img.height() - 10, "QGIS " + "· Altlık © Esri")
    painter.end()
    fname = f"qgis_{name[:2]}.png"
    img.save(str(FIG / fname))
    errs = [e.message for e in job.errors()]
    print(f"rendered {fname}: {name} ({len(visible)} layers){' ERRORS ' + str(errs[:2]) if errs else ''}")

print("layers:", len(layers))
for key, l in layers.items():
    if l.type() == 0:
        print(f"  {key:22s} {l.featureCount():>8d}  {l.name()}")
print("PROBLEMS:", problems if problems else "none")
print("saved", OUT)
app.exitQgis()
sys.exit(1 if problems else 0)
