# Faz 09 — Frontend Tasarım Sistemi, Layout ve Navigasyon İskeleti

## Hedef
Yapay zekâ şablonu görüntüsünden tamamen uzak, gerçek bir SCADA/telemetri kontrol odası estetiğine (`#0B0F14` mat koyu arka plan, `1px solid` kenarlıklar, `Inter` + `tabular-nums`) sahip tasarım sistemini, mobil öncelikli 4 sekmeli navigasyon iskeletini ve ortak UX bileşenlerini kurmaktır.

## Kapsam ve Yapılacaklar
1. **Tasarım Token'ları ve Tailwind Yapılandırması (`frontend/src/index.css`, `tailwind.config.js`):**
   - Renkler: `#0B0F14` (bg), `#111827` (surface), `#1F2937` (border), `#10B981` (boş/yeşil), `#EF4444` (dolu/kırmızı), `#F59E0B` (uyarı/kehribar), `#38BDF8` (bilgi/buz mavisi).
   - Tipografi: `Inter` / `Plus Jakarta Sans` + `JetBrains Mono`, `.tabular-nums` yardımcı sınıfı.
   - Mor gradyan ve neon glow kesinlikle yok.
2. **Ortak UX Bileşenleri (`frontend/src/components/ui/`):**
   - `Card`, `Badge`, `Button`, `Skeleton`, `EmptyState`, `ErrorState`, `ToastProvider`.
   - Erişilebilirlik: `focus-visible` halkaları, `aria-label` ve klavye kısayolları.
3. **Uygulama İskeleti ve Navigasyon (`frontend/src/components/layout/`):**
   - Üst Sabit Telemetri Çubuğu: AI-PARK logosu, canlı bağlantı durumu (WS + Kamera + Arduino), tek tıkla `Demo Modu` anahtarı ve hızlı `ROI Kalibrasyon` butonu.
   - Masaüstü: Sol kompakt kenar çubuğu (sidebar) + kontrol odası grid yapısı.
   - Mobil: Tek elle kullanıma uygun sabit alt navigasyon çubuğu (4 sekme: `Ana Sayfa`, `Grafikler`, `Bildirimler`, `Profil & Ayarlar`, min `44x44px` dokunma alanı).
4. **API & WebSocket İstemci Altyapısı (`frontend/src/services/`):**
   - Güvenli `apiClient` (token ekleme, zaman aşımı, hata normalizasyonu).
   - Otomatik yeniden bağlanan `useTelemetrySocket` hook'u (gereksiz re-render engelleyen seçici state güncellemesi).

## Teslimatlar (Deliverables)
- `frontend/src/index.css` & tema token'ları
- `frontend/src/components/ui/*`
- `frontend/src/components/layout/AppShell.tsx`
- `frontend/src/hooks/useTelemetrySocket.ts`

## Kabul Kriterleri
- [x] Mobil (`375px`) ve masaüstü (`1440px`) görünümlerde taşma veya hizalama hatası yok.
- [x] 4 ana sekme ve ROI Kalibrasyon modalı arasında akıcı geçiş sağlanıyor.
- [x] Bundle boyutu hafif ve `npm run build` hatasız tamamlanıyor.
