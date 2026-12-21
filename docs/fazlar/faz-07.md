# Faz 07 — Makine Öğrenmesi Yoğunluk Tahmin Modülü (1-2 Saat)

## Hedef
Geçmiş doluluk verilerini (`TelemetrySnapshot` ve `OccupancyLog`) kullanarak önümüzdeki **1 ve 2 saatlik** otopark yoğunluğunu tahmin eden hafif, hızlı ve açıklanabilir bir ML modülü geliştirmektir.

## Kapsam ve Yapılacaklar
1. **Özellik Mühendisliği (Feature Engineering) (`backend/app/ml/features.py`):**
   - Zaman özellikleri: günün saati (`sin`/`cos` döngüsel kodlama), haftanın günü, hafta sonu bayrağı.
   - Gecikmeli (lag) özellikler: mevcut doluluk oranı, son 15 dk / 30 dk / 60 dk ortalama doluluk ve trend eğimi.
2. **Tahmin Modeli (`backend/app/ml/predictor.py`):**
   - Hafif ve hızlı `scikit-learn` modeli (ör. `Ridge` / `RandomForestRegressor` veya `HistGradientBoostingRegressor` — 4 kapasiteli küçük veri setinde aşırı öğrenmeyi önleyen düzenli model).
   - Soğuk başlangıç (Cold Start) stratejisi: Yeterli gerçek veri yoksa sentetik gerçekçi otopark profili (sabah/öğle/akşam pik saatleri) ile önceden eğitilmiş temel model veya istatistiksel fallback.
   - Çıktı: `+1 saat` ve `+2 saat` için tahmini dolu araç sayısı (`0..4`), doluluk yüzdesi (`%0..%100`), güven aralığı ve yoğunluk seviyesi (`DÜŞÜK`, `ORTA`, `YÜKSEK`).
3. **Eğitim ve Önbellekleme:**
   - Model çıktılarının kısa süreli önbelleğe alınması (ör. 60 saniye TTL) ile gereksiz CPU yükünün önlenmesi.
   - `POST /api/analytics/predict/retrain` ile manuel yeniden eğitim tetikleme.

## Teslimatlar (Deliverables)
- `backend/app/ml/features.py`
- `backend/app/ml/predictor.py`
- ML tahmin ve cold-start birim testleri

## Kabul Kriterleri
- [ ] Veritabanı boşken bile (cold-start) `+1s` ve `+2s` tahminleri mantıklı sınırlar (`0..4`) içinde dönüyor.
- [ ] Tahmin çağrısı `< 15ms` içinde tamamlanıyor.
- [ ] Çıktılar Pydantic şemasıyla doğrulanmış olarak API'ye hazır.
