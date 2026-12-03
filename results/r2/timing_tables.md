### Self-join (yeni veri hattı, 2022; tekrar: 1, 5; yük ortalaması 0,9–1,7, 16 çekirdek;)

| Adım | Çift | GiST açık | GiST kapalı |
|---|---|---|---|
| Tüm çiftler (yalnız sayım) | 3.960.705 | — | 210 ms |
| + rota kutusu | 2.417.777 | 675 ms | 305 ms |
| + zaman örtüşmesi | 64.376 | 656 ms | 296 ms |
| + ST_Intersects | 37.825 | 1,0 s | 550 ms |
| Uzay-zaman kutusu (`trip && trip`) | 64.382 | 1,2 s | 29,1 s |
| + ST_Intersects | 37.829 | 1,5 s | — |

En yakın yaklaşma: süzgeçli tek sorgu **2,8 s**; süzgeçsiz **33,8 s** (tam koşu) → yaklaşık **12 kat**.
Uzay-zaman kutusu adımında indeksle yaklaşık 25 kat hızlı.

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
