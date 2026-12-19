#include "texte.h"
#include <string.h>
#include "einstellungen.h"

// Reihenfolge wie in text_id; je Eintrag {Deutsch, Englisch}
static const char *const TEXTE[T_ANZAHL][2] = {
  {"Gerade läuft nichts", "Nothing playing"},
  {"Stumm", "Mute"},
  {"Taub", "Deafen"},
  {"Kürzel in Discord:", "Discord shortcuts:"},
  {"%s-Taste 2 s halten = Display aus", "Hold %s for 2 s = display off"},
  {"Noch keine Kacheln.\nAm PC im Touch-Launcher\n\"Kacheln einrichten\" öffnen.",
   "No tiles yet.\nOn the PC, open \"Set up tiles\"\nin Touch-Launcher."},
  {"PC nicht verbunden", "PC not connected"},
};

const char *tx(text_id id) {
  if (id < 0 || id >= T_ANZAHL) return "";
  return TEXTE[id][strcmp(sprache(), "en") == 0 ? 1 : 0];
}
