# Faz 14 — Güvenlik Denetimi, Performans Testi, Demo Modu ve Dokümantasyon

## Hedef
Tüm sistemi uçtan uca doğrulamak; güvenlik açıklarını taramak, performans/bellek profilini kontrol etmek, tek tıkla **Demo Modu** sunum senaryosunu cilalamak ve kurulum/kullanım dokümantasyonunu tamamlamaktır.

## Kapsam ve Yapılacaklar
1. **Güvenlik Denetimi (Security Audit):**
   - Kod tabanında hardcoded secret/token taraması.
   - SSRF, SQLi, XSS/CSP, CSV injection, CORS ve rate-limit testlerinin toplu çalıştırılması.
   - Bağımlılık güvenlik kontrolü (`pip` / `npm`).
2. **Performans ve Kararlılık Testi:**
   - Uzun süreli (`Demo Modu`) akışta bellek sızıntısı (memory leak) ve CPU kullanım kontrolü.
   - FastAPI event loop gecikmesi ve WebSocket mesaj gecikmesi ölçümü.
   - Frontend `vite build` bundle boyutu ve Lighthouse/erişilebilirlik kontrolü.
3. **Tek Tıkla Demo Modu Cilası:**
   - Kamera ve Arduino yokken tek butonla aktif olan, 4 park yerine (`P1..P4`) sırayla araç girip çıkan, HC-SR04/bariyer/LCD/bildirim/analitik verilerini canlı besleyen kusursuz sunum akışı.
4. **Proje Dokümantasyonu (`README.md`):**
   - Mimari diyagramı, donanım bağlantı şeması, telefon kamerası kurulum adımları, `.env` yapılandırması, çalıştırma ve test komutları.

## Teslimatlar (Deliverables)
- `README.md` (kapsamlı kurulum ve sunum rehberi)
- Tamamlanmış backend (`pytest`) ve frontend (`build` + lint/typecheck) test raporları

## Kabul Kriterleri
- [x] Tüm backend testleri (`pytest`) %100 geçiyor.
- [x] Frontend production build (`npm run build`) uyarısız/hatasız tamamlanıyor.
- [x] Tek tıkla Demo Modu sıfır harici donanımla tüm 4 sekmeyi canlı verilerle besliyor.
- [x] `PROJE_YOL_HARITASI.md` üzerindeki tüm fazlar `[x]` olarak işaretlenmiş durumda.
