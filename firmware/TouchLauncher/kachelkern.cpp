#include "kachelkern.h"
#include <string.h>

uint32_t crc32_weiter(uint32_t crc, const uint8_t *d, size_t n) {
  crc = ~crc;
  while (n--) {
    crc ^= *d++;
    for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
  }
  return ~crc;
}

static bool id_gueltig(const char *id, size_t n) {
  if (n < 1 || n > ID_MAX) return false;
  for (size_t i = 0; i < n; i++) {
    char c = id[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-')) return false;
  }
  return true;
}

static bool name_gueltig(const char *name, size_t n) {
  if (n > NAME_MAX_BYTES) return false;
  for (size_t i = 0; i < n; i++)
    if ((unsigned char)name[i] < 0x20) return false;   // Steuerzeichen (auch 0) nicht erlaubt
  return true;
}

static uint32_t crc_kachel(uint32_t crc, const char *id, const char *name, const uint8_t *icon) {
  static const uint8_t null = 0;
  crc = crc32_weiter(crc, (const uint8_t *)id, strlen(id));
  crc = crc32_weiter(crc, &null, 1);
  crc = crc32_weiter(crc, (const uint8_t *)name, strlen(name));
  crc = crc32_weiter(crc, &null, 1);
  return crc32_weiter(crc, icon, ICON_BYTES);
}

uint32_t kern_satz_crc(const kern_satz_t *s, const uint8_t *icons) {
  uint32_t crc = 0;
  for (int i = 0; i < s->anzahl; i++)
    crc = crc_kachel(crc, s->id[i], s->name[i], icons + (size_t)i * ICON_BYTES);
  return crc;
}

bool kern_datei_lesen(const uint8_t *d, size_t n, kern_satz_t *aus, uint32_t icon_versatz[KACHELN_MAX]) {
  if (n < DATEI_KOPF || n > DATEI_MAX || memcmp(d, "TLK1", 4) != 0) return false;
  int anzahl = d[4];
  if (anzahl > KACHELN_MAX) return false;
  uint32_t crc_datei = (uint32_t)d[5] | ((uint32_t)d[6] << 8) | ((uint32_t)d[7] << 16) | ((uint32_t)d[8] << 24);
  size_t p = DATEI_KOPF;
  uint32_t crc = 0;
  memset(aus, 0, sizeof(*aus));
  for (int i = 0; i < anzahl; i++) {
    if (p + 1 > n) return false;
    size_t il = d[p++];
    if (p + il > n || !id_gueltig((const char *)d + p, il)) return false;
    memcpy(aus->id[i], d + p, il);
    p += il;
    if (p + 1 > n) return false;
    size_t nl = d[p++];
    if (nl > NAME_MAX_BYTES || p + nl + ICON_BYTES > n || !name_gueltig((const char *)d + p, nl)) return false;
    memcpy(aus->name[i], d + p, nl);
    p += nl;
    icon_versatz[i] = (uint32_t)p;
    crc = crc_kachel(crc, aus->id[i], aus->name[i], d + p);
    p += ICON_BYTES;
  }
  if (p != n || crc != crc_datei) return false;
  aus->anzahl = anzahl;
  aus->crc = crc;
  return true;
}

size_t kern_datei_bauen(const kern_satz_t *s, const uint8_t *icons, uint8_t *ziel, size_t max) {
  size_t gesamt = DATEI_KOPF;
  for (int i = 0; i < s->anzahl; i++)
    gesamt += 1 + strlen(s->id[i]) + 1 + strlen(s->name[i]) + ICON_BYTES;
  if (gesamt > max) return 0;
  memcpy(ziel, "TLK1", 4);
  ziel[4] = (uint8_t)s->anzahl;
  ziel[5] = (uint8_t)(s->crc);
  ziel[6] = (uint8_t)(s->crc >> 8);
  ziel[7] = (uint8_t)(s->crc >> 16);
  ziel[8] = (uint8_t)(s->crc >> 24);
  size_t p = DATEI_KOPF;
  for (int i = 0; i < s->anzahl; i++) {
    size_t il = strlen(s->id[i]), nl = strlen(s->name[i]);
    ziel[p++] = (uint8_t)il;
    memcpy(ziel + p, s->id[i], il);
    p += il;
    ziel[p++] = (uint8_t)nl;
    memcpy(ziel + p, s->name[i], nl);
    p += nl;
    memcpy(ziel + p, icons + (size_t)i * ICON_BYTES, ICON_BYTES);
    p += ICON_BYTES;
  }
  return p;
}

// ---------- Empfang ----------
void empfang_zuruecksetzen(empfang_t *e) {
  memset(e, 0, sizeof(*e));
}

const char *empfang_beginn(empfang_t *e, int anzahl, uint32_t crc, uint8_t *icons) {
  empfang_zuruecksetzen(e);   // ein halb empfangener Satz wird verworfen
  if (anzahl < 0 || anzahl > KACHELN_MAX) return "index";
  if (anzahl > 0 && !icons) return "index";
  e->aktiv = true;
  e->crc_soll = crc;
  e->icons = icons;
  e->satz.anzahl = anzahl;
  return NULL;
}

// Die Kachel, deren Icon gerade ankommt, ist die letzte begonnene und noch nicht fertige.
static bool offen(const empfang_t *e, int i) {
  return e->aktiv && e->begonnen > 0 && i == e->begonnen - 1 && e->fertig == e->begonnen - 1;
}

const char *empfang_kachel(empfang_t *e, int i, const char *id, const char *name) {
  if (!e->aktiv) return "index";
  if (i != e->begonnen || e->fertig != e->begonnen || i >= e->satz.anzahl) return "index";
  size_t il = strlen(id), nl = strlen(name);
  if (il < 1 || il > ID_MAX || nl > NAME_MAX_BYTES) return "laenge";
  if (!id_gueltig(id, il) || !name_gueltig(name, nl)) return "index";
  memcpy(e->satz.id[i], id, il + 1);
  memcpy(e->satz.name[i], name, nl + 1);
  e->begonnen = i + 1;
  e->gefuellt = 0;
  return NULL;
}

const char *empfang_icon(empfang_t *e, int i, uint32_t versatz, const uint8_t *d, size_t n) {
  if (!offen(e, i)) return "index";
  if (versatz != e->gefuellt || n == 0 || n > ICON_BYTES - e->gefuellt) return "laenge";
  memcpy(e->icons + (size_t)i * ICON_BYTES + versatz, d, n);
  e->gefuellt += (uint32_t)n;
  return NULL;
}

const char *empfang_icon_ende(empfang_t *e, int i) {
  if (!offen(e, i)) return "index";
  if (e->gefuellt != ICON_BYTES) return "laenge";
  e->fertig = e->begonnen;
  return NULL;
}

const char *empfang_ende(empfang_t *e) {
  if (!e->aktiv) return "index";
  if (e->begonnen != e->satz.anzahl || e->fertig != e->satz.anzahl) return "index";
  e->satz.crc = kern_satz_crc(&e->satz, e->icons);
  if (e->satz.crc != e->crc_soll) return "crc";
  return NULL;
}
