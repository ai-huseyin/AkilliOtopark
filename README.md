# AI-PARK — Akıllı Otopark Yönetim Sistemi

**AI-PARK**, 4 park yerli (`P1..P4`) fiziksel otopark prototipi için geliştirilmiş; **bilgisayarlı görü (OpenCV)**, **Arduino UNO R3 donanım köprüsü**, **Makine Öğrenmesi (1–2 saatlik yoğunluk tahmini)**, **gerçek zamanlı WebSocket telemetri** ve **SCADA tarzı React kontrol panelini** birleştiren uçtan uca akıllı otopark yönetim sistemidir.

---

## Özellikler

- **4 Park Alanı (`P1..P4`) Gerçek Zamanlı Tespit:** ROI poligon tabanlı OpenCV analizi + zamansal kararlılık filtresi (debounce) ile yanlış pozitiflerin önlenmesi.
- **Tarayıcı İçi ROI Kalibrasyon Editörü:** `P1..P4` poligonlarının canlı kamera görüntüsü üzerinden çizilip veritabanına kaydedilmesi.
- **Telefon Kamerası Soyutlama Katmanı:** `IP Webcam (MJPEG/HTTP)`, `RTSP`, `Sanal USB (DroidCam/Iriun)` ve harici kamera olmadan çalışan sentetik **Demo Modu** desteği.
- **Arduino UNO R3 Donanım Köprüsü & Simülatör:** `HC-SR04` ultrasonik sensör, `SG90` bariyer servosu, `16x2 I2C LCD`, yeşil/kırmızı LED ve piezo buzzer kontrolü (donanım yokken otomatik simülatör).
- **ML Yoğunluk Tahmini & Analitik:** `scikit-learn` tabanlı 1–2 saatlik doluluk tahmini, saatlik/günlük trend grafikleri, alan bazlı kullanım dağılımı ve CSV/JSON dışa aktarma (CSV injection korumalı).
- **Bildirim Merkezi & Kural Motoru:** Kapasite doluluğu, kamera bağlantı kopması ve bariyer engel uyarıları için cooldown destekli otomatik olay kuralları ve canlı toast bildirimleri.
- **Tek Tıkla Demo Modu:** Kamera ve Arduino bağlantısı olmadan tüm 4 sekmeyi (`Ana Sayfa`, `Grafikler`, `Bildirimler`, `Profil & Ayarlar`) canlı verilerle besleyen sunum modu.
- **Güvenlik Sertleştirmesi:** Bearer/API Token doğrulaması, WebSocket token kontrolü, SSRF korumalı kamera URL doğrulayıcısı, sıkı CORS, `slowapi` rate limiting, güvenlik başlıkları (`CSP`, `X-Frame-Options`, `nosniff`, `Referrer-Policy`) ve parametreli SQLAlchemy sorguları.

---

## Sistem Mimarisi

```mermaid
flowchart LR
    CAM["Telefon Kamerası / Demo"] --> SM["StreamManager (Daemon Thread)"]
    SM --> CV["OpenCV ParkingDetector (ROI + Debounce)"]
    CV --> ORC["ParkingOrchestrator"]
    ARD["Arduino UNO R3 / Simülatör"] <-->|PySerial 9600bps| ORC
    ORC <--> DB[("SQLite / SQLAlchemy")]
    ORC --> ML["OccupancyPredictor (scikit-learn)"]
    ORC -->|MJPEG + REST + WS| API["FastAPI Backend"]
    API <-->|HTTPS / WSS| UI["React + Vite SCADA UI"]
```

---

## Donanım Bağlantı Şeması (Arduino UNO R3)

