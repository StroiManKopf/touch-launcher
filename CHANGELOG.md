# Änderungen

*English version below.*

## Update vom 20.12.2026

Ein Pflege-Update: Fehler behoben, nichts an der Bedienung geändert.

### So aktualisierst du

Deine Kacheln und Einstellungen bleiben erhalten.

1. Die PC-App beenden: Rechtsklick auf das Tray-Symbol unten rechts (evtl.
   hinter dem kleinen Pfeil ^) → **Beenden**.
2. Auf der GitHub-Seite **Code → Download ZIP** klicken und die ZIP-Datei
   entpacken (Rechtsklick → „Alle extrahieren“).
3. Im neuen Ordner `pc` **`Installieren.cmd`** doppelklicken. Am Ende fragt das
   Fenster „Display jetzt aufspielen?“: Display per USB anstecken und **J**
   drücken.

Am besten beide Teile aktualisieren (PC-App und Display). Sie funktionieren
aber auch einzeln mit der älteren Version des anderen Teils zusammen.

### PC-App

- **PCs ohne Mikrofon oder ohne Lautsprecher:** Die Mikrofon-Taste bleibt
  dann einfach grau, Uhrzeit, Musik und Discord kommen trotzdem an. Vorher
  erschien auf dem Display alle zwei Sekunden eine rote Fehlermeldung.
- **Unerwartete Fehler** beenden die Verbindung zum Display nicht mehr still
  im Hintergrund. Die App verbindet sich neu und schreibt den Fehler ins
  Protokoll (`touch_launcher.log`). Eine von Hand falsch eingetragene
  Helligkeit hält auch nicht mehr die Uhr auf dem Display an.
- **Startet die App nicht**, zum Beispiel weil die Einstellungsdatei beschädigt
  ist, erscheint jetzt eine verständliche Meldung mit dem Grund, statt dass
  einfach nichts passiert.
- **Protokolldatei:** wächst nicht mehr endlos (höchstens etwa 2 MB).
- **Programm-Kacheln** starten das Programm in seinem eigenen Ordner. Manche
  Spiele und Programme brauchen das, um ihre Dateien zu finden.
- **Dateipfade in Anführungszeichen** (Explorer: „Als Pfad kopieren“) werden
  beim Einfügen jetzt angenommen. Schon so gespeicherte Kacheln starten
  wieder und bekommen ihr richtiges Symbol.
- **Aufwachen aus dem Standby:** Die App verbindet sich zuverlässiger neu.
- **Kacheln speichern:** Die App wartet länger auf die Bestätigung, während
  das Display die Kacheln in seinen Speicher schreibt.
- **Installation:** Die benötigten Pakete werden in genau den getesteten
  Versionen installiert (`pc/pakete.txt`). Ein späteres Update eines
  dieser Pakete kann die Installation so nicht mehr kaputt machen.
  Außerdem gibt es klare Hinweise, wenn Python nicht automatisch installiert
  werden kann oder die ZIP-Datei noch nicht entpackt wurde.

### Display

- **Musik-, Lautstärke- und Mikrofon-Tasten** zeigen „PC nicht verbunden“,
  wenn die PC-App nicht läuft. Vorher wurden die Tastendrücke gesammelt und
  später alle auf einmal ausgeführt.
- **Album-Cover:** Kommt ein Cover unvollständig an, erscheint der
  Platzhalter statt des Covers vom vorigen Lied.
- **Nach einer Pause** (zum Beispiel PC im Standby) holt sich das Display
  Musik, Cover und Discord-Status sofort neu.

---

# Changelog (English)

## Update of 2026-12-20

A maintenance update: bug fixes, no changes to how it is used.

**How to update** (your tiles and settings are kept): quit the tray app
(right-click → Beenden), download the ZIP again (**Code → Download ZIP**),
unpack it, double-click `pc/Installieren.cmd` and answer **J** at
"Display jetzt aufspielen?" with the display plugged in. Updating both parts is
recommended, but each part also works with the older version of the other.

**PC app**

- Works on PCs without a microphone or without speakers: the microphone
  button simply stays grey, and time, music and Discord still arrive. Before,
  a red error message popped up on the display every two seconds.
- Unexpected errors no longer silently stop the connection; the app reconnects
  and logs the error. A mistyped brightness value no longer stops the clock.
- If the app cannot start (for example a damaged settings file), a readable
  message explains why.
- The log file is capped at about 2 MB.
- Program tiles start the program in its own folder.
- File paths pasted in quotes ("Copy as path") are accepted; tiles already
  saved that way start again and get their proper icon.
- More reliable reconnect after standby.
- Longer wait while the display saves the tiles to its memory.
- Installation uses pinned package versions (`pc/pakete.txt`) and gives clear
  hints if Python cannot be installed automatically or the ZIP was not unpacked.

**Display**

- Music, volume and microphone buttons show "PC not connected" when the PC app
  is not running, instead of queuing the presses and running them all later.
- A cover image that arrives incomplete shows the placeholder instead of the
  previous song's cover.
- After a pause (for example PC standby) the display asks for music, cover and
  Discord state again right away.
