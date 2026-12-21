# Faz 03 — Telefon Kamerası Akış Motoru (IP/USB/Demo Soyutlama)

## Hedef
Özel webcam gerektirmeden telefon kamerasını (`IP Webcam MJPEG/HTTP`, `RTSP`, `Sanal USB / DroidCam / Iriun` ve `Demo Video / Sentetik Simülasyon`) tek bir soyutlama katmanında destekleyen, ana thread'i bloklamayan ve SSRF korumalı bir video akış motoru geliştirmektir.

## Kapsam ve Yapılacaklar
1. **SSRF ve URL Güvenlik Doğrulayıcı (`backend/app/services/camera/validator.py`):**
   - Yalnızca `http`, `https`, `rtsp` protokollerine izin ver.
   - `169.254.0.0/16` (cloud metadata), `0.0.0.0`, `file://` ve geçersiz şemaları reddet.
   - Yerel ağ IP'leri (`192.168.x.x`, `10.x.x.x`, `172.16-31.x.x`, `localhost`/`127.0.0.1`) ve USB cihaz indeksleri (`0..4`) için güvenli doğrulama kuralları.
2. **Soyut Kamera Sağlayıcıları (`backend/app/services/camera/providers.py`):**
   - `BaseCameraProvider` arayüzü (`connect()`, `read_frame()`, `release()`, `get_status()`).
   - `IPWebcamProvider`: HTTP/MJPEG veya RTSP URL üzerinden OpenCV `VideoCapture` + bağlantı zaman aşımı ve otomatik yeniden bağlanma (exponential backoff).
   - `USBCameraProvider`: DroidCam/Iriun sanal kamera indeksi (`0, 1, 2...`) desteği.
   - `DemoCameraProvider`: Örnek video dosyası varsa döngüsel oynatma; yoksa 4 park yerini (`P1..P4`) ve hareketli araç kutularını gerçekçi şekilde çizen sentetik OpenCV kare üreticisi (sıfır bağımlılıkla her ortamda çalışır).
3. **Asenkron / Thread-Safe Akış Yöneticisi (`backend/app/services/camera/stream_manager.py`):**
   - Ayrı daemon thread içinde kare okuma, hedef çözünürlüğe (`640x360` / `800x450`) yeniden boyutlandırma ve FPS sınırlama.
   - Thread-safe son kare (latest frame) tamponu, gerçek zamanlı FPS hesaplama ve JPEG byte çıktısı (`MJPEG` akışı için).
   - Çalışma zamanında kaynak değiştirme (`switch_source()`).

## Teslimatlar (Deliverables)
- `backend/app/services/camera/validator.py`
- `backend/app/services/camera/providers.py`
- `backend/app/services/camera/stream_manager.py`
- SSRF ve Demo akış birim testleri

## Kabul Kriterleri
- [ ] SSRF testleri (`169.254.169.254`, `file:///etc/passwd`, geçersiz şema) engelleniyor.
- [ ] `DemoCameraProvider` hiçbir harici kamera/dosya olmadan sürekli geçerli JPEG kareleri üretiyor.
- [ ] Kare okuma işlemi FastAPI event loop'unu bloklamıyor; FPS ölçümü stabil çalışıyor.
