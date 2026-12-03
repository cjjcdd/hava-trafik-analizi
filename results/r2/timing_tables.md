### Self-join (1. rapor verisi; tekrar: 1, 5; yük ortalaması 1,3–2,6, 16 çekirdek;)

| Adım | Çift | GiST açık | GiST kapalı |
|---|---|---|---|
| Tüm çiftler (yalnız sayım) | 5.166.505 | — | 343 ms |
| + rota kutusu | 3.107.408 | 1,1 s | 588 ms |
| + zaman örtüşmesi | 96.328 | 1,1 s | 569 ms |
| + ST_Intersects | 49.708 | 1,7 s | 994 ms |
| Uzay-zaman kutusu (`Flight && Flight`) | 97.135 | 3,7 s | 79,8 s |
| + ST_Intersects | 50.072 | 4,2 s | — |

En yakın yaklaşma: süzgeçli tek sorgu **3,5 s**; süzgeçsiz **83,5 s** (tam koşu) → yaklaşık **24 kat**.
Uzay-zaman kutusu adımında indeksle yaklaşık 22 kat hızlı.

### Yörünge başına çok kutu (güvenlik self-join'i; tekrar: 5; yük ortalaması 2,0–2,3, 16 çekirdek;)

| k | Aday çift | Gerçek çift | Aday üretme | Aday + `eDwithin` |
|---|---|---|---|---|
| 1 | 72.408 | 5.412 | 93 ms | 3,7 s |
| 4 | 30.340 | 5.412 | 814 ms | 2,7 s |
| 16 | 13.782 | 5.412 | 7,2 s | 8,1 s |

### `tgeompoint` (32635) ↔ `tgeogpoint` (aynı anlar; tekrar: 5; yük ortalaması 2,2–2,3, 16 çekirdek;)

| İşlem | tgeompoint | tgeogpoint | Oran | Sonuç (iki tip) |
|---|---|---|---|---|
| toplam yörünge uzunluğu | 16 ms | 149 ms | 9,6× | 481.700.447 / 481.701.237 |
| havalimanına 10 km yaklaşan uçuşlar (eDwithin) | 54 ms | 225 ms | 4,1× | 2.276 / 2.275 |
| en yakın yaklaşma, 2.000 uçuş çifti | 103 ms | 295 ms | 2,9× | 2.000 / 2.000 |
| zamansal uzaklık (<->), 500 uçuş çifti | 27 ms | 78 ms | 2,9× | 500 / 500 |
