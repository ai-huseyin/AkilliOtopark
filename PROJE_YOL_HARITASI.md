# AI-PARK — Profesyonel Akıllı Otopark Yönetim Sistemi Yol Haritası

Bu belge, **AI-PARK** projesinin sıfırdan üretime hazır (production-grade) hale getirilmesi için tasarlanmış **14 fazlı, token dostu** geliştirme planıdır. Her faz kendi bağımsız dokümanına (`docs/fazlar/faz-XX.md`) sahiptir; geliştirme sırasında yalnızca aktif fazın dosyası okunarak bağlam temiz ve odaklı tutulur.

---

## 1. Proje Özeti ve Donanım Kapsamı
- **Kapasite:** 4 park yerli fiziksel otopark prototipi (`Toplam Kapasite: 4`, Alanlar: `P1`, `P2`, `P3`, `P4`).
- **Donanım (Arduino UNO R3):**
  - `HC-SR04` Ultrasonik Mesafe Sensörü (Giriş kapısı algılama — `D6` Trig / `D7` Echo)
  - `SG90` Mikro Servo Motor (Giriş bariyeri — `D9`)
  - `16x2 I2C LCD` Ekran (`A4` SDA / `A5` SCL)
  - `Yeşil LED` (`D4` — Boş yer mevcut / Giriş onay) & `Kırmızı LED` (`D5` — Otopark dolu / Uyarı)
  - `Piezo Buzzer` (`D3` — Sesli uyarı / Bariyer bildirimi)
- **Kamera Soyutlama Katmanı (Telefon Kamerası Odaklı):**
  - `IP Webcam (MJPEG/HTTP)`
  - `RTSP` akışı
  - `Sanal USB (DroidCam / Iriun — OpenCV VideoCapture)`
  - `Demo Video / Sentetik Simülasyon`
- **Arayüz Yapısı (4 Ana Sekme + ROI Kalibrasyon):**
  - `Ana Sayfa (Dashboard)`: Canlı kamera yayını, 4 park yeri durum kartı, bariyer/donanım kontrolü ve üst telemetri çubuğu.
  - `Grafikler (Analitik)`: Doluluk trendleri, ML 1-2 saatlik yoğunluk tahmini, ortalama park süresi ve CSV/JSON dışa aktarma.
  - `Bildirimler`: Olay günlüğü, eşik/kural tabanlı uyarılar ve okundu/filtreleme yönetimi.
  - `Profil & Ayarlar`: Kamera kaynağı seçimi, Arduino seri port/simülatör ayarları, sistem eşikleri ve tema/hesap ayarları.
  - `ROI Kalibrasyon (Hızlı Erişim Modal/Sayfa)`: Tarayıcı üzerinden 4 park alanının poligon/dikdörtgen koordinatlarını çizme ve kaydetme.

---

## 2. Dört Temel Kalite Direği
1. **Güvenlik (Zero Vulnerability):** `.env` tabanlı sır yönetimi, Pydantic girdi doğrulama, sıkı CORS, rate limiting, güvenlik başlıkları (CSP, X-Content-Type-Options, X-Frame-Options), SQLite/ORM parametreli sorgular, WebSocket token doğrulaması ve SSRF koruması (IP Webcam URL beyaz liste/yerel ağ kontrolü).
2. **Performans ve Hız:** Asenkron FastAPI + WebSocket, ana thread'i bloklamayan ayrı CV worker thread'i, kare boyutlandırma, FPS sınırlama, optimize MJPEG akışı ve hafif frontend bundle'ı.
3. **Kullanıcı Deneyimi (UX):** Skeleton yükleyiciler, boş durum (empty state) ekranları, anlaşılır hata mesajları ve toast bildirimleri, tek elle mobil kullanım, erişilebilir kontrast, klavye kısayolları ve tek tıkla **Demo Modu**.
4. **Tasarım Kalitesi (Anti-AI-Look):** Mor gradyan ve neon glow yok. Gerçek SCADA/telemetri paneli estetiği: mat koyu arka plan (`#0B0F14` / `#111827`), `1px solid` ince kenarlıklar, `Inter` / `Plus Jakarta Sans` tipografi, `tabular-nums`, 4px/8px boşluk sistemi ve sade durum renkleri.

---

## 3. Ana Faz Kontrol Listesi (Master TODO)

- [x] **Faz 01:** [Mimari, Klasör Yapısı, Ortam ve Güvenlik Temeli](docs/fazlar/faz-01.md)
- [x] **Faz 02:** [Veritabanı Şeması, Modeller ve Güvenli Veri Katmanı](docs/fazlar/faz-02.md)
- [x] **Faz 03:** [Telefon Kamerası Akış Motoru (IP/USB/Demo Soyutlama)](docs/fazlar/faz-03.md)
- [x] **Faz 04:** [OpenCV Park Yeri Tespit Motoru (ROI + Kararlılık Filtresi)](docs/fazlar/faz-04.md)
- [x] **Faz 05:** [Tarayıcı İçi ROI Kalibrasyon Editörü (Görsel Araç)](docs/fazlar/faz-05.md)
- [x] **Faz 06:** [Arduino UNO Seri Haberleşme Köprüsü ve Simülatör](docs/fazlar/faz-06.md)
- [x] **Faz 07:** [Makine Öğrenmesi Yoğunluk Tahmin Modülü (1-2 Saat)](docs/fazlar/faz-07.md)
- [x] **Faz 08:** [Backend REST API, WebSocket ve Güvenlik Sertleştirmesi](docs/fazlar/faz-08.md)
- [x] **Faz 09:** [Frontend Tasarım Sistemi, Layout ve Navigasyon İskeleti](docs/fazlar/faz-09.md)
- [x] **Faz 10:** [Ana Sayfa (Dashboard), Canlı Yayın ve Telemetri Çubuğu](docs/fazlar/faz-10.md)
- [x] **Faz 11:** [Grafikler (Analitik) ve CSV/JSON Veri Dışa Aktarma](docs/fazlar/faz-11.md)
- [x] **Faz 12:** [Bildirim Merkezi ve Otomatik Olay Kuralları Motoru](docs/fazlar/faz-12.md)
- [x] **Faz 13:** [Profil, Sistem Ayarları, Tema ve Kamera Yönetim Paneli](docs/fazlar/faz-13.md)
- [x] **Faz 14:** [Güvenlik Denetimi, Performans Testi, Demo Modu ve Dokümantasyon](docs/fazlar/faz-14.md)
- [x] **Faz 15:** [Derinlemesine Güvenlik Sertleştirme ve Güvenlik Testleri](docs/fazlar/faz-15.md)

---

## 4. Çalışma Protokolü
1. Her faz öncesinde yalnızca ilgili `docs/fazlar/faz-XX.md` dosyası ve `.cursor/rules/ai-park.md` kuralları referans alınır.
2. Faz tamamlandığında doğrulama testleri çalıştırılır ve bu dosyadaki ilgili `[ ]` maddesi `[x]` olarak güncellenir.
3. Kullanıcı onayı alınmadan bir sonraki faza geçilmez.
