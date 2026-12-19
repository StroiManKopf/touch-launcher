#include "strom.h"
#include <Arduino.h>

static const uint8_t PIN_PWR_TASTE = 6;    // gedrückt = LOW; tasten.cpp nutzt sie danach als Display-Taste
static const uint8_t PIN_VERSORGUNG = 7;   // HIGH hält die Akkuversorgung eingeschaltet
static const uint32_t PRUEFEN_NACH_MS = 100;

void strom_start() {
  pinMode(PIN_PWR_TASTE, INPUT);
  pinMode(PIN_VERSORGUNG, OUTPUT);
  digitalWrite(PIN_VERSORGUNG, LOW);
  delay(PRUEFEN_NACH_MS);
  // Taste noch unten: Das Board wurde damit eingeschaltet (Akku), also Versorgung festhalten.
  // Beim Start über USB ist sie nicht gedrückt; dann bleibt die Leitung tief.
  bool per_taste_an = digitalRead(PIN_PWR_TASTE) == LOW;
  if (per_taste_an) digitalWrite(PIN_VERSORGUNG, HIGH);
}
