#include "beruehrung.h"
#include <Arduino.h>
#include <Wire.h>

// Leitungen; beide Chips hängen an denselben.
static const int PIN_SDA = 1;
static const int PIN_SCL = 3;
static const uint8_t PIN_RESET = 2;        // aktiv tief
static const uint8_t PIN_MELDUNG = 4;      // Interrupt-Ausgang des Chips; nur als Eingang geschaltet, ungenutzt
static const uint32_t I2C_TAKT = 400000;   // Hz
static const uint8_t FINGER_MAX = 5;       // größere Anzahlen gelten als Lesefehler

// V1: CST328, Registeradressen 16 Bit
static const uint8_t V1_ADRESSE = 0x1A;
static const uint16_t V1_INFO_MODUS = 0xD101;     // Info-Register einblenden
static const uint16_t V1_NORMAL_MODUS = 0xD109;   // zurück in den Normalbetrieb
static const uint16_t V1_INFO = 0xD1F4;           // 24 Byte; Byte 10 und 11 sind 0xCA beim CST328
static const uint16_t V1_PUNKTE = 0xD000;         // 27 Byte Punktdaten, erster Punkt in Byte 1..3
static const uint16_t V1_ANZAHL = 0xD005;         // untere 4 Bit: Zahl der Finger; danach mit 0 quittieren

// V2: CST3530, Registeradressen 32 Bit
static const uint8_t V2_ADRESSE = 0x58;
static const uint32_t V2_PUNKTE = 0xD0070000;     // 9 Byte: Kopf und erster Punkt
static const uint32_t V2_WEITERE = 0xD0070900;    // je 5 Byte für jeden weiteren Finger
static const uint32_t V2_FERTIG = 0xD00002AB;     // Lesen abschließen

enum Chip { KEIN_CHIP, CHIP_V1, CHIP_V2 };
static Chip chip = KEIN_CHIP;

// ---------- I2C ----------
// stopp = false: Gleich danach wird gelesen, mit wiederholtem Start statt STOP dazwischen.
static bool senden(uint8_t adresse, const uint8_t *bytes, size_t anzahl, bool stopp = true) {
  Wire1.beginTransmission(adresse);
  Wire1.write(bytes, anzahl);
  return Wire1.endTransmission(stopp) == 0;
}

static bool empfangen(uint8_t adresse, uint8_t *ziel, size_t anzahl) {
  if (Wire1.requestFrom(adresse, anzahl) != anzahl) return false;
  return Wire1.readBytes(ziel, anzahl) == anzahl;
}

// V1: Registeradresse (höherwertiges Byte zuerst) als eigene Übertragung mit STOP, danach lesen.
static bool v1_register(uint16_t reg) {
  const uint8_t b[2] = {(uint8_t)(reg >> 8), (uint8_t)reg};
  return senden(V1_ADRESSE, b, 2);
}

static bool v1_lesen(uint16_t reg, uint8_t *ziel, size_t anzahl) {
  return v1_register(reg) && empfangen(V1_ADRESSE, ziel, anzahl);
}

static void v1_quittieren() {
  const uint8_t b[3] = {(uint8_t)(V1_ANZAHL >> 8), (uint8_t)V1_ANZAHL, 0x00};
  senden(V1_ADRESSE, b, 3);
}

// V2: Registeradresse, höchstes Byte zuerst.
static bool v2_register(uint32_t reg, bool stopp) {
  const uint8_t b[4] = {(uint8_t)(reg >> 24), (uint8_t)(reg >> 16), (uint8_t)(reg >> 8), (uint8_t)reg};
  return senden(V2_ADRESSE, b, 4, stopp);
}

static bool v2_lesen(uint32_t reg, uint8_t *ziel, size_t anzahl) {
  return v2_register(reg, false) && empfangen(V2_ADRESSE, ziel, anzahl);
}

// ---------- Erkennen ----------
// Reset-Leitung: hoch halten, kurz tief ziehen, wieder hoch und dem Chip Zeit zum Anlaufen geben.
static void reset_puls(uint32_t hoch_ms, uint32_t tief_ms, uint32_t anlauf_ms) {
  digitalWrite(PIN_RESET, HIGH);
  delay(hoch_ms);
  digitalWrite(PIN_RESET, LOW);
  delay(tief_ms);
  digitalWrite(PIN_RESET, HIGH);
  delay(anlauf_ms);
}

static bool v1_erkennen() {
  reset_puls(50, 5, 50);
  if (!v1_register(V1_INFO_MODUS)) return false;   // unter 0x1A meldet sich niemand
  delay(10);
  uint8_t info[24];
  if (!v1_lesen(V1_INFO, info, sizeof(info))) return false;
  v1_register(V1_NORMAL_MODUS);
  return info[10] == 0xCA && info[11] == 0xCA;
}

static bool v2_erkennen() {
  reset_puls(0, 100, 500);
  Wire1.beginTransmission(V2_ADRESSE);   // leere Übertragung: bestätigt jemand die Adresse 0x58?
  return Wire1.endTransmission() == 0;
}

bool beruehrung_start() {
  Wire1.begin(PIN_SDA, PIN_SCL, I2C_TAKT);
  pinMode(PIN_MELDUNG, INPUT);
  pinMode(PIN_RESET, OUTPUT);
  // Erst V1 prüfen: Der Reset des CST3530 dauert über eine halbe Sekunde.
  if (v1_erkennen()) chip = CHIP_V1;
  else if (v2_erkennen()) chip = CHIP_V2;
  else chip = KEIN_CHIP;
  return chip != KEIN_CHIP;
}

// ---------- Lesen ----------
static bool v1_punkt(uint16_t *x, uint16_t *y) {
  uint8_t anzahl = 0;
  if (!v1_lesen(V1_ANZAHL, &anzahl, 1)) return false;
  anzahl &= 0x0F;
  if (anzahl == 0 || anzahl > FINGER_MAX) {
    v1_quittieren();
    return false;
  }
  uint8_t d[27];
  bool ok = v1_lesen(V1_PUNKTE, d, sizeof(d));
  v1_quittieren();
  if (!ok) return false;
  *x = (uint16_t)((d[1] << 4) | (d[3] >> 4));
  *y = (uint16_t)((d[2] << 4) | (d[3] & 0x0F));
  return true;
}

static bool v2_punkt(uint16_t *x, uint16_t *y) {
  uint8_t d[9];
  if (!v2_lesen(V2_PUNKTE, d, sizeof(d))) return false;
  uint8_t anzahl = d[3] & 0x0F;
  bool ok = anzahl > 0 && anzahl <= FINGER_MAX && (d[8] & 0xF0) != 0;
  if (ok && anzahl > 1) {   // weitere Finger abholen; ausgewertet wird nur der erste
    uint8_t rest[(FINGER_MAX - 1) * 5];
    ok = v2_lesen(V2_WEITERE, rest, (size_t)(anzahl - 1) * 5);
  }
  v2_register(V2_FERTIG, true);
  if (!ok) return false;
  *x = (uint16_t)(((d[7] & 0x0F) << 8) | d[4]);
  *y = (uint16_t)(((d[7] & 0xF0) << 4) | d[5]);
  return true;
}

bool beruehrung_lesen(uint16_t *x, uint16_t *y) {
  switch (chip) {
    case CHIP_V1: return v1_punkt(x, y);
    case CHIP_V2: return v2_punkt(x, y);
    default: return false;
  }
}
