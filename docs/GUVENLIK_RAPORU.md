# AI-PARK Güvenlik Denetimi ve Sertleştirme Raporu (Faz 15)

**Tarih:** 2026-12-22  
**Kapsam:** Backend (FastAPI, WebSocket, MJPEG), Kamera Akış Katmanı (IP Webcam/RTSP/USB/Demo), Arduino Seri Port Köprüsü, Veritabanı/Dosya/CSV Dışa Aktarma ve Frontend (React/Vite/TypeScript)

---

## 1. Yapılan Kontroller ve Tespit Edilen Bulgular

| Alan | Kontrol | Tespit Edilen Bulgu | Uygulanan Düzeltme |
| :--- | :--- | :--- | :--- |
| **Kimlik Doğrulama & Yazma Endpoint'leri** | Tüm `POST/PUT/PATCH/DELETE` endpoint'lerinin token koruması | `PUT /api/roi`, `POST /api/roi/reset` ve `POST /api/analytics/predict/retrain` endpoint'lerinde `require_api_token` bağımlılığı eksikti; `RoiCalibrationModal.tsx` istekleri Bearer token olmadan gönderiyordu. | İlgili 3 endpoint'e `Depends(require_api_token)` eklendi; `RoiCalibrationModal.tsx` `getApiToken()` ile `Authorization: Bearer` başlığı gönderecek şekilde güncellendi. |
| **Repo Hijyeni & Debug Modu** | `.gitignore`, `.env.example`, `DEBUG` ayarı | `roi_config.json` `.gitignore` içinde yer almıyordu; `Settings` içinde açık `debug: bool = False` alanı yoktu. | `.gitignore` içine `roi_config.json` ve `data/roi_config.json` eklendi; `.env.example` ve `config.py` içine `DEBUG=false` eklendi ve `FastAPI(debug=settings.debug and settings.app_env != "production")` ile bağlandı. |
| **SSRF & Kamera Akışı** | Protokol kısıtı, metadata IP engeli, DNS rebinding, HTTP yönlendirme ve kare boyutu limiti | `validator.py` IP literallerini engelliyordu ancak hostname çözümlemesinde DNS rebinding kontrolü, HTTP yönlendirme doğrulaması ve `IPWebcamProvider` içinde maksimum kare boyutu limiti eksikti. | `_resolve_and_validate_hostname` (`socket.getaddrinfo`) ile DNS rebinding koruması, `validate_http_redirects` ile HTTP 301/302/307/308 yönlendirme doğrulaması ve `IPWebcamProvider` içinde `max_frame_bytes` (10 MB) / `max_frame_pixels` (4096×4096) sınırı eklendi. |
| **MJPEG & WebSocket Sınırları** | Eşzamanlı bağlantı limitleri ve WebSocket mesaj doğrulama | `/api/camera/stream` ve `/ws/telemetry` için eşzamanlı bağlantı limiti yoktu; WebSocket mesaj boyutu ve geçersiz JSON doğrulaması eksikti. | `max_mjpeg_connections` (varsayılan 5, aşımında `429 Too Many Requests`) ve `max_ws_connections` (varsayılan 20, aşımında `1013`) eklendi. `/ws/telemetry` içine `MAX_WS_MESSAGE_BYTES = 1024` (aşımında `1009`) ve JSON doğrulaması eklendi. |
| **Dosya & Log Güvenliği** | `ROIManager` JSON okuma/yazma, log maskeleme ve rotasyon | `save_to_json`/`load_from_json` `../` path traversal kontrolü ve atomik yazma içermiyordu; `logging.py` URL içindeki `user:pass@` bilgilerini maskelemiyor ve dosya rotasyonu kullanmıyordu. | `ROIManager._validate_json_path` (`..` ve `base_dir` kontrolü) + `tempfile.mkstemp` + `os.replace` atomik yazma eklendi. `logging.py` içine URL kimlik bilgisi maskeleme ve `RotatingFileHandler` (`5 MB`, `backupCount=3`) eklendi. |
| **Arduino Seri Port Güvenliği** | Seri port allowlist ve parser DoS koruması | `configure_hardware` `mode="serial"` seçildiğinde portu `list_serial_ports()` ile doğrulamıyordu; `parse_telemetry_line` aşırı uzun satırları sınırlamıyordu. | `configure_hardware` içinde `list_serial_ports()` allowlist doğrulaması eklendi (`422` reddi). `parse_telemetry_line` ve `_read_loop` için `MAX_SERIAL_LINE_LENGTH = 512` sınırı eklendi. |
| **Frontend & Build** | XSS, `localStorage` ve production sourcemap | `dangerouslySetInnerHTML`/`innerHTML`/`eval` bulunmadı; token `sessionStorage` içinde tutuluyor; `vite.config.ts` içinde `build.sourcemap: false` açıkça tanımlı değildi. | `vite.config.ts` içine `build: { sourcemap: false }` eklendi; `npm run build` ile `.map` dosyası üretilmediği doğrulandı. |

