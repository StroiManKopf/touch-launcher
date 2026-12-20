# Touch-Launcher

Ein kleines Touch-Display für den Schreibtisch, das Programme auf deinem
Windows-PC startet: eine Kachel antippen, und das Programm, die Webseite oder
der Ordner öffnet sich. Dazu gibt es eine Musik-Seite (Titel, Lautstärke,
Vor/Zurück/Pause) und Tasten für Discord (Mikrofon stumm, Ton aus).

Passendes Gehäuse mit ausklappbarem Aufsteller zum 3D-Drucken:
https://www.printables.com/model/1965983

Das Projekt besteht aus zwei Teilen:

- dem **Display-Programm** (läuft auf dem Display), und
- der **PC-App** (läuft unten rechts in der Taskleiste, evtl. hinter dem kleinen Pfeil ^, und verbindet sich per USB-Kabel mit dem Display).

**Neu: Update vom 20.12.2026** (Fehlerbehebungen). Was sich geändert hat und
wie du aktualisierst: [`CHANGELOG.md`](CHANGELOG.md).

*English summary: see the end of this file.*

## Was du brauchst

- Waveshare ESP32-S3-Touch-LCD-2.8: https://www.waveshare.com/esp32-s3-touch-lcd-2.8.htm
  Unterstützt sind Version V1 (Touch-Chip CST328) und V2 (CST3530). Getestet wurde mit V2.
- ein USB-C-Datenkabel (kein reines Ladekabel)
- einen Windows-PC (Windows 10 oder 11) mit Internet für die Installation
- Gehäuse zum 3D-Drucken (freiwillig): https://www.printables.com/model/1965983
  Steckgehäuse mit ausklappbarem Aufsteller. Dazu passt ein gerades USB-C-Kabel oder ein
  Winkelstecker, der nach oben zeigt.

## Installation in 3 Schritten

1. Auf dieser GitHub-Seite oben auf **Code → Download ZIP** klicken, die ZIP-Datei
   entpacken (Rechtsklick → „Alle extrahieren“) und den Ordner an einen festen
   Platz legen, zum Beispiel in „Dokumente“.
2. Im entpackten Ordner den Ordner `pc` öffnen und **`Installieren.cmd`**
   doppelklicken. Fehlt Python 3.12, bietet das Fenster an, es zu installieren;
   danach `Installieren.cmd` noch einmal starten. Windows warnt unter Umständen
   vor einem unbekannten Programm: „Weitere Informationen → Trotzdem ausführen“.
3. Am Ende fragt das Fenster „Display jetzt aufspielen?“. Display per USB-Kabel
   anstecken und **J** drücken. Danach startet die PC-App, und das Display
   verbindet sich von selbst.

Später ein Update aufs Display spielen: **`Display-aufspielen.cmd`**
doppelklicken (vorher die PC-App über das Tray-Symbol unten rechts beenden,
das Symbol steckt unter Windows 11 evtl. hinter dem kleinen Pfeil ^). Meldet
sich das Display nicht als Touch-Launcher (zum Beispiel ein neues aus der
Packung), fragt das Fenster nach, ob es das richtige Gerät ist; nur **J**
schreibt etwas. Deine gespeicherten Kacheln bleiben dabei erhalten. Nach dem
Aufspielen startet die PC-App automatisch wieder, sofern sie installiert ist.

Mehr Hinweise (neuer PC, Probleme): `pc/LIESMICH.txt`.

## Kacheln einrichten

Tray-Symbol unten rechts (evtl. hinter dem kleinen Pfeil ^) → **Kacheln einrichten**. Dort legst du bis zu
12 Kacheln an: Name, Aktion (Programm, Webseite oder Datei/Ordner) und Symbol.
Die Symbole werden meist automatisch geholt. „Speichern“ schickt die Kacheln
ans Display und speichert sie dort dauerhaft. Helligkeit, Nachtzeit und die
Discord-Tastenkürzel stellst du im Reiter „Allgemein“ ein.

Beim ersten Start sind diese Kacheln voreingestellt: Explorer, Rechner, Editor,
Task-Mgr, Einstell. und Wikipedia.

Bekannte Einschränkungen:

