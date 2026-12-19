#include "einstellungen.h"
#include <Arduino.h>
#include <Preferences.h>
#include <string.h>

static const char *NAMENSRAUM = "launcher";
static const char *STANDARD_KUERZEL = "Strg+Alt+Umschalt+M / Strg+Alt+Umschalt+D";

static char sprache_wert[3] = "de";
static char kuerzel_wert[96];

static void kuerzel_standard() {
  strncpy(kuerzel_wert, STANDARD_KUERZEL, sizeof(kuerzel_wert) - 1);
  kuerzel_wert[sizeof(kuerzel_wert) - 1] = '\0';
}

void einstellungen_laden() {
  kuerzel_standard();
  Preferences p;
  if (!p.begin(NAMENSRAUM, true)) return;   // schreibgeschützt öffnen; klappt auch, wenn noch nichts gespeichert ist
  String s = p.getString("sprache", "de");
  if (s == "de" || s == "en") strcpy(sprache_wert, s.c_str());
  String k = p.getString("kuerzel", "");
  if (k.length() > 0 && k.length() < sizeof(kuerzel_wert)) strcpy(kuerzel_wert, k.c_str());
  p.end();
}

const char *sprache() { return sprache_wert; }

void sprache_setzen(const char *code) {
  if (!code || (strcmp(code, "de") != 0 && strcmp(code, "en") != 0)) return;
  if (strcmp(code, sprache_wert) == 0) return;   // unverändert: kein Schreiben (Flash schonen)
  strcpy(sprache_wert, code);
  Preferences p;
  if (p.begin(NAMENSRAUM, false)) {
    p.putString("sprache", sprache_wert);
    p.end();
  }
}

const char *discord_kuerzel() { return kuerzel_wert; }

void discord_kuerzel_setzen(const char *text) {
  if (!text || !*text || strlen(text) >= sizeof(kuerzel_wert)) return;
  if (strcmp(text, kuerzel_wert) == 0) return;
  strcpy(kuerzel_wert, text);
  Preferences p;
  if (p.begin(NAMENSRAUM, false)) {
    p.putString("kuerzel", kuerzel_wert);
    p.end();
  }
}
