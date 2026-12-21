# Faz 06 — Arduino UNO Seri Haberleşme Köprüsü ve Simülatör

## Hedef
Arduino UNO R3 donanımı (`HC-SR04`, `SG90 Servo`, `16x2 I2C LCD`, `Yeşil/Kırmızı LED`, `Piezo Buzzer`) için güvenilir Arduino C++ firmware'ini yazmak ve Python tarafında hem gerçek seri port (`pyserial`) hem de donanımsız **Arduino Simülatörü** ile çalışan köprü servisini kurmaktır.

## Kapsam ve Yapılacaklar
1. **Arduino Firmware (`hardware/arduino/ai_park_controller/ai_park_controller.ino`):**
   - Pin tanımları:
     - `HC-SR04`: Trig `D6`, Echo `D7`
     - `SG90 Servo`: `D9` (Kapalı: `0°`, Açık: `90°` yumuşak hareket)
     - `Yeşil LED`: `D4`, `Kırmızı LED`: `D5`, `Piezo Buzzer`: `D3`
     - `16x2 I2C LCD`: `A4` (SDA) / `A5` (SCL) (`0x27` / `0x3F`)
   - JSON veya sade satır tabanlı seri protokol (`115200 baud` veya `9600 baud`):
     - Arduino -> PC: `{"dist_cm": 14.2, "barrier": "CLOSED", "gate_trigger": true}`
     - PC -> Arduino: `{"cmd": "SET_STATUS", "free": 2, "total": 4, "barrier": "OPEN", "buzzer": "BEEP"}`
   - LCD güncelleme: Satır 1: `AI-PARK  BOS:2/4`, Satır 2: `DURUM: ACIK/DOLU`.
   - Otopark doluysa (`free == 0`) Kırmızı LED yak, Yeşil LED söndür, bariyer açma talebini reddet ve kısa buzzer uyarısı ver.
2. **Python Seri Köprü ve Simülatör (`backend/app/services/hardware/arduino_bridge.py`):**
   - `BaseHardwareBridge`: `connect()`, `send_status()`, `open_barrier()`, `close_barrier()`, `get_telemetry()`.
   - `SerialArduinoBridge`: `pyserial` ile arka plan okuma/yazma thread'i, port tarama (`list_serial_ports()`), kopma durumunda otomatik simülatöre veya güvenli bekleme moduna düşme (graceful fallback).
   - `SimulatedArduinoBridge`: Donanım yokken gerçekçi ultrasonik mesafe, bariyer durumu, LED ve LCD metni simülasyonu.

## Teslimatlar (Deliverables)
- `hardware/arduino/ai_park_controller/ai_park_controller.ino`
- `hardware/arduino/README.md` (bağlantı şeması ve pin tablosu)
- `backend/app/services/hardware/arduino_bridge.py` ve birim testleri

## Kabul Kriterleri
- [ ] Arduino bağlı değilken sistem `SimulatedArduinoBridge` ile hatasız çalışıyor.
- [ ] Seri protokol ayrıştırıcısı bozuk/yarım satırlara karşı dayanıklı (crash etmiyor).
- [ ] Bariyer aç/kapat ve kapasite=0 kilitleme mantığı testlerle doğrulanmış.
