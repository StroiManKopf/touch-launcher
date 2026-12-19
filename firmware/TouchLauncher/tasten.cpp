#include "tasten.h"
#include <Arduino.h>
#include "anzeige.h"
#include "oberflaeche.h"
#include "texte.h"
#include "verbindung.h"

static const uint8_t PIN[2] = {0, 6};               // BOOT, PWR
static const char *NAME[2] = {"BOOT", "PWR"};
static const uint32_t HALTEN_MS = 2000;             // so lange halten zum Ausschalten
static const uint32_t SCHARF_MS = 300;              // erst so lange losgelassen, dann zählt die Taste

struct Taste {
  bool unten;               // gerade gedrückt
  bool scharf;              // war lange genug losgelassen: zählt
  uint32_t oben_seit;       // seit wann losgelassen
  uint32_t unten_seit;      // seit wann gedrückt (0 = nicht)
  bool erledigt;            // dieser Druck hat schon etwas ausgelöst
};
static Taste taste[2];
static bool aus = false;
static uint32_t abgefragt_ms = 0;

bool tasten_display_aus() { return aus; }

static void ausschalten() {
  aus = true;
  anzeige_schlafen();
  setCpuFrequencyMhz(80);   // spart Strom; USB und Display-SPI laufen weiter
}

static void einschalten() {
  setCpuFrequencyMhz(240);
  anzeige_aufwachen();
  verbindung_bildschirm_an();  // auch ein "Uhr lange gedrückt"-Aus aufheben
  aus = false;
}

void tasten_starten() {
  uint32_t jetzt = millis();
  for (int i = 0; i < 2; i++) {
    pinMode(PIN[i], INPUT_PULLUP);
    taste[i].unten = digitalRead(PIN[i]) == LOW;
    taste[i].scharf = false;   // eine Taste, die beim Start schon unten ist, zählt erst nach dem Loslassen
    taste[i].oben_seit = jetzt;
    taste[i].unten_seit = 0;
    taste[i].erledigt = false;
  }
}

void tasten_schleife() {
  uint32_t jetzt = millis();
  if (jetzt - abgefragt_ms < 10) return;   // alle 10 ms reicht, entprellt nebenbei
  abgefragt_ms = jetzt;

  for (int i = 0; i < 2; i++) {
    Taste &t = taste[i];
    bool unten = digitalRead(PIN[i]) == LOW;

    if (!unten) {
      if (t.unten) t.oben_seit = jetzt;                       // gerade losgelassen
      if (!t.scharf && jetzt - t.oben_seit >= SCHARF_MS) t.scharf = true;
      if (t.unten && t.unten_seit && !t.erledigt && !aus) {   // kurzer Druck bei eingeschaltetem Display
        char hinweis[64];
        snprintf(hinweis, sizeof(hinweis), tx(T_TASTE_AUS), NAME[i]);
        ui_meldung(hinweis, false);
      }
      t.unten = false;
      t.unten_seit = 0;
      t.erledigt = false;
      continue;
    }

    t.unten = true;
    if (!t.scharf) continue;   // z. B. eine Leitung, die dauerhaft LOW ist: ignorieren
    if (!t.unten_seit) {
      t.unten_seit = jetzt;
      if (aus) {               // ausgeschaltet: jeder Druck schaltet sofort ein
        einschalten();
        t.erledigt = true;
      }
    } else if (!t.erledigt && !aus && jetzt - t.unten_seit >= HALTEN_MS) {
      ausschalten();
      t.erledigt = true;       // weiter gedrückt halten schaltet nicht gleich wieder ein
    }
  }
}
