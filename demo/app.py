#!/usr/bin/env python3
"""Hava Trafik Analizi: interaktif demo (Gradio).

    python3 -m venv .venv-demo && .venv-demo/bin/pip install -r demo/requirements-demo.txt
    .venv-demo/bin/python demo/app.py            # http://127.0.0.1:7860

Veritabanı gerekmez. Yalnızca toplu sonuçlar ve anonim (U#####) CPA olay ölçütleri kullanılır (demo/data/demo_data.json);
ham OpenSky satırları, mutlak konum, tam yörünge, çağrı işareti, ICAO24 ve GADM geometrisi yoktur
(olay başına yalnızca CPA orta noktasına göre göreli konum parçaları vardır).
"""
import json, math, os, re, sqlite3, sys, time
from pathlib import Path

import gradio as gr
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import project_info as PI  # noqa: E402
from core import NM, Aircraft, classify_movement, cpa, cpa_events  # noqa: E402

DATA = json.loads((HERE / "data" / "demo_data.json").read_text(encoding="utf-8"))
T = {k: pd.DataFrame(v["rows"], columns=v["columns"]) for k, v in DATA["tables"].items()}
CPA = DATA["cpa"]
THR_LABEL = {"H3_V245": "3 NM ve 245 m", "H5_V245": "5 NM ve 245 m"}

# ------------------------------------------------------------------ genel bakış
def tr(x):
    return f"{int(x):,}".replace(",", ".")


def project_md():
    fu = T["safety_funnel"]
    w = fu[fu.source == "weekly"].iloc[0]
    eu = T["eurocontrol_compare"]
    n_cpa = sum(1 for e in CPA if e["thr"] == "H3_V245")
    flow = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in PI.FLOW)
    cards = (f"- **{tr(w.flights_in_box)}** uçuş parçası (2022, kutu içi); **{tr(w.all_pairs)}** olası uçak çifti, süzgeçlerle **{tr(w.ever_within_5nm)}** çifte iner\n"
             f"- **{n_cpa}** aday yakınlaşma (3 NM, 245 m)\n- `|=|` ile PostGIS CPA farkı (olay penceresi): **< 0,0001 m**\n"
             f"- Q3 sayıları EUROCONTROL IFR sayılarının **%{eu.q3_pct.min():.0f}–{eu.q3_pct.max():.0f}**'i (havalimanı ve yöne göre)\n"
             "- **196** elle etiketli kart; SQL kalkış duyarlılığı 0,85, iniş 0,91")
    return (f"# Hava Trafik Analizi: demo\n\n{PI.SUMMARY}\n\n### Sistem baştan sona\n\n| Adım | Ne yapılıyor | Rapor |\n|---|---|---|\n{flow}\n\n"
            f"### Sayılarla\n\n{cards}\n\n### Finalde eklenen veya yenilenen\n\n" + "\n".join(f"- {x}" for x in PI.NEW_IN_FINAL) +
            "\n\n> Aday yakınlaşmalar ADS-B tabanlı adaylardır, **ihlal tespiti değildir**. Hesaplayıcılar sabit hızlı doğrusal hareket varsayar; raporun SQL işlevleri gerçek yörünge üzerinde çalışır "
            "(MobilityDB `nearestApproachDistance` ile 30 rastgele çiftte fark 0,000 m, `demo/test_core.py`). Veri: OpenSky Network (27 Haziran 2022 haftalık örnek, Kasım 2026 canlı toplama; canlı kapsama yaklaşık 83 saat). "
            "Uçaklar yalnız takma kimlikle görünür; mutlak konum ve ham yörünge yoktur, yalnızca olay başına CPA'ya göre göreli konum parçaları vardır.")


def _hour_chart(source, ident):
    d = T["peak_hours"]
    d = d[(d.source == source) & (d.ident == ident)].sort_values("local_hour")
    f = go.Figure()
    f.add_bar(x=d.local_hour, y=d.dep, name="Kalkış")
    f.add_bar(x=d.local_hour, y=d.arr, name="İniş")
    f.update_layout(barmode="group", title=f"{ident}: saatlik ortalama kalkış ve iniş ({'2022 haftalık' if source == 'weekly' else '2026 canlı'})",
                    xaxis_title="Yerel saat", yaxis_title="Ortalama hareket / saat", height=420, margin=dict(t=50))
    return f


