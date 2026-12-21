# Faz 12 — Bildirim Merkezi ve Otomatik Olay Kuralları Motoru

## Hedef
Otopark içi kritik olayları (kapasite doldu, kamera bağlantısı koptu, uzun süre park eden araç, donanım hatası) otomatik algılayan backend kural motorunu ve `Bildirimler` sekmesini geliştirmektir.

## Kapsam ve Yapılacaklar
1. **Olay Kuralları Motoru (`backend/app/services/notifications/rules_engine.py`):**
   - Tekrarlı bildirim fırtınasını (spam) önlemek için kural bazlı `cooldown` süresi.
   - Kurallar:
     - `CAPACITY_FULL`: Boş yer `0` olduğunda `CRITICAL` bildirim.
     - `CAPACITY_AVAILABLE`: Tam doluluktan sonra yer açıldığında `INFO` bildirim.
     - `CAMERA_DISCONNECTED`: Kamera akışı X saniye yanıt vermezse `WARNING` bildirim.
     - `BARRIER_BLOCKED_FULL`: Dolu otoparka araç girmeye çalışırsa (`HC-SR04 < eşik` ve `free == 0`) `WARNING` bildirim.
2. **Bildirim Merkezi Arayüzü (`frontend/src/pages/NotificationsPage.tsx`):**
   - Seviye filtreleri (`Tümü`, `Kritik`, `Uyarı`, `Bilgi`) ve `Okunmamış` filtresi.
   - Tekil okundu işaretleme ve "Tümünü Okundu İşaretle" butonu.
   - Navigasyon sekmesinde okunmamış bildirim sayısı rozeti (badge).
   - WebSocket üzerinden yeni bildirim geldiğinde anlık `Toast` gösterimi.

## Teslimatlar (Deliverables)
- `backend/app/services/notifications/rules_engine.py`
- `frontend/src/pages/NotificationsPage.tsx`
- Kural motoru cooldown ve tetikleme testleri

## Kabul Kriterleri
- [ ] Aynı olay cooldown süresi içinde tekrar tekrar bildirim üretmiyor.
- [ ] Okunmamış sayısı anlık güncelleniyor ve okundu işlemi kalıcı kaydediliyor.
- [ ] Bildirim listesi boşken sade `EmptyState` görünüyor.
