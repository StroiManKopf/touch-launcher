// Verbindung zum PC über das USB-Kabel: eine Textzeile pro Nachricht.
//
// Display -> PC                     PC -> Display
//   HELLO touch-launcher 2            HELLO?                  (Wer bist du?)
//   LAUNCH <id>                       TIME 21:17
//   KEY playpause|volup|voldown       MIC 0|1                 (0 = stumm)
//   MIC toggle                        VOL 45
//   DISCORD mute|deafen               DISCORD <stumm> <taub>  (je 0|1)
//   MEDIA prev|toggle|next            PC <cpu> <ram> <gpu> <gpu-temp> <vram> <cpu-temp>  (-1 = kein Wert)
//                                     NOW OFF
//                                     NOW <status> <pos-s> <laenge-s> <app>|<titel>|<kuenstler>
//                                         (status 0 gestoppt, 1 pausiert, 2 spielt; Texte nur ASCII)
//                                     ART <versatz> <base64>  ...  ART END <laenge> | ART NONE
//                                         (Cover 96 x 96, RGB565 little-endian, Stücke zu 512 Byte)
//                                     MSG <text> | ERR <text> | BRI <0..100>  (0 = Bild aus)
//                                     LANG de|en | KEYS <stumm-text>|<taub-text>
//                                     SET? | TILES BEGIN|END | TILE | ICON  (Kachelsatz, siehe kachelspeicher.h;
//                                         Antworten SET .., TILES READY|OK|ERR .., TILE OK <i>)
#pragma once

void verbindung_starten();
void verbindung_schleife();
void verbindung_senden(const char *zeile);
void verbindung_bildschirm_aus();  // Bild aus, bis zum nächsten Antippen
void verbindung_bildschirm_an();   // ein solches Aus wieder aufheben
