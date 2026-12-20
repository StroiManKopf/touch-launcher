// Bedienoberfläche mit LVGL 8.3: feste linke Leiste und vier Seiten zum Wischen
// (Apps, Musik, Discord, PC-Werte).
#include "oberflaeche.h"
#include <Arduino.h>
#include <lvgl.h>
#include "einstellungen.h"
#include "kacheln.h"
#include "kachelspeicher.h"
#include "schriften.h"
#include "texte.h"
#include "verbindung.h"

// ---------- Farben ----------
#define F_HINTERGRUND lv_color_hex(0x0f131b)
#define F_LEISTE      lv_color_hex(0x151b28)
#define F_FLAECHE     lv_color_hex(0x1d2536)
#define F_GEDRUECKT   lv_color_hex(0x33405c)
#define F_TEXT        lv_color_hex(0xe8ecf3)
#define F_GRAU        lv_color_hex(0x8a94a8)
#define F_GRUEN       lv_color_hex(0x2fa84f)
#define F_ROT         lv_color_hex(0xd64545)
#define F_ORANGE      lv_color_hex(0xf0a030)
#define F_BLAU        lv_color_hex(0x4a8cff)
#define F_DISCORD     lv_color_hex(0x5865f2)

static const int LEISTE_B = 68;
static const int SEITEN = 4;

static lv_style_t st_knopf, st_knopf_gedrueckt, st_flaeche;

// Elemente, die später aktualisiert werden
static lv_obj_t *uhr, *mikro_knopf, *mikro_bild;
static lv_obj_t *seiten, *seite[SEITEN], *punkte[SEITEN];
static lv_obj_t *meldung;
static lv_timer_t *meldung_timer;
static lv_obj_t *dc_stumm, *dc_stumm_bild, *dc_taub, *dc_taub_bild;
static lv_obj_t *dc_stumm_text, *dc_taub_text, *dc_kuerzel;
static lv_obj_t *pc_bogen[4], *pc_wert[4], *pc_name[4];
static lv_obj_t *mu_cover, *mu_platzhalter, *mu_app, *mu_titel, *mu_kuenstler;
static lv_obj_t *mu_balken, *mu_zeit, *mu_dauer, *mu_play;
static bool pc_da = false;   // Verbindung zum PC (aus ui_verbunden)
static int mu_status = 0;
static bool mu_leer = true;   // zeigt gerade "nichts läuft" (dann folgt der Titel der Sprache)
static long mu_pos = 0, mu_dauer_s = 0;

// Cover: zwei Puffer. Einer wird angezeigt, in den anderen kommt das nächste Bild.
static const int COVER = 96;
static const size_t COVER_BYTES = COVER * COVER * 2;
static uint8_t cover_puffer[2][COVER_BYTES];
static lv_img_dsc_t cover_dsc[2];
static int cover_vorne = 0;
static size_t cover_empfangen = 0;
static bool cover_ok = false;

// ---------- Hilfsfunktionen ----------
static void stile_anlegen() {
  lv_style_init(&st_knopf);
  lv_style_set_bg_color(&st_knopf, F_FLAECHE);
  lv_style_set_bg_opa(&st_knopf, LV_OPA_COVER);
  lv_style_set_radius(&st_knopf, 10);
  lv_style_set_text_color(&st_knopf, F_TEXT);

  lv_style_init(&st_knopf_gedrueckt);
  lv_style_set_bg_color(&st_knopf_gedrueckt, F_GEDRUECKT);
  lv_style_set_transform_width(&st_knopf_gedrueckt, -2);
  lv_style_set_transform_height(&st_knopf_gedrueckt, -2);

  lv_style_init(&st_flaeche);
  lv_style_set_bg_opa(&st_flaeche, LV_OPA_TRANSP);
  lv_style_set_border_width(&st_flaeche, 0);
  lv_style_set_pad_all(&st_flaeche, 0);
  lv_style_set_text_color(&st_flaeche, F_TEXT);
}