---

## 2. Doğrulanmış Kontroller (Değişiklik Gerektirmeyenler)

- **Pydantic Giriş Doğrulaması:** Tüm şemalar `StrictSchema` (`extra="forbid"`) kullanmaktadır; `ROIUpdateRequest` `[0.0, 1.0]` koordinat sınırlarını ve `P1..P4` anahtarlarını zorunlu kılar.
- **CORS & HTTP Güvenlik Başlıkları:** `CORS_ORIGINS` içinde `*` yasaklanmıştır; `SecurityHeadersMiddleware` tüm yanıtlara `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` ve `Permissions-Policy` başlıklarını ekler.
- **Veritabanı & CSV Dışa Aktarma:** Tüm ORM sorguları SQLAlchemy ile parametrelidir; `/api/analytics/export` CSV hücrelerinde `=`, `+`, `-`, `@`, `\t`, `\r`, `\n` öneklerini `'` ile kaçırır (`_sanitize_csv_cell`).
- **Tehlikeli Fonksiyon Taraması:** `backend/app` içinde `subprocess`, `os.system`, `eval`, `exec`, `pickle` veya güvensiz `yaml.load` kullanımı bulunmamaktadır.

---

## 3. Bağımlılık ve Otomatik Test Sonuçları

- **Backend Bağımlılık Taraması (`pip-audit -r requirements.txt`):** İlk taramada `pytest 8.4.2` (`PYSEC-2026-1845`) tespit edildi; `backend/requirements.txt` ve `.venv` içinde `pytest 9.2.0` sürümüne güncellendi. Tekrarlanan taramada `No known vulnerabilities found` sonucu alındı.
- **Frontend Bağımlılık Taraması (`npm audit --audit-level=high`):** `0` yüksek/kritik zafiyet (`found 0 vulnerabilities`).
- **Frontend Üretim Derlemesi (`npm run build`):** Hatasız tamamlandı, kaynak haritası (`.map`) üretilmedi.
- **Güvenlik Test Paketi (`backend/tests/test_security.py`):** 10/10 test başarılı:
  - SSRF (şema, metadata IP, DNS rebinding, HTTP yönlendirme) engelleme
  - Aşırı büyük kamera karesi reddi
  - Pydantic `extra="forbid"` ve koordinat sınır testleri
  - Auth (`401`) ve güvenlik başlıkları varlığı
  - Rate limit (`429`) ve MJPEG eşzamanlı bağlantı limiti (`429`)
  - WebSocket boyut sınırı (`1009`) ve geçersiz JSON koruması
  - CSV formula injection kaçışı
  - ROI JSON path traversal (`../`) engelleme ve atomik yazma
  - Log URL kimlik bilgisi ve Bearer token maskeleme
  - Arduino seri veri parser dayanıklılığı ve port allowlist doğrulaması

---

## 4. Kalan Riskler ve Öneriler

- **Üretim Dağıtımı:** Üretim ortamında `APP_ENV=production`, `DEBUG=false`, güçlü `SECRET_KEY` (>=32 karakter) ve `API_TOKEN` (>=16 karakter) değerlerinin `.env` üzerinden sağlanması ve HTTPS sonlandırmalı ters vekil (Nginx/Caddy) arkasında çalıştırılması önerilir.