| Bileşen | Arduino Pini | Görev |
| --- | --- | --- |
| `HC-SR04` Trig | `D6` | Giriş kapısı ultrasonik tetikleme |
| `HC-SR04` Echo | `D7` | Giriş kapısı mesafe ölçümü (`cm`) |
| `SG90` Servo Motor | `D9` | Giriş bariyeri açma / kapatma |
| Yeşil LED | `D4` | Boş yer mevcut / Giriş onay |
| Kırmızı LED | `D5` | Otopark dolu / Uyarı |
| Piezo Buzzer | `D3` | Sesli uyarı / Bariyer bildirimi |
| `16x2 I2C LCD` | `A4 (SDA)` / `A5 (SCL)` | Kalan boş yer (`BOS: X/4`) ve bariyer durumu |

Arduino firmware dosyaları `hardware/arduino/` dizinindedir. Donanım bağlı olmadığında backend otomatik olarak `SimulatedArduinoBridge` moduna geçer.

---

## Telefon Kamerası Kurulum Adımları

1. **IP Webcam (Android — Önerilen):**
   - Telefona **IP Webcam** uygulamasını kurup aynı Wi-Fi ağına bağlanın.
   - Uygulamada `Start server` seçeneğine dokunun (ör. `http://192.168.1.50:8080/video`).
   - `Profil & Ayarlar` sekmesinden kaynak tipini `IP Webcam (MJPEG/HTTP)` seçip URL'yi girin.
2. **RTSP Akışı:**
   - RTSP destekli kamera/uygulama URL'sini (`rtsp://192.168.1.50:554/...`) `RTSP` seçeneğiyle kaydedin.
3. **Sanal USB (DroidCam / Iriun):**
   - Bilgisayara DroidCam/Iriun istemcisini kurun ve `Sanal USB` seçeneğinden cihaz indeksini (`0`, `1` vb.) seçin.
4. **Demo Simülasyon:**
   - Kamera gerekmez; `P1..P4` üzerinde sırayla araç giriş-çıkışı yapan sentetik görüntü akışı otomatik başlar.

> **Not:** Güvenlik gereği SSRF koruması aktiftir; yalnızca geçerli yerel ağ / izinli `http`, `https` ve `rtsp` adreslerine izin verilir (`169.254.169.254`, `file://`, `gopher://` vb. engellenir).

---

## Ortam Yapılandırması (`.env`)

Örnek yapılandırmayı kopyalayın ve kendi değerlerinizi tanımlayın:

```bash
cp .env.example .env
```

Önemli değişkenler:
- `SECRET_KEY` & `API_TOKEN`: Üretim ortamında en az 32 karakterli rastgele değerler kullanın.
- `CORS_ORIGINS`: İzin verilen frontend origin listesi (ör. `http://localhost:5173,http://127.0.0.1:5173`).
- `CAMERA_SOURCE_TYPE`: `demo` | `ip_webcam` | `rtsp` | `usb`
- `ARDUINO_PORT` / `ARDUINO_BAUDRATE`: Seri port adı (`COM3`, `/dev/ttyUSB0`) ve baud hızı (`9600`).
- `DEMO_MODE`: `true` | `false`
- `TOTAL_CAPACITY`: `4`

---

## Kurulum ve Çalıştırma

### 1. Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Tarayıcıda `http://localhost:5173` adresini açın.

---

## Tek Tıkla Demo Modu (Sunum Akışı)

1. Üst telemetri çubuğundaki **`Demo Modu`** butonuna tıklayın (veya `.env` içinde `DEMO_MODE=true` bırakın).
2. Sistem otomatik olarak `DemoCameraProvider` ve `SimulatedArduinoBridge` moduna geçer.
3. `P1..P4` alanlarında sırayla araç giriş/çıkışı simüle edilir; `HC-SR04` mesafe değişimi, bariyer açma/kapama, `16x2 LCD` metni, kapasite bildirimleri ve analitik grafikleri canlı olarak güncellenir.

---

## Test ve Doğrulama Komutları

### Backend Testleri (`pytest`)

```bash
cd backend
.\.venv\Scripts\pytest.exe -v
```

### Frontend Tip Kontrolü ve Production Build

```bash
cd frontend
npm run build
```
