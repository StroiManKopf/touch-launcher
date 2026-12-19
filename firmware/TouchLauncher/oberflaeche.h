// Die Bedienoberfläche: linke Leiste und vier Seiten zum Wischen.
#pragma once
#include <stddef.h>
#include <stdint.h>

void ui_aufbauen();
void ui_kacheln_neu();   // Apps-Seite leeren und aus dem aktuellen Kachelsatz neu aufbauen
void ui_texte_neu();   // setzt alle festen Texte und den Kürzel-Text neu (nach LANG / KEYS)

void ui_uhr(const char *hhmm);
void ui_verbunden(bool verbunden);
void ui_mikro(int zustand);                    // -1 unbekannt, 0 stumm, 1 an
void ui_lautstaerke(int prozent);              // zeigt kurz die Lautstärke an
void ui_discord(int stumm, int taub);          // -1 unbekannt, 0 aus, 1 an
void ui_pc(int cpu, int ram, int gpu, int gpu_temp, int vram, int cpu_temp);  // -1 = kein Wert
void ui_meldung(const char *text, bool fehler);

// Musik: status 0 gestoppt, 1 pausiert, 2 spielt; Zeiten in Sekunden (laenge 0 = unbekannt)
void ui_musik(int status, long pos_s, long laenge_s, const char *app, const char *titel, const char *kuenstler);
void ui_musik_aus();
// Cover kommt stückweise in einen zweiten Puffer und wird erst bei "fertig" angezeigt.
void ui_cover_daten(long versatz, const uint8_t *daten, size_t n);  // versatz < 0: Cover verwerfen
void ui_cover_fertig(long laenge);
void ui_cover_keins();