static lv_obj_t *flaeche(lv_obj_t *eltern) {
  lv_obj_t *o = lv_obj_create(eltern);
  lv_obj_remove_style_all(o);
  lv_obj_add_style(o, &st_flaeche, 0);
  lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  return o;
}

static lv_obj_t *knopf(lv_obj_t *eltern, int x, int y, int b, int h) {
  lv_obj_t *k = lv_btn_create(eltern);
  lv_obj_remove_style_all(k);
  lv_obj_add_style(k, &st_knopf, 0);
  lv_obj_add_style(k, &st_knopf_gedrueckt, LV_STATE_PRESSED);
  lv_obj_set_pos(k, x, y);
  lv_obj_set_size(k, b, h);
  lv_obj_clear_flag(k, LV_OBJ_FLAG_SCROLL_ON_FOCUS);
  return k;
}

static lv_obj_t *text(lv_obj_t *eltern, const char *t, const lv_font_t *schrift, lv_color_t farbe) {
  lv_obj_t *l = lv_label_create(eltern);
  lv_label_set_text(l, t);
  lv_obj_set_style_text_font(l, schrift, 0);
  lv_obj_set_style_text_color(l, farbe, 0);
  return l;
}

static void ueberschrift(lv_obj_t *seite_obj, const char *t, lv_color_t farbe) {
  lv_obj_t *l = text(seite_obj, t, &schrift_16, farbe);
  lv_obj_set_pos(l, 10, 6);
}

// Knöpfe schicken beim Antippen eine Zeile an den PC; die Zeile steckt in user_data.
// Ohne PC-Verbindung nur eine Meldung: sonst blieben die Zeilen im USB-Puffer liegen und
// würden viel später ausgeführt, wenn die PC-App startet.
static void sende_bei_klick(lv_event_t *e) {
  if (!pc_da) { ui_meldung(tx(T_KEIN_PC), true); return; }
  const char *zeile = (const char *)lv_event_get_user_data(e);
  verbindung_senden(zeile);
}

static void knopf_sendet(lv_obj_t *k, const char *zeile, bool wiederholen = false) {
  lv_obj_add_event_cb(k, sende_bei_klick, LV_EVENT_CLICKED, (void *)zeile);
  if (wiederholen) lv_obj_add_event_cb(k, sende_bei_klick, LV_EVENT_LONG_PRESSED_REPEAT, (void *)zeile);
}

// ---------- Linke Leiste ----------
static void uhr_lang_gedrueckt(lv_event_t *) { verbindung_bildschirm_aus(); }

static void leiste_bauen(lv_obj_t *bild) {
  lv_obj_t *leiste = flaeche(bild);
  lv_obj_set_size(leiste, LEISTE_B, 240);
  lv_obj_set_style_bg_color(leiste, F_LEISTE, 0);
  lv_obj_set_style_bg_opa(leiste, LV_OPA_COVER, 0);

  uhr = text(leiste, "--:--", &schrift_20, F_GRAU);
  lv_obj_align(uhr, LV_ALIGN_TOP_MID, 0, 7);
  lv_obj_add_flag(uhr, LV_OBJ_FLAG_CLICKABLE);  // lange drücken: Display aus
  lv_obj_set_ext_click_area(uhr, 8);
  lv_obj_add_event_cb(uhr, uhr_lang_gedrueckt, LV_EVENT_LONG_PRESSED, NULL);

  mikro_knopf = knopf(leiste, 6, 36, 56, 54);
  mikro_bild = lv_img_create(mikro_knopf);
  lv_img_set_src(mikro_bild, &glyph_mikro_an);
  lv_obj_center(mikro_bild);
  knopf_sendet(mikro_knopf, "MIC toggle");

  lv_obj_t *k = knopf(leiste, 6, 96, 56, 40);
  lv_obj_t *l = text(k, LV_SYMBOL_PLAY LV_SYMBOL_PAUSE, &schrift_16, F_TEXT);
  lv_obj_center(l);
  knopf_sendet(k, "KEY playpause");

  k = knopf(leiste, 6, 142, 56, 42);
  l = text(k, LV_SYMBOL_VOLUME_MAX, &schrift_20, F_TEXT);
  lv_obj_center(l);
  knopf_sendet(k, "KEY volup", true);

  k = knopf(leiste, 6, 190, 56, 42);
  l = text(k, LV_SYMBOL_VOLUME_MID, &schrift_20, F_TEXT);
  lv_obj_center(l);
  knopf_sendet(k, "KEY voldown", true);
}

