# AI-PARK Kalıcı Mühendislik ve Tasarım Kuralları

Bu dosya, AI-PARK projesi boyunca yazılacak tüm backend, frontend, donanım ve ML kodlarında uyulması zorunlu standartları tanımlar.

---

## 1. Güvenlik Kuralları (Zero Vulnerability)
- **Sır Yönetimi:** Kod içinde kesinlikle hardcoded API anahtarı, şifre, JWT/WS gizli anahtarı veya yerel IP/port sabiti bırakma. Tüm yapılandırma `.env` üzerinden yüklenir; `.env.example` her zaman güncel tutulur.
- **Girdi Doğrulama:** Tüm FastAPI endpoint'leri ve WebSocket mesajları Pydantic v2 modelleri ile doğrulanır (`extra="forbid"` tercih edilir).
- **SSRF Koruması:** Kamera URL'leri (`IP Webcam`, `RTSP`) kullanıcıdan alındığında yalnızca `http`, `https`, `rtsp` şemalarına izin verilir; bulut metadata IP'leri (`169.254.169.254`), `file://`, `gopher://` vb. engellenir ve yalnızca geçerli yerel ağ / RFC1918 veya açıkça izin verilen adreslere bağlanılır.
- **SQL Injection Koruması:** Ham SQL string birleştirme yasaktır; SQLAlchemy ORM veya parametreli sorgular kullanılır.
- **Web ve API Güvenliği:**
  - Sıkı CORS yapılandırması (`allow_origins` yalnızca `.env` içindeki izinli origin listesi; `*` + `allow_credentials=True` yasak).
  - Rate limiting (özellikle `/api/auth`, `/api/camera`, `/api/barrier` ve yazma endpoint'lerinde).
  - Zorunlu güvenlik başlıkları: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy`.
  - WebSocket bağlantılarında token/session doğrulaması yapılır.
- **Hata Mesajları:** Üretim modunda istemciye stack trace veya iç dosya yolları sızdırılmaz; yapılandırılmış JSON hata yanıtları döndürülür.

---

## 2. Performans ve Eşzamanlılık Kuralları
- **Bloklamayan Görüntü İşleme:** OpenCV kare okuma ve park yeri tespiti **asla** FastAPI async event loop'u içinde senkron çalıştırılmaz. Ayrı bir daemon worker thread (`threading.Thread`) ve `queue` / thread-safe frame buffer kullanılır.
- **Kare Optimizasyonu:** İşleme öncesi kareler hedef çözünürlüğe (ör. `640x360` veya `800x450`) ölçeklenir; FPS üst sınırı (`.env` ile yapılandırılabilir, varsayılan `10-15 FPS` analiz, `15-20 FPS` MJPEG akış) uygulanır.
- **Frontend Performansı:**
  - WebSocket mesajları state'i toplu ve seçici günceller; gereksiz tam sayfa re-render engellenir.
  - Ağır grafik/editör bileşenleri gerektiğinde lazy-load edilir.
  - Canlı görüntü akışı için ayrı `<img>` (MJPEG) veya optimize canvas kullanılır; React state içine base64 kare basılmaz.

---

## 3. Kullanıcı Deneyimi (UX) Kuralları
- **Durum Geri Bildirimi:** Her veri çeken bileşende `Skeleton` yükleme durumu, veri yoksa anlamlı `Empty State`, hata durumunda net aksiyon sunan `Error State` ve kritik işlemlerde `Toast` bildirimi bulunmalıdır.
- **Mobil Öncelikli (Responsive):** Alt navigasyon çubuğu başparmak erişimine uygun (min `44x44px` dokunma alanı); masaüstünde kontrol odası (control-room) yerleşimine geçiş yapar.
- **Erişilebilirlik:** WCAG AA kontrast oranı, odak halkaları (`focus-visible`), klavye navigasyonu ve `aria-label` etiketleri eksiksiz olmalıdır.
- **Tek Tıkla Demo Modu:** Kamera veya Arduino bağlı olmadığında bile sunum/test yapılabilmesi için tüm sistemi sentetik/simülasyon verisiyle çalıştıran `Demo Modu` her zaman hazır ve erişilebilir olmalıdır.

---

## 4. UI/UX Tasarım Kuralları (Anti-AI-Look / SCADA Estetiği)
- **Yasaklar:** Mor/pembe gradyanlar, neon glow efektleri (`box-shadow: 0 0 20px ...`), cam efektli (glassmorphism) aşırı şeffaf kartlar, içi boş dekoratif widget'lar **kesinlikle kullanılmaz**.
- **Renk Paleti:**
  - Ana Arka Plan: `#0B0F14`
  - Yüzey / Kart Arka Planı: `#111827` (ikincil yüzey `#161E2E`)
  - Kenarlıklar: `1px solid #1F2937` (odak/aktif: `#374151`)
  - Birincil Metin: `#F3F4F6`, İkincil Metin: `#9CA3AF`
  - Durum Renkleri:
    - Boş / Sağlıklı (Yeşil): `#10B981`
    - Dolu / Hata (Kırmızı): `#EF4444`
    - Uyarı / Beklemede (Kehribar): `#F59E0B`
    - Bilgi / Telemetri (Buz Mavisi): `#38BDF8`
- **Tipografi ve Ölçü:**
  - Font: `Inter` veya `Plus Jakarta Sans` (monospace telemetri için `JetBrains Mono`).
  - Tüm sayaç, saat, doluluk yüzdesi ve mesafe değerlerinde `font-variant-numeric: tabular-nums` zorunludur.
  - Boşluk sistemi: `4px` / `8px` katları (`4, 8, 12, 16, 24, 32px`).

---

## 5. Kod Kalitesi ve Donanım Sabitleri
- **Tek Doğruluk Kaynağı:** Toplam park kapasitesi `4` (`P1..P4`), Arduino pinleri (`Trig: D6`, `Echo: D7`, `Servo: D9`, `Green LED: D4`, `Red LED: D5`, `Buzzer: D3`, `LCD: I2C A4/A5`) merkezi konfigürasyonda tanımlanır.
- **Modülerlik:** İş mantığı router dosyalarına gömülmez; `services/`, `core/`, `models/`, `schemas/` katmanları temiz tutulur.
