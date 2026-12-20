"""Spielt die fertige Display-Datei per esptool auf das Display.

Aufruf (meist ueber Display-aufspielen.cmd / display_aufspielen.ps1):
    py -3.12 aufspielen.py

Die Datei firmware/fertig/touch-launcher.bin ist ein zusammengefuegtes Abbild
(Bootloader, Partitionstabelle, boot_app0, App). Es wird ab Adresse 0x0
geschrieben. Es ist nur so gross wie sein Inhalt (rund 0,8 MB) und endet weit
vor der FFat-Partition (ab 0x610000) mit den gespeicherten Kacheln. esptool
loescht beim Schreiben nur die Bereiche, die es beschreibt, deshalb bleiben die
Kacheln erhalten. Die Plattform-Vorgabe von Arduino-ESP32 schreibt dieselben
vier Teile an ihren Adressen (esp32s3: Bootloader bei 0x0); hier sind sie zu
einer Datei zusammengefasst, siehe werkzeuge/firmware_paket.py.

Das Abbild bei 0x0 setzt auch den NVS-Bereich zurueck (Display-Sprache und
Discord-Tastenkuerzel); die PC-App sendet beides bei jedem Verbinden neu. Der
Kachelspeicher (FFat) wird nicht beruehrt.

Ein einzelnes Espressif-Geraet wird nur ohne Rueckfrage beschrieben, wenn es sich
vorher als Touch-Launcher meldet (HELLO?); sonst muss der Nutzer es bestaetigen.

Die Meldungen sind absichtlich in ASCII (ae/oe/ue), damit jede Konsole sie
richtig darstellt.
"""
import importlib
import importlib.metadata
import os
import subprocess
import sys
import time
from pathlib import Path

ESPRESSIF_VID = 0x303A
ESPTOOL_VERSION = "5.3.1"           # fest eingestellt: so wurde getestet (wie in pakete.txt)
PYSERIAL_VERSION = "3.5"            # ebenso
PAKETE = Path(__file__).resolve().parent / "pakete.txt"
CHIP = "esp32s3"
KENNUNG = "HELLO touch-launcher"
ANTWORT_SEKUNDEN = 2.0              # so lange wartet die Pruefung auf eine Antwort
BAUD = "921600"                     # Vorgabe der Arduino-Plattform (UploadSpeed)
SCHREIBADRESSE = "0x0"              # Bootloader des ESP32-S3 liegt bei 0x0

ORDNER = Path(__file__).resolve().parent
DATEI = ORDNER.parent / "firmware" / "fertig" / "touch-launcher.bin"
LIB = Path.home() / "Touch-Launcher" / "lib"


class KeinDisplay(Exception):
    """Kein Espressif-Geraet an den USB-Anschluessen gefunden."""


class MehrereDisplays(Exception):
    """Mehrere Espressif-Geraete gefunden; die Liste enthaelt deren Anschluesse."""

    def __init__(self, liste):
        super().__init__(f"{len(liste)} Geraete gefunden")
        self.liste = liste


class Abbruch(Exception):
    """Der Ablauf wird mit dieser Meldung beendet, ohne etwas zu schreiben."""


def port_waehlen(ports):
    """Genau ein Espressif-Geraet -> dessen Anschluss (z. B. 'COM3').

    ports: Eintraege von serial.tools.list_ports.comports() (Attribute device, vid).
    Kein Geraet -> KeinDisplay, mehrere -> MehrereDisplays(liste).
    """
    liste = [p.device for p in ports if p.vid == ESPRESSIF_VID]
    if not liste:
        raise KeinDisplay()
    if len(liste) > 1:
        raise MehrereDisplays(liste)
    return liste[0]


def esptool_argumente(port, datei):
    """Argumente fuer esptool (ohne Programmnamen).

    Entspricht dem Upload-Rezept der Arduino-ESP32-Plattform (platform.txt,
    tools.esptool_py.upload.pattern_args) mit einer einzigen Datei bei 0x0.
    Der Speicher wird nicht komplett geloescht (kein erase-flash, kein -e).
    """
    return [
        "--chip", CHIP,
        "--port", str(port),
        "--baud", BAUD,
        "--before", "default-reset",
        "--after", "hard-reset",
        "write-flash",
        "-z",
        "--flash-mode", "keep",
        "--flash-freq", "keep",
        "--flash-size", "keep",
        SCHREIBADRESSE, str(datei),
    ]


def _version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def benoetigte_pakete(version_von=_version):
    """Pip-Angaben der Pakete, die in lib fehlen (esptool in der festen Version)."""
    fehlend = []
    if version_von("pyserial") is None:
        fehlend.append(f"pyserial=={PYSERIAL_VERSION}")
    if version_von("esptool") != ESPTOOL_VERSION:
        fehlend.append(f"esptool=={ESPTOOL_VERSION}")
    return fehlend


def pakete_sicherstellen(lib=LIB, ausgabe=print, pip=None):
    """Legt lib auf den Suchpfad und installiert fehlende Pakete mit pip dorthin."""
    sys.path.insert(0, str(lib))
    importlib.invalidate_caches()
    fehlend = benoetigte_pakete()
    if not fehlend:
        return
    ausgabe("Lade das Aufspiel-Werkzeug (esptool), einmalig, braucht Internet ...")
    befehl = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
              "--quiet", "--upgrade", "--target", str(lib), *fehlend]
    if PAKETE.is_file():  # auch die Pakete, die esptool mitbringt, in den getesteten Versionen
        befehl += ["-c", str(PAKETE)]
    rueckgabe = (pip or subprocess.call)(befehl)
    if rueckgabe != 0:
        raise Abbruch("Das Aufspiel-Werkzeug konnte nicht geladen werden. "
                      "Bitte Internetverbindung pruefen und noch einmal versuchen.")
    importlib.invalidate_caches()