def q3(source, ident):
    tot = T["events_totals"]
    tot = tot[(tot.source == source) & (tot.ident == ident)]
    return _hour_chart(source, ident), tot, T["eurocontrol_compare"]


# ------------------------------------------------------------------ CPA olayları
def cpa_table(thr):
    rows = [e for e in CPA if e["thr"] == thr]
    return pd.DataFrame([dict(olay=e["id"], A=e["a"], B=e["b"], saat=e["t"], alan=e["area"], cpa_m=e["cpa_m"], dikey_fark_m=e["dz_m"], sure_s=e["dur_s"]) for e in rows])


def cpa_choices(thr):
    rows = [e for e in CPA if e["thr"] == thr]
    return gr.update(choices=[(f"{e['id']} | {e['a']}–{e['b']} | {e['t']} | CPA {e['cpa_m']} m | dz {e['dz_m']} m", e["id"]) for e in rows],
                     value=rows[0]["id"] if rows else None), cpa_table(thr), f"{len(rows)} olay"


def cpa_overview(thr):
    rows = [e for e in CPA if e["thr"] == thr]
    f = go.Figure()
    for area, colr in (("terminal", "#c0392b"), ("airspace", "#2c6fbb")):
        r = [e for e in rows if e["area"] == area]
        if r:
            f.add_scatter(x=[e["cpa_m"] for e in r], y=[e["dz_m"] for e in r], mode="markers", name=area, marker=dict(color=colr, size=7, opacity=0.7),
                          text=[f"olay {e['id']}: {e['a']}–{e['b']} {e['t']}" for e in r], hoverinfo="text+x+y")
    f.update_layout(title=f"Tüm aday olaylar ({len(rows)}): CPA uzaklığı ve CPA anındaki düşey fark", xaxis_title="CPA uzaklığı (m)", yaxis_title="Düşey fark (m)", height=380, margin=dict(t=50))
    return f


def cpa_event(eid):
    e = next((x for x in CPA if x["id"] == eid), None)
    if e is None:
        return go.Figure(), ""
    s = e["s"]
    t = [p[0] for p in s]
    h = [p[1] for p in s]
    dz = [p[2] for p in s]
    hn, vn = (3 * NM, 245) if e["thr"] == "H3_V245" else (5 * NM, 245)
    f = make_subplots(rows=1, cols=2, column_widths=[0.55, 0.45], subplot_titles=("Uzaklık ve düşey fark (CPA anına göre süre)", "Göreli plan görünümü (CPA orta noktasına göre)"))
    f.add_scatter(x=t, y=h, name="Yatay uzaklık (m)", line=dict(color="#c0392b"), row=1, col=1)
    f.add_scatter(x=t, y=dz, name="Düşey fark (m)", line=dict(color="#7f8c8d"), row=1, col=1)
    f.add_hline(y=hn, line_dash="dot", line_color="#c0392b", annotation_text=f"{hn/NM:.0f} NM", row=1, col=1)
    f.add_hline(y=vn, line_dash="dot", line_color="#7f8c8d", annotation_text="245 m", row=1, col=1)
    f.add_vline(x=0, line_dash="dash", line_color="black", row=1, col=1)
    f.add_vrect(x0=e["w0"], x1=e["w1"], fillcolor="#2c6fbb", opacity=0.10, line_width=0, row=1, col=1, annotation_text="olay penceresi", annotation_position="top left")
    f.add_scatter(x=[p[3] for p in s], y=[p[4] for p in s], mode="lines+markers", name=e["a"], line=dict(color="#2c6fbb"), row=1, col=2)
    f.add_scatter(x=[p[5] for p in s], y=[p[6] for p in s], mode="lines+markers", name=e["b"], line=dict(color="#e8912d"), row=1, col=2)
    k = min(range(len(s)), key=lambda i: abs(s[i][0]))
    f.add_scatter(x=[s[k][3], s[k][5]], y=[s[k][4], s[k][6]], mode="lines", name="CPA bağlantısı", line=dict(color="#c0392b", width=3), row=1, col=2)
    f.update_xaxes(title_text="s", row=1, col=1)
    f.update_xaxes(title_text="doğu (m)", row=1, col=2)
    f.update_yaxes(title_text="m", row=1, col=1)
    f.update_yaxes(title_text="kuzey (m)", scaleanchor="x2", row=1, col=2)
    f.update_layout(height=480, margin=dict(t=60), legend=dict(orientation="h", y=-0.2))
    info = (f"**Olay {e['id']}** ({THR_LABEL[e['thr']]}, {e['area']}): {e['a']} ve {e['b']}, yerel saat {e['t']}. "
            f"CPA uzaklığı **{e['cpa_m']} m** ({e['cpa_m']/NM:.2f} NM), CPA anında düşey fark **{e['dz_m']} m**, olay süresi {e['dur_s']} s, "
            f"irtifalar {e['za']} / {e['zb']} m. Bu bir ihlal değil, aday olaydır.\n\n"
            "*CPA, mavi gölgeli olay penceresi içinde hesaplanmıştır (iki eşiğin birlikte sağlandığı dönem). Pencere dışında uzaklık daha küçük olabilmektedir.*")
    return f, info