// ---------- Seite 1: Apps ----------
static char launch_zeilen[KACHELN_MAX][40];   // "LAUNCH <id>", die Knöpfe zeigen darauf

// Tippen auf eine Kachel: ohne PC-Verbindung nur eine Meldung, sonst LAUNCH an den PC.
static void kachel_getippt(lv_event_t *e) {
  if (!pc_da) { ui_meldung(tx(T_KEIN_PC), true); return; }
  verbindung_senden((const char *)lv_event_get_user_data(e));
}

static void apps_bauen(lv_obj_t *s) {
  const int anzahl = kacheln_anzahl();
  if (anzahl == 0) {
    lv_obj_t *l = text(s, tx(T_KEINE_KACHELN), &schrift_14, F_GRAU);
    lv_obj_set_width(l, 200);
    lv_label_set_long_mode(l, LV_LABEL_LONG_WRAP);
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_center(l);
    return;
  }
  // 4 Spalten; die Zeilen teilen sich die Höhe über den Seitenpunkten (bis 12 Kacheln)
  const int zeilen = (anzahl + 3) / 4;
  const int zeilen_h = 222 / (zeilen < 3 ? zeilen : 3);
  const int kachel_h = zeilen_h - 4 < 96 ? zeilen_h - 4 : 96;
  for (int i = 0; i < anzahl && i < KACHELN_MAX; i++) {
    const kachel_t *kk = kachel(i);
    int y = 4 + (i / 4) * zeilen_h + (zeilen_h - kachel_h) / 2;
    lv_obj_t *k = knopf(s, 3 + (i % 4) * 62, y, 60, kachel_h);
    lv_obj_set_style_bg_opa(k, LV_OPA_TRANSP, 0);
    lv_obj_set_style_bg_opa(k, LV_OPA_COVER, LV_STATE_PRESSED);

    // Logo (SYMBOL_GROESSE) und Name (ca. 14 px) zusammen senkrecht mittig.
    // Das Bild ist rundherum um SYMBOL_RAND größer (Schatten), daher um den Rand nach oben versetzt.
    const int oben = (kachel_h - (SYMBOL_GROESSE + 4 + 14)) / 2;
    lv_obj_t *b = lv_img_create(k);
    lv_img_set_src(b, &kk->bild);
    lv_obj_align(b, LV_ALIGN_TOP_MID, 0, oben - SYMBOL_RAND);

    lv_obj_t *l = text(k, kk->name, &schrift_12, F_GRAU);
    // Einzeilig mit "..." am Ende: LONG_DOT kürzt nur bei fester Höhe, sonst bricht LVGL um.
    // Zeichenabstand -1, damit auch "WhatsApp" (65 px) in die 60 px passt.
    lv_label_set_long_mode(l, LV_LABEL_LONG_DOT);
    lv_obj_set_style_text_letter_space(l, -1, 0);
    lv_obj_set_size(l, 60, lv_font_get_line_height(&schrift_12));
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_align(l, LV_ALIGN_TOP_MID, 0, oben + SYMBOL_GROESSE + 4);

    snprintf(launch_zeilen[i], sizeof(launch_zeilen[i]), "LAUNCH %s", kk->id);
    lv_obj_add_event_cb(k, kachel_getippt, LV_EVENT_CLICKED, launch_zeilen[i]);
  }
}

// ---------- Seite 2: Musik ----------
static void zeit_text(char *t, size_t n, long s) {
  if (s >= 3600) snprintf(t, n, "%ld:%02ld:%02ld", s / 3600, (s / 60) % 60, s % 60);
  else snprintf(t, n, "%ld:%02ld", s / 60, s % 60);
}

