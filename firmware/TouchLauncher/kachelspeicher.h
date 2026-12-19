// Der Kachelsatz auf dem Display: dauerhaft in /kacheln.bin (FFat), im Betrieb im PSRAM.
// Der PC schickt den Satz über die USB-Leitung (Zeilen SET?, TILES, TILE, ICON).
#pragma once
#include <lvgl.h>
#include "kachelkern.h"

typedef struct {
  char id[ID_PUFFER];        // Kennung, nur [a-z0-9-]
  char name[NAME_PUFFER];    // Anzeigename, UTF-8 (bis 24 Zeichen, höchstens 96 Byte)
  lv_img_dsc_t bild;         // Icon 58 x 58, Daten liegen im PSRAM
} kachel_t;

void kacheln_laden();                              // beim Start: Datei lesen und prüfen (0 Kacheln, wenn ungültig)
int kacheln_anzahl();
const kachel_t *kachel(int i);                     // nullptr, wenn i außerhalb liegt
bool kacheln_vorhanden_crc(uint32_t *crc);         // true, wenn ein gültiger Satz gespeichert ist
// Verarbeitet SET?, TILES, TILE und ICON (rest ist der Rest der Zeile nach dem ersten Wort)
// und antwortet selbst.
void kacheln_zeile(const char *befehl, char *rest);
void kacheln_empfang_abbrechen();                  // verwirft einen halb empfangenen Satz
