"""Fuegt die Build-Ergebnisse zur fertigen Display-Datei zusammen.

Aufruf (aus dem Ordner launcher, nach dem Firmware-Bau):
    py -3.12 werkzeuge/firmware_paket.py
    py -3.12 werkzeuge/firmware_paket.py --nur-version   (nur VERSION.txt aus der vorhandenen .bin)

Liest aus firmware/build/ Bootloader, Partitionstabelle, boot_app0 und App und
schreibt firmware/fertig/touch-launcher.bin sowie firmware/fertig/VERSION.txt.

Die Datei ist ein Abbild ab Flash-Adresse 0x0 (Luecken mit 0xFF) und endet mit
dem letzten Byte der App. Sie wird NICHT auf die 16 MB des Flash aufgefuellt.
Dadurch erreicht sie die FFat-Partition (Kacheln) nie; das wird hier anhand der
Partitionstabelle geprueft.

Adressen (wie das Upload-Rezept der Arduino-ESP32-Plattform, boards.txt:
esp32s3.build.bootloader_addr=0x0, platform.txt: 0x8000 / 0xe000 / 0x10000):
    0x0      Bootloader
    0x8000   Partitionstabelle
    0xE000   boot_app0 (otadata, waehlt die erste App)
    0x10000  App

Die Teile werden unveraendert uebernommen (esptool "flash-mode keep"). Dieses
Werkzeug braucht kein esptool.
"""
import datetime
import hashlib
import os
import re
import struct
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
BUILD = WURZEL / "firmware" / "build"
FERTIG = WURZEL / "firmware" / "fertig"
PROJEKT = "TouchLauncher.ino"

TEILE = [  # (Adresse, Datei in firmware/build/)
    (0x0, f"{PROJEKT}.bootloader.bin"),
    (0x8000, f"{PROJEKT}.partitions.bin"),
    (0xE000, "boot_app0.bin"),
    (0x10000, f"{PROJEKT}.bin"),
]
PARTITION_MAGIC = 0x50AA
ABSCHLUSS_MAGIC = 0xEBEB


def zusammenfuegen(teile):
    """teile: Liste (Adresse, bytes). Rueckgabe: Abbild ab 0x0, Luecken 0xFF."""
    teile = sorted(teile, key=lambda t: t[0])
    ende = 0
    for adresse, daten in teile:
        if adresse < ende:
            raise ValueError(f"Teil bei 0x{adresse:X} ueberlappt den vorigen (endet bei 0x{ende:X})")
        ende = adresse + len(daten)
    abbild = bytearray(b"\xff" * ende)
    for adresse, daten in teile:
        abbild[adresse:adresse + len(daten)] = daten
    return bytes(abbild)


def partitionen(tabelle):
    """Liest eine binaere Partitionstabelle: Liste (Name, Typ, Untertyp, Adresse, Groesse)."""
    typen = {0: "app", 1: "data"}
    ergebnis = []
    for versatz in range(0, len(tabelle) - 31, 32):
        magic, typ, untertyp, adresse, groesse = struct.unpack_from("<HBBII", tabelle, versatz)
        if magic == ABSCHLUSS_MAGIC or magic != PARTITION_MAGIC:
            break  # MD5-Eintrag (0xEBEB) oder leer: Ende der Liste
        name = tabelle[versatz + 12:versatz + 28].split(b"\0")[0].decode("ascii")
        ergebnis.append((name, typen.get(typ, str(typ)), untertyp, adresse, groesse))
    return ergebnis


UNTERTYP_FAT = 0x81


def ffat_pruefen(tabelle, abbild_laenge):
    """Stellt sicher, dass das Abbild keine FFat-Partition beruehrt. Rueckgabe: (Adresse, Groesse)."""
    ffat = [p for p in partitionen(tabelle) if p[1] == "data" and p[2] == UNTERTYP_FAT]
    if not ffat:
        raise ValueError("Keine FFat-Partition in der Partitionstabelle gefunden")
    _, _, _, adresse, groesse = ffat[0]
    if abbild_laenge > adresse:
        raise ValueError(f"Abbild (0x{abbild_laenge:X} Byte) reicht in FFat (ab 0x{adresse:X})")
    return adresse, groesse


