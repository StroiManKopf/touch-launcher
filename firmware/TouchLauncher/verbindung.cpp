#include "verbindung.h"
#include <Arduino.h>
#include "mbedtls/base64.h"
#include "anzeige.h"
#include "einstellungen.h"
#include "kachelspeicher.h"
#include "oberflaeche.h"

static const char *const HALLO = "HELLO touch-launcher 2";  // Kennung und Version für den PC
static const uint32_t STILLE_MS = 15000;   // so lange ohne Nachricht gilt der PC als weg
static const uint32_t AUS_MS = 120000;     // PC so lange weg (aus oder Standby): Bild ganz aus
static const uint32_t WACH_MS = 30000;     // so lange bleibt das Bild nach einer Berührung an
static const uint8_t DUNKEL = 15;          // PC gerade weg
static const uint8_t WACH = 50;            // mindestens so hell nach einer Berührung

static char zeile[1024];                   // Cover-Stücke sind die längsten Zeilen (ca. 700 Zeichen)
static size_t laenge = 0;
static uint32_t zuletzt_ms = 0;
static bool verbunden = false;
static uint8_t soll = 80;                  // Helligkeit, die der PC wünscht (BRI), 0 = aus
static bool von_hand_aus = false;          // lang auf die Uhr gedrückt
static uint32_t aus_bei_aufsetzer = 0;     // Zählerstand der Berührungen beim Ausschalten

void verbindung_senden(const char *z) {
  Serial.print(z);
  Serial.print('\n');
}

// "ART <versatz> <base64>" | "ART END <laenge>" | "ART NONE"
static void cover_zeile(char *rest) {
  if (!strncmp(rest, "END", 3)) { ui_cover_fertig(atol(rest + 3)); return; }
  if (!strncmp(rest, "NONE", 4)) { ui_cover_keins(); return; }
  char *b64 = strchr(rest, ' ');
  if (!b64) return;
  *b64++ = '\0';
  static uint8_t roh[768];
  size_t n = 0;
  if (mbedtls_base64_decode(roh, sizeof(roh), &n, (const unsigned char *)b64, strlen(b64)) == 0)
    ui_cover_daten(atol(rest), roh, n);
  else
    ui_cover_daten(-1, roh, 0);  // kaputtes Stück: dieses Cover verwerfen
}

// "NOW OFF" | "NOW <status> <pos-s> <laenge-s> <app>|<titel>|<kuenstler>"
static void musik_zeile(char *rest) {
  if (!strncmp(rest, "OFF", 3)) { ui_musik_aus(); return; }
  int status = 0, gelesen = 0;
  long pos = 0, dauer = 0;
  sscanf(rest, "%d %ld %ld %n", &status, &pos, &dauer, &gelesen);
  char *app = gelesen > 0 ? rest + gelesen : (char *)"";
  char *titel = strchr(app, '|');
  char *kuenstler = nullptr;
  if (titel) {
    *titel++ = '\0';
    kuenstler = strchr(titel, '|');
    if (kuenstler) *kuenstler++ = '\0';
  }
  ui_musik(status, pos, dauer, app, titel ? titel : "", kuenstler ? kuenstler : "");
}

