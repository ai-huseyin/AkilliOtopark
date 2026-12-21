# Faz 01 — Mimari, Klasör Yapısı, Ortam ve Güvenlik Temeli

## Hedef
Projenin backend, frontend, donanım (Arduino) ve dokümantasyon klasör yapısını oluşturmak; Python/Node bağımlılıklarını, `.env` yapılandırmasını, merkezi konfigürasyon (Pydantic Settings) ve yapılandırılmış loglama altyapısını kurmaktır.

## Kapsam ve Yapılacaklar
1. **Klasör İskeleti:**
   - `backend/` (`app/core/`, `app/models/`, `app/schemas/`, `app/services/`, `app/api/`, `app/ml/`, `tests/`)
   - `frontend/` (React + Vite + TypeScript + Tailwind CSS)
   - `hardware/arduino/` (`ai_park_controller.ino` ve pin dokümantasyonu için yer)
   - `data/` (SQLite DB, ROI konfigürasyonu, örnek demo videoları için `.gitkeep`)
2. **Ortam ve Sır Yönetimi:**
   - `.env.example` ve yerel `.env` şablonu: `APP_ENV`, `SECRET_KEY`, `API_TOKEN`, `CORS_ORIGINS`, `DATABASE_URL`, `CAMERA_SOURCE_TYPE`, `CAMERA_SOURCE_URL`, `ARDUINO_PORT`, `ARDUINO_BAUDRATE`, `DEMO_MODE`, `TOTAL_CAPACITY=4`.
   - `.gitignore` (`.env`, `*.db`, `__pycache__`, `node_modules`, `dist`, `.venv`).
3. **Merkezi Konfigürasyon (`backend/app/core/config.py`):**
   - `pydantic-settings` ile tip güvenli ayar yükleme.
   - Güvenli varsayılanlar ve üretim ortamında zayıf `SECRET_KEY` kontrolü.
4. **Loglama ve Sağlık Kontrolü:**
   - JSON/yapılandırılmış loglama (`backend/app/core/logging.py`), hassas verilerin (token/şifre) loglarda maskelenmesi.
   - İlk FastAPI giriş noktası (`backend/app/main.py`) ve `GET /api/health` endpoint'i.
5. **Paket Yönetimi:**
   - `backend/requirements.txt` (FastAPI, Uvicorn, Pydantic, SQLAlchemy, OpenCV-headless, PySerial, Scikit-learn/NumPy, SlowAPI, Pytest).
   - `frontend/package.json` temel kurulumu.

## Teslimatlar (Deliverables)
- Temiz monorepo klasör yapısı
- `.env.example`, `.gitignore`
- `backend/app/core/config.py`, `backend/app/core/logging.py`, `backend/app/main.py`
- Çalışan `GET /api/health` testi

## Kabul Kriterleri
- [x] `uvicorn app.main:app` hatasız ayağa kalkıyor ve `/api/health` `200 OK` dönüyor.
- [x] Kod içinde hiçbir hardcoded gizli anahtar veya şifre yok.
- [x] `.env.example` tüm gerekli değişkenleri açıklayıcı şekilde içeriyor.