- Die Kachel „Einstell.“ zeigt ein Globus-Symbol.
- Symbole von Webadressen brauchen beim ersten Start Internet.
- Reagiert das Display nach dem Einstecken nicht auf Berührung, das USB-Kabel
  kurz ab- und wieder anstecken (der Touch-Chip wird nur beim Start erkannt).

## Selbst bauen (für Fortgeschrittene)

Die fertige Display-Datei liegt in `firmware/fertig/touch-launcher.bin`. Selbst
bauen musst du nur, wenn du die Firmware ändern willst.

1. [arduino-cli](https://arduino.github.io/arduino-cli/) installieren und die
   Plattform **esp32 in Version 3.3.13** (Arduino-ESP32) einrichten.
2. Die Bibliothek **LVGL 8.3.10** nach `firmware/libraries/lvgl/` legen. Die
   mitgelieferte Datei `firmware/libraries/lvgl/src/lv_conf.h` bleibt dabei
   erhalten (sie gehört zum Projekt).
3. Bauen mit `py -3.12 werkzeuge/firmware_bauen.py` (aus dem Projektordner;
   nicht mit dem Python aus dem Microsoft Store). Liegt arduino-cli nicht im
   `PATH` (oder nicht unter `../tools/arduino-cli/` neben dem Projektordner),
   den Ort mit `--arduino-cli PFAD` angeben, z. B.
   `py -3.12 werkzeuge/firmware_bauen.py --arduino-cli C:\Werkzeuge\arduino-cli.exe`. Das Werkzeug benutzt das Board
   `esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,PSRAM=opi`
   und sorgt dafür, dass keine Benutzerpfade im Ergebnis landen. Der erste Bau
   dauert rund 20 bis 25 Minuten.
4. Das Ergebnis zur Display-Datei zusammenfügen:
   `py -3.12 werkzeuge/firmware_paket.py`. Es schreibt
   `firmware/fertig/touch-launcher.bin`, die dann wie oben aufgespielt wird.

Die Schriften und Glyphen lassen sich mit `werkzeuge/schriften_erzeugen.py`
und `werkzeuge/bilder_erzeugen.py` neu erzeugen. Für die Schriften wird
Node.js (`npx`) gebraucht.

## Lizenz und Haftung

Touch-Launcher steht unter der MIT-Lizenz (siehe `LICENSE`). Verwendete
Fremd-Software und ihre Lizenzen: `DRITTANBIETER.md`, die vollständigen
Lizenztexte im Ordner `lizenzen/`. Die Software wird ohne
Gewähr bereitgestellt; die Nutzung geschieht auf eigene Verantwortung.

Produkt- und Markennamen gehören ihren Inhabern. Dieses Projekt steht in
keinem Zusammenhang mit Waveshare oder anderen genannten Firmen und Diensten.

---

## English summary

Touch-Launcher turns a Waveshare ESP32-S3-Touch-LCD-2.8 (V1 with CST328 or
V2 with CST3530; V2 tested) into a desk touch panel that starts programs, web
pages and folders on a Windows PC, with a music page and Discord mute keys.
Printable snap-fit case with kickstand: https://www.printables.com/model/1965983

**New: update of 2026-12-20** (bug fixes). What changed and how to update:
[`CHANGELOG.md`](CHANGELOG.md).

Install: on GitHub choose **Code → Download ZIP**, unpack it, open the `pc`
folder, double-click `Installieren.cmd` (needs Python 3.12; offers to install
it), and answer J at "Display jetzt aufspielen" with the display plugged in via
USB. Later display updates: `Display-aufspielen.cmd` (quit the tray app first;
it restarts the app afterwards).
Tiles are edited via the tray icon → "Kacheln einrichten". The prebuilt
display file is `firmware/fertig/touch-launcher.bin`; to build it yourself see
the German section above (arduino-cli, esp32 core 3.3.13, LVGL 8.3.10,
`werkzeuge/firmware_bauen.py`, `werkzeuge/firmware_paket.py`).

MIT licence, no warranty. Third-party licences: `DRITTANBIETER.md`.
Product names belong to their owners; no affiliation with Waveshare.