static void verarbeiten(char *z) {
  zuletzt_ms = millis();
  if (!verbunden) {
    verbunden = true;
    ui_verbunden(true);
    // Nach einer Funkstille (z. B. PC im Standby) hat das Display Musik, Cover usw. geleert, der PC
    // weiß das aber nicht. Ein HELLO lässt ihn alles neu schicken. Auf "HELLO?" antwortet es unten ohnehin.
    if (strcmp(z, "HELLO?") != 0) verbindung_senden(HALLO);
  }

  char *rest = strchr(z, ' ');
  if (rest) *rest++ = '\0'; else rest = (char *)"";

  if (!strcmp(z, "HELLO?")) {
    verbindung_senden(HALLO);
  } else if (!strcmp(z, "TIME")) {
    ui_uhr(rest);
  } else if (!strcmp(z, "MIC")) {
    ui_mikro(atoi(rest));
  } else if (!strcmp(z, "VOL")) {
    ui_lautstaerke(atoi(rest));
  } else if (!strcmp(z, "DISCORD")) {
    int stumm = -1, taub = -1;
    sscanf(rest, "%d %d", &stumm, &taub);
    ui_discord(stumm, taub);
  } else if (!strcmp(z, "PC")) {
    int w[6] = {-1, -1, -1, -1, -1, -1};
    sscanf(rest, "%d %d %d %d %d %d", &w[0], &w[1], &w[2], &w[3], &w[4], &w[5]);
    ui_pc(w[0], w[1], w[2], w[3], w[4], w[5]);
  } else if (!strcmp(z, "NOW")) {
    musik_zeile(rest);
  } else if (!strcmp(z, "ART")) {
    cover_zeile(rest);
  } else if (!strcmp(z, "MSG")) {
    ui_meldung(rest, false);
  } else if (!strcmp(z, "ERR")) {
    ui_meldung(rest, true);
  } else if (!strcmp(z, "LANG")) {
    sprache_setzen(rest);
    ui_texte_neu();
  } else if (!strcmp(z, "KEYS")) {
    // "<stumm>|<taub>" wird zu "<stumm> / <taub>"
    char *taub = strchr(rest, '|');
    if (taub) {
      *taub++ = '\0';
      char text[96];
      snprintf(text, sizeof(text), "%s / %s", rest, taub);
      discord_kuerzel_setzen(text);
    }
    ui_texte_neu();
  } else if (!strcmp(z, "SET?") || !strcmp(z, "TILES") || !strcmp(z, "TILE") || !strcmp(z, "ICON")) {
    kacheln_zeile(z, rest);
  } else if (!strcmp(z, "BRI")) {
    soll = constrain(atoi(rest), 0, 100);
  }
}

// Welche Helligkeit gerade gilt: Wunsch vom PC, gedimmt/aus ohne PC, kurz heller nach Berührung.
void verbindung_bildschirm_aus() {
  von_hand_aus = true;
  aus_bei_aufsetzer = anzeige_beruehrungen();  // der Finger liegt noch auf: zählt nicht als Wecken
}

void verbindung_bildschirm_an() { von_hand_aus = false; }

static void helligkeit_regeln() {
  uint32_t jetzt = millis();
  if (von_hand_aus) {
    if (anzeige_beruehrungen() == aus_bei_aufsetzer) { anzeige_helligkeit(0); return; }
    von_hand_aus = false;  // neu angetippt: wieder normal
  }
  uint8_t ziel;
  if (verbunden) ziel = soll;
  else ziel = (jetzt - zuletzt_ms > AUS_MS) ? 0 : DUNKEL;

  uint32_t beruehrt = anzeige_letzte_beruehrung();
  if (beruehrt && jetzt - beruehrt < WACH_MS && ziel < WACH) ziel = WACH;
  anzeige_helligkeit(ziel);
}

void verbindung_starten() {
  // Vor begin(): sonst gehen Daten verloren. Der größte Kachel-Block des PCs (TILE + 20 ICON-Zeilen)
  // misst ca. 13,8 KB und wird ganz gesendet, bevor der PC auf die Antwort wartet; 16 KB fassen ihn.
  Serial.setRxBufferSize(16384);
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);      // nicht hängen bleiben, wenn am PC niemand mitliest
  verbindung_senden(HALLO);
}

void verbindung_schleife() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      zeile[laenge] = '\0';
      if (laenge) verarbeiten(zeile);
      laenge = 0;
    } else if (laenge < sizeof(zeile) - 1) {
      zeile[laenge++] = c;
    }
  }
  if (verbunden && millis() - zuletzt_ms > STILLE_MS) {
    verbunden = false;
    kacheln_empfang_abbrechen();   // halb empfangener Kachelsatz wird verworfen
    ui_verbunden(false);
  }
  helligkeit_regeln();
}
