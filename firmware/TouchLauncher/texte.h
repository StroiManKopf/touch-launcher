// Feste Texte des Displays auf Deutsch und Englisch; die Sprache steht in einstellungen.h.
#pragma once

enum text_id {
  T_NICHTS_LAEUFT,
  T_STUMM,
  T_TAUB,
  T_KUERZEL,
  T_TASTE_AUS,       // enthält %s für den Tastennamen
  T_KEINE_KACHELN,
  T_KEIN_PC,
  T_ANZAHL
};

// Der Text in der gerade eingestellten Sprache (UTF-8).
const char *tx(text_id id);
