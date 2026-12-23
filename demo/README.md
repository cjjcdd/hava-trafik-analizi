# Demo: Hava Trafik Analizi

Veritabanı veya Docker kurmadan denenebilen iki sürüm. İkisi de aynı veriyi kullanır: `demo/data/demo_data.json`
(toplu sonuçlar ve takma kimlikli olaylar). Ham OpenSky satırı, mutlak konum, tam yörünge, çağrı işareti, ICAO24 ve GADM
geometrisi bu veride yoktur; olay başına yalnızca CPA orta noktasına göre göreli konum parçaları (10 s örnekleme) vardır.

## 1. Tarayıcıda (kurulumsuz)
`docs/demo/index.html` ve yanındaki `media/` klasörü (video, tanıtım klibi, kapak karesi). Yerelde açmak için `docs/demo` içinde `python3 -m http.server` yeterlidir (Plotly CDN'den yüklenir, internet gerekir).
Sayfanın kaynağı `demo/site/` altındadır (`style.css`, `body.html`, `panels.html`, `app.js`); `demo/build_static.py` bunları veriyle birleştirir.
Gömülü video, kapanış (isim ve öğrenci bilgisi) sahnesi çıkarılmış 2 dk 46 sn'lik kesittir.
Depo GitHub Pages ile yayımlanırsa (Settings → Pages → Branch `main`, klasör `/docs`) adresi
`https://cjjcdd.github.io/hava-trafik-analizi/demo/` olur.

## 2. Gradio (tam arayüz, SQL sandbox dahil)
```
python3 -m venv .venv-demo
.venv-demo/bin/pip install -r demo/requirements-demo.txt
.venv-demo/bin/python demo/app.py          # http://127.0.0.1:7860
```
Sekmeler: Kalkış ve iniş, CPA olayları (158 aday + 5 NM kümesi), CPA hesaplayıcı, Kalkış/iniş kuralı,
Güvenlik ve gürültü, Doğrulama, SQL sandbox (yalnız tek `SELECT`, 3 s sınırı).

## Doğruluk
`demo/core.py` iki kuralı veritabanı olmadan yeniden uygular (CPA ve aday olay; kalkış/iniş kuralı).
Sabit hızlı doğrusal hareket varsayar. `demo/test_core.py`, `nearestApproachDistance` (MobilityDB) ile 30 rastgele
çiftte karşılaştırır (en büyük fark 0,000 m); veritabanı yoksa yalnız birim testleri çalışır.
Kalkış/iniş sekmesi basitleştirilmiş bir gösterimdir: 196 elle etiketli kartta bu basit kural SQL kararıyla 162 kartta uyuşur; 34 farkın tamamı SQL'in "hareket yok" dediği, basit kuralın hareket bulduğu kartlardır (SQL'de yükseklik koşullarına ek koşullar vardır).

## Veriyi yeniden üretmek (veritabanı gerekir)
```
env -u PYTHONPATH .venv/bin/python demo/export_demo_data.py
env -u PYTHONPATH .venv/bin/python demo/build_static.py
```

Aday yakınlaşmalar ADS-B tabanlı adaylardır, ihlal tespiti değildir.
