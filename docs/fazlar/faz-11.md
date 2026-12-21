# Faz 11 — Grafikler (Analitik) ve CSV/JSON Veri Dışa Aktarma

## Hedef
`Grafikler (Analitik)` sekmesini inşa etmek: saatlik/günlük doluluk trendleri, park yeri kullanım dağılımı (`P1..P4`), ML 1-2 saatlik yoğunluk tahmini kartları ve güvenli `CSV` / `JSON` veri dışa aktarma özellikleri.

## Kapsam ve Yapılacaklar
1. **Hafif Grafik Bileşenleri (Lazy-loaded):**
   - SCADA estetiğine uygun ince çizgili, sade renkli grafikler (mor gradyan yok; `#38BDF8`, `#10B981`, `#F59E0B`).
   - **Doluluk Trend Grafiği:** Seçilebilir zaman aralığı (`Son 1 Saat`, `Bugün`, `Son 7 Gün`).
   - **Park Yeri Kullanım Dağılımı:** `P1`, `P2`, `P3`, `P4` bazlı toplam giriş sayısı ve ortalama kalış süresi.
2. **ML Yoğunluk Tahmin Paneli:**
   - `+1 Saat` ve `+2 Saat` tahmini doluluk (`X / 4` ve `%`), güven seviyesi ve yoğunluk rozeti (`DÜŞÜK` / `ORTA` / `YÜKSEK`).
   - "Modeli Yeniden Eğit" butonu ve son eğitim zamanı bilgisi.
3. **Veri Dışa Aktarma (`CSV` & `JSON`):**
   - Tarih aralığı filtresi ile `OccupancyLog` ve `TelemetrySnapshot` verilerini indirme.
   - CSV injection koruması (hücre başındaki `=`, `+`, `-`, `@` karakterlerinin sanitize edilmesi).
4. **Durum Yönetimi:**
   - Veri yokken anlamlı `EmptyState` ("Henüz yeterli park kaydı yok; Demo Modunu başlatarak örnek veri üretebilirsiniz").

## Teslimatlar (Deliverables)
- `frontend/src/pages/AnalyticsPage.tsx`
- Backend CSV/JSON export sanitizer ve testleri

## Kabul Kriterleri
- [ ] Grafikler mobil ve masaüstünde taşmadan responsive çiziliyor.
- [ ] CSV dışa aktarmada formül enjeksiyonu (CSV injection) engellenmiş durumda.
- [ ] Boş veri setinde arayüz kırılmıyor, temiz `EmptyState` gösteriyor.
