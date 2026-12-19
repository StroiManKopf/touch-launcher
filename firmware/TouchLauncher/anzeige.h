// Display und Touch im Querformat (320 x 240) für LVGL einrichten.
#pragma once
#include <lvgl.h>

// Querformat-Drehung. Steht das Bild auf dem Kopf (USB-Buchse links statt rechts),
// diesen Wert von 0 auf 1 ändern und neu hochladen. Touch wird automatisch mitgedreht.
#define ANZEIGE_UMDREHEN 0

#define ANZEIGE_BREITE 320
#define ANZEIGE_HOEHE  240

void anzeige_starten();
void anzeige_helligkeit(uint8_t prozent);  // Ziel 0..100 (0 = aus), wird sanft angesteuert
uint32_t anzeige_letzte_beruehrung();       // millis() der letzten Berührung, 0 = noch nie
uint32_t anzeige_beruehrungen();            // zählt jedes neue Aufsetzen des Fingers
void anzeige_schleife();                    // regelmäßig aus loop() aufrufen
void anzeige_schlafen();                    // Licht sofort aus, Panel in den Schlafmodus
void anzeige_aufwachen();                   // Panel wecken und neu zeichnen (Licht blendet dann auf)