static void musik_fortschritt() {
  if (mu_dauer_s <= 0 || mu_status == 0) {
    lv_obj_add_flag(mu_balken, LV_OBJ_FLAG_HIDDEN);
    lv_label_set_text(mu_zeit, "");
    lv_label_set_text(mu_dauer, "");
    return;
  }
  long pos = mu_pos > mu_dauer_s ? mu_dauer_s : mu_pos;
  lv_obj_clear_flag(mu_balken, LV_OBJ_FLAG_HIDDEN);
  lv_bar_set_range(mu_balken, 0, mu_dauer_s);
  lv_bar_set_value(mu_balken, pos, LV_ANIM_OFF);
  char t[16];
  zeit_text(t, sizeof(t), pos);
  lv_label_set_text(mu_zeit, t);
  zeit_text(t, sizeof(t), mu_dauer_s);
  lv_label_set_text(mu_dauer, t);
}

// Zwischen den Meldungen vom PC zählt das Display die Spielzeit selbst weiter.
static void musik_tick(lv_timer_t *) {
  if (mu_status == 2 && mu_dauer_s > 0 && mu_pos < mu_dauer_s) {
    mu_pos++;
    musik_fortschritt();
  }
}

static lv_obj_t *musik_knopf(lv_obj_t *s, int x, int b, const char *symbol, const char *zeile) {
  lv_obj_t *k = knopf(s, x, 150, b, 56);
  lv_obj_t *l = text(k, symbol, &schrift_28, F_TEXT);
  lv_obj_center(l);
  knopf_sendet(k, zeile);
  return l;
}

static void musik_bauen(lv_obj_t *s) {
  for (int i = 0; i < 2; i++) {
    cover_dsc[i].header.cf = LV_IMG_CF_TRUE_COLOR;
    cover_dsc[i].header.always_zero = 0;
    cover_dsc[i].header.w = COVER;
    cover_dsc[i].header.h = COVER;
    cover_dsc[i].data_size = COVER_BYTES;
    cover_dsc[i].data = cover_puffer[i];
  }
  mu_platzhalter = flaeche(s);
  lv_obj_set_size(mu_platzhalter, COVER, COVER);
  lv_obj_set_pos(mu_platzhalter, 10, 12);
  lv_obj_set_style_bg_color(mu_platzhalter, F_FLAECHE, 0);
  lv_obj_set_style_bg_opa(mu_platzhalter, LV_OPA_COVER, 0);
  lv_obj_set_style_radius(mu_platzhalter, 10, 0);
  lv_obj_t *note = text(mu_platzhalter, LV_SYMBOL_AUDIO, &schrift_28, F_GRAU);
  lv_obj_center(note);

  mu_cover = lv_img_create(s);
  lv_obj_set_pos(mu_cover, 10, 12);
  lv_obj_add_flag(mu_cover, LV_OBJ_FLAG_HIDDEN);

  mu_app = text(s, "", &schrift_12, F_GRUEN);
  lv_obj_set_pos(mu_app, 116, 12);
  lv_obj_set_width(mu_app, 128);
  lv_label_set_long_mode(mu_app, LV_LABEL_LONG_DOT);

  const lv_coord_t zeile16 = lv_font_get_line_height(&schrift_16);
  mu_titel = text(s, "", &schrift_16, F_TEXT);
  lv_obj_set_pos(mu_titel, 116, 30);
  lv_obj_set_size(mu_titel, 128, zeile16 * 3);
  lv_label_set_long_mode(mu_titel, LV_LABEL_LONG_DOT);

  mu_kuenstler = text(s, "", &schrift_14, F_GRAU);
  lv_obj_set_pos(mu_kuenstler, 116, 30 + zeile16 * 3 + 2);
  lv_obj_set_size(mu_kuenstler, 128, lv_font_get_line_height(&schrift_14));
  lv_label_set_long_mode(mu_kuenstler, LV_LABEL_LONG_DOT);

  mu_balken = lv_bar_create(s);
  lv_obj_set_size(mu_balken, 232, 6);
  lv_obj_set_pos(mu_balken, 10, 118);
  lv_obj_set_style_bg_color(mu_balken, F_FLAECHE, LV_PART_MAIN);
  lv_obj_set_style_bg_color(mu_balken, F_GRUEN, LV_PART_INDICATOR);

  mu_zeit = text(s, "", &schrift_12, F_GRAU);
  lv_obj_set_pos(mu_zeit, 10, 128);
  mu_dauer = text(s, "", &schrift_12, F_GRAU);
  lv_obj_set_width(mu_dauer, 80);
  lv_obj_set_style_text_align(mu_dauer, LV_TEXT_ALIGN_RIGHT, 0);
  lv_obj_set_pos(mu_dauer, 162, 128);

  musik_knopf(s, 22, 60, LV_SYMBOL_PREV, "MEDIA prev");
  mu_play = musik_knopf(s, 94, 64, LV_SYMBOL_PLAY, "MEDIA toggle");
  lv_obj_set_style_bg_color(lv_obj_get_parent(mu_play), F_GRUEN, 0);
  musik_knopf(s, 170, 60, LV_SYMBOL_NEXT, "MEDIA next");

  lv_timer_create(musik_tick, 1000, NULL);
}

