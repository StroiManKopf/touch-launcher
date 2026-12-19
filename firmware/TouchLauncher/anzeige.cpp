// Verbindet Panel (panel.cpp) und Touch-Chip (beruehrung.cpp) mit LVGL, gedreht ins Querformat.
#include "anzeige.h"
#include <Arduino.h>
#include <esp_timer.h>
#include "beruehrung.h"
#include "panel.h"

// Hochformat-Maße des Panels, so wie der Touch-Chip seine Koordinaten liefert.
static const int16_t PANEL_B = 240;
static const int16_t PANEL_H = 320;

// ST7789-Register MADCTL: MV (0x20) tauscht Zeilen und Spalten, MX (0x40) / MY (0x80) spiegeln.
// 0x60 und 0xA0 sind die beiden Querformat-Lagen, 180 Grad gegeneinander verdreht.
#if ANZEIGE_UMDREHEN
static const uint8_t MADCTL = 0xA0;
#else
static const uint8_t MADCTL = 0x60;
#endif

static const uint32_t PUFFER_PIXEL = ANZEIGE_BREITE * 24;
// Auf 4 Byte ausgerichtet: panel_fenster() schickt die Pixel wortweise über SPI.
static lv_color_t puffer1[PUFFER_PIXEL] __attribute__((aligned(4)));
static lv_color_t puffer2[PUFFER_PIXEL] __attribute__((aligned(4)));
static lv_disp_draw_buf_t zeichenpuffer;

static void zeichnen(lv_disp_drv_t *drv, const lv_area_t *b, lv_color_t *farben) {
  panel_fenster(b->x1, b->y1, b->x2, b->y2, &farben->full);
  lv_disp_flush_ready(drv);
}

// Touch liefert Hochformat-Koordinaten (tx: 0..239, ty: 0..319). Umrechnen passend zu MADCTL.
// Helligkeit: Ist-Wert läuft in kleinen Schritten zum Ziel (sanftes Auf- und Abblenden).
static uint8_t hell_ist = 0, hell_ziel = 0;
static uint32_t hell_schritt_ms = 0;
static uint32_t beruehrt_ms = 0;
static bool schlucken = false;  // Berührung auf dunklem Bild: nur aufwecken, nichts auslösen
static uint32_t aufsetzer = 0;
static bool war_gedrueckt = false;

static void touch_lesen(lv_indev_drv_t *, lv_indev_data_t *daten) {
  uint16_t x = 0, y = 0;
  if (beruehrung_lesen(&x, &y)) {
    beruehrt_ms = millis() | 1;  // nie 0
    if (!war_gedrueckt) aufsetzer++;
    war_gedrueckt = true;
    if (hell_ist == 0 || schlucken) {  // bis zum Loslassen ignorieren
      schlucken = true;
      daten->state = LV_INDEV_STATE_REL;
      return;
    }
    int16_t tx = x, ty = y;
#if ANZEIGE_UMDREHEN
    int16_t lx = (PANEL_H - 1) - ty, ly = tx;
#else
    int16_t lx = ty, ly = (PANEL_B - 1) - tx;
#endif
    daten->point.x = constrain(lx, 0, ANZEIGE_BREITE - 1);
    daten->point.y = constrain(ly, 0, ANZEIGE_HOEHE - 1);
    daten->state = LV_INDEV_STATE_PR;
  } else {
    schlucken = false;
    war_gedrueckt = false;
    daten->state = LV_INDEV_STATE_REL;
  }
}

static void tick(void *) { lv_tick_inc(2); }

void anzeige_starten() {
  panel_start();
  panel_befehl(0x36);     // MADCTL: Ausrichtung ins Querformat umstellen
  panel_daten(MADCTL);
  licht_start();          // dunkel starten, verbindung.cpp blendet auf
  beruehrung_start();     // CST328 (V1) oder CST3530 (V2); antwortet keiner, bleibt der Touch stumm

  lv_init();
  lv_disp_draw_buf_init(&zeichenpuffer, puffer1, puffer2, PUFFER_PIXEL);

  static lv_disp_drv_t disp;
  lv_disp_drv_init(&disp);
  disp.hor_res = ANZEIGE_BREITE;
  disp.ver_res = ANZEIGE_HOEHE;
  disp.flush_cb = zeichnen;
  disp.draw_buf = &zeichenpuffer;
  lv_disp_drv_register(&disp);

  static lv_indev_drv_t touch;
  lv_indev_drv_init(&touch);
  touch.type = LV_INDEV_TYPE_POINTER;
  touch.read_cb = touch_lesen;
  lv_indev_drv_register(&touch);

  const esp_timer_create_args_t args = { .callback = &tick, .name = "lvgl_tick" };
  esp_timer_handle_t timer = nullptr;
  esp_timer_create(&args, &timer);
  esp_timer_start_periodic(timer, 2000);
}

void anzeige_helligkeit(uint8_t prozent) { hell_ziel = prozent > 100 ? 100 : prozent; }

uint32_t anzeige_letzte_beruehrung() { return beruehrt_ms; }

uint32_t anzeige_beruehrungen() { return aufsetzer; }

void anzeige_schlafen() {
  hell_ist = hell_ziel = 0;
  licht_setzen(0);
  panel_befehl(0x28);      // DISPOFF
  panel_befehl(0x10);      // SLPIN: Panel braucht dann fast keinen Strom mehr
}

void anzeige_aufwachen() {
  panel_befehl(0x11);      // SLPOUT
  delay(120);              // laut ST7789-Datenblatt vor dem nächsten Befehl abwarten
  panel_befehl(0x29);      // DISPON
  schlucken = false;
  lv_obj_invalidate(lv_scr_act());
}

void anzeige_schleife() {
  uint32_t jetzt = millis();
  if (hell_ist != hell_ziel && jetzt - hell_schritt_ms >= 10) {  // 4 % alle 10 ms
    hell_schritt_ms = jetzt;
    int schritt = hell_ziel > hell_ist ? 4 : -4;
    int neu = hell_ist + schritt;
    if ((schritt > 0 && neu > hell_ziel) || (schritt < 0 && neu < hell_ziel)) neu = hell_ziel;
    hell_ist = neu;
    licht_setzen(hell_ist);
  }
  lv_timer_handler();
}
