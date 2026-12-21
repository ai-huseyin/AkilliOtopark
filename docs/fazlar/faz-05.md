# Faz 05 — Tarayıcı İçi ROI Kalibrasyon Editörü (Görsel Araç)

## Hedef
Kullanıcının telefon kamerasını otopark maketine yerleştirdikten sonra kod yazmadan, doğrudan tarayıcı üzerinden 4 park alanının (`P1`, `P2`, `P3`, `P4`) köşe noktalarını çizip, sürükleyip kaydedebileceği API ve görsel kalibrasyon aracını tasarlamaktır.

## Kapsam ve Yapılacaklar
1. **Backend ROI Kalibrasyon API (`backend/app/api/roi.py`):**
   - `GET /api/roi`: Mevcut `P1..P4` normalize koordinatlarını ve aktif kare çözünürlüğünü döner.
   - `PUT /api/roi`: Pydantic ile doğrulanmış 4 park alanı poligonlarını (en az 3, en fazla 8 köşe; `0.0 <= x, y <= 1.0` sınır kontrolü) günceller, DB'ye kaydeder ve Vision Detector'a anlık uygular.
   - `POST /api/roi/reset`: Varsayılan 4'lü ızgara düzenine sıfırlar.
   - `GET /api/camera/snapshot`: Kalibrasyon arka planı için tekil yüksek kaliteli JPEG kare döner.
2. **Frontend ROI Editör Bileşeni (`frontend/src/components/roi/RoiCalibrationModal.tsx`):**
   - HTML5 `<canvas>` veya SVG tabanlı etkileşimli editör.
   - Aktif alan seçici (`P1`, `P2`, `P3`, `P4`), köşe noktası sürükleme (drag & drop), 4 noktalı hızlı dikdörtgen yerleştirme ve dokunmatik (touch) desteği.
   - Canlı anlık önizleme, "Sıfırla" ve "Kaydet" aksiyonları + toast geri bildirimi.

## Teslimatlar (Deliverables)
- `backend/app/api/roi.py` ve Pydantic ROI doğrulama testleri
- `frontend/src/components/roi/RoiCalibrationModal.tsx` (Faz 9'daki tasarım sistemiyle uyumlu olacak şekilde API sözleşmesi ve bileşen taslağı)

## Kabul Kriterleri
- [x] Geçersiz koordinatlar (`< 0` veya `> 1`, eksik nokta) API tarafından `422` ile reddediliyor.
- [x] Kaydedilen ROI değişiklikleri kamera akışı yeniden başlatılmadan anında tespit motoruna yansıyor.
- [x] Hem fare hem dokunmatik ekranda köşe sürükleme sorunsuz çalışıyor.
