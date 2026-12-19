// Reiner Kern des Kachelspeichers ohne Arduino, FFat und LVGL: Prüfsumme, Dateiformat "TLK1"
// und die Zustandsmaschine für den Empfang. Dadurch auch auf dem PC mit g++ prüfbar.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define KACHELN_MAX 12
#define ICON_BYTES 10092u        // 58 x 58 Pixel, je Pixel RGB565 (2 Byte) + Deckkraft (1 Byte)
#define ID_MAX 16                // Zeichen der Kennung
#define NAME_MAX_BYTES 96        // Name in UTF-8
#define ID_PUFFER (ID_MAX + 1)
#define NAME_PUFFER (NAME_MAX_BYTES + 1)
#define DATEI_KOPF 9u            // "TLK1" + Anzahl (1) + CRC (4)
#define DATEI_MAX (DATEI_KOPF + KACHELN_MAX * (1u + ID_MAX + 1u + NAME_MAX_BYTES + ICON_BYTES))

// CRC-32 wie zlib.crc32(daten, crc): mit 0 beginnen, das Ergebnis weiterreichen.
uint32_t crc32_weiter(uint32_t crc, const uint8_t *d, size_t n);

// Kennungen und Namen eines Satzes (ohne die Icons).
typedef struct {
  int anzahl;
  uint32_t crc;
  char id[KACHELN_MAX][ID_PUFFER];
  char name[KACHELN_MAX][NAME_PUFFER];
} kern_satz_t;

// Prüfsumme über den Satz wie auf dem PC: je Kachel kennung 00 name 00 icon.
uint32_t kern_satz_crc(const kern_satz_t *s, const uint8_t *icons);

// Datei prüfen (Magie, Anzahl, Längen, genaue Dateigröße, CRC). Bei Erfolg stehen in *aus der
// Satz und in icon_versatz[i] die Stelle des Icons i in d.
bool kern_datei_lesen(const uint8_t *d, size_t n, kern_satz_t *aus, uint32_t icon_versatz[KACHELN_MAX]);
// Datei aufbauen. Rückgabe: Länge, 0 wenn ziel zu klein ist.
size_t kern_datei_bauen(const kern_satz_t *s, const uint8_t *icons, uint8_t *ziel, size_t max);

// Empfang eines Satzes. Der Puffer für die Icons (anzahl * ICON_BYTES) gehört dem Aufrufer.
// Alle Funktionen geben NULL (alles gut) oder den Grund zurück: "index", "laenge", "crc".
typedef struct {
  bool aktiv;
  uint32_t crc_soll;      // laut TILES BEGIN
  uint8_t *icons;
  int begonnen;           // Kacheln, für die TILE kam
  int fertig;             // Kacheln, deren Icon vollständig ist (ICON END)
  uint32_t gefuellt;      // Bytes des gerade laufenden Icons
  kern_satz_t satz;
} empfang_t;

void empfang_zuruecksetzen(empfang_t *e);   // nur den Zustand, der Puffer bleibt Sache des Aufrufers
const char *empfang_beginn(empfang_t *e, int anzahl, uint32_t crc, uint8_t *icons);
const char *empfang_kachel(empfang_t *e, int i, const char *id, const char *name);
const char *empfang_icon(empfang_t *e, int i, uint32_t versatz, const uint8_t *d, size_t n);
const char *empfang_icon_ende(empfang_t *e, int i);
const char *empfang_ende(empfang_t *e);     // prüft Vollständigkeit und CRC
