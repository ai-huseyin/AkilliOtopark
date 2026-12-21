/*
 * AI-PARK Akıllı Otopark Yönetim Sistemi — Arduino UNO R3 Firmware
 *
 * Donanım Pinleri:
 *   - HC-SR04 Trig : D6
 *   - HC-SR04 Echo : D7
 *   - SG90 Servo   : D9  (Kapalı: 0°, Açık: 90°)
 *   - Yeşil LED    : D4
 *   - Kırmızı LED  : D5
 *   - Piezo Buzzer : D3
 *   - 16x2 I2C LCD : A4 (SDA), A5 (SCL) — Varsayılan adres: 0x27 (veya 0x3F)
 *
 * Seri Haberleşme Protokolü (9600 baud, satır sonu '\n'):
 *   Arduino -> PC:
 *     {"dist_cm":14.2,"barrier":"CLOSED","gate_trigger":true}
 *   PC -> Arduino:
 *     {"cmd":"SET_STATUS","free":2,"total":4,"barrier":"OPEN","buzzer":"BEEP"}
 */

#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Servo.h>

// --- Pin Tanımları ---
#define PIN_TRIG        6
#define PIN_ECHO        7
#define PIN_SERVO       9
#define PIN_LED_GREEN   4
#define PIN_LED_RED     5
#define PIN_BUZZER      3

// --- Sabitler ---
#define SERIAL_BAUDRATE       9600
#define LCD_I2C_ADDR          0x27   // Alternatif modüller için 0x3F
#define LCD_COLS              16
#define LCD_ROWS              2

#define BARRIER_CLOSED_ANGLE  0
#define BARRIER_OPEN_ANGLE    90
#define SERVO_STEP_INTERVAL   15     // ms (yumuşak hareket adımı)
#define SERVO_STEP_DEG        3

#define GATE_TRIGGER_CM       15.0f  // Araç algılama eşiği (cm)
#define TELEMETRY_INTERVAL_MS 250    // PC'ye telemetri gönderme periyodu
#define SERIAL_BUF_SIZE       192

// --- Global Nesneler ---
LiquidCrystal_I2C lcd(LCD_I2C_ADDR, LCD_COLS, LCD_ROWS);
Servo barrierServo;

// --- Sistem Durumu ---
int freeSlots = 4;
int totalSlots = 4;
bool barrierOpen = false;
int currentServoAngle = BARRIER_CLOSED_ANGLE;
int targetServoAngle = BARRIER_CLOSED_ANGLE;

float lastDistCm = 100.0f;
bool lastGateTrigger = false;

unsigned long lastTelemetryMs = 0;
unsigned long lastServoStepMs = 0;

// Seri okuma tamponu
char serialBuffer[SERIAL_BUF_SIZE];
uint8_t serialPos = 0;

// Buzzer zamanlayıcı (non-blocking)
unsigned long buzzerOffMs = 0;
bool buzzerActive = false;

// --- Yardımcı Fonksiyonlar ---

void triggerBuzzer(unsigned int freqHz, unsigned long durationMs) {
  tone(PIN_BUZZER, freqHz);
  buzzerOffMs = millis() + durationMs;
  buzzerActive = true;
}

void updateBuzzer() {
  if (buzzerActive && (long)(millis() - buzzerOffMs) >= 0) {
    noTone(PIN_BUZZER);
    buzzerActive = false;
  }
}

float measureDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  // 30ms timeout (~500 cm max)
  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (duration == 0) {
    return 400.0f;
  }
  float dist = (duration * 0.0343f) / 2.0f;
  if (dist < 2.0f) dist = 2.0f;
  if (dist > 400.0f) dist = 400.0f;
  return dist;
}

void updateLeds() {
  if (freeSlots <= 0) {
    digitalWrite(PIN_LED_GREEN, LOW);
    digitalWrite(PIN_LED_RED, HIGH);
  } else {
    digitalWrite(PIN_LED_GREEN, HIGH);
    digitalWrite(PIN_LED_RED, LOW);
  }
}

void updateLcd() {
  char line1[17];
  char line2[17];

  int safeFree = freeSlots < 0 ? 0 : freeSlots;
  int safeTotal = totalSlots < 1 ? 4 : totalSlots;

  snprintf(line1, sizeof(line1), "AI-PARK  BOS:%d/%d", safeFree, safeTotal);
  if (safeFree <= 0) {
    snprintf(line2, sizeof(line2), "DURUM: DOLU     ");
  } else if (barrierOpen) {
    snprintf(line2, sizeof(line2), "BARIYER: ACIK   ");
  } else {
    snprintf(line2, sizeof(line2), "DURUM: ACIK     ");
  }

  // Satır sonlarını boşlukla doldur (16 karakter)
  for (int i = strlen(line1); i < 16; i++) line1[i] = ' ';
  line1[16] = '\0';
  for (int i = strlen(line2); i < 16; i++) line2[i] = ' ';
  line2[16] = '\0';

  lcd.setCursor(0, 0);
  lcd.print(line1);
  lcd.setCursor(0, 1);
  lcd.print(line2);
}

void updateServo() {
  if (currentServoAngle == targetServoAngle) {
    return;
  }
  unsigned long now = millis();
  if (now - lastServoStepMs < SERVO_STEP_INTERVAL) {
    return;
  }
  lastServoStepMs = now;

  if (currentServoAngle < targetServoAngle) {
    currentServoAngle += SERVO_STEP_DEG;
    if (currentServoAngle > targetServoAngle) {
      currentServoAngle = targetServoAngle;
    }
  } else {
    currentServoAngle -= SERVO_STEP_DEG;
    if (currentServoAngle < targetServoAngle) {
      currentServoAngle = targetServoAngle;
    }
  }
  barrierServo.write(currentServoAngle);
}

