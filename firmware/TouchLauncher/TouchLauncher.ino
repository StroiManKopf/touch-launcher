// Touch-Launcher für das Waveshare ESP32-S3-Touch-LCD-2.8 (V1 und V2).
//
// Board-Einstellungen (Arduino IDE oder arduino-cli):
//   Board ESP32S3 Dev Module, Flash 16 MB, PSRAM "OPI PSRAM", USB CDC On Boot "Enabled",
//   Partition "16M Flash (3MB APP/9.9MB FATFS)".
// Bibliothek: LVGL 8.3.10 (mit angepasster lv_conf.h im Ordner libraries).
//
// Die Kacheln (Namen und Symbole) schickt die PC-App; sie liegen in /kacheln.bin (kachelspeicher.cpp).
// kacheln.h und bilder.c enthalten nur die eingebauten Glyphen (werkzeuge/bilder_erzeugen.py).

#include "anzeige.h"
#include "einstellungen.h"
#include "kachelspeicher.h"
#include "oberflaeche.h"
#include "strom.h"
#include "tasten.h"
#include "verbindung.h"

void setup() {
  strom_start();
  tasten_starten();
  anzeige_starten();
  einstellungen_laden();
  kacheln_laden();
  ui_aufbauen();
  verbindung_starten();
}

void loop() {
  tasten_schleife();
  verbindung_schleife();  // läuft auch bei ausgeschaltetem Display weiter (Daten vom PC abholen)
  if (tasten_display_aus()) {
    delay(20);            // nichts zeichnen, Touch nicht lesen
  } else {
    anzeige_schleife();
    delay(5);
  }
}
