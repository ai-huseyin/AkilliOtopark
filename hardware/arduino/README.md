# AI-PARK Arduino UNO R3 Donanım Dokümantasyonu

Bu klasör `ai_park_controller.ino` firmware dosyasını ve donanım bağlantı şemasını barındırır.

## Pin Bağlantı Tablosu (Sabit Referans)

| Bileşen | Arduino Pin | Açıklama |
|---|---|---|
| HC-SR04 Trig | `D6` | Ultrasonik sensör tetikleme pini |
| HC-SR04 Echo | `D7` | Ultrasonik sensör yankı pini |
| SG90 Mikro Servo | `D9` | Giriş bariyeri PWM kontrol pini (`0°` kapalı, `90°` açık) |
| Yeşil LED | `D4` | Boş yer mevcut / Giriş onay (220Ω direnç ile) |
| Kırmızı LED | `D5` | Otopark dolu / Uyarı (220Ω direnç ile) |
| Piezo Buzzer | `D3` | Sesli uyarı / Bariyer bildirimi |
| 16x2 I2C LCD SDA | `A4` | I2C veri hattı |
| 16x2 I2C LCD SCL | `A5` | I2C saat hattı (`0x27` veya `0x3F`) |

## Güç ve Bağlantı Notları

- **SG90 Servo:** Mümkünse harici 5V kaynaktan beslenmeli ve GND hattı Arduino GND ile ortaklanmalıdır.
- **LED'ler:** `D4` ve `D5` pinlerine seri olarak `220Ω` akım sınırlama direnci bağlanmalıdır.
- **I2C LCD:** `VCC -> 5V`, `GND -> GND`, `SDA -> A4`, `SCL -> A5`. Ekranda yazı görünmezse arka potansiyometreyi ayarlayın veya firmware'deki `LCD_I2C_ADDR` değerini `0x3F` yapın.

## Seri Haberleşme Protokolü (`9600 baud`, `\n` ile sonlanan JSON)

- **Arduino -> PC (Telemetri, 250 ms periyot):**
  ```json
  {"dist_cm":14.2,"barrier":"CLOSED","gate_trigger":true}
  ```
- **PC -> Arduino (Durum ve Bariyer Komutu):**
  ```json
  {"cmd":"SET_STATUS","free":2,"total":4,"barrier":"OPEN","buzzer":"BEEP"}
  ```
- **Kapasite Kilidi:** `free == 0` iken Kırmızı LED yanar, Yeşil LED söner, bariyer açma komutları reddedilir ve kısa uyarı sesi çalınır.

## Arduino IDE Kurulumu

1. Arduino IDE Kütüphane Yöneticisi'nden `LiquidCrystal I2C` (Frank de Brabander) kütüphanesini yükleyin (`Servo.h` ve `Wire.h` yerleşiktir).
2. `hardware/arduino/ai_park_controller/ai_park_controller.ino` dosyasını açın.
3. Kart olarak **Arduino Uno** ve bağlı **COM** portunu seçip yükleyin.
4. Backend `.env` dosyasında `ARDUINO_PORT=COM3` (veya ilgili port) ve `ARDUINO_BAUDRATE=9600` ayarını doğrulayın. Donanım bağlı değilse backend otomatik olarak `SimulatedArduinoBridge` moduna geçer.
