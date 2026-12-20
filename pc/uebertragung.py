"""Übertragung des Kachelsatzes an das Display (Prüfsumme, Zeilen, Quittungen).

Es wird kein serieller Port angefasst: KachelSender bekommt eine Funktion zum
Senden einer Zeile und eine Warteschlange mit den Antwortzeilen des Displays.
"""
import base64
import queue
import time
import zlib

STUECK = 512  # Icon-Bytes je ICON-Zeile


def kachel_bytes(kennung, name, icon):
    """Bytes einer Kachel für die Prüfsumme: kennung 00 name(UTF-8) 00 icon."""
    return kennung.encode("ascii") + b"\x00" + name.encode("utf-8") + b"\x00" + icon


def satz_crc(satz):
    """CRC-32 über alle Kacheln des Satzes (Liste aus (kennung, name, icon))."""
    crc = 0
    for kennung, name, icon in satz:
        crc = zlib.crc32(kachel_bytes(kennung, name, icon), crc)
    return crc


def satz_zeilen(satz, crc):
    """Zeilen des Protokolls als Blöcke; nach jedem Block kommt eine Antwort."""
    bloecke = [[f"TILES BEGIN {len(satz)} {crc:08x}"]]
    for i, (kennung, name, icon) in enumerate(satz):
        block = [f"TILE {i} {kennung} {name}"]
        for versatz in range(0, len(icon), STUECK):
            daten = base64.b64encode(icon[versatz:versatz + STUECK]).decode("ascii")
            block.append(f"ICON {i} {versatz} {daten}")
        block.append(f"ICON {i} END")
        bloecke.append(block)
    bloecke.append(["TILES END"])
    return bloecke


class KachelSender:
    """Schickt einen Kachelsatz Block für Block und wartet auf die Quittungen."""

    def __init__(self, senden, antworten, warte_s=5.0, warte_speichern_s=20.0):
        self.senden = senden          # Funktion: eine Zeile (str) senden
        self.antworten = antworten    # queue.Queue mit Antwortzeilen (str)
        self.warte_s = warte_s
        # Nach TILES END schreibt das Display den ganzen Satz (bis ca. 120 KB) in seinen Speicher
        self.warte_speichern_s = warte_speichern_s

    def _antwort(self, erwartet, warte_s):
        """Wartet auf die erwartete Zeile. Rückgabe: (True, Zeile) oder (False, Grund)."""
        ende = time.monotonic() + warte_s
        while True:
            rest = ende - time.monotonic()
            if rest <= 0:
                return False, "timeout"
            try:
                zeile = self.antworten.get(timeout=rest)
            except queue.Empty:
                return False, "timeout"
            if zeile.startswith("TILES ERR"):
                return False, zeile[len("TILES ERR"):].strip() or "unbekannt"
            if zeile.startswith(erwartet):
                return True, zeile
            # andere Zeilen (nicht zur Übertragung gehörig) werden übergangen

    def senden_satz(self, satz):
        """Überträgt den Satz. Rückgabe: (True, crc als 8 Hex) oder (False, grund)."""
        crc = satz_crc(satz)
        crc_text = f"{crc:08x}"
        # Reste früherer Antworten verwerfen
        while True:
            try:
                self.antworten.get_nowait()
            except queue.Empty:
                break
        bloecke = satz_zeilen(satz, crc)
        erwartet = ["TILES READY"] + [f"TILE OK {i}" for i in range(len(satz))]
        erwartet.append("TILES OK")
        for block, erwartung in zip(bloecke, erwartet):
            for zeile in block:
                self.senden(zeile)
            ok, antwort = self._antwort(erwartung, self.warte_speichern_s if erwartung == "TILES OK"
                                        else self.warte_s)
            if not ok:
                return False, antwort
        if antwort.split()[-1].lower() != crc_text:
            return False, "crc"
        return True, crc_text