def benutzerpfad_spuren(abbild, benutzername=None):
    """Liefert die Namen der Suchbegriffe, die im Abbild vorkommen und auf einen Benutzerpfad hindeuten.

    Geprueft werden '\\Users\\', '/Users/' und der aktuelle Windows-Benutzername
    (Umgebung USERNAME, Gross-/Kleinschreibung egal). benutzername=None liest die Umgebung.
    """
    if benutzername is None:
        benutzername = os.environ.get("USERNAME", "")
    begriffe = [("\\Users\\", b"\\Users\\"), ("/Users/", b"/Users/")]
    if len(benutzername) >= 3:
        begriffe.append(("<Benutzername>", benutzername.encode("utf-8")))
    klein = abbild.lower()
    return [name for name, suche in begriffe if suche.lower() in klein]


def version_text(abbild, datum):
    """Inhalt von VERSION.txt: Versionsname (Bau-Datum), Pruefsumme und Groesse, ohne Commit-Kennung."""
    pruefsumme = hashlib.sha256(abbild).hexdigest()
    return f"Version: {datum}\nSHA-256: {pruefsumme}\nGroesse: {len(abbild)} Byte\n"


def datum_aus_version(text):
    """Das Datum aus einer vorhandenen VERSION.txt ('Version: JJJJ-MM-TT' oder altes 'Datum: ...') oder None."""
    treffer = re.search(r"^(?:Version|Datum): (\d{4}-\d{2}-\d{2})\s*$", text, re.MULTILINE)
    return treffer.group(1) if treffer else None


def nur_version():
    """Schreibt nur VERSION.txt aus der vorhandenen touch-launcher.bin (die .bin bleibt unveraendert)."""
    bild = FERTIG / "touch-launcher.bin"
    if not bild.is_file():
        sys.exit(f"Fehlt: {bild}")
    version = FERTIG / "VERSION.txt"
    datum = datum_aus_version(version.read_text(encoding="ascii")) if version.is_file() else None
    if datum is None:
        datum = datetime.datetime.fromtimestamp(bild.stat().st_mtime, datetime.timezone.utc).strftime("%Y-%m-%d")
    abbild = bild.read_bytes()
    version.write_text(version_text(abbild, datum), encoding="ascii", newline="\n")
    print(f"VERSION.txt: Version {datum}, SHA-256 {hashlib.sha256(abbild).hexdigest()}")


def main():
    if "--nur-version" in sys.argv[1:]:
        return nur_version()
    teile = []
    for adresse, name in TEILE:
        pfad = BUILD / name
        if not pfad.is_file():
            sys.exit(f"Fehlt: {pfad}. Erst die Firmware bauen.")
        teile.append((adresse, pfad.read_bytes()))
    abbild = zusammenfuegen(teile)
    tabelle = dict(teile)[0x8000]
    ffat_adresse, _ = ffat_pruefen(tabelle, len(abbild))
    spuren = benutzerpfad_spuren(abbild)
    if spuren:
        sys.exit("Abbild enthaelt Benutzerpfade (Treffer fuer: " + ", ".join(spuren) + "). "
                 "Nicht veroeffentlichen. Mit werkzeuge/firmware_bauen.py neu bauen.")

    FERTIG.mkdir(parents=True, exist_ok=True)
    (FERTIG / "touch-launcher.bin").write_bytes(abbild)
    pruefsumme = hashlib.sha256(abbild).hexdigest()
    datum = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    (FERTIG / "VERSION.txt").write_text(version_text(abbild, datum), encoding="ascii", newline="\n")
    print(f"touch-launcher.bin: {len(abbild)} Byte, endet bei 0x{len(abbild):X} "
          f"(FFat beginnt bei 0x{ffat_adresse:X})")
    print(f"SHA-256: {pruefsumme}")


if __name__ == "__main__":
    main()
