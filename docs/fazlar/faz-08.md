# Faz 08 — Backend REST API, WebSocket ve Güvenlik Sertleştirmesi

## Hedef
Tüm sistem bileşenlerini (Veritabanı, Kamera Akışı, Vision Detector, Arduino Köprüsü, ML Tahmin) birleştiren, yüksek performanslı, rate-limited, güvenlik başlıklı ve WebSocket destekli REST API katmanını tamamlamaktır.

## Kapsam ve Yapılacaklar
1. **Güvenlik Ara Katmanları (Middleware) (`backend/app/core/security.py`):**
   - Güvenlik başlıkları middleware'i: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Content-Security-Policy`.
   - Sıkı CORS yapılandırması (`.env` `CORS_ORIGINS`).
   - `SlowAPI` ile rate limiting (ör. genel API `120/dk`, bariyer/kamera değiştirme `20/dk`).
   - Bearer/API Token veya oturum doğrulaması (korumalı yazma endpoint'leri ve WebSocket bağlantısı için).
2. **REST API Router'ları (`backend/app/api/`):**
   - `GET /api/dashboard/state`: Anlık 4 park yeri durumu, kapasite (`free/total`), bariyer, ultrasonik mesafe, FPS, kamera modu, demo modu.
   - `GET /api/camera/stream`: Optimize edilmiş `multipart/x-mixed-replace` MJPEG canlı yayın akışı.
   - `POST /api/camera/source`: Kamera kaynağı değiştirme (SSRF doğrulamalı).
   - `POST /api/barrier/control`: Manuel bariyer aç/kapat/oto komutu (doluysa güvenlik kilidi kontrolü ile).
   - `POST /api/system/demo-mode`: Tek tıkla Demo Modu aç/kapat.
   - `GET /api/analytics/summary`, `GET /api/analytics/export` (`csv` / `json` formatında güvenli indirme).
   - `GET /api/notifications`, `PATCH /api/notifications/{id}/read`, `POST /api/notifications/read-all`.
   - `GET /api/settings`, `PUT /api/settings`.
3. **Gerçek Zamanlı WebSocket (`WS /ws/telemetry`):**
   - Bağlantı anında token doğrulaması.
   - Durum değiştiğinde anlık push + periyodik (`1 sn`) hafif telemetri paketi yayını.

## Teslimatlar (Deliverables)
- `backend/app/core/security.py`
- `backend/app/api/*.py`
- `backend/app/services/orchestrator.py` (Vision + Arduino + DB + WS koordinatörü)
- API güvenlik, rate-limit, WebSocket ve entegrasyon testleri

## Kabul Kriterleri
- [x] Tüm güvenlik başlıkları HTTP yanıtlarında mevcut.
- [x] Yetkisiz WebSocket veya kritik POST istekleri reddediliyor.
- [x] Rate limit aşıldığında `429 Too Many Requests` dönüyor.
- [x] Tüm endpoint'ler Pydantic doğrulamalı ve testlerden geçiyor.
