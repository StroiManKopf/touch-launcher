#include "kachelspeicher.h"
#include <Arduino.h>
#include <FFat.h>
#include "mbedtls/base64.h"
#include "oberflaeche.h"
#include "verbindung.h"

static const char *DATEI = "/kacheln.bin";
static const char *DATEI_NEU = "/kacheln.neu";

// Der Satz, der gerade angezeigt wird. Die Icons liegen zusammen in einem Block im PSRAM.
static kachel_t satz[KACHELN_MAX];
static int satz_anzahl = 0;
static uint8_t *satz_block = nullptr;
static bool satz_gueltig = false;     // eine gültige Datei wurde geladen oder gespeichert
static uint32_t satz_crc = 0;
static bool ffat_ok = false;

// Der Satz, der gerade empfangen wird. rx.icons gehört dieser Datei (ps_malloc).
static empfang_t rx;

static void rx_verwerfen() {
  free(rx.icons);
  empfang_zuruecksetzen(&rx);
}

// Macht s mit dem Icon-Block zum angezeigten Satz. Rückgabe: der bisherige Block (noch nicht freigegeben).
static uint8_t *satz_setzen(const kern_satz_t *s, uint8_t *block) {
  uint8_t *alt = satz_block;
  for (int i = 0; i < s->anzahl; i++) {
    strcpy(satz[i].id, s->id[i]);
    strcpy(satz[i].name, s->name[i]);
    memset(&satz[i].bild, 0, sizeof(satz[i].bild));
    satz[i].bild.header.cf = LV_IMG_CF_TRUE_COLOR_ALPHA;
    satz[i].bild.header.always_zero = 0;
    satz[i].bild.header.reserved = 0;
    satz[i].bild.header.w = 58;
    satz[i].bild.header.h = 58;
    satz[i].bild.data_size = ICON_BYTES;
    satz[i].bild.data = block + (size_t)i * ICON_BYTES;
  }
  satz_anzahl = s->anzahl;
  satz_block = block;
  satz_crc = s->crc;
  satz_gueltig = true;
  return alt;
}

// ---------- Laden ----------
static bool lade_datei(const char *pfad) {
  File f = FFat.open(pfad, FILE_READ);
  if (!f) return false;
  size_t n = f.size();
  if (f.isDirectory() || n < DATEI_KOPF || n > DATEI_MAX) { f.close(); return false; }
  uint8_t *puffer = (uint8_t *)ps_malloc(n);
  if (!puffer) { f.close(); return false; }
  bool ok = f.read(puffer, n) == n;
  f.close();

  kern_satz_t s;
  uint32_t versatz[KACHELN_MAX];
  uint8_t *block = nullptr;
  if (ok) ok = kern_datei_lesen(puffer, n, &s, versatz);
  if (ok && s.anzahl > 0) {
    block = (uint8_t *)ps_malloc((size_t)s.anzahl * ICON_BYTES);
    if (!block) ok = false;
    else for (int i = 0; i < s.anzahl; i++) memcpy(block + (size_t)i * ICON_BYTES, puffer + versatz[i], ICON_BYTES);
  }
  free(puffer);
  if (!ok) return false;
  free(satz_setzen(&s, block));
  return true;
}

void kacheln_laden() {
  ffat_ok = FFat.begin(true);
  if (!ffat_ok) return;
  if (lade_datei(DATEI)) {
    if (FFat.exists(DATEI_NEU)) FFat.remove(DATEI_NEU);   // Rest einer abgebrochenen Übertragung
    return;
  }
  // Nur die neue Datei da (Strom weg zwischen Löschen und Umbenennen): übernehmen, wenn sie gültig ist.
  if (FFat.exists(DATEI_NEU) && lade_datei(DATEI_NEU)) {
    if (FFat.exists(DATEI)) FFat.remove(DATEI);
    FFat.rename(DATEI_NEU, DATEI);
  }
}

int kacheln_anzahl() { return satz_anzahl; }

const kachel_t *kachel(int i) { return (i >= 0 && i < satz_anzahl) ? &satz[i] : nullptr; }

bool kacheln_vorhanden_crc(uint32_t *crc) {
  if (!satz_gueltig) return false;
  if (crc) *crc = satz_crc;
  return true;
}

// ---------- Empfang ----------
static void fehler(const char *grund) {
  rx_verwerfen();
  char t[32];
  snprintf(t, sizeof(t), "TILES ERR %s", grund);
  verbindung_senden(t);
}

void kacheln_empfang_abbrechen() { rx_verwerfen(); }

static void tiles_beginn(char *p) {
  rx_verwerfen();                       // ein halb empfangener Satz wird verworfen
  char *ende;
  long anzahl = strtol(p, &ende, 10);
  if (ende == p || *ende != ' ' || anzahl < 0 || anzahl > KACHELN_MAX) { fehler("index"); return; }
  p = ende + 1;
  if (strlen(p) != 8 || strspn(p, "0123456789abcdefABCDEF") != 8) { fehler("crc"); return; }
  uint32_t crc = (uint32_t)strtoul(p, nullptr, 16);
  uint8_t *puffer = nullptr;
  if (anzahl > 0) {
    puffer = (uint8_t *)ps_malloc((size_t)anzahl * ICON_BYTES);
    if (!puffer) { fehler("speicher"); return; }
  }
  const char *grund = empfang_beginn(&rx, (int)anzahl, crc, puffer);
  if (grund) { free(puffer); fehler(grund); return; }
  verbindung_senden("TILES READY");
}