# ------------------------------------------------------------------ CPA hesaplayıcı
PRESETS = {
    "Karşılıklı yaklaşma, aynı irtifa": (-20000, 0, 9000, 200, 90, 0, 20000, 0, 9000, 200, 270, 0),
    "Kesişen rotalar, 600 m düşey ayrım": (-15000, -15000, 9000, 220, 45, 0, 15000, -15000, 9600, 220, 315, 0),
    "Yakın ama düşeyde ayrık (1500 m)": (-20000, 1000, 9000, 200, 90, 0, 20000, -1000, 10500, 200, 270, 0),
    "Paralel rota, 4 NM": (0, 0, 9000, 220, 0, 0, 7408, 0, 9000, 220, 0, 0),
}


def load_preset(name):
    return list(PRESETS[name])


def run_cpa(ax, ay, az, av, ah, avz, bx, by, bz, bv, bh, bvz, h_nm, v_m, win):
    a, b = Aircraft(ax, ay, az, av, ah, avz), Aircraft(bx, by, bz, bv, bh, bvz)
    r = cpa_events(a, b, h_nm * NM, v_m, win)
    ts = list(range(int(win) + 1))
    pa, pb = [a.at(t) for t in ts], [b.at(t) for t in ts]
    hh = [math.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(pa, pb)]
    dd = [abs(p[2] - q[2]) for p, q in zip(pa, pb)]
    f = make_subplots(rows=1, cols=2, subplot_titles=("Uzaklık ve düşey fark", "Plan görünümü"))
    f.add_scatter(x=ts, y=hh, name="Yatay uzaklık (m)", line=dict(color="#c0392b"), row=1, col=1)
    f.add_scatter(x=ts, y=dd, name="Düşey fark (m)", line=dict(color="#7f8c8d"), row=1, col=1)
    f.add_hline(y=h_nm * NM, line_dash="dot", line_color="#c0392b", row=1, col=1)
    f.add_hline(y=v_m, line_dash="dot", line_color="#7f8c8d", row=1, col=1)
    f.add_vline(x=r["t_cpa"], line_dash="dash", line_color="black", row=1, col=1)
    f.add_scatter(x=[p[0] for p in pa], y=[p[1] for p in pa], name="A", line=dict(color="#2c6fbb"), row=1, col=2)
    f.add_scatter(x=[p[0] for p in pb], y=[p[1] for p in pb], name="B", line=dict(color="#e8912d"), row=1, col=2)
    ca, cb = a.at(r["t_cpa"]), b.at(r["t_cpa"])
    f.add_scatter(x=[ca[0], cb[0]], y=[ca[1], cb[1]], name="CPA", mode="lines+markers", line=dict(color="#c0392b", width=3), row=1, col=2)
    f.update_xaxes(title_text="s", row=1, col=1)
    f.update_xaxes(title_text="doğu (m)", row=1, col=2)
    f.update_yaxes(scaleanchor="x2", title_text="kuzey (m)", row=1, col=2)
    f.update_layout(height=460, margin=dict(t=50), legend=dict(orientation="h", y=-0.2))
    if r["is_event"]:
        verdict = f"**Aday olay.** Her iki ölçüt {r['t_start']}–{r['t_end']} s arasında birlikte sağlanmaktadır (süre {r['duration_s']} s)."
    elif r["horizontal_only"]:
        verdict = "**Aday olay değil.** Yatay ölçüt sağlanmaktadır, ancak düşey ayrım yeterlidir. Yalnızca yatay yakınlık çatışma çıkarımı için yeterli değildir."
    else:
        verdict = "**Aday olay değil.** Yatay uzaklık eşiğin altına inmemektedir."
    return f, (f"CPA anı **{r['t_cpa']:.0f} s**, yatay uzaklık **{r['cpa_h_m']:.0f} m** ({r['cpa_h_m']/NM:.2f} NM), CPA anında düşey fark **{r['dz_at_cpa_m']:.0f} m**.\n\n{verdict}")


