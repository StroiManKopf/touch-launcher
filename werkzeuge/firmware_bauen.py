"""Baut die Firmware so, dass keine Benutzerpfade im Abbild landen.

Aufruf (aus dem Ordner launcher):
    py -3.12 werkzeuge/firmware_bauen.py [--arduino-cli PFAD]

Gleicher arduino-cli-Aufruf wie sonst (FQBN esp32s3, 16 MB, app3M_fat9M_16MB, PSRAM opi),
aber mit -ffile-prefix-map fuer das Benutzerverzeichnis und den Arduino15-Ordner.
Hintergrund: Assert-Texte der Arduino-Kernbibliothek enthalten __FILE__, und das waere
sonst der volle Pfad auf dem Bau-Rechner. Die Pfade werden zur Laufzeit aus der
Umgebung (USERPROFILE, LOCALAPPDATA) bestimmt; im Quelltext steht keiner.

Die Platform.txt (esp32 3.3.13) wertet compiler.c.extra_flags, compiler.cpp.extra_flags
und compiler.S.extra_flags fuer Kern, Sketch und Bibliotheken aus; alle drei werden
gesetzt. Geaenderte Flags erfordern einen vollen Neubau (--clean, rund 20 bis 25 Minuten).

Nicht mit dem Python aus dem Microsoft Store starten: Dessen Dateisystem-Umleitung fuer AppData
versteckt den Arduino15-Ordner vor arduino-cli ("Plattform nicht installiert"). Ein normales
Python (python.org) nehmen.

Die Ausgabe des Compilers steht in firmware/compile.log. Danach werkzeuge/firmware_paket.py
ausfuehren.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
FQBN = "esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,PSRAM=opi"
STANDARD_ARDUINO_CLI = WURZEL.parent / "tools" / "arduino-cli" / "arduino-cli.exe"
NEUTRAL_BENUTZER = "/benutzer"
NEUTRAL_ARDUINO = "/arduino15"


def _optionen(pfad, neutral):
    """Eine Karte je Schreibweise (mit \\ und mit /), damit beide Formen ersetzt werden."""
    formen = []
    for schreibweise in (str(pfad), str(pfad).replace("\\", "/")):
        if schreibweise not in formen:
            formen.append(schreibweise)
    ergebnis = []
    for form in formen:
        flag = f"-ffile-prefix-map={form}={neutral}"
        ergebnis.append(f'"{flag}"' if " " in flag else flag)
    return ergebnis


def prefix_flags(umgebung=None):
    """Flags fuer gcc. Das Allgemeine zuerst, das Genauere danach (spaetere gewinnen)."""
    umgebung = os.environ if umgebung is None else umgebung
    flags = []
    benutzer = umgebung.get("USERPROFILE")
    if not benutzer:
        raise SystemExit("USERPROFILE ist nicht gesetzt.")
    flags += _optionen(benutzer, NEUTRAL_BENUTZER)
    lokal = umgebung.get("LOCALAPPDATA")
    if lokal:
        flags += _optionen(Path(lokal) / "Arduino15", NEUTRAL_ARDUINO)
    return flags


def befehl(arduino_cli, flags):
    text = " ".join(flags)
    return [
        str(arduino_cli), "compile", "--clean", "-b", FQBN,
        "--libraries", str(WURZEL / "firmware" / "libraries"),
        "--build-path", str(WURZEL / "firmware" / "build"),
        "--build-property", f"compiler.c.extra_flags={text}",
        "--build-property", f"compiler.cpp.extra_flags={text}",
        "--build-property", f"compiler.S.extra_flags={text}",
        str(WURZEL / "firmware" / "TouchLauncher"),
    ]


def arduino_cli_finden(angegeben, suche=shutil.which):
    """Gibt --arduino-cli zurueck; fehlt die Standarddatei, wird arduino-cli im PATH gesucht."""
    if angegeben is not None and Path(angegeben).is_file():
        return Path(angegeben)
    gefunden = suche("arduino-cli")
    return Path(gefunden) if gefunden else (Path(angegeben) if angegeben else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--arduino-cli", type=Path,
                        default=STANDARD_ARDUINO_CLI,
                        help="Pfad zu arduino-cli.exe (Standard: ../tools/arduino-cli neben dem Projektordner; "
                             "fehlt die Datei, wird arduino-cli im PATH gesucht)")
    argumente = parser.parse_args()
    if "WindowsApps" in sys.executable:
        sys.exit("Dieses Python stammt aus dem Microsoft Store und sieht Arduino15 nicht richtig. "
                 "Bitte ein normales Python (python.org) benutzen.")
    arduino_cli = arduino_cli_finden(argumente.arduino_cli)
    if not arduino_cli.is_file():
        sys.exit(f"arduino-cli nicht gefunden: {argumente.arduino_cli}. "
                 "Entweder arduino-cli in den PATH aufnehmen oder --arduino-cli PFAD angeben.")
    kommando = befehl(arduino_cli, prefix_flags())
    with open(WURZEL / "firmware" / "compile.log", "wb") as protokoll:
        rueckgabe = subprocess.call(kommando, stdout=protokoll, stderr=subprocess.STDOUT)
    print("Bau fertig." if rueckgabe == 0 else f"Bau fehlgeschlagen (Exit {rueckgabe}), siehe firmware/compile.log")
    sys.exit(rueckgabe)


if __name__ == "__main__":
    main()