// Basit JSON anahtar ayrıştırıcıları (harici kütüphane gerektirmez)
bool extractJsonInt(const char* json, const char* key, int* outVal) {
  char pattern[32];
  snprintf(pattern, sizeof(pattern), "\"%s\"", key);
  const char* pos = strstr(json, pattern);
  if (!pos) return false;
  pos = strchr(pos, ':');
  if (!pos) return false;
  pos++;
  while (*pos == ' ' || *pos == '\t') pos++;
  if (*pos == '\0' || (!isdigit(*pos) && *pos != '-')) return false;
  *outVal = atoi(pos);
  return true;
}

bool extractJsonString(const char* json, const char* key, char* outBuf, size_t maxLen) {
  char pattern[32];
  snprintf(pattern, sizeof(pattern), "\"%s\"", key);
  const char* pos = strstr(json, pattern);
  if (!pos) return false;
  pos = strchr(pos, ':');
  if (!pos) return false;
  pos = strchr(pos, '"');
  if (!pos) return false;
  pos++;
  size_t i = 0;
  while (*pos && *pos != '"' && i < maxLen - 1) {
    outBuf[i++] = *pos++;
  }
  outBuf[i] = '\0';
  return i > 0;
}

void handleSerialCommand(const char* line) {
  if (line[0] != '{') {
    return;
  }

  char cmd[24] = {0};
  if (!extractJsonString(line, "cmd", cmd, sizeof(cmd))) {
    return;
  }

  if (strcmp(cmd, "SET_STATUS") == 0) {
    int parsedFree = freeSlots;
    int parsedTotal = totalSlots;
    extractJsonInt(line, "free", &parsedFree);
    extractJsonInt(line, "total", &parsedTotal);

    if (parsedTotal >= 1 && parsedTotal <= 99) {
      totalSlots = parsedTotal;
    }
    if (parsedFree >= 0 && parsedFree <= totalSlots) {
      freeSlots = parsedFree;
    }

    char barrierCmd[16] = {0};
    if (extractJsonString(line, "barrier", barrierCmd, sizeof(barrierCmd))) {
      if (strcmp(barrierCmd, "OPEN") == 0) {
        if (freeSlots <= 0) {
          // Kapasite doluysa bariyer açma talebini reddet
          barrierOpen = false;
          targetServoAngle = BARRIER_CLOSED_ANGLE;
          triggerBuzzer(900, 250);
        } else {
          barrierOpen = true;
          targetServoAngle = BARRIER_OPEN_ANGLE;
        }
      } else if (strcmp(barrierCmd, "CLOSED") == 0) {
        barrierOpen = false;
        targetServoAngle = BARRIER_CLOSED_ANGLE;
      }
    } else if (freeSlots <= 0 && barrierOpen) {
      // Otopark dolduğunda açık bariyeri kapat
      barrierOpen = false;
      targetServoAngle = BARRIER_CLOSED_ANGLE;
    }

    char buzzerCmd[16] = {0};
    if (extractJsonString(line, "buzzer", buzzerCmd, sizeof(buzzerCmd))) {
      if (strcmp(buzzerCmd, "BEEP") == 0) {
        triggerBuzzer(1800, 120);
      } else if (strcmp(buzzerCmd, "DENY") == 0) {
        triggerBuzzer(800, 300);
      }
    }

    updateLeds();
    updateLcd();
  } else if (strcmp(cmd, "OPEN_BARRIER") == 0) {
    if (freeSlots <= 0) {
      barrierOpen = false;
      targetServoAngle = BARRIER_CLOSED_ANGLE;
      triggerBuzzer(800, 300);
    } else {
      barrierOpen = true;
      targetServoAngle = BARRIER_OPEN_ANGLE;
      triggerBuzzer(1800, 100);
    }
    updateLcd();
  } else if (strcmp(cmd, "CLOSE_BARRIER") == 0) {
    barrierOpen = false;
    targetServoAngle = BARRIER_CLOSED_ANGLE;
    updateLcd();
  }
}

void readSerialInput() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      serialBuffer[serialPos] = '\0';
      if (serialPos > 0) {
        handleSerialCommand(serialBuffer);
      }
      serialPos = 0;
    } else if (serialPos < SERIAL_BUF_SIZE - 1) {
      serialBuffer[serialPos++] = c;
    } else {
      // Taşma durumunda tamponu sıfırla
      serialPos = 0;
    }
  }
}

void sendTelemetry() {
  Serial.print("{\"dist_cm\":");
  Serial.print(lastDistCm, 1);
  Serial.print(",\"barrier\":\"");
  Serial.print(barrierOpen ? "OPEN" : "CLOSED");
  Serial.print("\",\"gate_trigger\":");
  Serial.print(lastGateTrigger ? "true" : "false");
  Serial.println("}");
}

// --- Arduino Setup & Loop ---

void setup() {
  Serial.begin(SERIAL_BAUDRATE);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  barrierServo.attach(PIN_SERVO);
  barrierServo.write(BARRIER_CLOSED_ANGLE);

  lcd.init();
  lcd.backlight();

  updateLeds();
  updateLcd();

  // Başlangıç kısa bip
  triggerBuzzer(2000, 80);
}

void loop() {
  readSerialInput();
  updateServo();
  updateBuzzer();

  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    lastDistCm = measureDistanceCm();
    lastGateTrigger = (lastDistCm > 0.0f && lastDistCm <= GATE_TRIGGER_CM);
    sendTelemetry();
  }
}