# ------------------------------------------------------------------ kalkış/iniş kuralı
def run_move(text, a_m, g_m):
    try:
        pts = [tuple(float(x) for x in re.split(r"[,;\s]+", ln.strip())[:2]) for ln in text.strip().splitlines() if ln.strip()]
        t, z = [p[0] for p in pts], [p[1] for p in pts]
        res = classify_movement(t, z, a_m, g_m)
    except Exception as ex:  # noqa: BLE001
        return go.Figure(), f"Girdi okunamadı: {ex}"
    f = go.Figure(go.Scatter(x=t, y=z, mode="lines+markers", line=dict(color="#2c6fbb")))
    f.add_hline(y=a_m, line_dash="dot", line_color="#c0392b", annotation_text=f"A = {a_m:.0f} m")
    f.update_layout(xaxis_title="Süre (s)", yaxis_title="Alan kotundan yükseklik (m)", height=380, margin=dict(t=30))
    exp = {"DEP": "kalkış", "ARR": "iniş", "DEP+ARR": "hem kalkış hem iniş", "none": "kalkış veya iniş yok"}[res]
    return f, f"Kural kararı: **{res}** ({exp})."


# ------------------------------------------------------------------ diğer sekmeler
def noise(source, h):
    d = T["noise_districts"]
    d = d[(d.source == source) & (d.h_m == h)].sort_values("flights", ascending=False).head(15)
    f = go.Figure()
    for col, nm in (("day", "Gündüz"), ("evening", "Akşam"), ("night", "Gece")):
        f.add_bar(y=d.name, x=d[col], name=nm, orientation="h")
    f.update_layout(barmode="stack", yaxis=dict(autorange="reversed"), height=520, margin=dict(t=40),
                    title=f"{h:.0f} m altındaki geçişler (uçuş sayısı)", xaxis_title="Uçuş")
    return f, d[["name", "province", "flights", "dep", "arr", "flights_per_hour"]]


SQL_DB = sqlite3.connect(":memory:", check_same_thread=False)
for _k, _df in T.items():
    _df.to_sql(_k, SQL_DB, index=False)
_pc = pd.DataFrame([dict(olay=e["id"], esik=e["thr"], alan=e["area"], a=e["a"], b=e["b"], saat=e["t"], cpa_m=e["cpa_m"], dz_m=e["dz_m"], sure_s=e["dur_s"], za=e["za"], zb=e["zb"]) for e in CPA])
_pc.to_sql("cpa_olaylari", SQL_DB, index=False)
SQL_DB.execute("PRAGMA query_only = ON")
EXAMPLES = ["SELECT esik, alan, COUNT(*) AS olay, ROUND(AVG(cpa_m)) AS ort_cpa_m FROM cpa_olaylari GROUP BY esik, alan",
            "SELECT * FROM cpa_olaylari WHERE esik='H3_V245' ORDER BY cpa_m LIMIT 10",
            "SELECT source, ident, kind, events FROM events_totals ORDER BY source, ident, kind",
            "SELECT name FROM sqlite_master WHERE type='table'"]


