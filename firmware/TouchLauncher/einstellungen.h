// Einstellungen, die das Display dauerhaft behält (Preferences, Namensraum "launcher").
#pragma once

void einstellungen_laden();                 // einmal in setup(), vor ui_aufbauen()

const char *sprache();                      // "de" oder "en"
void sprache_setzen(const char *code);      // andere Werte werden ignoriert; schreibt nur bei Änderung

const char *discord_kuerzel();              // Anzeigetext, z. B. "Strg+Alt+Umschalt+M / Strg+Alt+Umschalt+D"
void discord_kuerzel_setzen(const char *text);  // leer oder zu lang wird ignoriert; schreibt nur bei Änderung