def esptool_starten(argumente, lib=LIB):
    """Startet esptool als eigenen Prozess (Ausgabe erscheint im Fenster)."""
    umgebung = dict(os.environ)
    vorher = umgebung.get("PYTHONPATH")
    umgebung["PYTHONPATH"] = str(lib) + (os.pathsep + vorher if vorher else "")
    return subprocess.call([sys.executable, "-m", "esptool", *argumente], env=umgebung)


def display_meldet_sich(port, serial_modul=None, sekunden=ANTWORT_SEKUNDEN, uhr=time.monotonic):
    """True, wenn am Anschluss ein Touch-Launcher antwortet (HELLO? -> HELLO touch-launcher ...).

    Der Anschluss wird wie in der PC-App geoeffnet (DTR/RTS aus, damit das Board nicht
    in den Download-Modus springt) und immer wieder geschlossen, bevor esptool laeuft.
    Jeder Fehler (belegt, ungewoehnlicher Anschluss) heisst: meldet sich nicht.
    """
    try:
        if serial_modul is None:
            import serial as serial_modul
        verbindung = serial_modul.Serial()
        verbindung.port, verbindung.baudrate, verbindung.timeout = str(port), 115200, 0.2
        verbindung.dtr = False
        verbindung.rts = False
        verbindung.open()
    except Exception:
        return False
    try:
        ende = uhr() + sekunden
        puffer = b""
        letzte_frage = None
        while uhr() < ende:
            if letzte_frage is None or uhr() - letzte_frage >= 0.5:
                verbindung.write(b"HELLO?\n")
                letzte_frage = uhr()
            puffer += verbindung.read(256)
            for zeile in puffer.split(b"\n"):
                if zeile.strip().startswith(KENNUNG.encode()):
                    return True
            puffer = puffer[-1024:]
        return False
    except Exception:
        return False
    finally:
        try:
            verbindung.close()
        except Exception:
            pass


def anschluss_bestimmen(ports, eingabe=input, ausgabe=print, probe=None):
    """Wie port_waehlen, fragt aber nach, wenn es nicht eindeutig ist. Nie wird geraten.

    Ein einzelnes Geraet wird ohne Frage genommen, wenn probe(port) True liefert (es meldet
    sich als Touch-Launcher). Sonst (z. B. ein neues Display aus der Packung oder ein ganz
    anderes ESP32-Board) muss der Nutzer mit J bestaetigen. probe=None: display_meldet_sich.
    """
    try:
        port = port_waehlen(ports)
    except KeinDisplay:
        raise Abbruch("Kein Display gefunden. Bitte das Display per USB-Datenkabel "
                      "anstecken (nicht nur ein Ladekabel) und noch einmal versuchen. "
                      "Hilft das nicht: BOOT-Taste am Display gedrueckt halten, dabei das "
                      "USB-Kabel anstecken, Taste loslassen und noch einmal versuchen.")
    except MehrereDisplays as fehler:
        beschreibung = {p.device: getattr(p, "description", "") or "" for p in ports}
        ausgabe("Es sind mehrere ESP32-Geraete angesteckt:")
        for nummer, geraet in enumerate(fehler.liste, 1):
            zusatz = f"  ({beschreibung[geraet]})" if beschreibung.get(geraet) else ""
            ausgabe(f"  {nummer}) {geraet}{zusatz}")
        antwort = eingabe("Nummer des Displays eingeben (leer = abbrechen): ").strip()
        if antwort.isdigit() and 1 <= int(antwort) <= len(fehler.liste):
            return fehler.liste[int(antwort) - 1]
        raise Abbruch("Keine gueltige Auswahl, es wurde nichts geschrieben.")
    if (probe or display_meldet_sich)(port):
        return port
    try:
        antwort = eingabe(f"{port} gefunden. Es meldet sich nicht als Touch-Launcher (ein neues "
                          "Display aus der Packung tut das noch nicht). Ist das dein Display? (J/N) ")
    except EOFError:
        antwort = ""
    if antwort.strip().upper() == "J":
        return port
    raise Abbruch("Es wurde nichts geschrieben.")


def aufspielen(ports, datei=DATEI, eingabe=input, ausgabe=print, starten=None, probe=None):
    """Schreibt die Datei aufs gewaehlte Display. Rueckgabe: Exitcode (0 = Erfolg)."""
    if not Path(datei).is_file():
        raise Abbruch(f"Die Display-Datei fehlt: {datei}")
    port = anschluss_bestimmen(ports, eingabe, ausgabe, probe)
    ausgabe(f"Spiele {Path(datei).name} auf {port} auf. Bitte nichts abstecken ...")
    rueckgabe = (starten or esptool_starten)(esptool_argumente(port, datei))
    if rueckgabe != 0:
        raise Abbruch("Das Aufspielen ist fehlgeschlagen. Bitte das Display neu "
                      "anstecken (Kabel direkt am PC) und noch einmal versuchen. "
                      "Hilft das nicht: BOOT-Taste gedrueckt halten, anstecken, "
                      "Taste loslassen und noch einmal versuchen.")
    ausgabe("Fertig. Das Display startet neu.")
    return 0


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
        pakete_sicherstellen()
        from serial.tools import list_ports
        return aufspielen(list_ports.comports())
    except Abbruch as grund:
        print()
        print(str(grund))
        return 1


if __name__ == "__main__":
    sys.exit(main())
