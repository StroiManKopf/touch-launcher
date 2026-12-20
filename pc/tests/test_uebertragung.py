"""Tests für pc/uebertragung.py (Prüfsumme, Zeilen, KachelSender)."""
import base64
import queue
import sys
import threading
import time
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uebertragung  # noqa: E402

ICON = (bytes(range(256)) * 40)[:10092]
SATZ = [("steam", "Steam Ü", ICON), ("mail", "Post", bytes(10092))]


class FakeDisplay:
    """Liest gesendete Zeilen und antwortet wie das echte Display."""

    def __init__(self, antworten, fehler_nach=None):
        self.antworten = antworten
        self.zeilen = []
        self.fehler_nach = fehler_nach  # Zeile (Anfang), nach der ein Fehler kommt

    def senden(self, zeile):
        self.zeilen.append(zeile)
        if self.fehler_nach and zeile.startswith(self.fehler_nach):
            self.antworten.put("TILES ERR voll")
        elif zeile.startswith("TILES BEGIN"):
            self.antworten.put("TILES READY")
        elif zeile.startswith("ICON ") and zeile.endswith(" END"):
            self.antworten.put("TILE OK " + zeile.split()[1])
        elif zeile == "TILES END":
            crc = uebertragung.satz_crc(SATZ)
            self.antworten.put(f"TILES OK {crc:08x}")


class PruefsummeTest(unittest.TestCase):
    def test_crc_bekannt(self):
        self.assertEqual(uebertragung.satz_crc([("a", "B", bytes(10092))]),
                         zlib.crc32(b"a\x00B\x00" + bytes(10092)))

    def test_kachel_bytes_utf8(self):
        self.assertEqual(uebertragung.kachel_bytes("x", "Ü", b"\x01"),
                         b"x\x00\xc3\x9c\x00\x01")

    def test_leerer_satz(self):
        self.assertEqual(uebertragung.satz_crc([]), 0)


class ZeilenTest(unittest.TestCase):
    def test_zeilen(self):
        crc = uebertragung.satz_crc(SATZ)
        bloecke = uebertragung.satz_zeilen(SATZ, crc)
        self.assertEqual(len(bloecke), 4)
        self.assertEqual(bloecke[0], [f"TILES BEGIN 2 {crc:08x}"])
        block = bloecke[1]
        self.assertEqual(block[0], "TILE 0 steam Steam Ü")
        icons = block[1:-1]
        self.assertEqual(len(icons), 20)
        self.assertEqual(block[-1], "ICON 0 END")
        daten = b""
        for i, zeile in enumerate(icons):
            teile = zeile.split(" ")
            self.assertEqual(teile[:2], ["ICON", "0"])
            self.assertEqual(int(teile[2]), i * 512)
            daten += base64.b64decode(teile[3])
        self.assertEqual(len(base64.b64decode(icons[-1].split(" ")[3])), 364)
        self.assertEqual(daten, ICON)
        self.assertTrue(bloecke[2][0].startswith("TILE 1 mail Post"))
        self.assertEqual(bloecke[3], ["TILES END"])
        for block in bloecke:
            for zeile in block:
                self.assertLessEqual(len(zeile.encode("utf-8")), 1000)


class SenderTest(unittest.TestCase):
    def test_sender_erfolg(self):
        antworten = queue.Queue()
        antworten.put("TILES OK veraltet")  # alte Reste müssen verworfen werden
        display = FakeDisplay(antworten)
        sender = uebertragung.KachelSender(display.senden, antworten, warte_s=1.0)
        ergebnis = sender.senden_satz(SATZ)
        self.assertEqual(ergebnis, (True, f"{uebertragung.satz_crc(SATZ):08x}"))
        self.assertEqual(display.zeilen[0][:11], "TILES BEGIN")
        self.assertEqual(display.zeilen[-1], "TILES END")

    def test_sender_erfolg_mit_thread(self):
        zeilen = queue.Queue()
        antworten = queue.Queue()
        crc = uebertragung.satz_crc(SATZ)

        def display():
            while True:
                zeile = zeilen.get()
                if zeile.startswith("TILES BEGIN"):
                    antworten.put("TILES READY")
                elif zeile.endswith(" END") and zeile.startswith("ICON"):
                    antworten.put("TILE OK " + zeile.split()[1])
                elif zeile == "TILES END":
                    antworten.put(f"TILES OK {crc:08x}")
                    return

        thread = threading.Thread(target=display, daemon=True)
        thread.start()
        sender = uebertragung.KachelSender(zeilen.put, antworten, warte_s=2.0)
        self.assertEqual(sender.senden_satz(SATZ), (True, f"{crc:08x}"))
        thread.join(2)

    def test_display_darf_zum_speichern_laenger_brauchen(self):
        # Nach TILES END schreibt das Display bis zu 120 KB in seinen Speicher, bevor es TILES OK sagt.
        antworten = queue.Queue()
        display = FakeDisplay(antworten)
        crc = uebertragung.satz_crc(SATZ)

        def senden(zeile):
            if zeile == "TILES END":
                display.zeilen.append(zeile)
                threading.Timer(0.3, antworten.put, args=(f"TILES OK {crc:08x}",)).start()
            else:
                display.senden(zeile)

        sender = uebertragung.KachelSender(senden, antworten, warte_s=0.1, warte_speichern_s=1.0)
        self.assertEqual(sender.senden_satz(SATZ), (True, f"{crc:08x}"))

    def test_vorgabe_fuer_das_speichern_ist_grosszuegig(self):
        sender = uebertragung.KachelSender(print, queue.Queue())
        self.assertGreaterEqual(sender.warte_speichern_s, 15)

    def test_sender_zeitueberschreitung(self):
        gesendet = []
        sender = uebertragung.KachelSender(gesendet.append, queue.Queue(), warte_s=0.2)
        start = time.monotonic()
        self.assertEqual(sender.senden_satz(SATZ), (False, "timeout"))
        self.assertLess(time.monotonic() - start, 1.0)
        self.assertEqual(len(gesendet), 1)  # nur TILES BEGIN, dann Abbruch

    def test_sender_fehler(self):
        antworten = queue.Queue()
        display = FakeDisplay(antworten, fehler_nach="TILES BEGIN")
        sender = uebertragung.KachelSender(display.senden, antworten, warte_s=1.0)
        self.assertEqual(sender.senden_satz(SATZ), (False, "voll"))
        self.assertEqual(len(display.zeilen), 1)

    def test_sender_fehler_mitten_drin(self):
        antworten = queue.Queue()
        display = FakeDisplay(antworten, fehler_nach="ICON 0 END")
        sender = uebertragung.KachelSender(display.senden, antworten, warte_s=1.0)
        self.assertEqual(sender.senden_satz(SATZ), (False, "voll"))
        self.assertEqual(display.zeilen[-1], "ICON 0 END")

    def test_sender_falsche_crc(self):
        antworten = queue.Queue()
        display = FakeDisplay(antworten)
        antworten_alt = display.senden

        def senden(zeile):
            antworten_alt(zeile)
            if zeile == "TILES END":
                antworten.get_nowait()
                antworten.put("TILES OK 00000000")

        sender = uebertragung.KachelSender(senden, antworten, warte_s=1.0)
        self.assertEqual(sender.senden_satz(SATZ), (False, "crc"))


if __name__ == "__main__":
    unittest.main()