// ---------- Seite 3: Discord ----------
static lv_obj_t *discord_knopf(lv_obj_t *s, int x, const lv_img_dsc_t *glyph, text_id t,
                               const char *zeile, lv_obj_t **bild, lv_obj_t **beschriftung) {
  lv_obj_t *k = knopf(s, x, 34, 112, 136);
  lv_obj_set_style_bg_color(k, F_DISCORD, 0);
  *bild = lv_img_create(k);
  lv_img_set_src(*bild, glyph);
  lv_obj_align(*bild, LV_ALIGN_TOP_MID, 0, 34);
  *beschriftung = text(k, tx(t), &schrift_16, F_TEXT);
  lv_obj_align(*beschriftung, LV_ALIGN_BOTTOM_MID, 0, -18);
  knopf_sendet(k, zeile);
  return k;
}

// Hinweistext unter den Knöpfen: "Kürzel in Discord:" und darunter die Tasten
static void kuerzel_text_setzen() {
  char t[160];
  snprintf(t, sizeof(t), "%s\n%s", tx(T_KUERZEL), discord_kuerzel());
  lv_label_set_text(dc_kuerzel, t);
}

static void discord_bauen(lv_obj_t *s) {
  ueberschrift(s, "Discord", F_DISCORD);
  dc_stumm = discord_knopf(s, 10, &glyph_mikro_an_gross, T_STUMM, "DISCORD mute", &dc_stumm_bild, &dc_stumm_text);
  dc_taub = discord_knopf(s, 132, &glyph_taub_an, T_TAUB, "DISCORD deafen", &dc_taub_bild, &dc_taub_text);
  dc_kuerzel = text(s, "", &schrift_12, F_GRAU);
  lv_obj_set_width(dc_kuerzel, 236);
  lv_label_set_long_mode(dc_kuerzel, LV_LABEL_LONG_WRAP);
  // Bis zu drei Zeilen (Deutsch: 279 px Tastentext bei 236 px Breite): enden bei y=222, über den Seitenpunkten (y=230)
  lv_obj_set_pos(dc_kuerzel, 10, 174);
  kuerzel_text_setzen();
}

