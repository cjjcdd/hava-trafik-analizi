"""Static project description shown in both demos (Gradio and the GitHub Pages page).
Section numbers refer to the final report (UK_Final.pdf)."""

SUMMARY = ("OpenSky ADS-B durum vektörleri, İstanbul analiz kutusunda (40,3–41,9 °K, 27,5–30,5 °D) MobilityDB'ye zamansal yörünge "
           "(tgeompoint, EPSG:32635) olarak yüklenmiştir. Kalkış ve iniş, havayolu payları, ısı haritaları, aday yakınlaşmalar (CPA), "
           "ilçe bazlı alçak irtifa geçişleri ve rota kümeleri ST-SQL ile çıkarılmıştır. Sonuçlar, bağımsız bir Python hesabıyla, EUROCONTROL "
           "sayılarıyla ve 196 uçuşluk elle etiketli bir örneklemle sınanmıştır.")

# (title, what happens, where)
FLOW = [
    ("1. Toplama", "2022 haftalık örnek dosyası ve Kasım 2026 canlı veri, OpenSky REST arayüzünden alınmaktadır (30 s örnekleme).", "Bölüm 3.1.3"),
    ("2. Temizlik", "Veri kurallarla süzülmekte, silinen satırlar ise nedenleriyle birlikte saklanmaktadır.", "Bölüm 3.1.4"),
    ("3. Yörünge", "Her uçuş parçası için bir tgeompoint oluşturulmakta, 10 dakikayı aşan boşluklarda parça ayrılmaktadır.", "Bölüm 3.1.5"),
    ("4. Analizler", "Kalkış ve iniş, havayolu payı, ısı, yakınlaşma (CPA), gürültü, kümeleme ve anomali analizleri ST-SQL ile yapılmaktadır.", "Bölüm 4.2"),
    ("5. Doğrulama", "Sonuçlar bağımsız bir Python hesabıyla, traffic kütüphanesiyle, EUROCONTROL sayılarıyla ve 196 elle etiketli kartla karşılaştırılmaktadır.", "Bölüm 4.3"),
    ("6. Arayüzler", "Sonuçlar HTML pano, QGIS projesi ve bu demo ile incelenebilmektedir.", "Bölüm 3.3"),
]

NEW_IN_FINAL = [
    "CPA (Closest Point of Approach) terimi kullanılmış, |=| operatörü atMin, nearestApproachDistance ve PostGIS ST_DistanceCPA ile karşılaştırılmıştır (4.2.10)",
    "158 aday olayın tamamı panoda ve QGIS projesinde gösterilmekte, seçilen olaya yakınlaşılabilmekte, uzaklık ve düşey fark grafiği sunulmaktadır (3.3, 4.2.9)",
    "Bölütleme, kayıt dışı kalma analizi olarak yeniden yazılmıştır (3.1.5)",
    "196 uçuşluk elle etiketli doğrulama, kesinlik ve duyarlılık değerleri, eşik duyarlılığı ve traffic karşılaştırması eklenmiştir (4.3.4)",
    "2. ara rapordaki 15 notun karşılığı uygulanmıştır",
]

