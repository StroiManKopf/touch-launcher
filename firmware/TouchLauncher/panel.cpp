#include "panel.h"
#include <Arduino.h>
#include <SPI.h>

// Leitungen zum Panel
static const int8_t PIN_TAKT = 40;     // SCLK
static const int8_t PIN_DATEN = 45;    // MOSI; zurückgelesen wird nichts
static const uint8_t PIN_WAHL = 42;    // CS, aktiv tief
static const uint8_t PIN_ART = 41;     // D/C: tief = Befehl, hoch = Daten
static const uint8_t PIN_RESET = 39;   // aktiv tief

static SPIClass spi_bus(FSPI);
static const SPISettings SPI_EINSTELLUNG(80000000, MSBFIRST, SPI_MODE0);

// Hintergrundlicht
static const uint8_t PIN_LICHT = 5;
static const uint32_t LICHT_FREQUENZ = 20000;   // Hz
static const uint8_t LICHT_BITS = 10;           // Tastgrad 0..1023, 1024 = dauerhaft an

// Ein Schritt der Startfolge: Befehl, seine Parameter, Wartezeit danach.
struct Schritt {
  uint8_t befehl;
  uint8_t anzahl;
  uint8_t werte[14];
  uint8_t warten_ms;
};

// Startfolge des ST7789. Reihenfolge, Werte und Wartezeiten sind die bisher auf dem Gerät
// erprobten (auch das frühe DISPON vor SLPOUT); nur die Datenblatt-Namen stehen dahinter.
static const Schritt START[] = {
  {0x29, 0, {}, 120},                          // DISPON
  {0x11, 0, {}, 120},                          // SLPOUT
  {0x36, 1, {0x00}},                           // MADCTL (anzeige.cpp stellt danach das Querformat ein)
  {0x3A, 1, {0x05}},                           // COLMOD: 16 Bit je Pixel
  {0xB0, 2, {0x00, 0xE8}},                     // RAMCTRL: Pixel mit dem niederwertigen Byte zuerst (LV_COLOR_16_SWAP 0)
  {0xB2, 5, {0x0C, 0x0C, 0x00, 0x33, 0x33}},   // PORCTRL
  {0xB7, 1, {0x75}},                           // GCTRL
  {0xBB, 1, {0x1A}},                           // VCOMS
  {0xC0, 1, {0x2C}},                           // LCMCTRL
  {0xC2, 2, {0x01, 0xFF}},                     // VDVVRHEN
  {0xC3, 1, {0x13}},                           // VRHS
  {0xC4, 1, {0x20}},                           // VDVS
  {0xC6, 1, {0x0F}},                           // FRCTRL2
  {0xD0, 2, {0xA4, 0xA1}},                     // PWCTRL1
  {0xD6, 1, {0xA1}},
  {0xE0, 14, {0xD0, 0x0D, 0x14, 0x0D, 0x0D, 0x09, 0x38, 0x44, 0x4E, 0x3A, 0x17, 0x18, 0x2F, 0x30}},  // PVGAMCTRL
  {0xE1, 14, {0xD0, 0x09, 0x0F, 0x08, 0x07, 0x14, 0x37, 0x44, 0x4D, 0x38, 0x15, 0x16, 0x2C, 0x2E}},  // NVGAMCTRL
  {0x21, 0, {}},                               // INVON
  {0x29, 0, {}},                               // DISPON
  {0x2C, 0, {}},                               // RAMWR
};

// Panel für eine Übertragung auswählen; art: LOW = Befehl, HIGH = Daten.
static void auswaehlen(uint8_t art) {
  spi_bus.beginTransaction(SPI_EINSTELLUNG);
  digitalWrite(PIN_WAHL, LOW);
  digitalWrite(PIN_ART, art);
}

static void freigeben() {
  digitalWrite(PIN_WAHL, HIGH);
  spi_bus.endTransaction();
}

// Befehl und seine Parameter in einem Zug (CS bleibt dazwischen tief).
static void senden(uint8_t befehl, const uint8_t *werte, uint8_t anzahl) {
  auswaehlen(LOW);
  spi_bus.write(befehl);
  if (anzahl > 0) {
    digitalWrite(PIN_ART, HIGH);
    for (uint8_t i = 0; i < anzahl; i++) spi_bus.write(werte[i]);
  }
  freigeben();
}

void panel_befehl(uint8_t befehl) { senden(befehl, nullptr, 0); }

void panel_daten(uint8_t wert) {
  auswaehlen(HIGH);
  spi_bus.write(wert);
  freigeben();
}

static void hart_zuruecksetzen() {
  delay(50);
  digitalWrite(PIN_RESET, LOW);
  delay(50);
  digitalWrite(PIN_RESET, HIGH);
  delay(50);
}

void panel_start() {
  pinMode(PIN_WAHL, OUTPUT);
  digitalWrite(PIN_WAHL, HIGH);
  pinMode(PIN_ART, OUTPUT);
  pinMode(PIN_RESET, OUTPUT);
  spi_bus.begin(PIN_TAKT, -1, PIN_DATEN);

  hart_zuruecksetzen();
  delay(120);
  for (const Schritt &s : START) {
    senden(s.befehl, s.werte, s.anzahl);
    if (s.warten_ms) delay(s.warten_ms);
  }
}

// Erster und letzter Wert eines Bereichs (Spalten oder Zeilen), je 2 Byte, höherwertiges zuerst.
static void bereich(uint8_t befehl, uint16_t von, uint16_t bis) {
  const uint8_t werte[4] = {(uint8_t)(von >> 8), (uint8_t)von, (uint8_t)(bis >> 8), (uint8_t)bis};
  senden(befehl, werte, 4);
}

void panel_fenster(uint16_t x1, uint16_t y1, uint16_t x2, uint16_t y2, const uint16_t *farben) {
  bereich(0x2A, x1, x2);   // CASET: Spalten
  bereich(0x2B, y1, y2);   // RASET: Zeilen
  panel_befehl(0x2C);      // RAMWR: ab hier Pixel
  size_t bytes = (size_t)(x2 - x1 + 1) * (y2 - y1 + 1) * sizeof(uint16_t);
  auswaehlen(HIGH);
  spi_bus.writeBytes((const uint8_t *)farben, bytes);   // liest 32-Bit-Wörter, daher die Ausrichtung
  freigeben();
}

void licht_start() {
  ledcAttach(PIN_LICHT, LICHT_FREQUENZ, LICHT_BITS);
  licht_setzen(0);
}

// 10 Tastgrad-Schritte je Prozent; 100 % schaltet ganz durch.
void licht_setzen(uint8_t prozent) {
  if (prozent > 100) return;
  uint32_t tastgrad = prozent == 100 ? (1u << LICHT_BITS) : prozent * 10u;
  ledcWrite(PIN_LICHT, tastgrad);
}