def run_sql(q):
    q = (q or "").strip().rstrip(";")
    if not re.match(r"(?is)^(select|with|pragma\s+table_info)\b", q) or ";" in q:
        return pd.DataFrame({"hata": ["Yalnızca tek bir SELECT sorgusu çalıştırılabilir."]})
    try:
        t0 = time.time()
        SQL_DB.set_progress_handler(lambda: 1 if time.time() - t0 > 3 else 0, 10000)  # 3 s üst sınır
        cur = SQL_DB.execute(q)
        rows = cur.fetchmany(500)
        return pd.DataFrame(rows, columns=[c[0] for c in cur.description])
    except Exception as ex:  # noqa: BLE001
        return pd.DataFrame({"hata": [str(ex)]})


def build():
    with gr.Blocks(title="Hava Trafik Analizi demo") as demo:
        with gr.Tab("Proje"):
            gr.Markdown(project_md())
        with gr.Tab("Hoca notları"):
            gr.Markdown("2. ara rapordaki notlar ve karşılıkları. Bölüm numaraları final raporunundur.")
            gr.Dataframe(pd.DataFrame(PI.NOTES, columns=["Not", "Yapılan", "Bölüm", "Durum"]), wrap=True)
        with gr.Tab("ST-SQL"):
            gr.Markdown("Projedeki gerçek ST-SQL'den kısaltılmış parçalar (kimlik içeren sütunlar çıkarıldı). Tamamı depoda.")
            for title, f, code in PI.SQL:
                gr.Markdown(f"#### {title}  \n`{f}`")
                gr.Code(code, language="sql", interactive=False)
        with gr.Tab("Kalkış ve iniş"):
            with gr.Row():
                s = gr.Dropdown([("2022 haftalık örnek", "weekly"), ("2026 canlı veri", "live")], value="weekly", label="Veri")
                i = gr.Dropdown(["LTFM", "LTFJ"], value="LTFM", label="Havalimanı")
            plot = gr.Plot()
            tot = gr.Dataframe(label="Olay sayıları (Q3)")
            eu = gr.Dataframe(label="EUROCONTROL IFR sayılarıyla karşılaştırma (27 Haziran 2022)")
            for c in (s, i):
                c.change(q3, [s, i], [plot, tot, eu])
            demo.load(q3, [s, i], [plot, tot, eu])
        with gr.Tab("CPA olayları"):
            thr = gr.Dropdown([(v, k) for k, v in THR_LABEL.items()], value="H3_V245", label="Ölçüt (yatay ve düşey eşik)")
            cnt = gr.Markdown()
            gr.Markdown("**Tüm adaylar tek haritada** (3 NM / 245 m ölçütü, 158 olay; renk CPA uzaklığı, sağ üstte yakınlaştırılmış kesit). Bir olayı aşağıdan seçince ayrıntısı açılır.")
            gr.Image(str(HERE / "assets" / "cpa_overview.png"), show_label=False, height=640)
            ovf = gr.Plot()
            tbl = gr.Dataframe(label="Tüm aday olaylar (CPA uzaklığına göre sıralı)")
            ev = gr.Dropdown(label="Olay seç")
            fig = gr.Plot()
            inf = gr.Markdown()
            thr.change(cpa_choices, thr, [ev, tbl, cnt])
            thr.change(cpa_overview, thr, ovf)
            ev.change(cpa_event, ev, [fig, inf])
            demo.load(cpa_choices, thr, [ev, tbl, cnt])
            demo.load(cpa_overview, thr, ovf)
        with gr.Tab("CPA hesaplayıcı"):
            gr.Markdown("İki uçak için sabit hızlı doğrusal hareket. Konum metre cinsinden (doğu x, kuzey y), yön derece (0 = kuzey), düşey hız m/s.")
            pre = gr.Dropdown(list(PRESETS), value=list(PRESETS)[0], label="Hazır örnek")
            comps = []
            for nm in ("A", "B"):
                with gr.Row():
                    for lab, val in (("x", 0), ("y", 0), ("z (m)", 9000), ("hız (m/s)", 200), ("yön (°)", 0), ("düşey hız", 0)):
                        comps.append(gr.Number(value=val, label=f"{nm} {lab}"))
            with gr.Row():
                hn = gr.Number(value=3, label="Yatay eşik (NM)")
                vm = gr.Number(value=245, label="Düşey eşik (m)")
                win = gr.Number(value=240, label="Pencere (s)")
            go_ = gr.Button("Hesapla", variant="primary")
            pf, pt = gr.Plot(), gr.Markdown()
            pre.change(load_preset, pre, comps)
            go_.click(run_cpa, comps + [hn, vm, win], [pf, pt])
            demo.load(load_preset, pre, comps)
        with gr.Tab("Kalkış/iniş kuralı"):
            gr.Markdown("10 km'lik bölge içindeki örnekler: her satırda `süre_s, alan_kotundan_yükseklik_m`. Basitleştirilmiş kural gösterimi (SQL'deki kuralın yükseklik ve dikey hız koşulları; bölge geometrisi yok). 196 elle etiketli kartta bu basit kural SQL kararıyla 162 kartta uyuşur; 34 farkın tamamı SQL'in 'hareket yok' dediği, basit kuralın hareket bulduğu kartlardır (SQL'de yükseklik koşullarına ek koşullar vardır). Kural: yükseklik A'dan küçük, değişim G'den büyük ve 1–50 m/s tırmanma (veya alçalma) evresi.")
            tx = gr.Textbox(lines=8, value="0, 120\n30, 360\n60, 620\n90, 900\n120, 1250", label="Profil")
            with gr.Row():
                am = gr.Number(value=800, label="A (m)")
                gm = gr.Number(value=100, label="G (m)")
            bt = gr.Button("Sınıflandır", variant="primary")
            mf, mt = gr.Plot(), gr.Markdown()
            bt.click(run_move, [tx, am, gm], [mf, mt])
        with gr.Tab("Güvenlik ve gürültü"):
            gr.Markdown("### Eşik duyarlılığı (olay sayıları)")
            gr.Dataframe(T["safety_sensitivity"])
            gr.Markdown("### Süzgeç hunisi (tüm çiftler → aday)")
            gr.Dataframe(T["safety_funnel"])
            gr.Markdown("### İlçe bazlı alçak irtifa geçişleri")
            with gr.Row():
                ns = gr.Dropdown([("2022 haftalık", "weekly"), ("2026 canlı", "live")], value="weekly", label="Veri")
                nh = gr.Dropdown([1000.0, 2000.0], value=1000.0, label="Yükseklik eşiği (m)")
            nf, nt = gr.Plot(), gr.Dataframe()
            for c in (ns, nh):
                c.change(noise, [ns, nh], [nf, nt])
            demo.load(noise, [ns, nh], [nf, nt])
        with gr.Tab("Doğrulama"):
            gr.Markdown("### SQL ve Python karşılaştırması")
            gr.Dataframe(T["validation_summary"])
            gr.Markdown("### Elle etiketli 196 kart: kesinlik ve duyarlılık (ağırlıklı, %95 aralık)")
            gr.Dataframe(T["manual_scores"])
            gr.Markdown("### Karışıklık tablosu (satır: SQL kararı, sütun: elle etiket)")
            gr.Dataframe(T["manual_confusion"])
            gr.Markdown("### Eşik çözümlemesi (örneklem içi; raporlanan sonuçlar A = 800 m, G = 100 m)")
            gr.Dataframe(T["rule_sensitivity"])
        with gr.Tab("SQL sandbox"):
            gr.Markdown("Bu sayfadaki sonuç tabloları üzerinde salt okunur SQL (SQLite). Tablolar: " + ", ".join(sorted(list(T) + ["cpa_olaylari"])))
            q = gr.Textbox(lines=4, value=EXAMPLES[0], label="SELECT sorgusu")
            gr.Examples(EXAMPLES, q)
            r = gr.Button("Çalıştır", variant="primary")
            out = gr.Dataframe()
            r.click(run_sql, q, out)
    return demo


if __name__ == "__main__":
    build().launch(server_name="127.0.0.1", server_port=int(os.environ.get("DEMO_PORT", "7860")))
