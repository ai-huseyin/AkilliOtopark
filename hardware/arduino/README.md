# AI-PARK Arduino UNO R3 Donanım Dokümantasyonu

Bu klasör `ai_park_controller.ino` firmware dosyasını ve donanım bağlantı şemasını barındırır (Faz 06'da tam implementasyon yapılacaktır).

## Pin Bağlantı Tablosu (Sabit Referans)

| Bileşen | Arduino Pin | Açıklama |
|---|---|---|
| HC-SR04 Trig | `D6` | Ultrasonik sensör tetikleme pini |
| HC-SR04 Echo | `D7` | Ultrasonik sensör yankı pini |
| SG90 Mikro Servo | `D9` | Giriş bariyeri PWM kontrol pini |
| Yeşil LED | `D4` | Boş yer mevcut / Giriş onay |
| Kırmızı LED | `D5` | Otopark dolu / Uyarı |
| Piezo Buzzer | `D3` | Sesli uyarı / Bariyer bildirimi |
| 16x2 I2C LCD SDA | `A4` | I2C veri hattı |
| 16x2 I2C LCD SCL | `A5` | I2C saat hattı |