// Schreibt den Satz als /kacheln.neu (in einem Stück) und tauscht dann die Dateien.
static const char *speichern() {
  if (!ffat_ok) return "datei";
  uint8_t *puffer = (uint8_t *)ps_malloc(DATEI_MAX);
  if (!puffer) return "speicher";
  size_t n = kern_datei_bauen(&rx.satz, rx.icons, puffer, DATEI_MAX);
  if (n == 0) { free(puffer); return "datei"; }
  File f = FFat.open(DATEI_NEU, FILE_WRITE);
  if (!f) { free(puffer); return "datei"; }
  size_t geschrieben = f.write(puffer, n);
  f.close();
  free(puffer);
  if (geschrieben != n) { FFat.remove(DATEI_NEU); return "datei"; }
  if (FFat.exists(DATEI) && !FFat.remove(DATEI)) { FFat.remove(DATEI_NEU); return "datei"; }
  // Schlägt das Umbenennen fehl, bleibt /kacheln.neu liegen und wird beim nächsten Start übernommen.
  if (!FFat.rename(DATEI_NEU, DATEI)) return "datei";
  return nullptr;
}

static void tiles_ende() {
  if (!rx.aktiv) { verbindung_senden("TILES ERR index"); return; }
  const char *grund = empfang_ende(&rx);
  if (!grund) grund = speichern();
  if (grund) { fehler(grund); return; }

  // Satz im RAM tauschen, die Seite neu aufbauen und erst danach den alten Block freigeben.
  uint32_t crc = rx.satz.crc;
  uint8_t *alt = satz_setzen(&rx.satz, rx.icons);
  rx.icons = nullptr;                   // gehört jetzt dem angezeigten Satz
  empfang_zuruecksetzen(&rx);
  ui_kacheln_neu();
  free(alt);
  char t[24];
  snprintf(t, sizeof(t), "TILES OK %08x", (unsigned)crc);
  verbindung_senden(t);
}

static void tiles_zeile(char *rest) {
  if (!strncmp(rest, "BEGIN ", 6)) tiles_beginn(rest + 6);
  else if (!strcmp(rest, "END")) tiles_ende();
}

// "TILE <i> <kennung> <name>": der Name ist der Rest der Zeile
static void tile_zeile(char *rest) {
  char *ende;
  long i = strtol(rest, &ende, 10);
  if (ende == rest || *ende != ' ') { fehler("index"); return; }
  char *id = ende + 1;
  char *name = (char *)"";
  char *leer = strchr(id, ' ');
  if (leer) { *leer = '\0'; name = leer + 1; }
  const char *grund = empfang_kachel(&rx, (int)i, id, name);
  if (grund) fehler(grund);
}

// "ICON <i> <versatz> <base64>" | "ICON <i> END"
static void icon_zeile(char *rest) {
  char *ende;
  long i = strtol(rest, &ende, 10);
  if (ende == rest || *ende != ' ') { fehler("index"); return; }
  char *p = ende + 1;
  if (!strcmp(p, "END")) {
    const char *grund = empfang_icon_ende(&rx, (int)i);
    if (grund) { fehler(grund); return; }
    char t[24];
    snprintf(t, sizeof(t), "TILE OK %d", (int)i);
    verbindung_senden(t);
    return;
  }
  unsigned long versatz = strtoul(p, &ende, 10);
  if (ende == p || *ende != ' ') { fehler("laenge"); return; }
  p = ende + 1;
  static uint8_t roh[520];              // ein Stück sind höchstens 512 Byte
  size_t n = 0;
  if (mbedtls_base64_decode(roh, sizeof(roh), &n, (const unsigned char *)p, strlen(p)) != 0) { fehler("laenge"); return; }
  const char *grund = empfang_icon(&rx, (int)i, (uint32_t)versatz, roh, n);
  if (grund) fehler(grund);
}

void kacheln_zeile(const char *befehl, char *rest) {
  if (!strcmp(befehl, "SET?")) {
    uint32_t crc;
    char t[24];
    if (kacheln_vorhanden_crc(&crc)) snprintf(t, sizeof(t), "SET %08x", (unsigned)crc);
    else snprintf(t, sizeof(t), "SET NONE");
    verbindung_senden(t);
  } else if (!strcmp(befehl, "TILES")) {
    tiles_zeile(rest);
  } else if (!strcmp(befehl, "TILE")) {
    if (rx.aktiv) tile_zeile(rest);   // ohne laufende Übertragung (nach einem Fehler) still übergehen
  } else if (!strcmp(befehl, "ICON")) {
    if (rx.aktiv) icon_zeile(rest);
  }
}
