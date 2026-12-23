# Kalkış / iniş sınıflandırmasının elle doğrulanması (İP12)

1. `make label-cards`: 196 kart (LTFM, LTFJ; 2022 ve 2026): SQL'in kalkış, iniş dediği uçuşlar ile "hareket yok" dediği alçak ve yüksek uçuşlardan katmanlı örnek. `traffic` etiketi de aynı kartlar için hesaplanır. (Zaten üretildi; yeniden çalıştırmak aynı kartları verir, tohum sabittir.)
2. `make label`, ardından tarayıcıda http://127.0.0.1:8765: → öneri doğru, ← yanlış (sonra D/A/N/G), D kalkış, A iniş, N hareket yok, G pas geçme/diğer, ↑ emin değilim, Z geri al. Kartların yaklaşık %25'inde öneri gizlidir (etiketi kendin seçersin). Kaldığın yerden devam eder; kararlar `results/r2/manual/labels.jsonl` dosyasına yazılır.
3. `make label-score`: SQL ve `traffic` için kesinlik (precision) ve duyarlılık (recall) (ağırlıklı, bootstrap %95 aralık), karışıklık tablosu, öneri görünür/gizli karşılaştırması (`scores.csv`, `confusion_sql.csv`, `anchoring.csv`).

Sınırlılıklar: kartlar tek gözden geçirenindir (uyum ölçülemez); öneri SQL'in kendi kararıdır, bu yüzden gizli kartlar ve "N" kararları bağımsızlığı korur; örneklem 196 karttır, aralıklar geniş olabilir.
