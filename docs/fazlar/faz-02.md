# Faz 02 — Veritabanı Şeması, Modeller ve Güvenli Veri Katmanı

## Hedef
4 park yerli AI-PARK sisteminin kalıcı veri katmanını SQLAlchemy ORM + SQLite (WAL modu destekli) ile kurmak; tüm sorguların parametreli/ORM tabanlı olmasını sağlamak ve başlangıç seed verilerini oluşturmaktır.

## Kapsam ve Yapılacaklar
1. **Veritabanı Bağlantısı (`backend/app/core/database.py`):**
   - Async/sync uyumlu SQLAlchemy engine ve session yönetimi.
   - SQLite için `PRAGMA journal_mode=WAL;` ve `PRAGMA foreign_keys=ON;` ayarları (eşzamanlı okuma/yazma performansı için).
2. **ORM Modelleri (`backend/app/models/`):**
   - `ParkingSpot`: `id`, `code` (`P1`..`P4`), `name`, `is_occupied`, `confidence`, `roi_polygon_json`, `last_changed_at`, `updated_at`.
   - `OccupancyLog`: `id`, `spot_code`, `event_type` (`ENTER`, `EXIT`, `MANUAL_OVERRIDE`), `occupied_count`, `duration_seconds`, `source` (`CAMERA`, `SENSOR`, `DEMO`), `created_at`.
   - `SystemSetting`: `key`, `value`, `value_type`, `updated_at` (kamera kaynağı, eşik değerleri, demo modu, tema vb.).
   - `Notification`: `id`, `level` (`INFO`, `WARNING`, `CRITICAL`), `category`, `title`, `message`, `is_read`, `created_at`.
   - `TelemetrySnapshot`: `id`, `occupied_count`, `free_count`, `barrier_state`, `ultrasonic_cm`, `fps`, `created_at` (ML ve grafikler için saatlik/dakikalık özet).
3. **Pydantic Şemaları (`backend/app/schemas/`):**
   - Girdi/çıktı doğrulama şemaları (`extra="forbid"`).
4. **Seed & Repository Katmanı:**
   - Uygulama ilk açılışında `P1`, `P2`, `P3`, `P4` kayıtlarını ve varsayılan `SystemSetting` değerlerini idempotent olarak oluşturan `seed_initial_data()` fonksiyonu.

## Teslimatlar (Deliverables)
- `backend/app/core/database.py`
- `backend/app/models/*.py`
- `backend/app/schemas/*.py`
- `backend/app/services/seed.py` ve birim testleri

## Kabul Kriterleri
- [x] Veritabanı tabloları otomatik oluşuyor ve `P1..P4` başlangıç kayıtları idempotent ekleniyor.
- [x] Tüm veri erişimleri ORM üzerinden yapılıyor (ham SQL string birleştirme yok).
- [x] CRUD ve seed testleri `pytest` ile geçiyor.
