// Bildschirm des Waveshare ESP32-S3-Touch-LCD-2.8: ST7789-Panel (240 x 320) an SPI
// und das Hintergrundlicht (PWM). Die Ausrichtung (MADCTL) stellt anzeige.cpp ein.
#pragma once
#include <stdint.h>

void panel_start();                  // SPI, Reset, Startfolge; danach ist das Panel an, das Licht noch nicht
void panel_befehl(uint8_t befehl);   // ein Befehlsbyte senden
void panel_daten(uint8_t wert);      // ein Datenbyte senden (Parameter zum letzten Befehl)

// Schreibt Pixel in das Rechteck x1..x2 / y1..y2 (Ränder eingeschlossen), Zeile für Zeile.
// farben: RGB565 so, wie LVGL sie ablegt; der Puffer muss auf 4 Byte ausgerichtet sein.
void panel_fenster(uint16_t x1, uint16_t y1, uint16_t x2, uint16_t y2, const uint16_t *farben);

void licht_start();                  // PWM fürs Hintergrundlicht einrichten; startet dunkel
void licht_setzen(uint8_t prozent);  // 0 = aus .. 100 = ganz hell; Werte über 100 ändern nichts
