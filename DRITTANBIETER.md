# Drittanbieter-Software

Touch-Launcher selbst steht unter der MIT-Lizenz (siehe `LICENSE`). Dieses
Projekt benutzt außerdem die folgenden Werke anderer. Sie behalten ihre
eigenen Lizenzen.

*Third-party software: the table lists everything that is built into the
display file or downloaded by the installer, with its licence.*

## In der Display-Datei enthalten (`firmware/fertig/touch-launcher.bin`)

| Bestandteil | Lizenz | Quelle |
|---|---|---|
| LVGL 8.3.10 (Grafikbibliothek) | MIT | https://github.com/lvgl/lvgl |
| Montserrat (Schrift, als Bitmap-Schrift in die Firmware eingebaut) | SIL Open Font License 1.1 | https://github.com/JulietaUla/Montserrat |
| Font Awesome Free 5 (sieben Symbole: Musik, Lautstärke, Vor, Zurück, Wiedergabe, Pause) | Symbole: CC BY 4.0, Schriftdateien: SIL OFL 1.1 | https://fontawesome.com/license/free |
| Arduino-ESP32-Kern 3.3.13 | LGPL-2.1 | https://github.com/espressif/arduino-esp32 |
| ESP-IDF (Espressif IoT Development Framework, im Arduino-ESP32-Kern enthalten) | Apache-2.0 | https://github.com/espressif/esp-idf |

Von LVGL liegt nur die Konfigurationsdatei `firmware/libraries/lvgl/src/lv_conf.h`
im Projekt (Vorlage von LVGL, MIT). LVGL selbst wird zum Selbstbauen separat
geladen (siehe README).

Die Schriftdateien `firmware/TouchLauncher/schrift_*.c` wurden mit dem
Werkzeug `werkzeuge/schriften_erzeugen.py` aus Montserrat-Medium und
Font Awesome 5 Free (Solid) erzeugt.

Die Mikrofon- und Kopfhörer-Symbole (`bilder.c`) sind selbst gezeichnet
(`werkzeuge/bilder_erzeugen.py`) und fallen unter die MIT-Lizenz des Projekts.

### Lizenztexte

Die vollständigen Lizenztexte liegen im Ordner [`lizenzen/`](lizenzen/):

- [`LVGL-MIT.txt`](lizenzen/LVGL-MIT.txt): LVGL (Copyright (c) 2021 LVGL Kft)
- [`Montserrat-OFL.txt`](lizenzen/Montserrat-OFL.txt): Montserrat, SIL OFL 1.1, mit Urheberrechtszeile
- [`FontAwesome-OFL-CCBY.txt`](lizenzen/FontAwesome-OFL-CCBY.txt): Font Awesome Free, SIL OFL 1.1 für die Schrift, CC-BY-4.0-Hinweis für die Symbole
- [`LGPL-2.1.txt`](lizenzen/LGPL-2.1.txt): Arduino-ESP32-Kern
- [`Apache-2.0.txt`](lizenzen/Apache-2.0.txt): ESP-IDF

Der Arduino-ESP32-Kern und ESP-IDF enthalten weitere Bestandteile (z. B.
lwIP) mit eigenen Lizenzen; sie stehen in deren Quelltexten. Zusätzlich sind in
der Display-Datei gelinkt: FreeRTOS (MIT), FatFs (BSD-ähnlich), newlib
(BSD-Varianten), die Xtensa HAL (MIT) und mbedTLS/mbedcrypto (Apache-2.0).
Die Lizenzübersicht für ESP-IDF v5.x steht auf der Seite „Copyrights and
Licenses“: https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/COPYRIGHT.html .
Der MIT-Hinweis von FreeRTOS: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/LICENSE.md .

### Hinweise zu den Lizenzpflichten

- **Font Awesome (CC BY 4.0):** Die Symbole stammen von Font Awesome Free,
  https://fontawesome.com, Lizenz https://creativecommons.org/licenses/by/4.0/ .
  Sie wurden in Bitmaps umgewandelt (Änderung).
- **Montserrat (OFL 1.1):** Copyright 2011 The Montserrat Project Authors
  (https://github.com/JulietaUla/Montserrat); Text in `lizenzen/Montserrat-OFL.txt`.
- **Arduino-ESP32 (LGPL-2.1):** Der Kern ist statisch in
  `touch-launcher.bin` eingebunden. Seine Quellen in genau dieser Version:
  https://github.com/espressif/arduino-esp32/tree/3.3.13 . Die Quellen der
  Touch-Launcher-Firmware liegen in `firmware/TouchLauncher/`. Wer den Kern
  durch eine eigene Version ersetzen will, baut die Firmware neu: der genaue
  Bau-Aufruf steht in `werkzeuge/firmware_bauen.py` (danach
  `werkzeuge/firmware_paket.py`, siehe README) und spielt sie auf.
- **ESP-IDF (Apache-2.0):** Text in `lizenzen/Apache-2.0.txt`, Quellen:
  https://github.com/espressif/esp-idf

## Vom Installer geladen (nicht mitgeliefert)

`pc/installieren.ps1` lädt diese Python-Pakete beim Installieren von PyPI in
den Ordner `Touch-Launcher\lib` im Benutzerordner. Sie sind nicht Teil dieses
Projekts und werden unverändert verwendet.

| Paket | Lizenz | Quelle |
|---|---|---|
| pyserial | BSD-3-Clause | https://github.com/pyserial/pyserial |
| psutil | BSD-3-Clause | https://github.com/giampaolo/psutil |
| pycaw | MIT | https://github.com/AndreMiras/pycaw |
| comtypes | MIT | https://github.com/enthought/comtypes |
| pystray | LGPL-3.0 | https://github.com/moses-palmer/pystray |
| Pillow | MIT-CMU (HPND-Variante) | https://python-pillow.org |
| winrt-runtime und winrt-Windows.* (Foundation, Foundation.Collections, Media.Control, Storage.Streams) | MIT | https://github.com/pywinrt/pywinrt |
| esptool 5.3.1 (Aufspielen aufs Display) | GPL-2.0-oder-später | https://github.com/espressif/esptool |
| six (von pystray benötigt) | MIT | https://github.com/benjaminp/six |
| typing_extensions (von winrt benötigt) | PSF-2.0 | https://github.com/python/typing_extensions |

Hinweis: pystray (LGPL) und esptool (GPL) werden als eigene, unveränderte
Pakete installiert und lassen sich jederzeit durch eine andere Version
ersetzen (`pip install --target`). Das Projekt gibt sie nicht weiter.

## Marken

Produkt- und Markennamen (z. B. Waveshare, ESP32, Espressif, Discord,
Windows, Wikipedia, Font Awesome) gehören ihren jeweiligen Inhabern. Dieses
Projekt steht in keinem Zusammenhang mit Waveshare oder den genannten
Diensten und wird von ihnen weder unterstützt noch empfohlen.
