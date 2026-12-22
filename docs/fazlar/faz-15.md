# Faz 15: Derinlemesine Güvenlik Sertleştirme ve Güvenlik Testleri (Security Hardening)

## Amaç
AI-PARK sisteminin backend (FastAPI, WebSocket, MJPEG), donanım köprüsü (Arduino seri port), telefon kamerası akışı (IP Webcam/SSRF) ve frontend (React/Vite/TypeScript) katmanlarını gerçek dünya saldırı senaryolarına karşı test etmek, bulunan açıkları kapatmak ve doğrulanmış bir güvenlik kontrol raporu üretmek.

## Bağımlılıklar
* `faz-01.md` ile `faz-14.md` arasındaki tüm fazların tamamlanmış olması.
* Uygulamanın yerel ortamda sorunsuz ayağa kalkması ve temel testlerin geçmesi.

## Görev Listesi (TODO)

### 1. Kimlik Doğrulama, Gizli Bilgi (Secrets) ve Repo Hijyeni
- [x] Proje genelinde (Git geçmişi dahil) hardcoded API anahtarı, token, şifre veya özel IP adresi taraması yap; tespit edilenleri `.env` içine taşı.
- [x] `.env`, `*.db`, `*.sqlite`, `roi_config.json` (kişisel/ortam ayarları varsa) ve log dosyalarının `.gitignore` içinde olduğunu doğrula.
- [x] Debug/geliştirme modunun üretim ortamında kapalı olduğunu kontrol et (`DEBUG=false`); hata yanıtlarında stack trace veya dosya yolu sızıntısını engelle.
- [x] Tüm yönetim/yazma endpoint’leri (`POST/PUT/DELETE` — kamera URL güncelleme, ROI kaydetme, Demo Modu açma, bildirim temizleme, ML yeniden eğitim) için API Key / yerel erişim token kontrolünü doğrula.

### 2. SSRF ve Telefon Kamerası (IP Webcam / RTSP) Güvenliği
- [x] Kamera URL doğrulayıcısını sıkılaştır: Yalnızca izin verilen protokolleri (`http`, `https`, `rtsp`) kabul et; `file://`, `ftp://`, `gopher://`, `javascript:` gibi şemaları reddet.
- [x] Cloud metadata adreslerini (`169.254.169.254`, `metadata.google.internal`) ve beklenen dışı portları/hedefleri engelle; DNS rebinding riskine karşı çözümlenen IP’yi doğrula.
- [x] Yönlendirme (HTTP 301/302 redirect) takibini kapat veya her yönlendirme hedefini aynı SSRF filtresinden geçir.
- [x] Kamera bağlantı zaman aşımı (timeout) ve maksimum kare boyutu limiti (DoS/RAM şişmesi koruması) uygula.

### 3. API, WebSocket, Rate Limiting ve Giriş Doğrulama
- [x] Tüm FastAPI endpoint’lerinde Pydantic şemalarını gözden geçir: maksimum string uzunluğu, sayısal sınırlar (`P1-P4` aralığı, geçerli koordinat `[0..1]`), beklenmeyen ek alan reddi (`extra="forbid"`).
- [x] `/api/camera/stream` (MJPEG) ve WebSocket bağlantıları için eşzamanlı bağlantı limiti ve rate limiting ekle; aşırı isteklerde `429 Too Many Requests` döndür.
- [x] WebSocket mesajlarını sunucu tarafında doğrula; boyut sınırı ve geçersiz JSON koruması ekle.
- [x] CORS ayarlarında `allow_origins=["*"]` kullanılmadığını doğrula; yalnızca izin verilen frontend origin’lerini ve gerekli HTTP metotlarını tanımla.
- [x] HTTP güvenlik başlıklarını middleware ile doğrula ve sıkılaştır (`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`).

### 4. Dosya, Veritabanı ve Dışa Aktarma Güvenliği
- [x] SQLAlchemy/ORM sorgularında ham string birleştirme (SQL Injection riski) olmadığını doğrula; tüm sorgular parametreli olmalı.
- [x] `roi_config.json` okuma/yazma işlemlerinde path traversal (`../`) koruması ve şema doğrulaması uygula; atomik yazma (temp file → rename) kullan.
- [x] **CSV Formula Injection Koruması:** Grafikler ekranındaki CSV dışa aktarma modülünde `=`, `+`, `-`, `@`, `\t`, `\r` ile başlayan hücreleri güvenli şekilde kaçır (escape).
- [x] Log dosyalarında hassas bilgilerin (token, şifre, tam URL kimlik bilgileri) maskelendiğini ve log rotasyonu / boyut limiti bulunduğunu doğrula.

### 5. Arduino Seri Port ve Sistem Komutu Güvenliği
- [x] Seri port seçiminde kullanıcıdan gelen değeri `serial.tools.list_ports` ile sistemdeki gerçek mevcut port listesiyle (allowlist) eşleştir.
- [x] Backend içinde gereksiz `subprocess`, `os.system`, `eval`, `exec`, `pickle` veya güvensiz YAML (`yaml.load`) kullanımı olmadığını doğrula.
- [x] Arduino’dan gelen bozuk, aşırı uzun veya beklenmeyen seri mesajların backend’i çökertmesini (DoS/parser crash) engelleyen maksimum satır uzunluğu ve hata yakalama ekle.

### 6. Frontend (React / Vite / TypeScript) Güvenliği
- [x] `dangerouslySetInnerHTML`, `innerHTML`, `eval` veya doğrulanmamış dinamik URL (`href`/`src`) kullanımlarını tara ve temizle (XSS koruması).
- [x] `localStorage` içinde gizli token/şifre tutulmadığını doğrula (yalnızca tema gibi zararsız UI tercihleri; token `sessionStorage` içinde).
- [x] Üretim derlemesinde (`npm run build`) kaynak haritalarının (`sourcemap`) kapalı olduğunu kontrol et.

### 7. Bağımlılık Taraması ve Otomatik Güvenlik Testleri
- [x] Backend bağımlılıklarını tara (`pip-audit` veya `safety`) ve kritik/yüksek (High/Critical) zafiyetleri güncelle (`pytest` `9.2.0` sürümüne yükseltildi; `pip-audit`: `No known vulnerabilities found`).
- [x] Frontend bağımlılıklarını tara (`npm audit --audit-level=high`) ve kritik açıkları gider (`found 0 vulnerabilities`).
- [x] `backend/tests/test_security.py` dosyasına otomatik güvenlik testlerini ekle ve çalıştır (`10/10` geçti).
- [x] `docs/GUVENLIK_RAPORU.md` dosyasını oluştur: yapılan kontroller, tespit edilen bulgular, uygulanan düzeltmeler ve kalan riskler.
