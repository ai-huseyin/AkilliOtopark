# Faz 04 — OpenCV Park Yeri Tespit Motoru (ROI + Kararlılık Filtresi)

## Hedef
Kamera kareleri üzerinden tanımlı 4 park yerinin (`P1..P4`) doluluk durumunu OpenCV ile gerçek zamanlı analiz eden, ışık değişimi/gölge/anlık geçişlere karşı kararlılık filtresi (temporal debounce) uygulayan tespit motorunu geliştirmektir.

## Kapsam ve Yapılacaklar
1. **ROI Konfigürasyon Yöneticisi (`backend/app/services/vision/roi_manager.py`):**
   - Normalize edilmiş koordinatlar (`0.0 - 1.0` arası `x, y` noktaları; farklı kamera çözünürlüklerine otomatik uyum sağlar).
   - 4 park yeri (`P1..P4`) için varsayılan poligon/dikdörtgen şablonu ve DB/JSON kalıcılığı.
2. **Görüntü İşleme ve Doluluk Analizi (`backend/app/services/vision/detector.py`):**
   - Gri tonlama, Gaussian Blur, adaptif eşikleme (`adaptiveThreshold`) ve kenar/piksel yoğunluğu (Canny + morfolojik işlemler) kombinasyonu.
   - Her ROI poligonu için maskeleme ve doluluk skoru (`0.0 - 1.0`) hesaplama.
   - Yapılandırılabilir eşik değeri (`occupancy_threshold`).
3. **Kararlılık Filtresi (Temporal Debounce / Hysteresis):**
   - Bir aracın önünden yaya geçmesi veya anlık ışık parlaması nedeniyle durumun sürekli değişmesini önlemek için ardışık `N` kare (veya `T` saniye) doğrulama penceresi.
   - Durum gerçekten değiştiğinde olay (event) tetikleme ve veritabanına/WebSocket'e bildirme.
4. **Görsel Overlay Üretici:**
   - Canlı yayına opsiyonel olarak çizilen temiz SCADA tarzı ROI çerçeveleri (Boş: `#10B981`, Dolu: `#EF4444`, etiketler: `P1..P4` ve güven skoru).

## Teslimatlar (Deliverables)
- `backend/app/services/vision/roi_manager.py`
- `backend/app/services/vision/detector.py`
- Sentetik dolu/boş kareler üzerinde doğrulama testleri

## Kabul Kriterleri
- [x] Normalize ROI koordinatları farklı çözünürlüklerde (`640x360`, `1280x720`) doğru piksel alanına eşleniyor.
- [x] Tek karelik gürültü/parlama durumu değiştirmiyor (debounce çalışıyor).
- [x] 4 park yeri analizi kare başına `< 25ms` sürede tamamlanıyor.
