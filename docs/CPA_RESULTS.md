# CPA (Closest Point of Approach) ve `|=|` operatörü

Betik: `sql/36_r2_cpa.sql` (yalnızca yeni nesneler: `r2.cpa_pairs`, `r2.cpa_events`, `r2.cpa_series`, `qgis.cpa_links`, `qgis.cpa_tracks`; `r2.flights` ve `r2.safety_events` okunur, değiştirilmez).

## Bulgular
- `|=|(tgeompoint, tgeompoint)` operatörünün işlevi `nearestApproachDistance`'tır (`pg_operator.oprcode`). Aynı çıktı bağımsız doğrulama değildir.
- Bağımsız karşılaştırma: PostGIS `ST_DistanceCPA` (yörünge, M = Unix saniyesi olan LINESTRING). Fark ≤ 5·10⁻⁵ m.
- Karşılaştırılan hesaplar: `a.trip |=| b.trip`, `minValue(atMin(a.trip <-> b.trip))`, `nearestApproachDistance`, `ST_DistanceCPA`, saklanan `r2.safety_events.h_min_m`.

| Düzey | Karşılaştırma | 2022 n / en büyük fark (m) | 2026 n / en büyük fark (m) |
|---|---|---|---|
| Çift (ortak ömür) | `|=|` – `nearestApproachDistance` | 5.412 / 0 | 21.795 / 0 |
| Çift | `|=|` – `atMin(<->)` | 5.411 / 0 | 21.789 / 0 |
| Çift | `|=|` – `ST_DistanceCPA` | 5.412 / 5·10⁻⁵ | 21.795 / 2·10⁻⁸ |
| Olay (olay süresi) | `|=|` – saklanan `h_min_m` | 1.167 / 0 | 7.431 / 0 |
| Olay | `|=|` – `ST_DistanceCPA` | 1.167 / 2·10⁻⁵ | 7.431 / 8·10⁻⁶ |

- 158 olay (3 NM, 245 m, 2022): 144 farklı çift; CPA 1.702–5.504 m; CPA anı saklanan değerle aynı; `shortestLine` uzunluğu CPA uzaklığıyla 158/158 eşleşiyor.
- `atMin(<->)` 2022'de 1, 2026'da 6 çiftte NULL döndürüyor (|=| değer veriyor); hiçbiri aday olay değil, neden incelenmedi.
- Tanım farkı: çift düzeyi tüm ortak ömrü, olay düzeyi olay süresini kapsar. 158 olayın 55’inde ömür boyu CPA daha küçüktür (en çok 5.111 m): 43’ünde CPA anında düşey fark 245 m’den büyük, 9’unda an aynı çiftin başka bir olayında, 2’sinde iki yörüngenin ortak güvenilir döneminin dışında, 1’inde belirsiz. Tablodaki “saklanan h_min_m” karşılaştırması bağımsız değildir (aynı işlev).
- Süre (5.412 çift): `|=|` 0,36 s, `atMin` 0,38 s, `ST_DistanceCPA` 1,4 s. `ORDER BY a.trip |=| b.trip LIMIT 5` GiST ile 14 ms, indekssiz 143 ms (14.248 uçuş).
- Önceki videodaki örnek (U12294–U12300, 6.171 m) 5 NM kümesine aittir, 158'e değil. Yeni örnek: olay 7519 (U12785–U12800, CPA 4.096 m, düşey 3 m; olay CPA’sı = ömür boyu CPA, CPA anı olayın içinde).

## Arayüz
- Pano: `web/out/hava_trafik_pano.html`; CPA bölümü (3 NM / 5 NM), olay listesi, tıklayınca yakınlaştırma, uzaklık–zaman grafiği, konum kaydırıcısı. URL: `#cpaThr=H3_V245&cpaSel=7519&cpaT=10`.
- QGIS: grup "3b CPA", temalar 12 ve 13.
- Şekiller: `figures/r2/r2_cpa_overview.png`, `r2_cpa_detail.png` (`src/viz/r2_cpa_figs.py`).
