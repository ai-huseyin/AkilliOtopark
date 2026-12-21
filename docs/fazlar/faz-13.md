# Faz 13 — Profil, Sistem Ayarları, Tema ve Kamera Yönetim Paneli

## Hedef
`Profil & Ayarlar` sekmesini oluşturarak operatörün telefon kamerası kaynağını (`IP Webcam`, `RTSP`, `Sanal USB`, `Demo`), Arduino seri portunu, görüntü işleme eşiklerini ve sistem/profil tercihlerini güvenli bir şekilde yönetmesini sağlamaktır.

## Kapsam ve Yapılacaklar
1. **Kamera Kaynağı Yönetim Kartı:**
   - Kaynak tipi seçimi: `IP Webcam (MJPEG/HTTP)`, `RTSP`, `Sanal USB (DroidCam/Iriun)`, `Demo Simülasyon`.
   - URL / USB İndeksi girişi + anlık doğrulama geri bildirimi (SSRF hatası varsa net kullanıcı mesajı).
   - Telefon kamerası kurulum rehberi (kısa, anlaşılır 3 adımlı bilgi kutusu).
2. **Arduino & Donanım Ayarları Kartı:**
   - Mevcut seri portları listeleme (`GET /api/hardware/ports`), baudrate seçimi, `Simülatör Modu` veya `Gerçek Arduino` geçişi.
   - `HC-SR04` tetikleme mesafesi (`cm`) ve `Buzzer` ses açık/kapalı ayarı.
3. **Vision & Sistem Eşikleri Kartı:**
   - Doluluk algılama eşiği (`occupancy_threshold`), kararlılık penceresi (`debounce_frames`), maksimum analiz FPS'i.
   - `ROI Kalibrasyon Editörünü Aç` hızlı butonu.
4. **Profil, Erişim ve Görünüm:**
   - Operatör profil özeti, API/WS oturum durumu, kompakt/geniş görünüm tercihi ve sistem versiyon bilgisi.

## Teslimatlar (Deliverables)
- `frontend/src/pages/SettingsPage.tsx`
- Backend ayar doğrulama ve dinamik yeniden yapılandırma testleri

## Kabul Kriterleri
- [x] Kamera kaynağı değiştirildiğinde sayfa yenilenmeden canlı akış yeni kaynağa geçiyor.
- [x] Geçersiz/güvensiz kamera URL'si girildiğinde backend reddediyor ve UI anlaşılır hata gösteriyor.
- [x] Ayarlar veritabanında kalıcı olarak saklanıyor.