// ---------- Seite 4: PC-Werte ----------
static void pc_bauen(lv_obj_t *s) {
  ueberschrift(s, "PC", F_BLAU);
  static const char *namen[4] = {"CPU", "GPU", "RAM", "VRAM"};
  for (int i = 0; i < 4; i++) {
    lv_obj_t *f = flaeche(s);
    lv_obj_set_size(f, 120, 96);
    lv_obj_set_pos(f, 4 + (i % 2) * 124, 28 + (i / 2) * 100);

    lv_obj_t *b = lv_arc_create(f);
    lv_obj_set_size(b, 66, 66);
    lv_arc_set_rotation(b, 135);
    lv_arc_set_bg_angles(b, 0, 270);
    lv_arc_set_range(b, 0, 100);
    lv_arc_set_value(b, 0);
    lv_obj_remove_style(b, NULL, LV_PART_KNOB);
    lv_obj_clear_flag(b, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_arc_width(b, 7, LV_PART_MAIN);
    lv_obj_set_style_arc_width(b, 7, LV_PART_INDICATOR);
    lv_obj_set_style_arc_color(b, F_FLAECHE, LV_PART_MAIN);
    lv_obj_set_style_arc_color(b, F_GRUEN, LV_PART_INDICATOR);
    lv_obj_align(b, LV_ALIGN_TOP_MID, 0, 0);
    pc_bogen[i] = b;

    pc_wert[i] = text(f, "-", &schrift_16, F_TEXT);
    lv_obj_align_to(pc_wert[i], b, LV_ALIGN_CENTER, 0, 2);

    pc_name[i] = text(f, namen[i], &schrift_12, F_GRAU);
    lv_obj_align(pc_name[i], LV_ALIGN_BOTTOM_MID, 0, -6);
  }
}

// ---------- Seitenpunkte ----------
static void punkte_setzen() {
  lv_obj_t *aktiv = lv_tileview_get_tile_act(seiten);
  for (int i = 0; i < SEITEN; i++)
    lv_obj_set_style_bg_color(punkte[i], seite[i] == aktiv ? F_BLAU : F_FLAECHE, 0);
}

static void seite_gewechselt(lv_event_t *) { punkte_setzen(); }

static void meldung_ausblenden(lv_timer_t *) {
  lv_obj_add_flag(meldung, LV_OBJ_FLAG_HIDDEN);
  lv_timer_pause(meldung_timer);
}

// ---------- Aufbau ----------
void ui_aufbauen() {
  stile_anlegen();
  lv_obj_t *bild = lv_scr_act();
  lv_obj_set_style_bg_color(bild, F_HINTERGRUND, 0);
  lv_obj_set_style_bg_opa(bild, LV_OPA_COVER, 0);
  lv_obj_clear_flag(bild, LV_OBJ_FLAG_SCROLLABLE);

  leiste_bauen(bild);

  seiten = lv_tileview_create(bild);
  lv_obj_set_pos(seiten, LEISTE_B, 0);
  lv_obj_set_size(seiten, 320 - LEISTE_B, 240);
  lv_obj_set_style_bg_opa(seiten, LV_OPA_TRANSP, 0);
  lv_obj_set_scrollbar_mode(seiten, LV_SCROLLBAR_MODE_OFF);
  for (int i = 0; i < SEITEN; i++) {
    lv_dir_t r = (lv_dir_t)((i > 0 ? LV_DIR_LEFT : 0) | (i < SEITEN - 1 ? LV_DIR_RIGHT : 0));
    seite[i] = lv_tileview_add_tile(seiten, i, 0, r);
    lv_obj_clear_flag(seite[i], LV_OBJ_FLAG_SCROLLABLE);
  }
  apps_bauen(seite[0]);
  musik_bauen(seite[1]);
  discord_bauen(seite[2]);
  pc_bauen(seite[3]);
  lv_obj_add_event_cb(seiten, seite_gewechselt, LV_EVENT_VALUE_CHANGED, NULL);

  for (int i = 0; i < SEITEN; i++) {
    punkte[i] = flaeche(bild);
    lv_obj_set_size(punkte[i], 7, 7);
    lv_obj_set_style_radius(punkte[i], LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_bg_opa(punkte[i], LV_OPA_COVER, 0);
    lv_obj_set_pos(punkte[i], LEISTE_B + (320 - LEISTE_B) / 2 - ((SEITEN - 1) * 14 + 7) / 2 + i * 14, 230);
  }
  punkte_setzen();

  meldung = text(bild, "", &schrift_14, F_TEXT);
  lv_obj_set_style_bg_opa(meldung, LV_OPA_COVER, 0);
  lv_obj_set_style_radius(meldung, 8, 0);
  lv_obj_set_style_pad_hor(meldung, 10, 0);
  lv_obj_set_style_pad_ver(meldung, 6, 0);
  lv_obj_set_width(meldung, 230);
  lv_label_set_long_mode(meldung, LV_LABEL_LONG_WRAP);
  lv_obj_set_style_text_align(meldung, LV_TEXT_ALIGN_CENTER, 0);
  lv_obj_align(meldung, LV_ALIGN_BOTTOM_MID, LEISTE_B / 2, -16);
  lv_obj_add_flag(meldung, LV_OBJ_FLAG_HIDDEN);
  meldung_timer = lv_timer_create(meldung_ausblenden, 2000, NULL);
  lv_timer_pause(meldung_timer);

  ui_mikro(-1);
  ui_discord(-1, -1);
  ui_musik_aus();
}

// ---------- Aktualisieren ----------
// Neuer Text im Knopf: die Breite ändert sich, also unten mittig neu ausrichten.
static void discord_beschriftung_setzen(lv_obj_t *l, text_id t) {
  lv_label_set_text(l, tx(t));
  lv_obj_update_layout(l);
  lv_obj_align(l, LV_ALIGN_BOTTOM_MID, 0, -18);
}

// Nach einem Wechsel der Sprache oder des Kürzel-Textes: alle festen Texte sofort neu setzen.
void ui_texte_neu() {
  discord_beschriftung_setzen(dc_stumm_text, T_STUMM);
  discord_beschriftung_setzen(dc_taub_text, T_TAUB);
  kuerzel_text_setzen();
  if (mu_leer) lv_label_set_text(mu_titel, tx(T_NICHTS_LAEUFT));   // nur, wenn nichts läuft
}

void ui_uhr(const char *hhmm) {
  lv_label_set_text(uhr, hhmm);
  lv_obj_set_style_text_color(uhr, F_TEXT, 0);
}

void ui_kacheln_neu() {
  if (!seite[0]) return;
  lv_obj_clean(seite[0]);
  apps_bauen(seite[0]);
}

void ui_verbunden(bool verbunden) {
  pc_da = verbunden;
  if (!verbunden) {
    lv_label_set_text(uhr, "--:--");
    lv_obj_set_style_text_color(uhr, F_GRAU, 0);
    ui_mikro(-1);
    ui_musik_aus();
    ui_cover_keins();
  }
}

void ui_mikro(int zustand) {
  lv_color_t farbe = zustand == 1 ? F_GRUEN : zustand == 0 ? F_ROT : F_FLAECHE;
  lv_obj_set_style_bg_color(mikro_knopf, farbe, 0);
  lv_img_set_src(mikro_bild, zustand == 0 ? &glyph_mikro_aus : &glyph_mikro_an);
}

void ui_lautstaerke(int prozent) {
  char t[32];
  snprintf(t, sizeof(t), LV_SYMBOL_VOLUME_MAX "  %d %%", prozent);
  lv_label_set_text(meldung, t);
  lv_obj_set_style_bg_color(meldung, F_GEDRUECKT, 0);
  lv_obj_clear_flag(meldung, LV_OBJ_FLAG_HIDDEN);
  lv_timer_set_period(meldung_timer, 1200);
  lv_timer_reset(meldung_timer);
  lv_timer_resume(meldung_timer);
}

void ui_discord(int stumm, int taub) {
  lv_obj_set_style_bg_color(dc_stumm, stumm == 1 ? F_ROT : F_DISCORD, 0);
  lv_img_set_src(dc_stumm_bild, stumm == 1 ? &glyph_mikro_aus_gross : &glyph_mikro_an_gross);
  lv_obj_set_style_bg_color(dc_taub, taub == 1 ? F_ROT : F_DISCORD, 0);
  lv_img_set_src(dc_taub_bild, taub == 1 ? &glyph_taub_aus : &glyph_taub_an);
}

static lv_color_t ampel(int prozent) {
  return prozent >= 85 ? F_ROT : prozent >= 60 ? F_ORANGE : F_GRUEN;
}

void ui_pc(int cpu, int ram, int gpu, int gpu_temp, int vram, int cpu_temp) {
  int werte[4] = {cpu, gpu, ram, vram};
  int temps[4] = {cpu_temp, gpu_temp, -1, -1};
  static const char *namen[4] = {"CPU", "GPU", "RAM", "VRAM"};
  for (int i = 0; i < 4; i++) {
    char t[24];
    if (werte[i] < 0) {
      lv_arc_set_value(pc_bogen[i], 0);
      lv_label_set_text(pc_wert[i], "-");
    } else {
      lv_arc_set_value(pc_bogen[i], werte[i]);
      lv_obj_set_style_arc_color(pc_bogen[i], ampel(werte[i]), LV_PART_INDICATOR);
      snprintf(t, sizeof(t), "%d%%", werte[i]);
      lv_label_set_text(pc_wert[i], t);
    }
    lv_obj_align_to(pc_wert[i], pc_bogen[i], LV_ALIGN_CENTER, 0, 2);
    if (temps[i] >= 0) snprintf(t, sizeof(t), "%s  %d C", namen[i], temps[i]);
    else snprintf(t, sizeof(t), "%s", namen[i]);
    lv_label_set_text(pc_name[i], t);
  }
}

void ui_meldung(const char *t, bool fehler) {
  lv_label_set_text(meldung, t);
  lv_obj_set_style_bg_color(meldung, fehler ? F_ROT : F_GEDRUECKT, 0);
  lv_obj_clear_flag(meldung, LV_OBJ_FLAG_HIDDEN);
  lv_timer_set_period(meldung_timer, fehler ? 3500 : 2000);
  lv_timer_reset(meldung_timer);
  lv_timer_resume(meldung_timer);
}

void ui_musik(int status, long pos_s, long laenge_s, const char *app, const char *titel, const char *kuenstler) {
  mu_status = status;
  mu_leer = false;
  mu_pos = pos_s;
  mu_dauer_s = laenge_s;
  lv_label_set_text(mu_app, app);
  lv_label_set_text(mu_titel, titel);
  lv_label_set_text(mu_kuenstler, kuenstler);
  lv_label_set_text(mu_play, status == 2 ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
  musik_fortschritt();
}

void ui_musik_aus() {
  mu_status = 0;
  mu_dauer_s = 0;
  lv_label_set_text(mu_app, "");
  mu_leer = true;
  lv_label_set_text(mu_titel, tx(T_NICHTS_LAEUFT));
  lv_label_set_text(mu_kuenstler, "");
  lv_label_set_text(mu_play, LV_SYMBOL_PLAY);
  musik_fortschritt();
}

void ui_cover_daten(long versatz, const uint8_t *daten, size_t n) {
  if (versatz == 0) {
    cover_ok = true;
    cover_empfangen = 0;
  }
  // Stücke müssen lückenlos hintereinander kommen, sonst ist dieses Cover kaputt.
  if (!cover_ok || versatz != (long)cover_empfangen || cover_empfangen + n > COVER_BYTES) {
    cover_ok = false;
    return;
  }
  memcpy(cover_puffer[1 - cover_vorne] + cover_empfangen, daten, n);
  cover_empfangen += n;
}

void ui_cover_fertig(long laenge) {
  if (!cover_ok || laenge != (long)COVER_BYTES || cover_empfangen != COVER_BYTES) {
    ui_cover_keins();  // kaputt angekommen: Platzhalter statt des Covers vom vorigen Lied
    return;
  }
  cover_ok = false;
  cover_vorne = 1 - cover_vorne;
  lv_img_cache_invalidate_src(&cover_dsc[cover_vorne]);
  lv_img_set_src(mu_cover, &cover_dsc[cover_vorne]);
  lv_obj_invalidate(mu_cover);
  lv_obj_clear_flag(mu_cover, LV_OBJ_FLAG_HIDDEN);
  lv_obj_add_flag(mu_platzhalter, LV_OBJ_FLAG_HIDDEN);
}

void ui_cover_keins() {
  cover_ok = false;
  lv_obj_add_flag(mu_cover, LV_OBJ_FLAG_HIDDEN);
  lv_obj_clear_flag(mu_platzhalter, LV_OBJ_FLAG_HIDDEN);
}
