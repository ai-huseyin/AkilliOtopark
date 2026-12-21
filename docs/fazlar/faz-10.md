# Faz 10 — Ana Sayfa (Dashboard), Canlı Yayın ve Telemetri Çubuğu

## Hedef
Operatörün otoparkı tek bakışta izleyip yönetebileceği `Ana Sayfa (Dashboard)` sekmesini geliştirmektir: canlı telefon kamerası akışı, 4 park yeri durum kartı (`P1..P4`), donanım/bariyer kontrol paneli ve gerçek zamanlı telemetri göstergeleri.

## Kapsam ve Yapılacaklar
1. **Özet KPI Satırı (`tabular-nums`):**
   - `Boş Yer` (`X / 4`), `Doluluk Oranı` (`%`), `Giriş Sensörü` (`cm`), `Bariyer Durumu` (`AÇIK` / `KAPALI`).
2. **Canlı Kamera Akış Paneli (`LiveFeedPanel.tsx`):**
   - MJPEG stream (`<img>`) üzerinde temiz köşe etiketleri: aktif kaynak tipi (`IP Webcam` / `USB` / `Demo`), anlık `FPS`, `ROI Overlay` aç/kapa ve `ROI Kalibre Et` kısayol butonu.
   - Bağlantı kopması veya yüklenme durumunda `Skeleton` / `ErrorState` + "Demo Moduna Geç" hızlı aksiyonu.
3. **4 Park Yeri Durum Matrisi (`ParkingGrid.tsx`):**
   - `P1`, `P2`, `P3`, `P4` kartları: Boş (`#10B981`) / Dolu (`#EF4444`) net sol şerit veya rozet, son değişim zamanı, güven skoru (`%`) ve gerektiğinde manuel durum düzeltme (override) aksiyonu.
4. **Donanım & Bariyer Kontrol Paneli (`HardwareControlPanel.tsx`):**
   - Tek tıkla `Bariyeri Aç` / `Bariyeri Kapat` butonları (kapasite `0` iken güvenlik uyarısı).
   - Arduino bileşenlerinin canlı durum özeti: `HC-SR04` mesafe, `Yeşil/Kırmızı LED`, `16x2 LCD` önizleme satırları.

## Teslimatlar (Deliverables)
- `frontend/src/pages/DashboardPage.tsx`
- `frontend/src/components/dashboard/LiveFeedPanel.tsx`
- `frontend/src/components/dashboard/ParkingGrid.tsx`
- `frontend/src/components/dashboard/HardwareControlPanel.tsx`

## Kabul Kriterleri
- [x] WebSocket üzerinden gelen park yeri değişiklikleri `< 200ms` içinde ekranda güncelleniyor.
- [x] Tüm sayısal değerler `tabular-nums` ile hizalı; kayma (layout shift) yok.
- [x] Bariyer kontrolü toast bildirimi ile kullanıcıya net geri bildirim veriyor.