# (advisor note, what was done, report section, status)
NOTES = [
    ('Closest Point of Approach (CPA) terimi kullanılmalı', 'Kısaltmalar tablosuna, Girişe ve ilgili bölümlere eklenmiştir', '4.2.9', 'yapıldı'),
    ('CPA için |=| operatörü incelenmeli, çıktılar karşılaştırılmalı', "Operatör, PostGIS ST_DistanceCPA ve atMin ile 5.412 çiftte ve olaylarda karşılaştırılmıştır. Olay penceresinde fark 0,0001 m'nin altındadır", '4.2.10', 'yapıldı'),
    ('CPA sonuçları arayüzde, tüm adaylar büyük ölçekte; birine yakınlaşılabilmeli', 'HTML pano ve QGIS projesine CPA katmanı, olay listesi ve yakınlaştırma eklenmiştir. Aynı seçim bu demoda da yapılabilmektedir', '3.3', 'yapıldı'),
    ('Bölütlemeye gerek yok; kayıt dışı kalma analizi olarak raporlanabilir', 'Bölüm yeniden yazılmış ve bölütleme tablosu çıkarılmıştır. Ancak 10 dakikalık kural korunmuştur, çünkü çağrı işareti tek başına parçaları ayırmamaktadır', '3.1.5', 'yapıldı'),
    ('Koordinat sistemi tablosu ve şekli gereksiz', 'Çıkarılmış, yalnızca seçim gerekçesi bırakılmıştır', '3.1.2', 'yapıldı'),
    ('Koordinat sırası (x, y) olmalı', 'Boylam, enlem sırası kullanılmıştır', '1.1', 'yapıldı'),
    ('Gün ve saat bazlı trend, hafta içi ve hafta sonu', 'Saatlik trend sunulmuştur. Ancak hafta içi ve hafta sonu karşılaştırması için yeterli veri bulunmamaktadır (haftalık veri tek hafta, canlı verinin etkin kapsaması yaklaşık 83 saattir)', '4.2.3', 'kısmen'),
    ('ARI kısaca, küçük bir örnekle açıklanmalı', 'Küçük bir örnek eklenmiş, formül verilmemiştir', '2.1.3', 'yapıldı'),
    ('Toplayıcı yanıtları neden diske yazılıyor', 'Gerekçe eklenmiştir', '3.2.2', 'yapıldı'),
    ('Kapsama tanımı, konum–hız tutarsızlığı ölçümü, haftalık dosyaların kaldırılması', 'Kapsama örnekle açıklanmış ve ölçüm tanımlanmıştır. Ancak haftalık dosyaların kaldırılma nedeni belirlenememiştir', '3.1.3', 'kısmen'),
    ("Temizlik kuralları 6 ve 7'nin SQL'i", 'Eklenmiştir', '3.1.4', 'yapıldı'),
    ('flights tablosundan örnek satırlar', 'Tablo eklenmiştir', '3.1.5', 'yapıldı'),
    ('Kullanım diyagramında toplayıcı ve OpenSky tek aktör', 'Toplayıcı, sistem bileşeni olarak bırakılmıştır', '3.2.2', 'uygulanmadı'),
    ('Pano ve QGIS şekilleri açıklanmalı; yakınlaşan uçaklar belli olmalı', 'Şekiller yenilenmiş ve açıklanmıştır', '3.3', 'yapıldı'),
    ('Ortanca (medyan) başta tanımlanmalı, nedeni yazılmalı', 'Giriş bölümüne eklenmiştir', '1.1', 'yapıldı'),
]

# (title, file, code) real excerpts from the project SQL (no identifiers)
SQL = [
    ("CPA: |=| operatörü ve üç bağımsız hesap", "sql/36_r2_cpa.sql", """\
SELECT p.source, p.fa, p.fb,
       a.trip |=| b.trip                                      AS cpa_op_m,     -- operatör
       minValue(atMin(a.trip <-> b.trip))                      AS cpa_atmin_m,  -- zamansal uzaklığın en küçüğü
       nearestApproachDistance(a.trip, b.trip)                 AS cpa_nad_m,    -- |=| operatörünün işlevi
       NULLIF(ST_DistanceCPA(a.lm, b.lm), -1)                  AS cpa_postgis_m, -- bağımsız PostGIS hesabı
       getTimestamp(nearestApproachInstant(a.trip, b.trip))    AS t_cpa
FROM r2.safety_pairs p JOIN fl a ON a.flightid = p.fa JOIN fl b ON b.flightid = p.fb;"""),
    ("Yakınlaşma: aday çiftler ve eşzamanlı yatay + düşey koşul", "sql/25_r2_safety.sql", """\
-- Aşama 1: uzay-zaman kutuları örtüşen ve hiç 9,26 km içine giren çiftler
CREATE TABLE r2.safety_pairs AS
SELECT a.source, a.flightid AS fa, b.flightid AS fb
FROM r2.flights a JOIN r2.flights b
  ON a.trip && expandSpace(b.trip, 9260.0)      -- x, y ve zamanda kutular örtüşür
 AND a.flightid < b.flightid
WHERE a.source = b.source AND a.icao24 <> b.icao24 AND a.in_box AND b.in_box
  AND eDwithin(a.trip, b.trip, 9260.0);

-- Aşama 2: yatay eşik VE düşey eşik aynı anda sağlanan süreler
SELECT whenTrue(tDwithin(a.trip, b.trip, t.h_m))                              AS h_time,   -- yatay süre kümesi
       h_time * getTime(atValues(dz, span(-v_m, v_m, false, false)))          AS conflict  -- düşey ile kesişim
FROM ..."""),
    ("Kalkış ve iniş kuralı", "sql/23_r2_events.sql", """\
-- Bölge içinde (10 km): başlangıç alan kotundan < 800 m, > 100 m kazanç ve 1-50 m/s tırmanma evresi
CASE WHEN startValue(zalt) - elev_m < 800 AND endValue(zalt) - startValue(zalt) > 100
          AND atValues(zvr, floatspan '[1,50]') IS NOT NULL THEN 'DEP'
     WHEN endValue(zalt) - elev_m < 800 AND startValue(zalt) - endValue(zalt) > 100
          AND atValues(zvr, floatspan '[-50,-1]') IS NOT NULL THEN 'ARR' END AS kind"""),
]
